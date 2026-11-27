"""ms03-03-004 启动入口（端口 8113）。"""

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
from .consumers import delivery_confirmed_runner


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """启动事件总线、Kafka 消费与定时任务，退出时逆序释放。"""

    await publisher.start()
    scheduler = create_scheduler()
    add_job(scheduler, tasks.t1_settle_job, "cron", hour=0, minute=30)
    add_job(scheduler, tasks.recon_freeze_job, "cron", hour=0, minute=45)
    if scheduler is not None:
        scheduler.start()
    await delivery_confirmed_runner.start()
    try:
        yield
    finally:
        await delivery_confirmed_runner.stop()
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await publisher.stop()
        await close_redis()
        await dispose_engine()


app = create_app(
    service_code="ms03-03-004",
    service_name="结算分账服务",
    routers=[router],
    lifespan=lifespan,
    description="T+1 结算制单、分账规则与执行、复核付账；一单一结与分账守恒。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms03_03_004_settlement.app.main:app", host="0.0.0.0", port=8113, reload=False)
