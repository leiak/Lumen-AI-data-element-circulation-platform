"""ms03-03-004 定时任务（AD01 §十：T+1 结算制单 每日 00:30，R-SETTLE-003）。

- t1_settle_job：扫描前一日已确认且未制单的交付凭证，逐单事务制单，分批 500；
- recon_freeze_job：对账差异冻结后置步骤，按前一日不平报表冻结相关结算单。
"""

from __future__ import annotations

import datetime as dt
import logging

from sqlalchemy import select

from decp_common.db import session_scope
from decp_common.errors import BizError

from . import service
from .clients import query_unbalanced_reports
from .models import DeliveryVoucher, Settlement, TradeOrder

logger = logging.getLogger("decp.settlement.tasks")

BATCH_SIZE = 500


async def _settle_one(
    voucher_no: str, order_no: str, org_code: str, settle_date: dt.date
) -> str | None:
    """单张凭证制单（独立事务），已结算返回 None。"""

    async with session_scope() as session:
        exists = await session.scalar(
            select(Settlement.ID)
            .where(Settlement.ORDER_NO == order_no)
            .execution_options(skip_org_scope=True)
        )
        if exists is not None:
            return None
        order = await session.scalar(
            select(TradeOrder)
            .where(TradeOrder.ORDER_NO == order_no, TradeOrder.VALID_FLAG == "1")
            .execution_options(skip_org_scope=True)
        )
        if order is None:
            raise BizError("000404", message="订单不存在")
        result = await service.create_settlement(
            session,
            voucher_no=voucher_no,
            order_no=order_no,
            total_amount=order.TOTAL_AMOUNT,
            currency=order.CURRENCY,
            settle_date=settle_date,
            prepared_user="SYSTEM",
            org_code=org_code or order.ORG_CODE,
            headers=None,
        )
        return result["settleNo"]


async def t1_settle_job() -> dict:
    """每日 00:30 批量制单：前一日 CONFIRMED 交付凭证 → 当日结算单。"""

    yesterday = dt.date.today() - dt.timedelta(days=1)
    start = dt.datetime.combine(yesterday, dt.time.min)
    end = start + dt.timedelta(days=1)
    last_id = 0
    created = 0
    skipped = 0
    failed = 0

    while True:
        async with session_scope() as session:
            vouchers = (
                await session.execute(
                    select(
                        DeliveryVoucher.ID,
                        DeliveryVoucher.VOUCHER_NO,
                        DeliveryVoucher.ORDER_NO,
                        DeliveryVoucher.ORG_CODE,
                    )
                    .where(
                        DeliveryVoucher.STATUS == "CONFIRMED",
                        DeliveryVoucher.VALID_FLAG == "1",
                        DeliveryVoucher.CONFIRM_TIME >= start,
                        DeliveryVoucher.CONFIRM_TIME < end,
                        DeliveryVoucher.ID > last_id,
                    )
                    .order_by(DeliveryVoucher.ID)
                    .limit(BATCH_SIZE)
                    .execution_options(skip_org_scope=True)
                )
            ).all()

        if not vouchers:
            break
        last_id = vouchers[-1][0]
        for _, voucher_no, order_no, org_code in vouchers:
            try:
                settle_no = await _settle_one(voucher_no, order_no, org_code, dt.date.today())
                if settle_no is None:
                    skipped += 1
                else:
                    created += 1
            except BizError as exc:
                failed += 1
                logger.warning(
                    "T+1 制单跳过 voucher=%s code=%s message=%s", voucher_no, exc.code, exc.message
                )
            except Exception:  # noqa: BLE001 - 单张失败不阻断批任务
                failed += 1
                logger.exception("T+1 制单失败 voucher=%s", voucher_no)

    result = {
        "settleDate": dt.date.today().isoformat(),
        "batchSize": BATCH_SIZE,
        "created": created,
        "skipped": skipped,
        "failed": failed,
    }
    logger.info("T+1 结算制单完成 result=%s", result)
    return result


async def recon_freeze_job() -> dict:
    """对账不平后置冻结：读取前一日不平报表，冻结同日相关非终态结算单。"""

    recon_date = dt.date.today() - dt.timedelta(days=1)
    reports = await query_unbalanced_reports(recon_date)
    frozen = 0
    for report in reports:
        recon_no = str(report.get("reconNo") or "RECON")[:30]
        async with session_scope() as session:
            frozen += await service.freeze_settlements(
                session,
                settle_date=recon_date,
                recon_no=recon_no,
                operator="SYSTEM",
                org_code="SYSTEM",
            )
    result = {
        "reconDate": recon_date.isoformat(),
        "unbalancedReports": len(reports),
        "frozen": frozen,
    }
    logger.info("对账差异冻结后置完成 result=%s", result)
    return result
