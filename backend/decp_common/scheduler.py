"""定时任务（AD01 §十）。

统一使用 APScheduler，时区 Asia/Shanghai；由 DECP_SCHEDULER_ENABLED 控制启停，
多实例部署时仅单实例开启，避免重复执行。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from .config import get_settings

logger = logging.getLogger("decp.scheduler")


def create_scheduler():
    """创建异步调度器，未启用时返回 None。"""

    if not get_settings().scheduler_enabled:
        return None
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    return AsyncIOScheduler(timezone="Asia/Shanghai")


def add_job(scheduler: Any, func: Callable[..., Any], trigger: str, **kwargs: Any) -> None:
    """注册任务，trigger 支持 cron/interval 参数。"""

    if scheduler is None:
        return
    scheduler.add_job(func, trigger, max_instances=1, coalesce=True, **kwargs)
    logger.info("job registered func=%s trigger=%s kwargs=%s", getattr(func, "__name__", func), trigger, kwargs)
