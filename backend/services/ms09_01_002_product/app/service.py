"""ms09-01-002 业务实现（DD02 §3.2 五个功能点）。"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import re
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.auth import Identity
from decp_common.config import get_settings
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders
from decp_common.ids import next_business_no, next_id
from decp_common.internal import build_internal_headers, call_service
from decp_common.redis_client import redis_delete, redis_get, redis_set
from decp_common.storage import get_storage

from .models import DataGradePolicy, DataProduct, OrgRef, ProductCategory
from .schemas import (
    CategoryAddRequest,
    CategoryUpdateRequest,
    PolicyAddRequest,
    PolicyUpdateRequest,
    ProductAddRequest,
    ProductFreezeRequest,
    ProductQueryRequest,
    ProductUpdateRequest,
)

BIZ_DOMAIN = "09"
GRADES = {"L1", "L2", "L3", "L4"}
PROD_FORMS = {"DATASET", "API", "REPORT"}
SENSITIVE_GRADES = {"L3", "L4"}
DELIVERY_MODES = {"API", "FILE", "ALL"}
CATALOG_CACHE_PREFIX = "decp:prod:catalog:"
CATALOG_CACHE_TTL = 300
CONSUME_DEDUPE_TTL = 2592000
COMPLIANCE_ADD_PATH = "/api.decp/ms01-03-001/compliance-review/add/v1"

logger = logging.getLogger("decp.product")

MOBILE_RE = re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)(\d{6})\d{8}(\d{3}[\dXx])(?!\d)")
EMAIL_RE = re.compile(r"([\w.+-]{1,2})[\w.+-]*(@[\w-]+\.[\w.-]+)")
MAX_SAMPLE_BYTES = 20 * 1024 * 1024


async def _commit(session: AsyncSession, *, duplicate_code: str = "000409", fail_code: str = "000500") -> None:
    """提交并翻译唯一约束/其他异常。"""

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError(duplicate_code, detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception as exc:  # noqa: BLE001 - 统一转业务码
        await session.rollback()
        raise BizError(fail_code, detail=str(exc)) from exc


async def _invalidate_catalog_cache() -> None:
    """目录与策略变更后失效检索缓存（DD02 §3.2.2.7）。"""

    await redis_delete(f"{CATALOG_CACHE_PREFIX}*")


async def _mgt_chain(session: AsyncSession, org_code: str) -> str:
    """组装管理组织链（自身 + 至多 5 级祖���），只读 P_ORG。"""

    chain: list[str] = []
    current = org_code
    for _ in range(5):
        if not current:
            break
        org = await session.scalar(
            select(OrgRef)
            .where(OrgRef.ORG_CODE == current, OrgRef.VALID_FLAG == "1")
            .execution_options(skip_org_scope=True)
        )
        if org is None:
            break
        chain.append(org.ORG_CODE)
        current = org.PARENT_ORG_CODE or ""
    return ",".join(chain) or org_code


async def _ensure_supplier_verified(session: AsyncSession, org_code: str | None) -> None:
    """供方组织实名守卫：USCC 已登记且组织有效（不跨服务写库）。"""

    if not org_code:
        raise BizError("010010", message="供方组织缺失，无法核验实名信息")
    org = await session.scalar(
        select(OrgRef)
        .where(OrgRef.ORG_CODE == org_code, OrgRef.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if org is None or org.STATUS != "ACTIVE" or not org.USCC_ENCRYPT:
        raise BizError("010010", detail={"orgCode": org_code})


async def _leaf_category(session: AsyncSession, category_code: str) -> ProductCategory:
    """校验分类存在、有效且为叶子节点（R-PROD-003）。"""

    category = await session.scalar(
        select(ProductCategory).where(
            ProductCategory.CATEGORY_CODE == category_code,
            ProductCategory.VALID_FLAG == "1",
        )
    )
    if category is None or category.STATUS != "ACTIVE" or category.LEAF_FLAG != "1":
        raise BizError("090503", detail={"categoryCode": category_code})
    return category


async def _active_policy_exists(session: AsyncSession, grade: str) -> None:
    """校验该分级存在日期有效的 ACTIVE 策略（R-PROD-002）。"""

    today = dt.date.today()
    policy_id = await session.scalar(
        select(DataGradePolicy.ID).where(
            DataGradePolicy.GRADE == grade,
            DataGradePolicy.STATUS == "ACTIVE",
            DataGradePolicy.VALID_FLAG == "1",
            DataGradePolicy.EFFECTIVE_DATE <= today,
            DataGradePolicy.EXPIRE_DATE >= today,
        )
    )
    if policy_id is None:
        raise BizError("090502", detail={"grade": grade})


def _mask_sample(data: bytes, grade: str) -> tuple[bytes, str]:
    """样本脱敏：L3 及以上强制字段级掩码，返回（脱敏字节, MASK_FLAG）。"""

    if grade not in SENSITIVE_GRADES:
        return data, "0"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        # 无法解析的二进制样本不能保证字段级脱敏，拒绝落库
        raise BizError("090504", detail="样本非文本格式，无法完成字段级脱敏") from exc
    masked = MOBILE_RE.sub(r"\1****\2", text)
    masked = ID_CARD_RE.sub(r"\1********\2", masked)
    masked = EMAIL_RE.sub(r"\1***\2", masked)
    return masked.encode("utf-8"), "1"


def _mask_sample_path(path: str | None, grade: str, role_code: str) -> str | None:
    """检索视图按策略隐藏 L3 及以上样本路径（R-PROD-004）。"""

    if path and grade in SENSITIVE_GRADES and role_code != "SUPPLIER_STAFF":
        return "***"
    return path


async def _category_depth(session: AsyncSession, parent_code: str) -> int:
    """计算给定分类自身的层级深度（根为 1），最多回溯 5 层。"""

    depth = 0
    current: str | None = parent_code
    for _ in range(5):
        if not current:
            break
        depth += 1
        category = await session.scalar(
            select(ProductCategory).where(ProductCategory.CATEGORY_CODE == current)
        )
        if category is None:
            if depth == 1:
                raise BizError("000404", message="父分类不存在")
            break
        current = category.PARENT_CODE
    return depth


def _require_policy_activator(identity: Identity) -> None:
    """策略启用须合规岗确认（IND-01）。"""

    if identity.role_code not in {"COMP_OFFICER", "SYS_ADMIN"}:
        raise BizError("010007", message="策略启用须 COMP_OFFICER 确认")


async def _policy_overlap(
    session: AsyncSession,
    *,
    grade: str,
    effective_date: dt.date,
    expire_date: dt.date,
    exclude_code: str | None = None,
) -> bool:
    """同分级是否存在日期重叠的其他 ACTIVE 策略。"""

    stmt = select(DataGradePolicy.ID).where(
        DataGradePolicy.GRADE == grade,
        DataGradePolicy.STATUS == "ACTIVE",
        DataGradePolicy.VALID_FLAG == "1",
        DataGradePolicy.EFFECTIVE_DATE <= expire_date,
        DataGradePolicy.EXPIRE_DATE >= effective_date,
    )
    if exclude_code:
        stmt = stmt.where(DataGradePolicy.POLICY_CODE != exclude_code)
    return await session.scalar(stmt) is not None


async def _submit_review(session: AsyncSession, prod_no: str, headers: DecpHeaders) -> str | None:
    """调用合规审查 I-COMP-001 创建审查单（T2 独立事务，失败可重试）。"""

    try:
        data = await call_service(
            get_settings().svc_compliance,
            COMPLIANCE_ADD_PATH,
            {"prodNo": prod_no, "applicantUser": headers.user_no},
            headers=build_internal_headers(headers),
            timeout=5.0,
        )
    except BizError as exc:
        logger.warning("submit compliance review failed prodNo=%s code=%s", prod_no, exc.code)
        return None
    review_no = str((data or {}).get("reviewNo") or "")
    if not review_no:
        logger.warning("compliance review returned empty reviewNo prodNo=%s data=%s", prod_no, data)
        return None
    return review_no


async def register_product(
    session: AsyncSession, req: ProductAddRequest, headers: DecpHeaders
) -> dict:
    """F-PROD-001 产品登记（五要素→叶子分类→策略→实名→落库 DRAFT）。"""

    missing = [
        name
        for name, value in (
            ("prodName", req.prod_name),
            ("categoryCode", req.category_code),
            ("grade", req.grade),
            ("sourceDesc", req.source_desc),
            ("samplePath", req.sample_path),
            ("prodForm", req.prod_form),
        )
        if not (value or "").strip()
    ]
    if missing:
        raise BizError("090501", detail={"missing": missing})
    if req.grade not in GRADES:
        raise BizError("090501", detail={"grade": req.grade, "allowed": sorted(GRADES)})
    if req.prod_form not in PROD_FORMS:
        raise BizError("090501", detail={"prodForm": req.prod_form, "allowed": sorted(PROD_FORMS)})

    await _leaf_category(session, req.category_code)
    await _active_policy_exists(session, req.grade)
    await _ensure_supplier_verified(session, headers.org_no)

    prod_no = await next_business_no("DP", width=6)
    now = dt.datetime.now()
    sample_path = (req.sample_path or "").strip() or None
    product = DataProduct(
        ID=next_id(),
        PROD_NO=prod_no,
        PROD_NAME=req.prod_name.strip(),
        PROD_FORM=req.prod_form,
        CATEGORY_CODE=req.category_code,
        GRADE=req.grade,
        SOURCE_DESC=req.source_desc.strip(),
        SAMPLE_PATH=sample_path,
        MASK_FLAG="1" if sample_path else "0",
        VERSION_NO=1,
        STATUS="DRAFT",
        SUPPLIER_ORG=headers.org_no or "",
        ORG_CODE=headers.org_no or "",
        MGT_ORG_CODE=await _mgt_chain(session, headers.org_no or ""),
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=now,
    )
    session.add(product)
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=prod_no,
        action_type="ADD",
        before={},
        after=to_snapshot(product),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()

    # 步骤 6：送审创建审查单，成功后产品置 PENDING（独立事务 T2）
    review_no = await _submit_review(session, prod_no, headers)
    if review_no:
        before = to_snapshot(product)
        product.STATUS = "PENDING"
        product.UPD_USER = headers.user_no
        product.UPD_TIME = dt.datetime.now()
        await session.flush()
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=prod_no,
            action_type="UPDATE",
            before=before,
            after=to_snapshot(product),
            headers=headers,
        )
        await _commit(session, duplicate_code="000409", fail_code="080004")
        await _invalidate_catalog_cache()

    return {
        "prodNo": prod_no,
        "status": product.STATUS,
        "versionNo": product.VERSION_NO,
        "maskFlag": product.MASK_FLAG,
        "reviewNo": review_no,
    }


async def upload_sample(
    session: AsyncSession, prod_no: str | None, file: UploadFile, headers: DecpHeaders
) -> dict:
    """I-PROD-002 样本上传：L3 及以上脱敏后写私有桶。

    prodNo 为空时用于登记前上传样本，写入 prod-sample/staging/{org}，
    返回的 samplePath 作为 I-PROD-001 的入参；prodNo 存在时回写产品档案。
    """

    product = None
    grade = "L3"  # 登记前无法得知分级，按最严口径脱敏
    if prod_no:
        product = await session.scalar(
            select(DataProduct)
            .where(DataProduct.PROD_NO == prod_no)
            .execution_options(skip_org_scope=True)
        )
        if product is None or product.STATUS == "INVALID":
            raise BizError("090506", detail={"prodNo": prod_no})
        grade = product.GRADE

    content = await file.read()
    if not content:
        raise BizError("090504", detail="样本内容为空")
    if len(content) > MAX_SAMPLE_BYTES:
        raise BizError("090504", detail=f"样本超过 {MAX_SAMPLE_BYTES // (1024 * 1024)}MB 限制")

    masked, mask_flag = _mask_sample(content, grade)
    digest = hashlib.sha256(content).hexdigest()[:16]
    suffix = Path(file.filename or "").suffix.lower()
    if len(suffix) > 10 or not suffix[1:].isalnum():
        suffix = ""
    if product is not None:
        object_key = f"prod-sample/{product.PROD_NO}/v{product.VERSION_NO}/{digest}{suffix}"
    else:
        org_segment = re.sub(r"[^0-9A-Za-z_-]", "", headers.org_no or "unknown") or "unknown"
        object_key = f"prod-sample/staging/{org_segment}/{digest}{suffix}"
    try:
        await get_storage().put(
            masked, key=object_key, content_type=file.content_type or "application/octet-stream"
        )
    except Exception as exc:  # noqa: BLE001 - 存储失败统一 090504
        raise BizError("090504", detail=str(exc)) from exc

    if product is None:
        return {
            "prodNo": None,
            "samplePath": object_key,
            "maskFlag": mask_flag,
            "uploadTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    before = to_snapshot(product)
    product.SAMPLE_PATH = object_key
    product.MASK_FLAG = mask_flag
    product.UPD_USER = headers.user_no
    product.UPD_TIME = dt.datetime.now()
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=product.PROD_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(product),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="090504")
    await _invalidate_catalog_cache()
    return {
        "prodNo": product.PROD_NO,
        "samplePath": object_key,
        "maskFlag": mask_flag,
        "uploadTime": product.UPD_TIME.strftime("%Y-%m-%d %H:%M:%S"),
    }


async def query_products(
    session: AsyncSession, req: ProductQueryRequest, identity: Identity
) -> dict:
    """F-PROD-003 产品目录检索（组织隔离由基座钩子注入，热点走 Redis）。"""

    if req.grade and req.grade not in GRADES:
        raise BizError("000400", message="分级取值非法")
    if req.prod_form and req.prod_form not in PROD_FORMS:
        raise BizError("000400", message="产品形态取值非法")
    if req.status and req.status not in {"DRAFT", "PENDING", "ACTIVE", "SUSPENDED", "INVALID"}:
        raise BizError("000400", message="产品状态取值非法")

    scope_key = json.dumps(
        {
            "org": identity.org_no,
            "role": identity.role_code,
            "keyword": req.keyword,
            "prodNo": req.prod_no,
            "categoryCode": req.category_code,
            "prodForm": req.prod_form,
            "grade": req.grade,
            "status": req.status,
            "supplierOrg": req.supplier_org,
            "pageNum": req.page_num,
            "pageSize": req.page_size,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = f"{CATALOG_CACHE_PREFIX}{hashlib.sha256(scope_key.encode('utf-8')).hexdigest()[:16]}"
    cached = await redis_get(cache_key)
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            pass

    stmt = select(DataProduct).where(DataProduct.VALID_FLAG == "1")
    if req.prod_no:
        stmt = stmt.where(DataProduct.PROD_NO == req.prod_no)
    if req.keyword:
        stmt = stmt.where(DataProduct.PROD_NAME.like(f"%{req.keyword.strip()}%"))
    if req.category_code:
        stmt = stmt.where(DataProduct.CATEGORY_CODE == req.category_code)
    if req.prod_form:
        stmt = stmt.where(DataProduct.PROD_FORM == req.prod_form)
    if req.grade:
        stmt = stmt.where(DataProduct.GRADE == req.grade)
    if req.supplier_org:
        stmt = stmt.where(DataProduct.SUPPLIER_ORG == req.supplier_org)
    if identity.role_code == "BUYER_STAFF":
        # 需方仅见 ACTIVE 已挂牌脱敏视图（DD02 §3.2.3 步骤 1）
        stmt = stmt.where(DataProduct.STATUS == "ACTIVE")
    elif req.status:
        stmt = stmt.where(DataProduct.STATUS == req.status)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await session.scalars(
            stmt.order_by(DataProduct.CRT_TIME.desc())
            .offset((req.page_num - 1) * req.page_size)
            .limit(req.page_size)
        )
    ).all()
    prod_list = [
        {
            "prodNo": row.PROD_NO,
            "prodName": row.PROD_NAME,
            "prodForm": row.PROD_FORM,
            "categoryCode": row.CATEGORY_CODE,
            "grade": row.GRADE,
            "supplierOrg": row.SUPPLIER_ORG,
            "versionNo": row.VERSION_NO,
            "status": row.STATUS,
            "samplePath": _mask_sample_path(row.SAMPLE_PATH, row.GRADE, identity.role_code),
            "maskFlag": row.MASK_FLAG,
            "readOnly": row.STATUS == "INVALID",
            "crtTime": row.CRT_TIME.strftime("%Y-%m-%d %H:%M:%S") if row.CRT_TIME else None,
            "updTime": row.UPD_TIME.strftime("%Y-%m-%d %H:%M:%S") if row.UPD_TIME else None,
        }
        for row in rows
    ]
    result = {
        "total": total,
        "prodList": prod_list,
        "maskFlag": "1",
        "pageNum": req.page_num,
        "pageSize": req.page_size,
    }
    await redis_set(cache_key, json.dumps(result, ensure_ascii=False), CATALOG_CACHE_TTL)
    return result


async def update_product(
    session: AsyncSession, req: ProductUpdateRequest, headers: DecpHeaders
) -> dict:
    """F-PROD-004 产品变更：版本乐观锁 + 升版重审/发布回写/拒绝回写。"""

    change_type = req.change_type.upper()
    if change_type not in {"INFO_CHANGE", "LISTING_PUBLISH", "REVIEW_REJECT"}:
        raise BizError("000400", message="changeType 仅支持 INFO_CHANGE/LISTING_PUBLISH/REVIEW_REJECT")

    product = await session.scalar(
        select(DataProduct)
        .where(DataProduct.PROD_NO == req.prod_no)
        .execution_options(skip_org_scope=True)
    )
    if product is None:
        raise BizError("000404", message="产品不存在")
    if product.STATUS == "INVALID":
        raise BizError("090506", detail={"prodNo": req.prod_no})
    if product.VERSION_NO != req.version_no:
        raise BizError("090505", detail={"currentVersion": product.VERSION_NO})

    before = to_snapshot(product)
    if change_type == "INFO_CHANGE":
        new_name = (req.prod_name or product.PROD_NAME or "").strip()
        new_source = (req.source_desc or product.SOURCE_DESC or "").strip()
        new_category = req.category_code or product.CATEGORY_CODE
        new_grade = req.grade or product.GRADE
        missing = [
            name
            for name, value in (
                ("prodName", new_name),
                ("sourceDesc", new_source),
                ("categoryCode", new_category),
                ("grade", new_grade),
            )
            if not value
        ]
        if missing:
            raise BizError("090501", detail={"missing": missing})
        if new_grade not in GRADES:
            raise BizError("090501", detail={"grade": new_grade})
        if req.prod_form and req.prod_form not in PROD_FORMS:
            raise BizError("090501", detail={"prodForm": req.prod_form})
        if req.category_code and req.category_code != product.CATEGORY_CODE:
            await _leaf_category(session, req.category_code)
        if new_grade != product.GRADE:
            await _active_policy_exists(session, new_grade)

        product.PROD_NAME = new_name
        product.SOURCE_DESC = new_source
        product.CATEGORY_CODE = new_category
        product.GRADE = new_grade
        if req.prod_form:
            product.PROD_FORM = req.prod_form
        if req.sample_path:
            product.SAMPLE_PATH = req.sample_path.strip()
        product.VERSION_NO += 1
        product.STATUS = "PENDING"
    elif change_type == "LISTING_PUBLISH":
        # 挂牌审核通过回写 ACTIVE，不升版（DD02 §3.2.4 步骤 6）
        product.STATUS = "ACTIVE"
    else:
        # 审查拒绝回写 DRAFT，整改重报（DD02 §3.2.4 步骤 5）
        product.STATUS = "DRAFT"

    product.UPD_USER = headers.user_no
    product.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=product.PROD_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(product),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    if change_type == "INFO_CHANGE":
        # 步骤 4：送审新版本（独立事务 T2，失败保持 PENDING 可重试）
        await _submit_review(session, product.PROD_NO, headers)
    return {
        "prodNo": product.PROD_NO,
        "status": product.STATUS,
        "versionNo": product.VERSION_NO,
        "auditLogNo": log_no,
    }


async def freeze_product(
    session: AsyncSession, req: ProductFreezeRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """F-PROD-005 下架/恢复/归档（ARCHIVE 置 INVALID 且 VALID_FLAG=0）。"""

    operate_type = req.operate_type.upper()
    if operate_type not in {"SUSPEND", "RESUME", "ARCHIVE"}:
        raise BizError("000400", message="operateType 仅支持 SUSPEND/RESUME/ARCHIVE")
    if not req.reason.strip():
        raise BizError("000400", message="操作原因不能为空")

    product = await session.scalar(
        select(DataProduct)
        .where(DataProduct.PROD_NO == req.prod_no)
        .execution_options(skip_org_scope=True)
    )
    if product is None:
        raise BizError("000404", message="产品不存在")
    if product.STATUS == "INVALID":
        raise BizError("090506", detail={"prodNo": req.prod_no})

    before = to_snapshot(product)
    if operate_type == "SUSPEND":
        if product.STATUS != "ACTIVE":
            raise BizError("090505", message="仅 ACTIVE 产品可下架")
        listing_effect = "挂牌暂停"
        product.STATUS = "SUSPENDED"
    elif operate_type == "RESUME":
        if product.STATUS != "SUSPENDED":
            raise BizError("090505", message="仅 SUSPENDED 产品可恢复")
        listing_effect = "挂牌恢复"
        product.STATUS = "ACTIVE"
    else:
        if product.STATUS not in {"ACTIVE", "SUSPENDED"}:
            raise BizError("090505", message="仅 ACTIVE/SUSPENDED 产品可归档")
        if req.approve_flag != "1":
            raise BizError("010007", message="归档须 OPS_MGR 审批通过")
        if identity.role_code not in {"OPS_MGR", "SYS_ADMIN"}:
            raise BizError("010007", message="归档审批须 OPS_MGR 角色")
        listing_effect = "挂牌终止，不可再挂牌或被下单"
        product.STATUS = "INVALID"
        product.VALID_FLAG = "0"

    product.UPD_USER = headers.user_no
    product.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=product.PROD_NO,
        action_type="DELETE" if operate_type == "ARCHIVE" else "UPDATE",
        before=before,
        after=to_snapshot(product),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    return {
        "prodNo": product.PROD_NO,
        "status": product.STATUS,
        "listingEffect": listing_effect,
        "auditLogNo": log_no,
    }


async def add_category(
    session: AsyncSession, req: CategoryAddRequest, headers: DecpHeaders
) -> dict:
    """I-PROD-006 分类新增：深度≤3，父节点转非叶子。"""

    exists = await session.scalar(
        select(ProductCategory.ID).where(ProductCategory.CATEGORY_CODE == req.category_code)
    )
    if exists is not None:
        raise BizError("000409", message="分类编码已存在")

    parent = None
    depth = 1
    if req.parent_code:
        parent = await session.scalar(
            select(ProductCategory).where(ProductCategory.CATEGORY_CODE == req.parent_code)
        )
        if parent is None:
            raise BizError("000404", message="父分类不存在")
        if parent.STATUS != "ACTIVE" or parent.VALID_FLAG != "1":
            raise BizError("000404", message="父分类已失效")
        depth = await _category_depth(session, req.parent_code) + 1
        if depth > 3:
            raise BizError("090508", detail={"parentCode": req.parent_code})

    now = dt.datetime.now()
    if parent is not None:
        parent.LEAF_FLAG = "0"
        parent.UPD_USER = headers.user_no
        parent.UPD_TIME = now
    category = ProductCategory(
        ID=next_id(),
        CATEGORY_CODE=req.category_code,
        CATEGORY_NAME=req.category_name.strip(),
        PARENT_CODE=req.parent_code or None,
        LEAF_FLAG="1",
        SORT_NO=req.sort_no,
        STATUS="ACTIVE",
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=now,
    )
    session.add(category)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=category.CATEGORY_CODE,
        action_type="ADD",
        before={},
        after=to_snapshot(category),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    return {
        "operateResult": "SUCCESS",
        "categoryCode": category.CATEGORY_CODE,
        "leafFlag": category.LEAF_FLAG,
        "auditLogNo": log_no,
    }


async def update_category(
    session: AsyncSession, req: CategoryUpdateRequest, headers: DecpHeaders
) -> dict:
    """I-PROD-007 分类修改：改名/排序/失效（挂载守卫）。"""

    category = await session.scalar(
        select(ProductCategory).where(ProductCategory.CATEGORY_CODE == req.category_code)
    )
    if category is None or category.VALID_FLAG != "1":
        raise BizError("000404", message="分类不存在")
    before = to_snapshot(category)

    if req.status:
        status = req.status.upper()
        if status not in {"ACTIVE", "INVALID"}:
            raise BizError("000400", message="分类状态仅支持 ACTIVE/INVALID")
        if status == "INVALID":
            mounted = await session.scalar(
                select(func.count())
                .select_from(DataProduct)
                .where(
                    DataProduct.CATEGORY_CODE == req.category_code,
                    DataProduct.VALID_FLAG == "1",
                )
                .execution_options(skip_org_scope=True)
            )
            if mounted:
                raise BizError("090507", detail={"mounted": int(mounted)})
            category.STATUS = "INVALID"
            category.VALID_FLAG = "0"
        else:
            category.STATUS = "ACTIVE"
    if req.category_name:
        category.CATEGORY_NAME = req.category_name.strip()
    if req.sort_no is not None:
        category.SORT_NO = req.sort_no

    category.UPD_USER = headers.user_no
    category.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=category.CATEGORY_CODE,
        action_type="DELETE" if category.STATUS == "INVALID" else "UPDATE",
        before=before,
        after=to_snapshot(category),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    return {
        "operateResult": "SUCCESS",
        "categoryCode": category.CATEGORY_CODE,
        "leafFlag": category.LEAF_FLAG,
        "status": category.STATUS,
        "auditLogNo": log_no,
    }


async def add_policy(
    session: AsyncSession, req: PolicyAddRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-PROD-008 分级策略新增：日期校验 + 同分级 ACTIVE 重叠守卫。"""

    grade = req.grade.upper()
    status = req.status.upper()
    if grade not in GRADES:
        raise BizError("000400", message="分级取值非法")
    if status not in {"DRAFT", "ACTIVE"}:
        raise BizError("000400", message="策略状态仅支持 DRAFT/ACTIVE")
    if req.delivery_mode_limit not in DELIVERY_MODES:
        raise BizError("000400", message="交付方式限制取值非法")
    if req.approval_required not in {"0", "1"}:
        raise BizError("000400", message="额外审批标志取值非法")
    if req.expire_date < req.effective_date:
        raise BizError("090509")
    if status == "ACTIVE":
        _require_policy_activator(identity)
        if await _policy_overlap(
            session,
            grade=grade,
            effective_date=req.effective_date,
            expire_date=req.expire_date,
        ):
            raise BizError("000409", message="同分级已存在重叠的 ACTIVE 策略")

    policy_code = (req.policy_code or "").strip()
    if policy_code:
        exists = await session.scalar(
            select(DataGradePolicy.ID).where(DataGradePolicy.POLICY_CODE == policy_code)
        )
        if exists is not None:
            raise BizError("000409", message="策略编码已存在")
    else:
        policy_code = await next_business_no(f"GP{grade}", width=4)

    policy = DataGradePolicy(
        ID=next_id(),
        POLICY_CODE=policy_code,
        GRADE=grade,
        MASK_RULE=req.mask_rule,
        DELIVERY_MODE_LIMIT=req.delivery_mode_limit,
        APPROVAL_REQUIRED=req.approval_required,
        EFFECTIVE_DATE=req.effective_date,
        EXPIRE_DATE=req.expire_date,
        STATUS=status,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=dt.datetime.now(),
    )
    session.add(policy)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=policy.POLICY_CODE,
        action_type="ADD",
        before={},
        after=to_snapshot(policy),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    return {
        "operateResult": "SUCCESS",
        "policyCode": policy.POLICY_CODE,
        "policyStatus": policy.STATUS,
        "auditLogNo": log_no,
    }


