"""ms01-01-001 业务实现（DD01 §3.2）。"""

from __future__ import annotations

import datetime as dt
import re

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.crypto import encrypt_field, mask_id_card, mask_mobile, mask_uscc
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders
from decp_common.ids import next_business_no, next_id, org_prefix
from decp_common.pagination import page_result
from decp_common.redis_client import get_redis
from decp_common.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

from .models import Org, Role, StdCode, User, UserRole
from .schemas import (
    OrgAddRequest,
    OrgUpdateRequest,
    RegisterRequest,
    RoleUpdateRequest,
    StdCodeUpdateRequest,
    TokenApplyRequest,
    TokenRefreshRequest,
    UserQueryRequest,
    UserRoleAddRequest,
)

PASSWORD_RE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,20}$")
ID_CARD_RE = re.compile(r"^\d{17}[\dXx]$")
BIZ_DOMAIN = "01"


async def _commit(session: AsyncSession, *, duplicate_code: str, fail_code: str = "000500") -> None:
    """提交并翻译唯一约束/其他异常。"""

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError(duplicate_code, detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        raise BizError(fail_code, detail=str(exc)) from exc


async def _mgt_chain(session: AsyncSession, org_code: str) -> str:
    """组装管理组织链（自身 + 至多 5 级祖先）。"""

    chain: list[str] = []
    current = org_code
    for _ in range(5):
        if not current:
            break
        org = await session.scalar(select(Org).where(Org.ORG_CODE == current, Org.VALID_FLAG == "1"))
        if org is None:
            if not chain:
                raise BizError("000404", message="组织不存在")
            break
        chain.append(org.ORG_CODE)
        current = org.PARENT_ORG_CODE or ""
    return ",".join(chain)


async def _active_role(session: AsyncSession, user_no: str) -> tuple[str, str]:
    """取用户当前生效角色与数据范围。"""

    stmt = (
        select(UserRole.ROLE_CODE, Role.DATA_SCOPE)
        .join(Role, Role.ROLE_CODE == UserRole.ROLE_CODE)
        .where(
            UserRole.USER_NO == user_no,
            UserRole.VALID_FLAG == "1",
            Role.VALID_FLAG == "1",
            Role.STATUS == "ACTIVE",
        )
        .order_by(UserRole.GRANT_TIME.asc())
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise BizError("010007", message="用户未分配有效角色")
    return row[0], row[1]


async def register(session: AsyncSession, req: RegisterRequest, headers: DecpHeaders) -> dict:
    """F-USER-001 用户注册与实名认证。"""

    if not PASSWORD_RE.match(req.password):
        raise BizError("010002")
    if not ID_CARD_RE.match(req.id_card_no):
        raise BizError("000400", message="证件号格式不正确")
    if req.user_type not in {"STAFF", "EXTERNAL", "SYSTEM"}:
        raise BizError("000400", message="用户类型非法")

    org = await session.scalar(
        select(Org)
        .where(Org.ORG_CODE == req.org_code, Org.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if org is None or org.STATUS != "ACTIVE":
        raise BizError("010003", message="组织不存在或已冻结")

    id_card_encrypt = encrypt_field(req.id_card_no)
    duplicated = await session.scalar(
        select(User.ID)
        .where(User.ID_CARD_NO_ENCRYPT == id_card_encrypt)
        .execution_options(skip_org_scope=True)
    )
    if duplicated is not None:
        raise BizError("010001")

    seq = (await next_business_no("US", width=6))[-6:]
    user_no = f"U{org_prefix(req.org_code)}{seq}"
    now = dt.datetime.now()
    user = User(
        ID=next_id(),
        USER_NO=user_no,
        USER_NAME=req.user_name,
        USER_TYPE=req.user_type,
        ID_CARD_NO_ENCRYPT=id_card_encrypt,
        ID_CARD_NO_MASK=mask_id_card(req.id_card_no),
        MOBILE_ENCRYPT=encrypt_field(req.mobile),
        MOBILE_MASK=mask_mobile(req.mobile),
        EMAIL=req.email,
        PWD_HASH=hash_password(req.password),
        PWD_EXPIRE_TIME=dt.date.today() + dt.timedelta(days=90),
        ORG_CODE=org.ORG_CODE,
        MGT_ORG_CODE=await _mgt_chain(session, org.ORG_CODE),
        STATUS="ACTIVE",
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=now,
    )
    session.add(user)
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=user_no,
        action_type="ADD",
        before={},
        after=to_snapshot(user),
        headers=headers,
    )
    await _commit(session, duplicate_code="010001", fail_code="080004")
    return {
        "userNo": user_no,
        "status": "ACTIVE",
        "maskIdCard": user.ID_CARD_NO_MASK,
        "crtTime": now.strftime("%Y-%m-%d %H:%M:%S"),
    }


async def query_users(session: AsyncSession, req: UserQueryRequest) -> dict:
    """F-USER-002 用户查询（组织隔离由 SQLAlchemy 事件钩子注入）。"""

    stmt = select(User).where(User.VALID_FLAG == "1")
    if req.user_name:
        stmt = stmt.where(User.USER_NAME.like(f"%{req.user_name}%"))
    if req.org_code:
        stmt = stmt.where(User.ORG_CODE == req.org_code)
    if req.status:
        stmt = stmt.where(User.STATUS == req.status)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await session.scalars(
            stmt.order_by(User.CRT_TIME.desc())
            .offset((req.page_no - 1) * req.page_size)
            .limit(req.page_size)
        )
    ).all()
    data = [
        {
            "userNo": row.USER_NO,
            "userName": row.USER_NAME,
            "userType": row.USER_TYPE,
            "orgCode": row.ORG_CODE,
            "maskIdCard": row.ID_CARD_NO_MASK,
            "maskMobile": row.MOBILE_MASK,
            "status": row.STATUS,
            "crtTime": row.CRT_TIME.strftime("%Y-%m-%d %H:%M:%S") if row.CRT_TIME else None,
        }
        for row in rows
    ]
    return page_result(total, req.page_no, req.page_size, data)


async def add_org(session: AsyncSession, req: OrgAddRequest, headers: DecpHeaders) -> dict:
    """F-USER-002 组织新增（R-USER-004）。"""

    if req.org_type not in {"SUPPLIER", "BUYER", "OPERATOR"}:
        raise BizError("000400", message="组织类型非法")
    exists = await session.scalar(select(Org.ID).where(Org.ORG_CODE == req.org_code))
    if exists is not None:
        raise BizError("010005")

    level = 1
    mgt_chain = req.org_code
    if req.parent_org_code:
        parent = await session.scalar(
            select(Org).where(Org.ORG_CODE == req.parent_org_code, Org.VALID_FLAG == "1")
        )
        if parent is None:
            raise BizError("010005", message="上级组织不存在")
        level = parent.ORG_LEVEL + 1
        if level > 5:
            raise BizError("010005", message="组织层级超过 5 级")
        mgt_chain = await _mgt_chain(session, parent.ORG_CODE)
        mgt_chain = f"{mgt_chain},{req.org_code}" if mgt_chain else req.org_code

    org = Org(
        ID=next_id(),
        ORG_CODE=req.org_code,
        ORG_NAME=req.org_name,
        ORG_TYPE=req.org_type,
        PARENT_ORG_CODE=req.parent_org_code,
        ORG_LEVEL=level,
        USCC_ENCRYPT=encrypt_field(req.uscc),
        USCC_MASK=mask_uscc(req.uscc),
        CONTACT_MOBILE_ENCRYPT=encrypt_field(req.contact_mobile),
        CONTACT_MOBILE_MASK=mask_mobile(req.contact_mobile),
        STATUS="ACTIVE",
        VALID_FLAG="1",
        CRT_USER=headers.user_no or "SYSTEM",
        CRT_TIME=dt.datetime.now(),
    )
    session.add(org)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=org.ORG_CODE,
        action_type="ADD",
        before={},
        after=to_snapshot(org),
        headers=headers,
    )
    await _commit(session, duplicate_code="010005", fail_code="010009")
    return {
        "operateResult": "SUCCESS",
        "auditLogNo": log_no,
        "affectedCount": 1,
        "effectiveTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bizNo": org.ORG_CODE,
    }


async def update_org(session: AsyncSession, req: OrgUpdateRequest, headers: DecpHeaders) -> dict:
    """F-USER-002 组织修改/暂停/失效，级联禁登。"""

    org = await session.scalar(select(Org).where(Org.ORG_CODE == req.org_code, Org.VALID_FLAG == "1"))
    if org is None:
        raise BizError("000404", message="组织不存在")

    before = to_snapshot(org)
    affected = 0
    action = req.action.upper()
    now = dt.datetime.now()
    if action == "UPDATE":
        if req.org_name:
            org.ORG_NAME = req.org_name
        if req.contact_mobile:
            org.CONTACT_MOBILE_ENCRYPT = encrypt_field(req.contact_mobile)
            org.CONTACT_MOBILE_MASK = mask_mobile(req.contact_mobile)
    elif action in {"SUSPEND", "ACTIVE", "INVALID"}:
        target_org_status = {"SUSPEND": "SUSPENDED", "ACTIVE": "ACTIVE", "INVALID": "INVALID"}[action]
        if org.STATUS == target_org_status:
            raise BizError("000400", message="组织状态未发生变化")
        user_status = {"SUSPEND": "LOCKED", "ACTIVE": "ACTIVE", "INVALID": "INVALID"}[action]
        result = await session.execute(
            update(User)
            .where(User.ORG_CODE == req.org_code, User.VALID_FLAG == "1")
            .values(STATUS=user_status, LOCK_REASON=req.reason, UPD_USER=headers.user_no, UPD_TIME=now)
        )
        affected = result.rowcount or 0
        org.STATUS = target_org_status
        if action == "INVALID":
            org.VALID_FLAG = "0"
    else:
        raise BizError("000400", message="action 仅支持 UPDATE/SUSPEND/ACTIVE/INVALID")

    org.UPD_USER = headers.user_no
    org.UPD_TIME = now
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=org.ORG_CODE,
        action_type="UPDATE" if action != "INVALID" else "DELETE",
        before=before,
        after=to_snapshot(org),
        headers=headers,
    )
    await _commit(session, duplicate_code="010005", fail_code="010009")
    return {
        "operateResult": "SUCCESS",
        "auditLogNo": log_no,
        "affectedCount": affected,
        "effectiveTime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "bizNo": org.ORG_CODE,
    }


