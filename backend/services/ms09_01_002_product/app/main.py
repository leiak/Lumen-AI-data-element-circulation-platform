"""ms09-01-002 启动入口（端口 8091）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from decp_common.app import create_app, default_lifespan

from .api import router
from .consumers import runner


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """启停合规审查通过事件消费者。"""

    async with default_lifespan(app):
        await runner.start()
        try:
            yield
        finally:
            await runner.stop()


app = create_app(
    service_code="ms09-01-002",
    service_name="数据产品档案服务",
    routers=[router],
    lifespan=lifespan,
    description="数据产品五要素登记、分类与分级策略维护、目录检索、变更升版重审与下架归档。",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("services.ms09_01_002_product.app.main:app", host="0.0.0.0", port=8091, reload=False)
