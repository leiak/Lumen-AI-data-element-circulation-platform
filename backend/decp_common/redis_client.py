"""Redis 连接与常用的序号、缓存工具。"""

from __future__ import annotations

import asyncio
from typing import Any

from redis.asyncio import Redis

from .config import get_settings

_redis: Redis | None = None


def get_redis() -> Redis:
    """惰性创建 Redis 客户端（decode_responses）。"""

    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


async def close_redis() -> None:
    """关闭连接。"""

    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def redis_get(key: str) -> str | None:
    """容错读取：Redis 不可用时返回 None。"""

    try:
        return await asyncio.wait_for(get_redis().get(key), timeout=1.0)
    except Exception:  # noqa: BLE001 - 缓存降级
        return None


async def redis_set(key: str, value: str, ttl: int | None = None) -> None:
    """容错写入。"""

    try:
        await asyncio.wait_for(get_redis().set(key, value, ex=ttl), timeout=1.0)
    except Exception:  # noqa: BLE001 - 缓存降级
        return


async def redis_delete(pattern: str) -> None:
    """按模式删除键。"""

    try:
        client = get_redis()
        async for key in client.scan_iter(match=pattern):
            await client.delete(key)
    except Exception:  # noqa: BLE001 - 缓存降级
        return


async def redis_hgetall(key: str) -> dict[str, Any]:
    """读取哈希，失败返回空字典。"""

    try:
        return await asyncio.wait_for(get_redis().hgetall(key), timeout=1.0)  # type: ignore[return-value]
    except Exception:  # noqa: BLE001
        return {}