async def grant_user_role(
    session: AsyncSession, req: UserRoleAddRequest, headers: DecpHeaders
) -> dict:
    """F-USER-002 角色授权（R-USER-005/006）。"""

    user = await session.scalar(select(User).where(User.USER_NO == req.user_no, User.VALID_FLAG == "1"))
    if user is None:
        raise BizError("000404", message="用户不存在")
    if user.STATUS != "ACTIVE":
        raise BizError("010003", message="用户已冻结或失效")

    role = await session.scalar(
        select(Role).where(Role.ROLE_CODE == req.role_code, Role.VALID_FLAG == "1", Role.STATUS == "ACTIVE")
    )
    if role is None:
        raise BizError("010007", message="角色不存在或已失效")

    org_code = req.org_code or user.ORG_CODE
    org = await session.scalar(
        select(Org).where(Org.ORG_CODE == org_code, Org.VALID_FLAG == "1", Org.STATUS == "ACTIVE")
    )
    if org is None:
        raise BizError("010003", message="授权组织不存在或已冻结")

    # 互斥校验：双向检查
    granted = (
        await session.execute(
            select(Role.ROLE_CODE, Role.MUTEX_ROLE_CODE)
            .join(UserRole, UserRole.ROLE_CODE == Role.ROLE_CODE)
            .where(UserRole.USER_NO == req.user_no, UserRole.VALID_FLAG == "1", Role.VALID_FLAG == "1")
        )
    ).all()
    for existing_code, mutex_code in granted:
        if existing_code == req.role_code:
            continue
        if mutex_code == req.role_code or role.MUTEX_ROLE_CODE == existing_code:
            raise BizError("010006", detail={"existing": existing_code, "grant": req.role_code})

    existing = await session.scalar(
        select(UserRole).where(
            UserRole.USER_NO == req.user_no,
            UserRole.ROLE_CODE == req.role_code,
            UserRole.ORG_CODE == org_code,
        )
    )
    before = to_snapshot(existing)
    if existing is None:
        existing = UserRole(
            ID=next_id(),
            USER_NO=req.user_no,
            ROLE_CODE=req.role_code,
            ORG_CODE=org_code,
            GRANT_USER=headers.user_no or "SYSTEM",
            GRANT_TIME=dt.datetime.now(),
            VALID_FLAG="1",
            CRT_USER=headers.user_no or "SYSTEM",
            CRT_TIME=dt.datetime.now(),
        )
        session.add(existing)
    else:
        existing.VALID_FLAG = "1"
        existing.GRANT_USER = headers.user_no or "SYSTEM"
        existing.GRANT_TIME = dt.datetime.now()
        existing.UPD_USER = headers.user_no
        existing.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=req.user_no,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(existing),
        headers=headers,
    )
    await _commit(session, duplicate_code="010006", fail_code="010009")
    return {
        "operateResult": "SUCCESS",
        "auditLogNo": log_no,
        "affectedCount": 1,
        "effectiveTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bizNo": req.user_no,
    }


