"""ms09-03-002 定时任务（AD01 §十）。

- 每分钟：超时未支付订单取消（R-ORDER-003，阈值 30 分钟）；
- 每日 03:00：过期幂等键清理，分批 1000（MD01 §三）。
"""

from __future__ import annotations

from typing import Any

from decp_common.scheduler import add_job

from . import service


def register_jobs(scheduler: Any) -> None:
    """把交易域定时任务挂到调度器（未启用时 add_job 自动跳过）。"""

    add_job(scheduler, service.cancel_timeout_orders, "cron", minute="*")
    add_job(scheduler, service.cleanup_idempotent_keys, "cron", hour=3, minute=0)
