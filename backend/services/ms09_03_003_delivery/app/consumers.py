"""ms09-03-003 Kafka 消费者。

o-decp-order-paid：支付成功事件，记录交付待办依据；凭证由供方按需发起。
"""

from __future__ import annotations

import logging
from typing import Any

from decp_common.events import TOPIC_ORDER_PAID, KafkaConsumerRunner

from . import service

logger = logging.getLogger("ms09-03-003.consumer")


async def handle_order_paid(payload: dict[str, Any]) -> None:
    """记录支付成功事件（orderNo 幂等由消费端日志留痕）。"""

    await service.handle_order_paid(payload)


consumer_runner = KafkaConsumerRunner(
    "ms09-03-003",
    {TOPIC_ORDER_PAID: handle_order_paid},
)
