"""幂等控制。

写操作以报文头 reqID 为幂等键，键构造为 BIZ_TYPE + reqID：
- Redis 作为热点层（TTL 7 天）；
- P_PAY_IDEMPOTENT 作为权威层（交易/结算类写操作使用，重放首次应答）。
"""

from __future__ import annotations

import datetime as dt
import json
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .ids import next_id
from .models import PayIdempotent
from .redis_client import get_redis


class IdempotencyStore:
    """Redis 幂等存储，Redis 不可用时退化为进程内字典。"""

    def __init__(self, ttl_seconds: int = 7 * 86400) -> None:
        self.ttl = ttl_seconds
        self._memory: dict[str, tuple[float, str]] = {}

    @staticmethod
    def key(biz_type: str, req_id: str) -> str:
        return f"decp:trade:idem:{biz_type}:{req_id}"

    async def get(self, biz_type: str, req_id: str) -> dict | None:
        if not req_id:
            return None
        cache_key = self.key(biz_type, req_id)
        try:
            raw = await get_redis().get(cache_key)
        except Exception:  # noqa: BLE001 - 缓存降级
            entry = self._memory.get(cache_key)
            if entry and entry[0] > time.time():
                return json.loads(entry[1])
            return None
        return json.loads(raw) if raw else None

    async def save(self, biz_type: str, req_id: str, data: dict) -> None:
        if not req_id:
            return
        cache_key = self.key(biz_type, req_id)
        payload = json.dumps(data, ensure_ascii=False, default=str)
        try:
            await get_redis().set(cache_key, payload, ex=self.ttl)
        except Exception:  # noqa: BLE001 - 缓存降级
            self._memory[cache_key] = (time.time() + self.ttl, payload)

    async def acquire_lock(self, biz_type: str, req_id: str, ttl: int = 10) -> bool:
        """并发防重：同一幂等键同时只允许一个请求执行。"""

        if not req_id:
            return True
        key = f"decp:idem:lock:{biz_type}:{req_id}"
        try:
            return bool(await get_redis().set(key, "1", nx=True, ex=ttl))
        except Exception:  # noqa: BLE001 - 无 Redis 时放行（DB 唯一键兜底）
            return True

    async def release_lock(self, biz_type: str, req_id: str) -> None:
        if not req_id:
            return
        try:
            await get_redis().delete(f"decp:idem:lock:{biz_type}:{req_id}")
        except Exception:  # noqa: BLE001
            return


idempotency = IdempotencyStore()


class DbIdempotencyStore:
    """数据库幂等（P_PAY_IDEMPOTENT 权威层）。"""

    @staticmethod
    def make_key(biz_type: str, req_id: str) -> str:
        return f"{biz_type}:{req_id}"

    @staticmethod
    async def get(session: AsyncSession, biz_type: str, req_id: str) -> dict | None:
        if not req_id:
            return None
        stmt = select(PayIdempotent).where(
            PayIdempotent.IDEMPOTENT_KEY == DbIdempotencyStore.make_key(biz_type, req_id)
        )
        row = (await session.execute(stmt)).scalar_one_or_none()
        if row and row.RESPONSE_BODY:
            try:
                return json.loads(row.RESPONSE_BODY)
            except json.JSONDecodeError:
                return None
        return None

    @staticmethod
    async def save(
        session: AsyncSession,
        *,
        biz_type: str,
        req_id: str,
        biz_no: str | None,
        response: dict,
        ttl_days: int = 7,
    ) -> None:
        if not req_id:
            return
        session.add(
            PayIdempotent(
                ID=next_id(),
                IDEMPOTENT_KEY=DbIdempotencyStore.make_key(biz_type, req_id),
                BIZ_TYPE=biz_type,
                BIZ_NO=biz_no,
                RESPONSE_BODY=json.dumps(response, ensure_ascii=False, default=str),
                CRT_TIME=dt.datetime.now(),
                EXPIRE_TIME=dt.datetime.now() + dt.timedelta(days=ttl_days),
            )
        )
        await session.flush()
