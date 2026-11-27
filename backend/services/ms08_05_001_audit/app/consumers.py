"""ms08-05-001 Kafka 消费：o-decp-audit-event 落审计日志（AD01 §八）。"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from sqlalchemy import and_, or_, select

from decp_common.db import session_scope
from decp_common.events import TOPIC_AUDIT_EVENT, KafkaConsumerRunner
from decp_common.ids import next_business_no, next_id

from .models import AuditLog

logger = logging.getLogger("decp.audit.consumer")

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _pick(payload: dict[str, Any], *names: str) -> Any:
    """兼容 camelCase / 大写列名两种消息字段。"""

    for name in names:
        value = payload.get(name)
        if value not in (None, ""):
            return value
    return None


def _oper_time(payload: dict[str, Any]) -> dt.datetime:
    raw = _pick(payload, "operTime", "OPER_TIME")
    if isinstance(raw, dt.datetime):
        return raw
    if isinstance(raw, str):
        try:
            return dt.datetime.strptime(raw, TIME_FORMAT)
        except ValueError:
            logger.warning("audit event operTime 非法，使用当前时间: %s", raw)
    return dt.datetime.now()


async def handle_audit_event(payload: dict[str, Any]) -> None:
    """消费审计事件：按 reqID + logNo 幂等去重后追加写入 P_AUDIT_LOG。"""

    biz_no = _pick(payload, "bizNo", "BIZ_NO")
    if not biz_no:
        logger.warning("audit event missing bizNo payload=%s", payload)
        return
    req_id = _pick(payload, "reqID", "reqId", "req_id")
    log_no = _pick(payload, "logNo", "LOG_NO")

    async with session_scope() as session:
        conditions = []
        if log_no:
            conditions.append(AuditLog.LOG_NO == str(log_no))
        if req_id:
            conditions.append(and_(AuditLog.TRACE_ID == str(req_id), AuditLog.BIZ_NO == str(biz_no)))
        if conditions:
            exists = await session.scalar(select(AuditLog.ID).where(or_(*conditions)).limit(1))
            if exists is not None:
                logger.info("audit event duplicated reqID=%s logNo=%s", req_id, log_no)
                return

        if not log_no:
            log_no = await next_business_no("AL", 8)

        session.add(
            AuditLog(
                ID=next_id(),
                LOG_NO=str(log_no),
                BIZ_DOMAIN=str(_pick(payload, "bizDomain", "BIZ_DOMAIN") or "08")[:2],
                BIZ_NO=str(biz_no)[:30],
                ACTION_TYPE=str(_pick(payload, "actionType", "ACTION_TYPE") or "UPDATE"),
                OPER_USER=str(_pick(payload, "operUser", "OPER_USER") or "SYSTEM"),
                OPER_ORG=str(_pick(payload, "operOrg", "OPER_ORG") or "SYSTEM"),
                OPER_TIME=_oper_time(payload),
                OPER_IP=_pick(payload, "operIp", "OPER_IP"),
                BEFORE_VALUE=_pick(payload, "beforeValue", "BEFORE_VALUE"),
                AFTER_VALUE=_pick(payload, "afterValue", "AFTER_VALUE"),
                RESULT_FLAG=str(_pick(payload, "resultFlag", "RESULT_FLAG") or "1"),
                TRACE_ID=str(_pick(payload, "traceId", "TRACE_ID") or req_id or "") or None,
            )
        )


consumer = KafkaConsumerRunner("ms08-05-001", {TOPIC_AUDIT_EVENT: handle_audit_event})
