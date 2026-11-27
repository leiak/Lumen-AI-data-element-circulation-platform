"""审计写入（同事务）与实体快照工具。"""

from __future__ import annotations

import datetime as dt
import decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from .context import get_context
from .headers import DecpHeaders
from .ids import next_business_no, next_id
from .models import AuditLog

SENSITIVE_KEYS = {
    "ID_CARD_NO_ENCRYPT",
    "MOBILE_ENCRYPT",
    "USCC_ENCRYPT",
    "CONTACT_MOBILE_ENCRYPT",
    "PWD_HASH",
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat(sep=" ") if isinstance(value, dt.datetime) else value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def to_snapshot(entity: Any, *, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    """把 ORM 实体转成脱敏后的字典快照（用于 BEFORE_VALUE/AFTER_VALUE）。"""

    if entity is None:
        return {}
    mapper = inspect(entity).mapper
    data: dict[str, Any] = {}
    for column in mapper.columns:
        name = column.key
        if name in exclude:
            continue
        if name in SENSITIVE_KEYS:
            data[name] = "***"
            continue
        data[name] = _jsonable(getattr(entity, name, None))
    return data


async def record_audit(
    session: AsyncSession,
    *,
    biz_domain: str,
    biz_no: str,
    action_type: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    headers: DecpHeaders | None = None,
    oper_user: str | None = None,
    oper_org: str | None = None,
    oper_ip: str | None = None,
    trace_id: str | None = None,
    result: bool = True,
) -> str:
    """在同一事务内追加审计日志，返回日志号。"""

    ctx = get_context()
    user = oper_user or (headers.user_no if headers else None) or (ctx.user_no if ctx else None) or "SYSTEM"
    org = oper_org or (headers.org_no if headers else None) or (ctx.org_no if ctx else None) or "SYSTEM"
    ip = oper_ip or (headers.client_ip() if headers else None) or (ctx.user_ip if ctx else None)
    trace = trace_id or (headers.trace_id if headers else None) or (ctx.trace_id if ctx else None)

    log_no = await next_business_no("AL", width=8)
    entry = AuditLog(
        ID=next_id(),
        LOG_NO=log_no,
        BIZ_DOMAIN=biz_domain,
        BIZ_NO=biz_no,
        ACTION_TYPE=action_type,
        OPER_USER=user,
        OPER_ORG=org,
        OPER_TIME=dt.datetime.now(),
        OPER_IP=ip,
        BEFORE_VALUE=before,
        AFTER_VALUE=after,
        RESULT_FLAG="1" if result else "0",
        TRACE_ID=trace,
    )
    session.add(entry)
    await session.flush()
    return log_no
