"""Kafka 消费：合规审查通过事件（o-decp-compliance-approved）。"""

from __future__ import annotations

import logging
from typing import Any

from decp_common.db import session_scope
from decp_common.events import TOPIC_COMPLIANCE_APPROVED, KafkaConsumerRunner
from decp_common.redis_client import redis_get, redis_set

from . import service

logger = logging.getLogger("decp.ms09-01-002.consumer")

DEDUPE_PREFIX = "decp:consume:compliance:"
DEDUPE_TTL = 2592000


def _pick(payload: dict[str, Any], *names: str) -> str:
    for name in names:
        value = payload.get(name)
        if value:
            return str(value).strip()
    return ""


async def handle_compliance_approved(payload: dict[str, Any]) -> None:
    """审查通过后确认产品挂牌资格，reviewNo 幂等去重。"""

    review_no = _pick(payload, "reviewNo", "review_no")
    prod_no = _pick(payload, "prodNo", "prod_no")
    if not prod_no:
        logger.warning("compliance event missing prodNo, ignored: %s", payload)
        return

    dedupe_key = f"{DEDUPE_PREFIX}{review_no}" if review_no else ""
    if dedupe_key and await redis_get(dedupe_key):
        logger.info("duplicate compliance event skipped reviewNo=%s", review_no)
        return

    async with session_scope() as session:
        unlocked = await service.unlock_product(session, prod_no=prod_no, review_no=review_no)

    if dedupe_key:
        await redis_set(dedupe_key, "1", DEDUPE_TTL)
    logger.info(
        "compliance approved consumed prodNo=%s reviewNo=%s unlocked=%s", prod_no, review_no, unlocked
    )


runner = KafkaConsumerRunner(
    group_id="ms09-01-002",
    handlers={TOPIC_COMPLIANCE_APPROVED: handle_compliance_approved},
)
