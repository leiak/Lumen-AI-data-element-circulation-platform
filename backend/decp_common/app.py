"""FastAPI 应用工厂：统一中间件、异常、健康探针与服务元信息。"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import Settings, get_settings
from .db import dispose_engine, session_scope
from .events import publisher
from .redis_client import close_redis
from .response import EnvelopeMiddleware, RequestContextMiddleware, register_exception_handlers

logger = logging.getLogger("decp.app")


def configure_logging(settings: Settings | None = None) -> None:
    """结构化基础日志配置。"""

    cfg = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def default_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """默认生命周期：启动事件总线，退出释放连接。"""

    await publisher.start()
    try:
        yield
    finally:
        await publisher.stop()
        await close_redis()
        await dispose_engine()


def health_router() -> APIRouter:
    """存活/就绪探针（DD01 §6.3）。"""

    router = APIRouter(tags=["health"])

    @router.get("/health/live", include_in_schema=False)
    async def live() -> dict[str, str]:
        return {"status": "UP"}

    @router.get("/health/ready", include_in_schema=False)
    async def ready() -> JSONResponse:
        try:
            async with session_scope() as session:
                await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)
        except Exception as exc:  # noqa: BLE001 - 就绪探针
            logger.warning("readiness failed: %s", exc)
            return JSONResponse({"status": "DOWN", "reason": "database unreachable"}, status_code=503)
        return JSONResponse({"status": "UP"})

    return router


def create_app(
    *,
    service_code: str,
    service_name: str,
    routers: Sequence[APIRouter] = (),
    lifespan: Callable[[FastAPI], AsyncIterator[None]] | None = None,
    description: str = "",
) -> FastAPI:
    """构建一个微服务实例。

    用法：
        app = create_app(service_code="ms01-01-001", service_name="用户组织档案服务", routers=[api_router])
    """

    settings = get_settings()
    settings.service_code = service_code
    settings.service_name = service_name
    configure_logging(settings)
    app = FastAPI(
        title=f"{service_code} {service_name}",
        version="1.0.0",
        description=description,
        lifespan=lifespan or default_lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.add_middleware(EnvelopeMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=False,
    )
    register_exception_handlers(app)

    @app.get("/", include_in_schema=False)
    async def index() -> dict[str, str]:
        return {"serviceCode": service_code, "serviceName": service_name, "version": "1.0.0"}

    app.include_router(health_router())
    for router in routers:
        app.include_router(router)
    return app