async def update_policy(
    session: AsyncSession, req: PolicyUpdateRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-PROD-009 分级策略修改：INVALID 保留不删。"""

    policy = await session.scalar(
        select(DataGradePolicy).where(DataGradePolicy.POLICY_CODE == req.policy_code)
    )
    if policy is None or policy.VALID_FLAG != "1":
        raise BizError("000404", message="策略不存在")
    before = to_snapshot(policy)

    effective_date = req.effective_date or policy.EFFECTIVE_DATE
    expire_date = req.expire_date or policy.EXPIRE_DATE
    if expire_date < effective_date:
        raise BizError("090509")
    if req.delivery_mode_limit and req.delivery_mode_limit not in DELIVERY_MODES:
        raise BizError("000400", message="交付方式限制取值非法")
    if req.approval_required and req.approval_required not in {"0", "1"}:
        raise BizError("000400", message="额外审批标志取值非法")

    status = (req.status or "").upper()
    if status and status not in {"DRAFT", "ACTIVE", "INVALID"}:
        raise BizError("000400", message="策略状态仅支持 DRAFT/ACTIVE/INVALID")
    if status == "ACTIVE":
        _require_policy_activator(identity)
        if await _policy_overlap(
            session,
            grade=policy.GRADE,
            effective_date=effective_date,
            expire_date=expire_date,
            exclude_code=policy.POLICY_CODE,
        ):
            raise BizError("000409", message="同分级已存在重叠的 ACTIVE 策略")

    if req.mask_rule:
        policy.MASK_RULE = req.mask_rule
    if req.delivery_mode_limit:
        policy.DELIVERY_MODE_LIMIT = req.delivery_mode_limit
    if req.approval_required:
        policy.APPROVAL_REQUIRED = req.approval_required
    policy.EFFECTIVE_DATE = effective_date
    policy.EXPIRE_DATE = expire_date
    if status == "ACTIVE":
        policy.STATUS = "ACTIVE"
        policy.VALID_FLAG = "1"
    elif status == "INVALID":
        # INVALID 保留记录备查，不物理删除（MD02 §3.3）
        policy.STATUS = "INVALID"
        policy.VALID_FLAG = "0"
    elif status == "DRAFT":
        policy.STATUS = "DRAFT"

    policy.UPD_USER = headers.user_no
    policy.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=policy.POLICY_CODE,
        action_type="DELETE" if policy.STATUS == "INVALID" else "UPDATE",
        before=before,
        after=to_snapshot(policy),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    await _invalidate_catalog_cache()
    return {
        "operateResult": "SUCCESS",
        "policyCode": policy.POLICY_CODE,
        "policyStatus": policy.STATUS,
        "auditLogNo": log_no,
    }


async def unlock_product(session: AsyncSession, *, prod_no: str, review_no: str) -> bool:
    """消费审查通过事件：确认 PENDING 产品已取得挂牌资格。

    产品状态仍保持 PENDING，待挂牌审核通过后由挂牌模块回写 ACTIVE
    （BM03 状态机：审查通过 + 挂牌发布 → ACTIVE）。
    """

    product = await session.scalar(
        select(DataProduct)
        .where(DataProduct.PROD_NO == prod_no)
        .execution_options(skip_org_scope=True)
    )
    if product is None or product.STATUS != "PENDING":
        return False
    await redis_set(f"decp:prod:approved:{prod_no}", review_no or "1", CONSUME_DEDUPE_TTL)
    await _invalidate_catalog_cache()
    return True
