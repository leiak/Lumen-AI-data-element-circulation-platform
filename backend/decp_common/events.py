"""Kafka 事件总线（AD01 §八）。

生产者在业务事务提交后发送；消费者按主题注册处理函数并幂等消费。
Kafka 未启用或不可用时自动降级为日志记录，不阻塞主业务。
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from .config import get_settings

logger = logging.getLogger("decp.events")

TOPIC_COMPLIANCE_APPROVED = "o-decp-compliance-approved"
TOPIC_ORDER_PAID = "o-decp-order-paid"
TOPIC_DELIVERY_CONFIRMED = "o-decp-delivery-confirmed"
TOPIC_SETTLEMENT_PAID = "o-decp-settlement-paid"
TOPIC_AUDIT_EVENT = "o-decp-audit-event"

ALL_TOPICS = (
    TOPIC_COMPLIANCE_APPROVED,
    TOPIC_ORDER_PAID,
    TOPIC_DELIVERY_CONFIRMED,
    TOPIC_SETTLEMENT_PAID,
    TOPIC_AUDIT_EVENT,
)


class EventPublisher:
    """Kafka 生产者封装。"""

    def __init__(self) -> None:
        self._producer = None

    async def start(self) -> None:
        settings = get_settings()
        if not settings.kafka_enabled:
            logger.info("kafka disabled, events fall back to log")
            return
        try:
            from aiokafka import AIOKafkaProducer

            self._producer = AIOKafkaProducer(
                bootstrap_servers=settings.kafka_bootstrap,
                value_serializer=lambda v: json.dumps(v, ensure_ascii=False, default=str).encode("utf-8"),
                key_serializer=lambda v: v.encode("utf-8") if isinstance(v, str) else v,
                acks="all",
                enable_idempotence=True,
            )
            await self._producer.start()
            logger.info("kafka producer started")
        except Exception as exc:  # noqa: BLE001 - 事件不可用不阻塞业务
            logger.warning("kafka producer unavailable: %s", exc)
            self._producer = None

    async def publish(self, topic: str, payload: dict[str, Any], key: str | None = None) -> bool:
        """发送事件，返回是否成功入队。"""

        if self._producer is None:
            logger.info("event skipped topic=%s key=%s payload=%s", topic, key, payload)
            return False
        try:
            await self._producer.send_and_wait(topic, value=payload, key=key)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("event publish failed topic=%s key=%s error=%s", topic, key, exc)
            return False

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None


publisher = EventPublisher()

Handler = Callable[[dict[str, Any]], Awaitable[None]]


class KafkaConsumerRunner:
    """按主题注册处理函数的消费者。"""

    def __init__(self, group_id: str, handlers: dict[str, Handler]) -> None:
        self.group_id = group_id
        self.handlers = handlers
        self._task: asyncio.Task | None = None
        self._consumer = None

    async def start(self) -> None:
        settings = get_settings()
        if not settings.kafka_enabled or not self.handlers:
            logger.info("kafka consumer disabled group=%s", self.group_id)
            return
        self._task = asyncio.create_task(self._run(), name=f"kafka-{self.group_id}")

    async def _run(self) -> None:
        settings = get_settings()
        try:
            from aiokafka import AIOKafkaConsumer

            self._consumer = AIOKafkaConsumer(
                *self.handlers.keys(),
                bootstrap_servers=settings.kafka_bootstrap,
                group_id=f"{settings.kafka_group_prefix}-{self.group_id}",
                enable_auto_commit=False,
                value_deserializer=lambda v: json.loads(v.decode("utf-8")),
                auto_offset_reset="earliest",
            )
            await self._consumer.start()
            async for message in self._consumer:
                handler = self.handlers.get(message.topic)
                if handler is None:
                    continue
                try:
                    await handler(message.value or {})
                    await self._consumer.commit()
                except Exception as exc:  # noqa: BLE001 - 单条失败不阻塞分区
                    logger.error("event handle failed topic=%s error=%s", message.topic, exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("kafka consumer unavailable group=%s error=%s", self.group_id, exc)

    async def stop(self) -> None:
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None
        if self._task is not None:
            self._task.cancel()
            self._task = None
