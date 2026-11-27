"""ms09-03-002 外部渠道网关（占位实现）。

真实环境对接微信/支付宝/银行网关；当前仅返回统一下单占位参数，
异常由调用方翻译为 091115。
"""

from __future__ import annotations

import decimal


async def channel_unified_order(*, order_no: str, channel: str, amount: decimal.Decimal) -> dict:
    """渠道统一下单占位：返回可透传前端的支付参数。"""

    return {
        "orderNo": order_no,
        "channel": channel,
        "amount": f"{amount:.2f}",
        "prepayId": f"PREPAY-{order_no}",
        "payUrl": f"https://pay.example.com/{channel.lower()}/{order_no}",
        "expireSeconds": 1800,
    }
