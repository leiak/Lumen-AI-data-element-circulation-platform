"""渠道账单读取器（DD04 §3.2.4 步骤 1）。

账单来源：decp_common.storage 的 `channel-bill/{date}/{channel}.csv`。
文件不存在时返回 None，由调用方决定报 030013 或按环境变量模拟。
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import os
from decimal import Decimal, InvalidOperation

from decp_common.errors import BizError
from decp_common.storage import get_storage

logger = logging.getLogger("decp.recon.clients")

BILL_KEY_TEMPLATE = "channel-bill/{date}/{channel}.csv"
SIMULATE_ENV = "DECP_CHANNEL_BILL_SIMULATE"


def bill_simulate_enabled() -> bool:
    """是否允许用系统流水模拟渠道账单（演示用，默认关闭）。"""

    value = os.getenv(SIMULATE_ENV, "false").strip().lower()
    return value in {"1", "true", "yes", "on"}


async def load_channel_bill(
    recon_date: dt.date, channel: str, key: str | None = None
) -> list[dict] | None:
    """读取渠道账单；文件不存在或不可读返回 None。"""

    object_key = key or BILL_KEY_TEMPLATE.format(date=recon_date.isoformat(), channel=channel)
    try:
        raw = await get_storage().get(object_key)
    except Exception as exc:  # noqa: BLE001 - 缺失按账单未就绪处理
        logger.info("渠道账单不可读 key=%s reason=%s", object_key, exc)
        return None
    if not raw:
        return []
    try:
        return _parse_bill(raw)
    except (UnicodeDecodeError, csv.Error, InvalidOperation, KeyError) as exc:
        raise BizError("030013", message="渠道账单文件无法解析") from exc


def _parse_bill(raw: bytes) -> list[dict]:
    """解析 CSV 账单，兼容表头大小写与下划线写法。"""

    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    field_map = {str(name).strip(): name for name in (reader.fieldnames or [])}
    flow_key = _pick_key(field_map, ("channelFlowNo", "CHANNEL_FLOW_NO", "channel_flow_no"))
    amount_key = _pick_key(field_map, ("amount", "AMOUNT"))
    type_key = _pick_key(field_map, ("flowType", "FLOW_TYPE", "flow_type"))
    if flow_key is None or amount_key is None:
        raise KeyError("账单缺少 channelFlowNo 或 amount 列")

    rows: list[dict] = []
    for item in reader:
        flow_no = (item.get(flow_key) or "").strip()
        if not flow_no:
            continue
        amount = Decimal(str(item.get(amount_key) or "0").strip())
        flow_type = (item.get(type_key) or "PAY").strip().upper() if type_key else "PAY"
        rows.append({"flow_no": flow_no, "amount": amount, "flow_type": flow_type})
    return rows


def _pick_key(field_map: dict[str, str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in field_map:
            return field_map[candidate]
    return None
