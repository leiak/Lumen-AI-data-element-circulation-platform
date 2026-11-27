"""ms03-04-001 启动入口（端口 8120）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from decp_common.app import create_app
from decp_common.db import dispose_engine
from decp_common.events import publisher
from decp_common.redis_client import close_redis
from decp_common.scheduler import add_job, create_scheduler

from . import tasks
from .api import router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """启动事件总线与日终对账任务，退出时逆序释放。"""

    await publisher.start()
    scheduler = create_scheduler()
    add_job(scheduler, tasks.daily_recon_job, "cron", hour=0, minute=30)
    if scheduler is not None:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await publisher.stop()
        await close_redis()
        await dispose_engine()


app = create_app(
    service_code="ms03-04-001",
    service_name="对账统计服务",
    routers=[router],
    lifespan=lifespan,
    description="日终渠道对账、差异告警与交易统计报表导出；只读财务数据。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms03_04_001_recon.app.main:app", host="0.0.0.0", port=8120, reload=False)
