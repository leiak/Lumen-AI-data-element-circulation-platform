"""ms03-04-001 业务实现（DD04 §3.2.4、§3.2.5）。

对账只读系统流水与渠道账单，结果落 P_RECON_REPORT；
不跨服务写 P_SETTLEMENT，冻结由结算分账服务的后置定时步骤执行。
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import uuid
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders
from decp_common.idempotency import DbIdempotencyStore
from decp_common.ids import next_business_no, next_id
from decp_common.pagination import page_result
from decp_common.storage import get_storage

from .clients import bill_simulate_enabled, load_channel_bill
from .models import PaymentFlow, ReconReport, Settlement, TradeOrder
from .schemas import ReconCallRequest, ReconQueryRequest, TradeStatRequest

logger = logging.getLogger("decp.recon")

BIZ_DOMAIN = "03"
BIZ_STAT_EXPORT = "TRADE_STAT_EXPORT"
CENT = Decimal("0.01")
DIFF_AMOUNT_THRESHOLD = Decimal("1.00")
DIFF_COUNT_THRESHOLD = 5
CHANNELS = ("WECHAT", "ALIPAY", "BANK")
GROUP_BY_FIELDS = ("DAY", "MONTH", "CHANNEL", "ORG")
TRADE_STATUS = ("PAID", "DELIVERING", "FINISHED")
SETTLE_STATUS = ("APPROVED", "SETTLED")


def money(value: object) -> Decimal:
    """金额四舍五入到分。"""

    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_date(value: str, label: str = "日期") -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise BizError("000400", message=f"{label}格式应为 yyyy-MM-dd") from exc


def _day(value: Any) -> str:
    """把 DATE() 聚合结果规整为 yyyy-MM-dd。"""

    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value or "")[:10]


def _fmt(value: dt.datetime | None) -> str | None:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else None


async def _commit(session: AsyncSession, *, duplicate_code: str = "000409") -> None:
    """提交并翻译唯一约束冲突。"""

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError(duplicate_code, detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        raise


async def _load_system_flows(
    session: AsyncSession, recon_date: dt.date, channel: str
) -> list[dict[str, Any]]:
    """取账务日内系统成功流水（支付+退款）。"""

    start = dt.datetime.combine(recon_date, dt.time.min)
    end = start + dt.timedelta(days=1)
    rows = (
        await session.scalars(
            select(PaymentFlow)
            .where(
                PaymentFlow.CHANNEL == channel,
                PaymentFlow.STATUS == "SUCCESS",
                PaymentFlow.VALID_FLAG == "1",
                PaymentFlow.FLOW_TIME >= start,
                PaymentFlow.FLOW_TIME < end,
            )
            .order_by(PaymentFlow.ID)
            .execution_options(skip_org_scope=True)
        )
    ).all()
    return [
        {
            "flow_no": row.CHANNEL_FLOW_NO or row.FLOW_NO,
            "amount": money(row.AMOUNT),
            "flow_type": row.FLOW_TYPE,
        }
        for row in rows
    ]


def _compare_flows(
    system_flows: list[dict[str, Any]], bill_rows: list[dict[str, Any]]
) -> tuple[int, Decimal, Decimal, Decimal]:
    """逐笔比对，返回 (差异笔数, 差异金额, 系统金额, 渠道金额)。"""

    system_map: dict[str, Decimal] = {item["flow_no"]: money(item["amount"]) for item in system_flows}
    bill_map: dict[str, Decimal] = {item["flow_no"]: money(item["amount"]) for item in bill_rows}

    diff_count = 0
    for flow_no, amount in system_map.items():
        bill_amount = bill_map.get(flow_no)
        if bill_amount is None or bill_amount != amount:
            diff_count += 1
    for flow_no in bill_map:
        if flow_no not in system_map:
            diff_count += 1

    system_amount = money(sum(system_map.values(), Decimal("0.00")))
    channel_amount = money(sum(bill_map.values(), Decimal("0.00")))
    return diff_count, money(abs(system_amount - channel_amount)), system_amount, channel_amount


async def _count_freeze_targets(session: AsyncSession, recon_date: dt.date) -> int:
    """统计对账差异涉及的未终结结算单数（只读，不跨服务写库）。"""

    return (
        await session.scalar(
            select(func.count())
            .select_from(Settlement)
            .where(
                Settlement.SETTLE_DATE == recon_date,
                Settlement.STATUS != "SETTLED",
                Settlement.VALID_FLAG == "1",
            )
            .execution_options(skip_org_scope=True)
        )
        or 0
    )


async def run_recon(
    session: AsyncSession, req: ReconCallRequest, headers: DecpHeaders | None = None
) -> tuple[dict[str, Any], bool]:
    """F-RECON-001 日终对账，返回 (报表结果, 是否差异超阈)。"""

    recon_date = _parse_date(req.recon_date, "账务日期")
    channel = req.channel.upper()

    exists = await session.scalar(
        select(ReconReport.ID).where(
            ReconReport.RECON_DATE == recon_date, ReconReport.CHANNEL == channel
        )
    )
    if exists is not None:
        raise BizError("030011")

    system_flows = await _load_system_flows(session, recon_date, channel)
    bill_rows = await load_channel_bill(recon_date, channel, req.bill_file_path)
    simulated = False
    if bill_rows is None:
        if not bill_simulate_enabled():
            raise BizError("030013")
        bill_rows = [
            {"flow_no": item["flow_no"], "amount": item["amount"], "flow_type": item["flow_type"]}
            for item in system_flows
        ]
        simulated = True
        logger.info("渠道账单缺失，按环境变量模拟 reconDate=%s channel=%s", recon_date, channel)

    diff_count, diff_amount, system_amount, channel_amount = _compare_flows(system_flows, bill_rows)
    status = "BALANCED" if diff_count == 0 and diff_amount == Decimal("0.00") else "UNBALANCED"
    over_threshold = diff_amount > DIFF_AMOUNT_THRESHOLD or diff_count > DIFF_COUNT_THRESHOLD
    freeze_count = await _count_freeze_targets(session, recon_date) if over_threshold else 0

    recon_no = await _next_recon_no(recon_date, channel)
    operator = (headers.user_no if headers else None) or "SYSTEM"
    org_code = (headers.org_no if headers else None) or "SYSTEM"
    row = ReconReport(
        ID=next_id(),
        RECON_NO=recon_no,
        RECON_DATE=recon_date,
        CHANNEL=channel,
        SYSTEM_COUNT=len(system_flows),
        CHANNEL_COUNT=len(bill_rows),
        SYSTEM_AMOUNT=system_amount,
        CHANNEL_AMOUNT=channel_amount,
        DIFF_AMOUNT=diff_amount,
        DIFF_COUNT=diff_count,
        CURRENCY="CNY",
        STATUS=status,
        HANDLE_NOTE=req.handle_note,
        VALID_FLAG="1",
        CRT_USER=operator,
        CRT_TIME=dt.datetime.now(),
    )
    session.add(row)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=recon_no,
        action_type="ADD",
        before={},
        after={**to_snapshot(row), "SIMULATED_BILL": "1" if simulated else "0"},
        headers=headers,
        oper_user=operator,
        oper_org=org_code,
    )

    result = {
        "reconNo": recon_no,
        "reconDate": recon_date.isoformat(),
        "channel": channel,
        "status": status,
        "systemCount": len(system_flows),
        "channelCount": len(bill_rows),
        "systemAmount": str(system_amount),
        "channelAmount": str(channel_amount),
        "diffAmount": str(diff_amount),
        "diffCount": diff_count,
        "freezeCount": freeze_count,
        "simulatedBill": simulated,
        "auditLogNo": log_no,
    }
    await _commit(session, duplicate_code="030011")
    return result, over_threshold


async def _next_recon_no(recon_date: dt.date, channel: str) -> str:
    """RC+yyyyMMdd+渠道+序号（唯一键 UK_RECON_NO 兜底）。"""

    raw = await next_business_no("RC", width=6)
    return f"RC{recon_date:%Y%m%d}{channel}{raw[-6:]}"


def _report_dict(row: ReconReport) -> dict[str, Any]:
    return {
        "reconNo": row.RECON_NO,
        "reconDate": row.RECON_DATE.isoformat() if row.RECON_DATE else None,
        "channel": row.CHANNEL,
        "systemCount": row.SYSTEM_COUNT,
        "channelCount": row.CHANNEL_COUNT,
        "systemAmount": str(money(row.SYSTEM_AMOUNT)),
        "channelAmount": str(money(row.CHANNEL_AMOUNT)),
        "diffAmount": str(money(row.DIFF_AMOUNT)),
        "diffCount": row.DIFF_COUNT,
        "status": row.STATUS,
        "handleUser": row.HANDLE_USER,
        "handleNote": row.HANDLE_NOTE,
        "crtTime": _fmt(row.CRT_TIME),
    }


async def query_reports(session: AsyncSession, req: ReconQueryRequest) -> dict:
    """I-RECON-002 对账结果查询（日期区间/渠道/状态，分页）。"""

    stmt = select(ReconReport).where(ReconReport.VALID_FLAG == "1")
    if req.start_date:
        stmt = stmt.where(ReconReport.RECON_DATE >= _parse_date(req.start_date, "开始日期"))
    if req.end_date:
        stmt = stmt.where(ReconReport.RECON_DATE <= _parse_date(req.end_date, "结束日期"))
    if req.channel:
        stmt = stmt.where(ReconReport.CHANNEL == req.channel.upper())
    if req.status:
        stmt = stmt.where(ReconReport.STATUS == req.status)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await session.scalars(
            stmt.order_by(ReconReport.RECON_DATE.desc(), ReconReport.CHANNEL.asc())
            .offset((req.page_no - 1) * req.page_size)
            .limit(req.page_size)
        )
    ).all()
    return page_result(total, req.page_no, req.page_size, [_report_dict(row) for row in rows])


def _new_bucket() -> dict[str, Any]:
    return {
        "orderCount": 0,
        "tradeAmount": Decimal("0.00"),
        "settleAmount": Decimal("0.00"),
        "refundAmount": Decimal("0.00"),
    }


async def trade_stat(session: AsyncSession, req: TradeStatRequest) -> dict:
    """I-RECON-003 交易统计查询：只读聚合订单数、成交/结算/退款金额。"""

    start = _parse_date(req.start_date, "开始日期")
    end = _parse_date(req.end_date, "结束日期")
    if end < start:
        raise BizError("000400", message="结束日期不得早于开始日期")
    if (end - start).days > 366:
        raise BizError("000400", message="统计跨度不得超过 1 年")
    group_by = (req.group_by or "DAY").upper()
    if group_by not in GROUP_BY_FIELDS:
        raise BizError("000400", message="groupBy 仅支持 DAY/MONTH/CHANNEL/ORG")

    start_dt = dt.datetime.combine(start, dt.time.min)
    end_dt = dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min)
    buckets: dict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(_new_bucket)

    order_stmt = (
        select(
            func.date(TradeOrder.PAY_TIME),
            TradeOrder.PAY_CHANNEL,
            TradeOrder.ORG_CODE,
            func.count(TradeOrder.ID),
            func.coalesce(func.sum(TradeOrder.TOTAL_AMOUNT), 0),
        )
        .where(
            TradeOrder.VALID_FLAG == "1",
            TradeOrder.STATUS.in_(TRADE_STATUS),
            TradeOrder.PAY_TIME >= start_dt,
            TradeOrder.PAY_TIME < end_dt,
        )
        .group_by(func.date(TradeOrder.PAY_TIME), TradeOrder.PAY_CHANNEL, TradeOrder.ORG_CODE)
        .execution_options(skip_org_scope=True)
    )
    if req.org_code:
        order_stmt = order_stmt.where(TradeOrder.ORG_CODE == req.org_code)
    for day, channel, org, count, amount in (await session.execute(order_stmt)).all():
        bucket = buckets[_bucket_key(_day(day), channel, org)]
        bucket["orderCount"] += int(count or 0)
        bucket["tradeAmount"] += money(amount)

    settle_stmt = (
        select(
            func.date(Settlement.SETTLE_DATE),
            TradeOrder.PAY_CHANNEL,
            TradeOrder.ORG_CODE,
            func.coalesce(func.sum(Settlement.TOTAL_AMOUNT), 0),
        )
        .select_from(Settlement)
        .join(TradeOrder, TradeOrder.ORDER_NO == Settlement.ORDER_NO)
        .where(
            Settlement.VALID_FLAG == "1",
            Settlement.STATUS.in_(SETTLE_STATUS),
            Settlement.SETTLE_DATE >= start,
            Settlement.SETTLE_DATE <= end,
            TradeOrder.VALID_FLAG == "1",
        )
        .group_by(func.date(Settlement.SETTLE_DATE), TradeOrder.PAY_CHANNEL, TradeOrder.ORG_CODE)
        .execution_options(skip_org_scope=True)
    )
    if req.org_code:
        settle_stmt = settle_stmt.where(TradeOrder.ORG_CODE == req.org_code)
    for day, channel, org, amount in (await session.execute(settle_stmt)).all():
        bucket = buckets[_bucket_key(_day(day), channel, org)]
        bucket["settleAmount"] += money(amount)

    refund_stmt = (
        select(
            func.date(PaymentFlow.FLOW_TIME),
            PaymentFlow.CHANNEL,
            PaymentFlow.ORG_CODE,
            func.coalesce(func.sum(PaymentFlow.AMOUNT), 0),
        )
        .where(
            PaymentFlow.VALID_FLAG == "1",
            PaymentFlow.FLOW_TYPE == "REFUND",
            PaymentFlow.STATUS == "SUCCESS",
            PaymentFlow.FLOW_TIME >= start_dt,
            PaymentFlow.FLOW_TIME < end_dt,
        )
        .group_by(func.date(PaymentFlow.FLOW_TIME), PaymentFlow.CHANNEL, PaymentFlow.ORG_CODE)
        .execution_options(skip_org_scope=True)
    )
    if req.org_code:
        refund_stmt = refund_stmt.where(PaymentFlow.ORG_CODE == req.org_code)
    for day, channel, org, amount in (await session.execute(refund_stmt)).all():
        bucket = buckets[_bucket_key(_day(day), channel, org)]
        bucket["refundAmount"] += money(amount)

    grouped: dict[str, dict[str, Any]] = {}
    for (day, month, channel, org), values in buckets.items():
        key = {"DAY": day, "MONTH": month, "CHANNEL": channel, "ORG": org}[group_by]
        key = key or "UNKNOWN"
        target = grouped.setdefault(
            key,
            {
                "groupKey": key,
                "orderCount": 0,
                "tradeAmount": Decimal("0.00"),
                "settleAmount": Decimal("0.00"),
                "refundAmount": Decimal("0.00"),
            },
        )
        target["orderCount"] += values["orderCount"]
        target["tradeAmount"] += values["tradeAmount"]
        target["settleAmount"] += values["settleAmount"]
        target["refundAmount"] += values["refundAmount"]

    rows = [
        {
            "groupKey": item["groupKey"],
            "orderCount": item["orderCount"],
            "tradeAmount": str(money(item["tradeAmount"])),
            "settleAmount": str(money(item["settleAmount"])),
            "refundAmount": str(money(item["refundAmount"])),
        }
        for _, item in sorted(grouped.items())
    ]
    total_trade = sum((item["tradeAmount"] for item in grouped.values()), Decimal("0.00"))
    total_settle = sum((item["settleAmount"] for item in grouped.values()), Decimal("0.00"))
    total_refund = sum((item["refundAmount"] for item in grouped.values()), Decimal("0.00"))
    order_count = sum(item["orderCount"] for item in grouped.values())
    return {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "groupBy": group_by,
        "statRows": rows,
        "totalAmount": str(money(total_trade)),
        "orderCount": order_count,
        "settleAmount": str(money(total_settle)),
        "refundAmount": str(money(total_refund)),
    }


def _bucket_key(day: str, channel: str | None, org: str | None) -> tuple[str, str, str, str]:
    day_value = day or ""
    return (
        day_value,
        day_value[:7],
        (channel or "UNKNOWN").upper(),
        org or "UNKNOWN",
    )


def _to_csv(rows: list[dict[str, Any]]) -> str:
    """统计行转 CSV 文本（导出时再拼 UTF-8 BOM）。"""

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["分组维度", "订单数", "成交金额", "结算金额", "退款金额"])
    for row in rows:
        writer.writerow(
            [
                row["groupKey"],
                row["orderCount"],
                row["tradeAmount"],
                row["settleAmount"],
                row["refundAmount"],
            ]
        )
    return buffer.getvalue()


async def export_trade_stat(
    session: AsyncSession, req: TradeStatRequest, headers: DecpHeaders
) -> dict:
    """I-RECON-004 统计报表导出：UTF-8 BOM CSV 落对象存储并写 EXPORT 审计。"""

    cached = (
        await DbIdempotencyStore.get(session, BIZ_STAT_EXPORT, headers.req_id)
        if headers.req_id
        else None
    )
    if cached is not None:
        return cached

    stat = await trade_stat(session, req)
    content = ("\ufeff" + _to_csv(stat["statRows"])).encode("utf-8")
    object_key = (
        f"trade-stat/{req.start_date}_{req.end_date}_{stat['groupBy']}_{uuid.uuid4().hex}.csv"
    )
    await get_storage().put(content, key=object_key, content_type="text/csv; charset=utf-8")

    file_name = f"交易统计_{req.start_date}_{req.end_date}_{stat['groupBy']}.csv"
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=f"TS{req.start_date}{req.end_date}"[:30],
        action_type="EXPORT",
        before={},
        after={
            "startDate": req.start_date,
            "endDate": req.end_date,
            "groupBy": stat["groupBy"],
            "rowCount": len(stat["statRows"]),
            "fileName": file_name,
            "exportFileId": object_key,
        },
        headers=headers,
    )
    result = {
        "exportFileId": object_key,
        "fileName": file_name,
        "rowCount": len(stat["statRows"]),
        "auditLogNo": log_no,
    }
    if headers.req_id:
        await DbIdempotencyStore.save(
            session,
            biz_type=BIZ_STAT_EXPORT,
            req_id=headers.req_id,
            biz_no=f"TS{req.start_date}{req.end_date}"[:30],
            response=result,
        )
    await _commit(session)
    return result
