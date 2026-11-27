"""ms08-05-001 启动入口（端口 8130）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from decp_common.app import create_app
from decp_common.db import dispose_engine
from decp_common.events import publisher
from decp_common.redis_client import close_redis
from decp_common.scheduler import add_job, create_scheduler

from .api import router
from .consumers import consumer
from .tasks import run_monthly_archive


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """启动事件总线、审计事件消费者与月度归档，退出时释放连接。"""

    await publisher.start()
    await consumer.start()
    scheduler = create_scheduler()
    add_job(scheduler, run_monthly_archive, "cron", day=1, hour=2, minute=0)
    if scheduler is not None:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await consumer.stop()
        await publisher.stop()
        await close_redis()
        await dispose_engine()


app = create_app(
    service_code="ms08-05-001",
    service_name="审计日志服务",
    routers=[router],
    lifespan=lifespan,
    description="审计日志在线与归档合并查询、CSV 导出留痕、月度归档与事件落库。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms08_05_001_audit.app.main:app", host="0.0.0.0", port=8130, reload=False)
