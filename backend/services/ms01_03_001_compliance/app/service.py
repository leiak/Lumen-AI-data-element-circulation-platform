"""ms01-03-001 业务实现（DD01 §3.2.4 F-COMP-001）。"""

from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.config import get_settings
from decp_common.db import session_scope
from decp_common.errors import BizError
from decp_common.events import TOPIC_COMPLIANCE_APPROVED, publisher
from decp_common.headers import DecpHeaders
from decp_common.ids import next_business_no, next_id
from decp_common.internal import build_internal_headers, call_service

from .models import ComplianceReview
from .schemas import ReviewAddRequest, ReviewAuditRequest

logger = logging.getLogger("decp.compliance")

BIZ_DOMAIN = "01"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
PRODUCT_QUERY_PATH = "/api.decp/ms09-01-002/data-product/query/v1"
ESCALATE_WORKDAYS = 5


async def _commit(session: AsyncSession, *, duplicate_code: str, fail_code: str = "080004") -> None:
    """提交事务并翻译唯一约束等异常。"""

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


async def _check_product(prod_no: str, headers: DecpHeaders) -> dict:
    """跨服务校验送审产品存在且未归档（禁止跨库直连）。"""

    # 分页参数同时给 pageNum/pageNo，兼容产品服务的入参命名
    payload = {"prodNo": prod_no, "pageNum": 1, "pageNo": 1, "pageSize": 20}
    data = await call_service(
        get_settings().svc_product,
        PRODUCT_QUERY_PATH,
        payload,
        headers=build_internal_headers(headers),
    )

    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("list") or data.get("records") or data.get("prodList") or []
        if not items and not (data.get("totalCount") or data.get("total") or 0):
            raise BizError("000404", message="送审产品不存在")
    else:
        items = []

    product = next((item for item in items if str(item.get("prodNo")) == prod_no), None)
    if product is None:
        raise BizError("000404", message="送审产品不存在")
    # 登记落库为 DRAFT，送审成功后置 PENDING，两者均允许创建审查单
    if str(product.get("status") or "").upper() not in {"DRAFT", "PENDING"}:
        raise BizError("000400", message="产品已归档或状态不允许送审")
    return product


async def create_review(session: AsyncSession, req: ReviewAddRequest, headers: DecpHeaders) -> dict:
    """F-COMP-001 步骤 1：创建审查单，置 PENDING，同事务写审计。"""

    applicant = req.applicant_user or headers.user_no
    if not applicant:
        raise BizError("000401", detail={"missing": ["applicantUser"]})

    product = await _check_product(req.prod_no, headers)

    review_no = await next_business_no("CR", 6)
    now = dt.datetime.now()
    org_code = str(product.get("supplierOrg") or headers.org_no or "")
    review = ComplianceReview(
        ID=next_id(),
        REVIEW_NO=review_no,
        PROD_NO=req.prod_no,
        APPLICANT_USER=applicant,
        SUBMIT_TIME=now,
        STATUS="PENDING",
        ESCALATED_FLAG="0",
        ORG_CODE=org_code,
        MGT_ORG_CODE=org_code,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or applicant,
        CRT_TIME=now,
    )
    session.add(review)
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=review_no,
        action_type="ADD",
        before={},
        after=to_snapshot(review),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")
    return {"reviewNo": review_no, "status": "PENDING", "submitTime": now.strftime(TIME_FORMAT)}


async def audit_review(session: AsyncSession, req: ReviewAuditRequest, headers: DecpHeaders) -> dict:
    """F-COMP-001 步骤 2-5：结论提交、审计快照与通过事件。"""

    result = req.review_result.upper()
    if result not in {"APPROVED", "REJECTED"}:
        raise BizError("000400", message="reviewResult 仅支持 APPROVED/REJECTED")
    reviewer = req.reviewer_user or headers.user_no
    if not reviewer:
        raise BizError("000401", detail={"missing": ["reviewerUser"]})

    review = await session.scalar(
        select(ComplianceReview)
        .where(ComplianceReview.REVIEW_NO == req.review_no, ComplianceReview.VALID_FLAG == "1")
        .with_for_update()
    )
    if review is None:
        raise BizError("000404", message="审查单不存在")
    if review.STATUS != "PENDING":
        raise BizError("010013")
    if reviewer == review.APPLICANT_USER:
        raise BizError("010012")

    reason = (req.reject_reason or "").strip()
    if result == "REJECTED" and len(reason) < 10:
        raise BizError("010014")

    before = to_snapshot(review)
    now = dt.datetime.now()
    review.REVIEWER_USER = reviewer
    review.STATUS = result
    review.CONCLUSION = result
    review.REJECT_REASON = reason if result == "REJECTED" else None
    review.REVIEW_TIME = now
    review.UPD_USER = headers.user_no or reviewer
    review.UPD_TIME = now
    await session.flush()
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=review.REVIEW_NO,
        action_type="AUDIT",
        before=before,
        after=to_snapshot(review),
        headers=headers,
    )
    await _commit(session, duplicate_code="000409", fail_code="080004")

    # 事务提交后发事件，Kafka 未启用时降级为日志，不影响主流程
    event_flag = "0"
    if result == "APPROVED":
        sent = await publisher.publish(
            TOPIC_COMPLIANCE_APPROVED,
            {
                "reqID": headers.req_id,
                "reviewNo": review.REVIEW_NO,
                "prodNo": review.PROD_NO,
                "eventTime": now.strftime(TIME_FORMAT),
                "traceId": headers.trace_id,
            },
            key=review.REVIEW_NO,
        )
        event_flag = "1" if sent else "0"

    return {
        "reviewNo": review.REVIEW_NO,
        "status": result,
        "reviewTime": now.strftime(TIME_FORMAT),
        "eventFlag": event_flag,
    }


def _workday_deadline(today: dt.date, workdays: int) -> dt.date:
    """向前回溯 N 个工作日（仅排除周六周日，不含节假日）。"""

    current = today
    counted = 0
    while counted < workdays:
        current -= dt.timedelta(days=1)
        if current.weekday() < 5:
            counted += 1
    return current


async def escalate_overdue_reviews() -> int:
    """R-COMP-003 超时扫描：超 5 个工作日未结论的 PENDING 单置升级标志。"""

    deadline = _workday_deadline(dt.date.today(), ESCALATE_WORKDAYS)
    cutoff = dt.datetime.combine(deadline, dt.time.min)
    escalated = 0
    async with session_scope() as session:
        rows = (
            await session.scalars(
                select(ComplianceReview)
                .where(
                    ComplianceReview.STATUS == "PENDING",
                    ComplianceReview.ESCALATED_FLAG == "0",
                    ComplianceReview.VALID_FLAG == "1",
                    ComplianceReview.SUBMIT_TIME < cutoff,
                )
                .execution_options(skip_org_scope=True)
            )
        ).all()
        for review in rows:
            before = to_snapshot(review)
            review.ESCALATED_FLAG = "1"
            review.UPD_USER = "SYSTEM"
            review.UPD_TIME = dt.datetime.now()
            await session.flush()
            await record_audit(
                session,
                biz_domain=BIZ_DOMAIN,
                biz_no=review.REVIEW_NO,
                action_type="UPDATE",
                before=before,
                after=to_snapshot(review),
                oper_user="SYSTEM",
                oper_org="SYSTEM",
            )
            escalated += 1
    return escalated