async def update_role(session: AsyncSession, req: RoleUpdateRequest, headers: DecpHeaders) -> dict:
    """F-USER-002 角色创建/修改/失效（R-USER-009）。"""

    action = req.action.upper()
    role = await session.scalar(select(Role).where(Role.ROLE_CODE == req.role_code))
    affected = 0
    if action == "CREATE":
        if role is not None and role.VALID_FLAG == "1":
            raise BizError("010005", message="角色编码已存在")
        role = role or Role(ID=next_id(), ROLE_CODE=req.role_code, CRT_USER=headers.user_no or "SYSTEM")
        role.ROLE_NAME = req.role_name or req.role_code
        role.ROLE_DESC = req.role_desc
        role.MUTEX_ROLE_CODE = req.mutex_role_code
        role.DATA_SCOPE = req.data_scope or "ORG"
        if role.DATA_SCOPE not in {"ALL", "ORG", "SELF"}:
            raise BizError("000400", message="数据范围非法")
        role.STATUS = "ACTIVE"
        role.VALID_FLAG = "1"
        session.add(role)
        affected = 1
    elif action == "UPDATE":
        if role is None or role.VALID_FLAG != "1":
            raise BizError("000404", message="角色不存在")
        if req.role_name:
            role.ROLE_NAME = req.role_name
        if req.role_desc is not None:
            role.ROLE_DESC = req.role_desc
        if req.mutex_role_code is not None:
            role.MUTEX_ROLE_CODE = req.mutex_role_code
        if req.data_scope:
            if req.data_scope not in {"ALL", "ORG", "SELF"}:
                raise BizError("000400", message="数据范围非法")
            role.DATA_SCOPE = req.data_scope
    elif action == "INVALID":
        if role is None or role.VALID_FLAG != "1":
            raise BizError("000404", message="角色不存在")
        role.STATUS = "INVALID"
        result = await session.execute(
            update(UserRole)
            .where(UserRole.ROLE_CODE == req.role_code, UserRole.VALID_FLAG == "1")
            .values(VALID_FLAG="0", UPD_USER=headers.user_no, UPD_TIME=dt.datetime.now())
        )
        affected = result.rowcount or 0
    else:
        raise BizError("000400", message="action 仅支持 CREATE/UPDATE/INVALID")

    before = to_snapshot(role) if action != "CREATE" else {}
    role.UPD_USER = headers.user_no
    role.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=role.ROLE_CODE,
        action_type="UPDATE" if action != "INVALID" else "DELETE",
        before=before,
        after=to_snapshot(role),
        headers=headers,
    )
    await _commit(session, duplicate_code="010005", fail_code="010009")
    return {
        "operateResult": "SUCCESS",
        "auditLogNo": log_no,
        "affectedCount": affected,
        "effectiveTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bizNo": role.ROLE_CODE,
    }


