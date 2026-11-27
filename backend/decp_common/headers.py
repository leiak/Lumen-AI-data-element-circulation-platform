"""报文头（AD01 §五，11 字段）。

HTTP 头大小写不敏感，兼容三种写法：
- 原字段名（bizCode / reqID / orgNo ...）
- 小写连字符（x-biz-code / x-req-id / x-org-no ...）
- 下划线（biz_code / req_id ...）
"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import unquote

from fastapi import Request, Response
from pydantic import BaseModel, Field

from .errors import BizError

UTF8_PREFIX = "UTF-8''"

_ALIASES: dict[str, tuple[str, ...]] = {
    "biz_code": ("bizcode", "x-biz-code", "biz_code"),
    "req_id": ("reqid", "x-req-id", "req_id"),
    "req_time": ("reqtime", "x-req-time", "req_time"),
    "channel_code": ("channelcode", "x-channel-code", "channel_code"),
    "priority_level": ("prioritylevel", "x-priority-level", "priority_level"),
    "org_no": ("orgno", "x-org-no", "org_no"),
    "user_no": ("userno", "x-user-no", "user_no"),
    "user_name": ("username", "x-user-name", "user_name"),
    "role_code": ("rolecode", "x-role-code", "role_code"),
    "user_ip": ("userip", "x-user-ip", "user_ip"),
    "version": ("x-api-version", "version", "api_version"),
    "trace_id": ("traceid", "x-trace-id", "trace_id"),
}


class DecpHeaders(BaseModel):
    """请求报文头快照。"""

    biz_code: str | None = None
    req_id: str | None = None
    req_time: str | None = None
    channel_code: str | None = None
    priority_level: str | None = None
    org_no: str | None = None
    user_no: str | None = None
    user_name: str | None = None
    role_code: str | None = None
    user_ip: str | None = None
    version: str = "1.0"
    trace_id: str | None = None
    authorization: str | None = Field(default=None, exclude=True)

    def require_write(self) -> None:
        """写操作必须具备幂等与组织身份要素。"""

        missing = [
            name
            for name, value in (
                ("reqID", self.req_id),
                ("orgNo", self.org_no),
                ("userNo", self.user_no),
                ("roleCode", self.role_code),
            )
            if not value
        ]
        if missing:
            raise BizError("000401", detail={"missing": missing})

    def client_ip(self) -> str | None:
        """取操作 IP，优先报文头，其次来源地址。"""

        return self.user_ip


def _decode_header_value(value: str | None) -> str | None:
    """还原 RFC 8187 编码的非 ASCII 报文头值。

    服务间调用（decp_common.internal）会把中文值编码为 UTF-8''<percent-encoded>，
    这里按同一前缀还原；其余取值原样返回。
    """

    if not value or not value.startswith(UTF8_PREFIX):
        return value
    try:
        return unquote(value[len(UTF8_PREFIX) :], encoding="utf-8", errors="strict")
    except UnicodeDecodeError:
        return value


def _pick(header_map: dict[str, str], names: tuple[str, ...]) -> str | None:
    for name in names:
        value = header_map.get(name)
        if value:
            return _decode_header_value(value)
    return None


def parse_headers(request: Request) -> DecpHeaders:
    """从请求中解析 11 字段报文头。"""

    raw = {key.lower(): value for key, value in request.headers.items()}
    values = {field: _pick(raw, aliases) for field, aliases in _ALIASES.items()}
    if not values.get("version"):
        values["version"] = "1.0"
    return DecpHeaders(
        **values,
        authorization=request.headers.get("authorization"),
    )


def get_headers(request: Request) -> DecpHeaders:
    """FastAPI 依赖：解析报文头。"""

    return parse_headers(request)


def format_time(value: datetime | None) -> str | None:
    """统一时间输出格式。"""

    return value.strftime("%Y-%m-%d %H:%M:%S") if value else None


def no_store(response: Response) -> Response:
    """资金与状态类响应禁止缓存。"""

    response.headers["Cache-Control"] = "no-store"
    return response
