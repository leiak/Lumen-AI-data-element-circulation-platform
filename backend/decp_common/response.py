"""统一返回、请求上下文中间件与全局异常处理。"""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

import jwt
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from .config import get_settings
from .context import RequestContext, reset_context, set_context
from .errors import BizError
from .headers import parse_headers

logger = logging.getLogger("decp.access")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """解析报文头/令牌，写请求上下文并输出结构化访问日志。"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        headers = parse_headers(request)
        identity = _identity_from_token(headers.authorization)
        if identity is None and get_settings().auth_disabled and headers.user_no:
            identity = {
                "sub": headers.user_no,
                "org": headers.org_no,
                "role": headers.role_code or "SYS_ADMIN",
                "scope": "ALL",
                "name": headers.user_name,
            }
        ctx = RequestContext(
            trace_id=headers.trace_id or request.headers.get("x-trace-id") or uuid.uuid4().hex,
            req_id=headers.req_id,
            org_no=(identity or {}).get("org") or headers.org_no,
            user_no=(identity or {}).get("sub") or headers.user_no,
            user_name=(identity or {}).get("name") or headers.user_name,
            role_code=(identity or {}).get("role") or headers.role_code,
            data_scope=(identity or {}).get("scope") or "ALL",
            user_ip=headers.user_ip or (request.client.host if request.client else None),
            biz_code=headers.biz_code,
        )
        token = set_context(ctx)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            reset_context(token)
            logger.info(
                json.dumps(
                    {
                        "service": get_settings().service_code,
                        "method": request.method,
                        "path": request.url.path,
                        "status": status_code,
                        "elapsedMs": elapsed_ms,
                        "reqID": ctx.req_id,
                        "userNo": ctx.user_no,
                        "orgNo": ctx.org_no,
                        "traceId": ctx.trace_id,
                    },
                    ensure_ascii=False,
                )
            )


def _identity_from_token(authorization: str | None) -> dict[str, Any] | None:
    """仅解析不校验业务库，令牌非法时交给接口依赖统一报 010008。"""

    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
        )
        return payload if payload.get("type") == "access" else None
    except jwt.PyJWTError:
        return None


class EnvelopeMiddleware(BaseHTTPMiddleware):
    """把 /api.decp 下的成功返回包装为 {code,message,data}。"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        if not request.url.path.startswith("/api.decp"):
            return response
        if response.status_code >= 400:
            return response
        content_type = response.headers.get("content-type", "")
        if not content_type.startswith("application/json"):
            return response

        body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
        try:
            payload = json.loads(body) if body else None
        except json.JSONDecodeError:
            return _rebuild(response, body)
        if isinstance(payload, dict) and "code" in payload:
            return _rebuild(response, body)
        wrapped = json.dumps({"code": 200, "message": "成功", "data": payload}, ensure_ascii=False, default=str)
        return _rebuild(response, wrapped.encode("utf-8"))


def _rebuild(response: Response, body: bytes) -> Response:
    headers = {key: value for key, value in response.headers.items() if key.lower() != "content-length"}
    return Response(
        content=body,
        status_code=response.status_code,
        headers=headers,
        media_type="application/json",
        background=response.background,
    )


def envelope(code: int | str, message: str, data: Any = None, http_status: int = 200) -> JSONResponse:
    """直接返回统一报文（用于警告码等非异常场景）。"""

    return JSONResponse(
        {"code": code, "message": message, "data": data},
        status_code=http_status,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """注册全局异常处理，保证所有错误都是 {code,message,data}。"""

    @app.exception_handler(BizError)
    async def _biz_error(_: Request, exc: BizError) -> JSONResponse:
        return JSONResponse(
            {"code": exc.code, "message": exc.message, "data": exc.detail},
            status_code=exc.http_status,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"code": "000400", "message": "请求参数校验失败", "data": exc.errors()},
            status_code=400,
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("integrity error: %s", exc)
        return JSONResponse(
            {"code": "000409", "message": "数据唯一约束冲突", "data": None},
            status_code=409,
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error: %s", exc)
        return JSONResponse(
            {"code": "000500", "message": "系统内部异常", "data": None},
            status_code=500,
        )
