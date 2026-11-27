"""Kafka 消费 o-decp-delivery-confirmed（DD04 §3.2.1 步骤 6）。

DD04 未定义待制单标记表列，按约定仅记录事件日志，T+1 批扫描兜底防漏单。
"""

from __future__ import annotations

import logging

from decp_common.events import TOPIC_DELIVERY_CONFIRMED, KafkaConsumerRunner

logger = logging.getLogger("decp.settlement.consumer")


async def handle_delivery_confirmed(payload: dict) -> None:
    """记录交付确认事件，供批扫描核对。"""

    logger.info(
        "交付确认事件 voucherNo=%s orderNo=%s traceId=%s",
        payload.get("voucherNo"),
        payload.get("orderNo"),
        payload.get("traceId"),
    )


delivery_confirmed_runner = KafkaConsumerRunner(
    "ms03-03-004",
    {TOPIC_DELIVERY_CONFIRMED: handle_delivery_confirmed},
)
