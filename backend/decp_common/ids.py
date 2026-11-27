"""主键与业务单号生成。

- 主键：雪花算法（41 位时间戳 + 10 位机器 + 12 位序列）。
- 业务单号：PREFIX + yyyyMMdd + 定长流水，流水优先取 Redis INCR，
  Redis 不可用时退化为进程内计数（单机部署可接受）。
"""

from __future__ import annotations

import asyncio
import datetime as dt
import random
import threading
import time

from .config import get_settings

_EPOCH = 1767225600000  # 2026-01-01T00:00:00Z
_lock = threading.Lock()
_last_ms = -1
_seq = 0
_fallback_seq: dict[str, int] = {}


def next_id() -> int:
    """生成全局唯一雪花主键。"""

    global _last_ms, _seq
    worker = get_settings().snowflake_worker_id & 0x3FF
    with _lock:
        now = int(time.time() * 1000)
        if now < _last_ms:
            now = _last_ms
        if now == _last_ms:
            _seq = (_seq + 1) & 0xFFF
            if _seq == 0:
                while now <= _last_ms:
                    now = int(time.time() * 1000)
        else:
            _seq = 0
        _last_ms = now
        return ((now - _EPOCH) << 22) | (worker << 12) | _seq


async def next_business_no(prefix: str, width: int = 6, biz_date: dt.date | None = None) -> str:
    """生成业务单号，如 LS20261126000001、AL2026112600000001。"""

    day = (biz_date or dt.date.today()).strftime("%Y%m%d")
    key = f"decp:seq:{prefix}:{day}"
    try:
        from .redis_client import get_redis

        seq = await asyncio.wait_for(get_redis().incr(key), timeout=1.0)
        if seq == 1:
            await asyncio.wait_for(get_redis().expire(key, 172800), timeout=1.0)
    except Exception:  # noqa: BLE001 - Redis 降级
        _fallback_seq[key] = _fallback_seq.get(key, random.randint(0, 999)) + 1
        seq = _fallback_seq[key]
    return f"{prefix}{day}{seq:0{width}d}"


def org_prefix(org_code: str) -> str:
    """组织码规整为 6 位，用于 USER_NO = U + 6 位组织码 + 6 位流水。"""

    digits = "".join(ch for ch in org_code if ch.isdigit())
    return (digits or "0")[-6:].zfill(6)
