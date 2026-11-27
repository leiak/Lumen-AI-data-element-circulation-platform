"""密码哈希与 JWT 令牌。"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from .config import get_settings
from .errors import BizError


def hash_password(plain: str) -> str:
    """bcrypt 哈希（P_USER.PWD_HASH）。"""

    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """bcrypt 校验，异常一律视为不匹配。"""

    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _encode(payload: dict[str, Any], expires: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    body = {
        **payload,
        "iss": settings.jwt_issuer,
        "iat": int(now.timestamp()),
        "exp": int((now + expires).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(body, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(
    *,
    user_no: str,
    org_no: str,
    role_code: str,
    data_scope: str,
    user_name: str | None = None,
) -> str:
    """签发访问令牌，载荷含 userNo/orgNo/roleCode（AD01 §五）。"""

    settings = get_settings()
    return _encode(
        {
            "sub": user_no,
            "org": org_no,
            "role": role_code,
            "scope": data_scope,
            "name": user_name,
            "type": "access",
        },
        timedelta(minutes=settings.access_token_minutes),
    )


def create_refresh_token(*, user_no: str, org_no: str, role_code: str, data_scope: str) -> str:
    """签发刷新令牌，有效期 7 天。"""

    settings = get_settings()
    return _encode(
        {
            "sub": user_no,
            "org": org_no,
            "role": role_code,
            "scope": data_scope,
            "type": "refresh",
        },
        timedelta(days=settings.refresh_token_days),
    )


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    """校验并解析令牌，失败统一返回 010008。"""

    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
        )
    except jwt.PyJWTError as exc:  # noqa: PERF203
        raise BizError("010008", detail=str(exc)) from exc
    if payload.get("type") != expected_type:
        raise BizError("010008", detail="token type mismatch")
    return payload
