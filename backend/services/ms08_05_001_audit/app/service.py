"""ms08-05-001 业务实现（DD01 §3.2.5 F-AUDIT-001）。"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import SENSITIVE_KEYS, record_audit
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders
from decp_common.storage import get_storage

from .models import AuditLog, AuditLogHis
from .schemas import AuditExportRequest, AuditQueryRequest

BIZ_DOMAIN = "08"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_SPAN_DAYS = 365
MASK_FLAG = "1"

# 在线表与归档表合并查询的列集合（两表结构一致，归档表多 ARCHIVE_TIME）
LOG_COLUMNS = (
    "ID",
    "LOG_NO",
    "BIZ_DOMAIN",
    "BIZ_NO",
    "ACTION_TYPE",
    "OPER_USER",
    "OPER_ORG",
    "OPER_TIME",
    "OPER_IP",
    "BEFORE_VALUE",
    "AFTER_VALUE",
    "RESULT_FLAG",
    "TRACE_ID",
)

CSV_HEADER = [
    "日志号",
    "业务域",
    "业务单号",
    "操作类型",
    "操作人",
    "操作组织",
    "操作时间",
    "操作IP",
    "操作前快照",
    "操作后快照",
    "操作结果",
    "链路追踪ID",
]

ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
MOBILE_RE = re.compile(r"(?<!\d)1\d{10}(?!\d)")


def _parse_time(value: str, field: str) -> dt.datetime:
    """解析 yyyy-MM-dd HH:mm:ss，格式非法返回 000400。"""

    try:
        return dt.datetime.strptime(value, TIME_FORMAT)
    except ValueError as exc:
        raise BizError("000400", detail=f"{field} 格式应为 yyyy-MM-dd HH:mm:ss") from exc


def _time_range(start_time: str, end_time: str) -> tuple[dt.datetime, dt.datetime]:
    """校验起止时间必填、正序且跨度不超过 1 年。"""

    start = _parse_time(start_time, "startTime")
    end = _parse_time(end_time, "endTime")
    if end < start:
        raise BizError("000400", detail="endTime 不得早于 startTime")
    if end - start > dt.timedelta(days=MAX_SPAN_DAYS):
        raise BizError("000400", detail="查询时间跨度不得超过 1 年")
    return start, end


def _mask_text(value: str) -> str:
    """文本内证件号与手机号按规则脱敏。"""

    value = ID_CARD_RE.sub(lambda m: f"{m.group(0)[:6]}********{m.group(0)[-4:]}", value)
    return MOBILE_RE.sub(lambda m: f"{m.group(0)[:3]}****{m.group(0)[-4:]}", value)


def _mask_value(value):
    """快照递归脱敏：敏感列置 ***，文本内证件/手机号打码。"""

    if isinstance(value, dict):
        return {key: ("***" if key in SENSITIVE_KEYS else _mask_value(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_value(item) for item in value]
    if isinstance(value, str):
        return _mask_text(value)
    return value


def _filters(model, start: dt.datetime, end: dt.datetime, biz_domain: str | None, biz_no: str | None):
    """构造在线表/归档表通用过滤条件（走 IDX_AUDIT_TIME）。"""

    conditions = [model.OPER_TIME >= start, model.OPER_TIME <= end]
    if biz_domain:
        conditions.append(model.BIZ_DOMAIN == biz_domain)
    if biz_no:
        conditions.append(model.BIZ_NO == biz_no)
    return conditions


def _union_subquery(start, end, biz_domain, biz_no):
    """P_AUDIT_LOG 与 P_AUDIT_LOG_HIS 纵向合并。"""

    online = select(*[getattr(AuditLog, name) for name in LOG_COLUMNS]).where(
        *_filters(AuditLog, start, end, biz_domain, biz_no)
    )
    history = select(*[getattr(AuditLogHis, name) for name in LOG_COLUMNS]).where(
        *_filters(AuditLogHis, start, end, biz_domain, biz_no)
    )
    return online.union_all(history).subquery()


def _row_to_dict(row) -> dict:
    """合并结果行转脱敏后的日志行。"""

    return {
        "logNo": row.LOG_NO,
        "bizDomain": row.BIZ_DOMAIN,
        "bizNo": row.BIZ_NO,
        "actionType": row.ACTION_TYPE,
        "operUser": row.OPER_USER,
        "operOrg": row.OPER_ORG,
        "operTime": row.OPER_TIME.strftime(TIME_FORMAT) if row.OPER_TIME else None,
        "operIp": row.OPER_IP,
        "beforeValue": _mask_value(row.BEFORE_VALUE),
        "afterValue": _mask_value(row.AFTER_VALUE),
        "resultFlag": row.RESULT_FLAG,
        "traceId": row.TRACE_ID,
    }


async def _fetch_page(
    session: AsyncSession,
    start: dt.datetime,
    end: dt.datetime,
    biz_domain: str | None,
    biz_no: str | None,
    page_no: int,
    page_size: int,
) -> tuple[int, list]:
    """合并查询后按时间倒序分页。"""

    union = _union_subquery(start, end, biz_domain, biz_no)
    total = await session.scalar(select(func.count()).select_from(union)) or 0
    statement = (
        select(*[union.c[name] for name in LOG_COLUMNS])
        .order_by(union.c.OPER_TIME.desc(), union.c.ID.desc())
        .offset((page_no - 1) * page_size)
        .limit(page_size)
    )
    rows = (await session.execute(statement)).all()
    return int(total), rows


async def _fetch_all(
    session: AsyncSession, start: dt.datetime, end: dt.datetime, biz_domain: str | None, biz_no: str | None
) -> list:
    """导出场景取全量命中行。"""

    union = _union_subquery(start, end, biz_domain, biz_no)
    statement = select(*[union.c[name] for name in LOG_COLUMNS]).order_by(
        union.c.OPER_TIME.desc(), union.c.ID.desc()
    )
    return (await session.execute(statement)).all()


async def query_logs(session: AsyncSession, req: AuditQueryRequest) -> dict:
    """I-AUDIT-001 审计日志查询（在线 + 归档合并，脱敏返回）。"""

    start, end = _time_range(req.start_time, req.end_time)
    total, rows = await _fetch_page(
        session, start, end, req.biz_domain, req.biz_no, req.page_no, req.page_size
    )
    logs = [_row_to_dict(row) for row in rows]
    # 同时给出 SP04 分页字段与 DD01 §3.2.5.3 输出字段，保证契约齐全
    return {
        "total": total,
        "totalCount": total,
        "pageNo": req.page_no,
        "pageSize": req.page_size,
        "list": logs,
        "logList": logs,
        "maskFlag": MASK_FLAG,
    }


def _csv_bytes(rows: list) -> bytes:
    """生成 UTF-8 BOM 的 CSV 内容。"""

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for row in rows:
        writer.writerow(
            [
                row.LOG_NO,
                row.BIZ_DOMAIN,
                row.BIZ_NO,
                row.ACTION_TYPE,
                row.OPER_USER,
                row.OPER_ORG,
                row.OPER_TIME.strftime(TIME_FORMAT) if row.OPER_TIME else "",
                row.OPER_IP or "",
                json.dumps(_mask_value(row.BEFORE_VALUE), ensure_ascii=False, default=str),
                json.dumps(_mask_value(row.AFTER_VALUE), ensure_ascii=False, default=str),
                row.RESULT_FLAG,
                row.TRACE_ID or "",
            ]
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


async def export_logs(session: AsyncSession, req: AuditExportRequest, headers: DecpHeaders) -> dict:
    """I-AUDIT-002 审计日志导出：同条件 CSV，并在同事务写 EXPORT 审计。"""

    start, end = _time_range(req.start_time, req.end_time)
    rows = await _fetch_all(session, start, end, req.biz_domain, req.biz_no)
    content = _csv_bytes(rows)

    now = dt.datetime.now()
    file_id = f"audit-export/{now:%Y%m%d}/{uuid.uuid4().hex}.csv"
    file_name = f"audit_log_{now:%Y%m%d%H%M%S}.csv"
    await get_storage().put(content, key=file_id, content_type="text/csv; charset=utf-8")

    try:
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=file_name[:30],
            action_type="EXPORT",
            before={},
            after={
                "exportFileId": file_id,
                "fileName": file_name,
                "totalCount": len(rows),
                "startTime": req.start_time,
                "endTime": req.end_time,
                "bizDomain": req.biz_domain,
                "bizNo": req.biz_no,
            },
            headers=headers,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError("080004", detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        raise BizError("080004", detail=str(exc)) from exc

    return {
        "exportFileId": file_id,
        "fileName": file_name,
        "fileSize": len(content),
        "total": len(rows),
        "totalCount": len(rows),
        "maskFlag": MASK_FLAG,
    }
