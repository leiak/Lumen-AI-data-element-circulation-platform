"""ms09-03-002 Kafka 消费者。

o-decp-settlement-paid：结算付账完成后把订单推进 FINISHED（orderNo 幂等）。
"""

from __future__ import annotations

import logging
from typing import Any

from decp_common.events import TOPIC_SETTLEMENT_PAID, KafkaConsumerRunner

from . import service

logger = logging.getLogger("ms09-03-002.consumer")


async def handle_settlement_paid(payload: dict[str, Any]) -> None:
    """付账完成事件：订单置 FINISHED，已 FINISHED 直接忽略。"""

    order_no = payload.get("orderNo")
    if not order_no:
        logger.warning("settlement-paid without orderNo: %s", payload)
        return
    await service.finish_order_by_settlement(str(order_no))


consumer_runner = KafkaConsumerRunner(
    "ms09-03-002",
    {TOPIC_SETTLEMENT_PAID: handle_settlement_paid},
)
