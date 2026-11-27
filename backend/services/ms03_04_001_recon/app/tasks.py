"""ms03-04-001 定时任务（AD01 §十：日终对账 每日 00:30，R-RECON-001）。"""

from __future__ import annotations

import datetime as dt
import logging

from decp_common.db import session_scope
from decp_common.errors import BizError

from . import service
from .schemas import ReconCallRequest

logger = logging.getLogger("decp.recon.tasks")


async def daily_recon_job() -> dict:
    """对前一日三渠道执行日终对账，账单缺失跳过并告警。"""

    recon_date = dt.date.today() - dt.timedelta(days=1)
    results: list[dict] = []
    for channel in service.CHANNELS:
        try:
            async with session_scope() as session:
                data, warning = await service.run_recon(
                    session,
                    ReconCallRequest(recon_date=recon_date.isoformat(), channel=channel),
                )
            results.append(
                {
                    "channel": channel,
                    "reconNo": data["reconNo"],
                    "status": data["status"],
                    "diffCount": data["diffCount"],
                    "warning": warning,
                }
            )
        except BizError as exc:
            logger.warning(
                "日终对账跳过 channel=%s code=%s message=%s", channel, exc.code, exc.message
            )
            results.append({"channel": channel, "skipped": True, "code": exc.code})
        except Exception:  # noqa: BLE001 - 单渠道失败不影响其余渠道
            logger.exception("日终对账失败 channel=%s", channel)
            results.append({"channel": channel, "failed": True})

    result = {"reconDate": recon_date.isoformat(), "results": results}
    logger.info("日终对账完成 result=%s", result)
    return result
