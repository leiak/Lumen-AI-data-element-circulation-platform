"""请求上下文（ContextVar）。

用于在同一次请求的任意调用栈中取得报文头、身份与链路信息，
组织隔离的 SQLAlchemy 事件钩子也从这里取组织范围。
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(slots=True)
class RequestContext:
    """单次请求的上下文快照。"""

    trace_id: str | None = None
    req_id: str | None = None
    org_no: str | None = None
    user_no: str | None = None
    user_name: str | None = None
    role_code: str | None = None
    data_scope: str = "SELF"
    user_ip: str | None = None
    biz_code: str | None = None


_CTX: ContextVar[RequestContext | None] = ContextVar("decp_request_context", default=None)


def set_context(ctx: RequestContext) -> Token[RequestContext | None]:
    """设置当前请求上下文并返回还原令牌。"""

    return _CTX.set(ctx)


def reset_context(token: Token[RequestContext | None]) -> None:
    """还原上下文，避免协程复用造成串扰。"""

    _CTX.reset(token)


def get_context() -> RequestContext | None:
    """获取当前请求上下文，非请求场景返回 None。"""

    return _CTX.get()


def org_scope() -> tuple[str, str] | None:
    """返回 (组织编码, 数据范围)，未登录或全域可见时返回 None。"""

    ctx = _CTX.get()
    if not ctx or not ctx.org_no or ctx.data_scope == "ALL":
        return None
    return ctx.org_no, ctx.data_scope
