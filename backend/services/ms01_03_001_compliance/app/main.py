"""ms01-03-001 启动入口（端口 8110）。"""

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
from .tasks import scan_overdue_reviews


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """启动事件总线与每日超时扫描，退出时释放连接。"""

    await publisher.start()
    scheduler = create_scheduler()
    add_job(scheduler, scan_overdue_reviews, "cron", hour=9, minute=0)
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
    service_code="ms01-03-001",
    service_name="合规审查服务",
    routers=[router],
    lifespan=lifespan,
    description="数据产品挂牌前的合规审查单创建与结论提交；超时自动升级催办。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms01_03_001_compliance.app.main:app", host="0.0.0.0", port=8110, reload=False)