async def update_std_code(
    session: AsyncSession, req: StdCodeUpdateRequest, headers: DecpHeaders
) -> dict:
    """F-USER-002 字典维护（R-USER-010，失效不物理删除）。"""

    if req.status not in {"ACTIVE", "INVALID"}:
        raise BizError("000400", message="字典状态非法")
    code = await session.scalar(
        select(StdCode).where(StdCode.CODE_TYPE == req.code_type, StdCode.CODE_VALUE == req.code_value)
    )
    before = to_snapshot(code)
    if code is None:
        code = StdCode(
            ID=next_id(),
            CODE_TYPE=req.code_type,
            CODE_VALUE=req.code_value,
            CRT_USER=headers.user_no or "SYSTEM",
            VALID_FLAG="1",
        )
        session.add(code)
    code.CODE_NAME = req.code_name
    code.SORT_NO = req.sort_no
    code.STATUS = req.status
    code.REMARK = req.remark
    code.UPD_USER = headers.user_no
    code.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=f"{req.code_type}:{req.code_value}",
        action_type="UPDATE",
        before=before,
        after=to_snapshot(code),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="010009")
    return {
        "operateResult": "SUCCESS",
        "auditLogNo": log_no,
        "affectedCount": 1,
        "effectiveTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bizNo": f"{req.code_type}:{req.code_value}",
    }


