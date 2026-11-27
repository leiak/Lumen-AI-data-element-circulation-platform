"""ms09-03-003 启动入口（端口 8112）。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from decp_common.app import create_app
from decp_common.db import dispose_engine
from decp_common.events import publisher
from decp_common.redis_client import close_redis
from decp_common.scheduler import create_scheduler

from .api import router
from .consumers import consumer_runner
from .tasks import register_jobs


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """启动事件总线、消费者与调度器；退出时依次释放。"""

    await publisher.start()
    await consumer_runner.start()
    scheduler = create_scheduler()
    register_jobs(scheduler)
    if scheduler is not None:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await consumer_runner.stop()
        await publisher.stop()
        await close_redis()
        await dispose_engine()


app = create_app(
    service_code="ms09-03-003",
    service_name="数据交付服务",
    routers=[router],
    lifespan=lifespan,
    description="交付凭证发起、完成、确认与下载；发布 o-decp-delivery-confirmed。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms09_03_003_delivery.app.main:app", host="0.0.0.0", port=8112, reload=False)
