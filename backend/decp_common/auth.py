"""认证与授权依赖。

令牌有效期 2 小时，刷新令牌 7 天；校验失败返回 010008，
角色不足返回 010007。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends

from .config import get_settings
from .errors import BizError
from .headers import DecpHeaders, get_headers
from .security import decode_token


@dataclass(slots=True)
class Identity:
    """请求身份。"""

    user_no: str
    org_no: str
    role_code: str
    data_scope: str = "SELF"
    user_name: str | None = None


def _bearer(headers: DecpHeaders) -> str | None:
    raw = headers.authorization or ""
    if raw.lower().startswith("bearer "):
        return raw[7:].strip()
    return None


def current_identity(headers: DecpHeaders = Depends(get_headers)) -> Identity:
    """解析访问令牌得到身份。"""

    settings = get_settings()
    token = _bearer(headers)
    if not token:
        if settings.auth_disabled and headers.user_no and headers.org_no:
            return Identity(
                user_no=headers.user_no,
                org_no=headers.org_no,
                role_code=headers.role_code or "SYS_ADMIN",
                data_scope="ALL",
                user_name=headers.user_name,
            )
        raise BizError("010008")
    payload = decode_token(token, expected_type="access")
    return Identity(
        user_no=str(payload.get("sub")),
        org_no=str(payload.get("org")),
        role_code=str(payload.get("role")),
        data_scope=str(payload.get("scope") or "SELF"),
        user_name=payload.get("name"),
    )


def require_roles(*roles: str) -> Callable[..., Identity]:
    """角色校验依赖工厂。"""

    allowed = set(roles)

    def _dep(identity: Identity = Depends(current_identity)) -> Identity:
        if identity.role_code not in allowed:
            raise BizError("010007", detail={"required": sorted(allowed), "actual": identity.role_code})
        return identity

    return _dep


def require_any_authenticated(identity: Identity = Depends(current_identity)) -> Identity:
    """仅要求登录。"""

    return identity
