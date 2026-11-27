"""服务间同步调用（内网 HTTP）。

仅用于必须同步取数的场景（如鉴权、产品状态校验），
异步联动一律走 Kafka，禁止跨服务直连数据库。
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from .errors import BizError
from .headers import DecpHeaders
from .security import create_access_token

UTF8_PREFIX = "UTF-8''"


def encode_header_value(value: str) -> str:
    """把报文头值压成 ASCII。

    HTTP 头只能承载 ASCII，httpx 遇到中文会直接抛
    'ascii' codec can't encode characters（如 userName=张三）。
    非 ASCII 值按 RFC 8187 编码为 UTF-8''<percent-encoded>，
    下游 decp_common.headers.parse_headers 会按同一前缀还原。
    """

    if value.isascii():
        return value
    return UTF8_PREFIX + quote(value, safe="")


def build_internal_headers(
    headers: DecpHeaders | None = None,
    *,
    role_code: str | None = None,
    org_no: str | None = None,
    user_no: str | None = None,
) -> dict[str, str]:
    """构造内部调用报文头。

    优先透传调用方令牌；调用方无令牌（定时任务/事件消费）时，
    以共享密钥签发服务令牌，角色默认 SYS_ADMIN。
    """

    result: dict[str, str] = {}
    if headers is not None:
        pairs = {
            "bizCode": headers.biz_code,
            "reqID": headers.req_id,
            "reqTime": headers.req_time,
            "channelCode": headers.channel_code,
            "priorityLevel": headers.priority_level,
            "orgNo": headers.org_no,
            "userNo": headers.user_no,
            "userName": headers.user_name,
            "roleCode": headers.role_code,
            "userIP": headers.user_ip,
            "version": headers.version,
            "traceId": headers.trace_id,
        }
        result.update({key: value for key, value in pairs.items() if value})
        if headers.authorization:
            result["Authorization"] = headers.authorization
    if "Authorization" not in result:
        token = create_access_token(
            user_no=user_no or (headers.user_no if headers else None) or "SVC000000",
            org_no=org_no or (headers.org_no if headers else None) or "000001",
            role_code=role_code or (headers.role_code if headers else None) or "SYS_ADMIN",
            data_scope="ALL",
            user_name="internal-service",
        )
        result["Authorization"] = f"Bearer {token}"
    return result


async def call_service(
    base_url: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 3.0,
    method: str = "POST",
) -> Any:
    """调用其他微服务接口，返回 data；非 200 业务码转 BizError。"""

    url = f"{base_url.rstrip('/')}{path}"
    safe_headers = {key: encode_header_value(value) for key, value in (headers or {}).items()}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(method, url, json=payload, headers=safe_headers)
    except httpx.HTTPError as exc:
        raise BizError("000500", detail=f"下游服务不可用: {exc}") from exc

    try:
        body = response.json()
    except ValueError as exc:
        raise BizError("000500", detail="下游返回非 JSON") from exc

    code = str(body.get("code"))
    if code != "200":
        raise BizError(code, detail=body.get("data"), message=body.get("message"))
    return body.get("data")
