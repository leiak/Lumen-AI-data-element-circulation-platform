"""ms09-03-003 定时任务（AD01 §十）。

- 每日 09:30：交付超时催办（R-DELIV-002）；
- 每小时：交付超 7 日自动确认（R-DELIV-003）。
"""

from __future__ import annotations

from typing import Any

from decp_common.scheduler import add_job

from . import service


def register_jobs(scheduler: Any) -> None:
    """把交付域定时任务挂到调度器（未启用时 add_job 自动跳过）。"""

    add_job(scheduler, service.remind_overdue_delivery, "cron", hour=9, minute=30)
    add_job(scheduler, service.auto_confirm_vouchers, "cron", minute=0)
