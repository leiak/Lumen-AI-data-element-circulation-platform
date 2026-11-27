"""ms08-05-001 定时任务：审计日志月度归档（AD01 §十）。

在线表只允许 INSERT；迁移删除必须使用归档账号 decp_arch（MD01 §四），
因此本模块单独创建归档引擎，与业务引擎隔离。
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from decp_common.audit import record_audit
from decp_common.config import get_settings
from decp_common.db import session_scope

from .models import AuditLog, AuditLogHis

logger = logging.getLogger("decp.audit.tasks")

BATCH_SIZE = 1000
ONLINE_RETAIN_DAYS = 365
ARCHIVE_BIZ_NO = "AUDIT-ARCHIVE"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

_archive_engine: Any = None
_archive_factory: async_sessionmaker[AsyncSession] | None = None


def _archive_sessions() -> async_sessionmaker[AsyncSession]:
    """归档账号会话工厂（DECP_ARCHIVE_DB_URL，缺省复用主库连接）。"""

    global _archive_engine, _archive_factory
    if _archive_factory is None:
        settings = get_settings()
        _archive_engine = create_async_engine(
            settings.archive_db_url or settings.db_url,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=2,
        )
        _archive_factory = async_sessionmaker(
            bind=_archive_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
    return _archive_factory


def _to_his(row: AuditLog, archive_time: dt.datetime) -> AuditLogHis:
    """在线行转归档行（结构与在线表一致，补 ARCHIVE_TIME）。"""

    return AuditLogHis(
        ID=row.ID,
        LOG_NO=row.LOG_NO,
        BIZ_DOMAIN=row.BIZ_DOMAIN,
        BIZ_NO=row.BIZ_NO,
        ACTION_TYPE=row.ACTION_TYPE,
        OPER_USER=row.OPER_USER,
        OPER_ORG=row.OPER_ORG,
        OPER_TIME=row.OPER_TIME,
        OPER_IP=row.OPER_IP,
        BEFORE_VALUE=row.BEFORE_VALUE,
        AFTER_VALUE=row.AFTER_VALUE,
        RESULT_FLAG=row.RESULT_FLAG,
        TRACE_ID=row.TRACE_ID,
        ARCHIVE_TIME=archive_time,
    )


async def archive_audit_logs() -> int:
    """R-AUDIT-003 归档：超 1 年在线日志分批（每批 1000）迁入归档表并核对行数。"""

    cutoff = dt.datetime.now() - dt.timedelta(days=ONLINE_RETAIN_DAYS)
    archived_total = 0
    while True:
        async with _archive_sessions()() as session:
            rows = (
                await session.scalars(
                    select(AuditLog)
                    .where(AuditLog.OPER_TIME < cutoff)
                    .order_by(AuditLog.ID)
                    .limit(BATCH_SIZE)
                    .execution_options(skip_org_scope=True)
                )
            ).all()
            if not rows:
                break

            ids = [row.ID for row in rows]
            online_before = (
                await session.scalar(
                    select(func.count()).select_from(AuditLog).where(AuditLog.OPER_TIME < cutoff)
                )
                or 0
            )
            now = dt.datetime.now()
            session.add_all([_to_his(row, now) for row in rows])
            await session.flush()

            landed = (
                await session.scalar(
                    select(func.count()).select_from(AuditLogHis).where(AuditLogHis.ID.in_(ids))
                )
                or 0
            )
            if landed != len(ids):
                raise RuntimeError(f"归档行数核对失败：期望 {len(ids)} 实际 {landed}")

            await session.execute(delete(AuditLog).where(AuditLog.ID.in_(ids)))
            await session.commit()

        # 归档动作审计由业务账号写入在线表（归档账号无 INSERT 权限）
        async with session_scope() as audit_session:
            await record_audit(
                audit_session,
                biz_domain="08",
                biz_no=ARCHIVE_BIZ_NO,
                action_type="ARCHIVE",
                before={"onlineCountBefore": int(online_before)},
                after={
                    "batchSize": len(ids),
                    "archivedTotal": archived_total + len(ids),
                    "cutoff": cutoff.strftime(TIME_FORMAT),
                },
                oper_user="SYSTEM",
                oper_org="SYSTEM",
            )
        archived_total += len(ids)
    return archived_total


async def run_monthly_archive() -> None:
    """每月 1 日 02:00 归档入口，单次失败不中断调度。"""

    try:
        count = await archive_audit_logs()
        logger.info("audit archive done archived=%s", count)
    except Exception as exc:  # noqa: BLE001 - 定时任务记录日志继续
        logger.exception("audit archive failed: %s", exc)