async def apply_token(session: AsyncSession, req: TokenApplyRequest, headers: DecpHeaders) -> dict:
    """F-USER-003 登录认证与会话管理。"""

    user = await session.scalar(
        select(User).where(User.USER_NO == req.user_no, User.VALID_FLAG == "1").execution_options(skip_org_scope=True)
    )
    if user is None or user.STATUS != "ACTIVE":
        raise BizError("010003", message="账号已冻结、失效或不存在")
    org = await session.scalar(
        select(Org).where(Org.ORG_CODE == user.ORG_CODE, Org.VALID_FLAG == "1").execution_options(skip_org_scope=True)
    )
    if org is None or org.STATUS != "ACTIVE":
        raise BizError("010003", message="所属组织已暂停或失效")

    fail_key = f"decp:auth:fail:{req.user_no}:{dt.date.today():%Y%m%d}"
    failed = int(await _redis_get(fail_key) or 0)
    if failed >= 5:
        raise BizError("010003", message="连续失败次数过多，账号已锁定")

    if not verify_password(req.password, user.PWD_HASH):
        failed += 1
        await _redis_set(fail_key, str(failed), 86400)
        if failed >= 5:
            before = to_snapshot(user)
            user.STATUS = "LOCKED"
            user.LOCK_REASON = "连续 5 次密码错误"
            user.UPD_TIME = dt.datetime.now()
            await record_audit(
                session,
                biz_domain=BIZ_DOMAIN,
                biz_no=user.USER_NO,
                action_type="UPDATE",
                before=before,
                after=to_snapshot(user),
                headers=headers,
                oper_user="SYSTEM",
                oper_org=user.ORG_CODE,
            )
            await session.commit()
        raise BizError("010003", message="账号或密码错误")

    if user.PWD_EXPIRE_TIME and user.PWD_EXPIRE_TIME < dt.date.today():
        raise BizError("010004")

    role_code, data_scope = await _active_role(session, user.USER_NO)
    access = create_access_token(
        user_no=user.USER_NO,
        org_no=user.ORG_CODE,
        role_code=role_code,
        data_scope=data_scope,
        user_name=user.USER_NAME,
    )
    refresh = create_refresh_token(
        user_no=user.USER_NO, org_no=user.ORG_CODE, role_code=role_code, data_scope=data_scope
    )
    user.LAST_LOGIN_TIME = dt.datetime.now()
    user.LAST_LOGIN_IP = headers.user_ip
    user.UPD_TIME = dt.datetime.now()
    await _commit(session, duplicate_code="000409", fail_code="000500")
    await _redis_delete(fail_key)
    await _redis_set(f"decp:auth:token:{user.USER_NO}", "1", 7200)
    expire_flag = "1" if user.PWD_EXPIRE_TIME and (user.PWD_EXPIRE_TIME - dt.date.today()).days <= 7 else "0"
    return {
        "accessToken": access,
        "refreshToken": refresh,
        "expiresIn": 7200,
        "pwdExpireFlag": expire_flag,
        "userNo": user.USER_NO,
        "orgNo": user.ORG_CODE,
        "roleCode": role_code,
    }


async def refresh_token(session: AsyncSession, req: TokenRefreshRequest) -> dict:
    """F-USER-003 令牌刷新。"""

    payload = decode_token(req.refresh_token, expected_type="refresh")
    user_no = str(payload.get("sub"))
    user = await session.scalar(
        select(User).where(User.USER_NO == user_no, User.VALID_FLAG == "1").execution_options(skip_org_scope=True)
    )
    if user is None or user.STATUS != "ACTIVE":
        raise BizError("010003")
    role_code, data_scope = await _active_role(session, user_no)
    access = create_access_token(
        user_no=user_no,
        org_no=user.ORG_CODE,
        role_code=role_code,
        data_scope=data_scope,
        user_name=user.USER_NAME,
    )
    refresh = create_refresh_token(
        user_no=user_no, org_no=user.ORG_CODE, role_code=role_code, data_scope=data_scope
    )
    return {
        "accessToken": access,
        "refreshToken": refresh,
        "expiresIn": 7200,
        "pwdExpireFlag": "0",
        "userNo": user_no,
        "orgNo": user.ORG_CODE,
        "roleCode": role_code,
    }


async def _redis_get(key: str) -> str | None:
    try:
        return await get_redis().get(key)
    except Exception:  # noqa: BLE001 - 缓存降级
        return None


async def _redis_set(key: str, value: str, ttl: int) -> None:
    try:
        await get_redis().set(key, value, ex=ttl)
    except Exception:  # noqa: BLE001 - 缓存降级
        return


async def _redis_delete(key: str) -> None:
    try:
        await get_redis().delete(key)
    except Exception:  # noqa: BLE001
        return
