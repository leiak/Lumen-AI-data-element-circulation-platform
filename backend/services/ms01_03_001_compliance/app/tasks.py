"""ms01-03-001 定时任务（AD01 §十）。"""

from __future__ import annotations

import logging

from .service import escalate_overdue_reviews

logger = logging.getLogger("decp.compliance.tasks")


async def scan_overdue_reviews() -> None:
    """每日 09:00 审查超时扫描（R-COMP-003），单次失败不中断调度。"""

    try:
        count = await escalate_overdue_reviews()
        logger.info("compliance overdue scan done escalated=%s", count)
    except Exception as exc:  # noqa: BLE001 - 定时任务记录日志继续
        logger.exception("compliance overdue scan failed: %s", exc)
