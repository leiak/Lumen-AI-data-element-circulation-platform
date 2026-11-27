"""ms09-03-002 业务实现（DD03 §3.2.1~§3.2.4）。

事务约定：建单/改单与审计、幂等记录同事务；事件在事务提交后发送；
回调先落 P_PAY_CALLBACK_LOG 再处理业务，渠道流水号唯一键防重。
"""

from __future__ import annotations

import asyncio
import datetime as dt
import decimal
import logging

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.auth import Identity
from decp_common.config import get_settings
from decp_common.errors import BizError
from decp_common.events import TOPIC_ORDER_PAID, publisher
from decp_common.headers import DecpHeaders
from decp_common.idempotency import DbIdempotencyStore, idempotency
from decp_common.ids import next_business_no, next_id
from decp_common.internal import build_internal_headers, call_service
from decp_common.models import PayIdempotent

from . import clients
from .models import (
    ComplianceReview,
    DataProduct,
    Listing,
    PayCallbackLog,
    PaymentFlow,
    Refund,
    TradeContract,
    TradeOrder,
)
from .schemas import (
    ContractAddRequest,
    ContractCommitRequest,
    ListingApplyRequest,
    ListingAuditRequest,
    ListingFreezeRequest,
    ListingUpdateRequest,
    OrderAddRequest,
    OrderUpdateRequest,
    PaymentCallbackRequest,
    PaymentCommitRequest,
)

logger = logging.getLogger("ms09-03-002")

BIZ_DOMAIN = "09"
PAY_CHANNELS = {"WECHAT", "ALIPAY", "BANK"}
LARGE_AMOUNT_THRESHOLD = decimal.Decimal("100000.00")
ORDER_TIMEOUT_MINUTES = 30
MONEY_STEP = decimal.Decimal("0.01")

BIZ_LISTING_APPLY = "LISTING_APPLY"
BIZ_LISTING_AUDIT = "LISTING_AUDIT"
BIZ_LISTING_UPDATE = "LISTING_UPDATE"
BIZ_LISTING_FREEZE = "LISTING_FREEZE"
BIZ_ORDER_ADD = "ORDER_ADD"
BIZ_ORDER_UPDATE = "ORDER_UPDATE"
BIZ_PAYMENT_COMMIT = "PAYMENT_COMMIT"
BIZ_PAY_CALLBACK = "PAY_CALLBACK"
BIZ_CONTRACT_ADD = "CONTRACT_ADD"
BIZ_CONTRACT_COMMIT = "CONTRACT_COMMIT"


def _money(value: decimal.Decimal | None) -> str | None:
    """金额统一输出两位小数字符串，避免浮点误差。"""

    return f"{value:.2f}" if value is not None else None


async def _commit(
    session: AsyncSession, *, duplicate_code: str = "000409", fail_code: str = "000500"
) -> None:
    """提交事务并翻译唯一约束/其他异常。"""

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise BizError(duplicate_code, detail=str(exc.orig)) from exc
    except BizError:
        await session.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        raise BizError(fail_code, detail=str(exc)) from exc


async def _replay(session: AsyncSession, biz_type: str, headers: DecpHeaders) -> dict | None:
    """幂等重放：先查 Redis 热点层，再查 P_PAY_IDEMPOTENT 权威层。"""

    if not headers.req_id:
        return None
    hit = await idempotency.get(biz_type, headers.req_id)
    if hit:
        return hit
    return await DbIdempotencyStore.get(session, biz_type, headers.req_id)


async def _remember(
    session: AsyncSession, biz_type: str, headers: DecpHeaders, biz_no: str | None, result: dict
) -> None:
    """同事务落幂等记录（权威层）。"""

    await DbIdempotencyStore.save(
        session, biz_type=biz_type, req_id=headers.req_id or "", biz_no=biz_no, response=result
    )


async def _cache(biz_type: str, headers: DecpHeaders, result: dict) -> None:
    """提交后写 Redis 热点层，失败自动降级。"""

    await idempotency.save(biz_type, headers.req_id or "", result)


async def _listing(session: AsyncSession, listing_no: str) -> Listing | None:
    """按挂牌号取单据（跨组织可见，由调用方做权限校验）。"""

    return await session.scalar(
        select(Listing)
        .where(Listing.LISTING_NO == listing_no)
        .execution_options(skip_org_scope=True)
    )


async def _order(session: AsyncSession, order_no: str) -> TradeOrder | None:
    """按订单号取单据（跨组织可见，由调用方做权限校验）。"""

    return await session.scalar(
        select(TradeOrder)
        .where(TradeOrder.ORDER_NO == order_no)
        .execution_options(skip_org_scope=True)
    )


async def apply_listing(
    session: AsyncSession, req: ListingApplyRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-LIST-001 挂牌申请：先审后挂，申请即提交待审（R-LIST-001/002/003）。"""

    replay = await _replay(session, BIZ_LISTING_APPLY, headers)
    if replay:
        return replay
    if req.price is None or req.price <= 0 or not (req.currency or "").strip():
        raise BizError("091101")
    if req.valid_days < 1 or req.valid_days > 365:
        raise BizError("091102")

    product = await session.scalar(
        select(DataProduct)
        .where(DataProduct.PROD_NO == req.prod_no, DataProduct.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    if product is None:
        raise BizError("000404", message="数据产品不存在")
    if product.STATUS == "INVALID":
        raise BizError("010011", detail={"prodNo": req.prod_no, "status": product.STATUS})
    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and product.SUPPLIER_ORG != identity.org_no:
        raise BizError("010007", message="仅可申请本组织产品挂牌")

    approved = await session.scalar(
        select(ComplianceReview.ID)
        .where(
            ComplianceReview.PROD_NO == req.prod_no,
            ComplianceReview.STATUS == "APPROVED",
            ComplianceReview.VALID_FLAG == "1",
        )
        .execution_options(skip_org_scope=True)
    )
    if approved is None:
        raise BizError("010011")

    now = dt.datetime.now()
    listing_no = await next_business_no("LS")
    listing = Listing(
        ID=next_id(),
        LISTING_NO=listing_no,
        PROD_NO=req.prod_no,
        PRICE=req.price.quantize(MONEY_STEP),
        CURRENCY=req.currency.upper(),
        VALID_DAYS=req.valid_days,
        STATUS="PENDING",
        ORG_CODE=product.SUPPLIER_ORG,
        MGT_ORG_CODE=product.MGT_ORG_CODE,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or identity.user_no,
        CRT_TIME=now,
    )
    session.add(listing)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=listing_no,
        action_type="ADD",
        before={},
        after=to_snapshot(listing),
        headers=headers,
    )
    result = {
        "listingNo": listing_no,
        "prodNo": req.prod_no,
        "price": _money(listing.PRICE),
        "currency": listing.CURRENCY,
        "validDays": req.valid_days,
        "status": "PENDING",
        "expireDate": (dt.date.today() + dt.timedelta(days=req.valid_days)).isoformat(),
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_LISTING_APPLY, headers, listing_no, result)
    await _commit(session)
    await _cache(BIZ_LISTING_APPLY, headers, result)
    return result


async def audit_listing(
    session: AsyncSession, req: ListingAuditRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-LIST-002 挂牌审核：仅 PENDING 可审，通过置 ACTIVE 并写上下架日期。"""

    replay = await _replay(session, BIZ_LISTING_AUDIT, headers)
    if replay:
        return replay
    result_flag = (req.audit_result or "").upper()
    if result_flag not in {"APPROVED", "REJECTED"}:
        raise BizError("000400", message="auditResult 仅支持 APPROVED/REJECTED")

    listing = await _listing(session, req.listing_no)
    if listing is None:
        raise BizError("000404", message="挂牌单不存在")
    if listing.STATUS != "PENDING":
        raise BizError("091103")

    before = to_snapshot(listing)
    now = dt.datetime.now()
    listing.AUDIT_USER = headers.user_no or identity.user_no
    listing.AUDIT_TIME = now
    listing.UPD_USER = headers.user_no or identity.user_no
    listing.UPD_TIME = now
    if result_flag == "APPROVED":
        listing.STATUS = "ACTIVE"
        listing.LISTING_DATE = dt.date.today()
        listing.EXPIRE_DATE = dt.date.today() + dt.timedelta(days=listing.VALID_DAYS)
    else:
        listing.STATUS = "REJECTED"
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=listing.LISTING_NO,
        action_type="AUDIT",
        before=before,
        after=to_snapshot(listing),
        headers=headers,
        result=result_flag == "APPROVED",
    )
    result = {
        "listingNo": listing.LISTING_NO,
        "status": listing.STATUS,
        "expireDate": listing.EXPIRE_DATE.isoformat() if listing.EXPIRE_DATE else None,
        "auditResult": result_flag,
        "rejectReason": req.reject_reason,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_LISTING_AUDIT, headers, listing.LISTING_NO, result)
    await _commit(session)
    await _cache(BIZ_LISTING_AUDIT, headers, result)
    if result_flag == "APPROVED":
        product = await session.scalar(
            select(DataProduct)
            .where(DataProduct.PROD_NO == listing.PROD_NO)
            .execution_options(skip_org_scope=True)
        )
        if product is not None:
            await _notify_product_published(
                product.PROD_NO, product.VERSION_NO, listing.LISTING_NO, headers
            )
    return result


async def _notify_product_published(
    prod_no: str, version_no: int, listing_no: str, headers: DecpHeaders
) -> bool:
    """挂牌发布后回写产品 ACTIVE（I-PROD-004，重试 3 次退避 2s）。"""

    payload = {
        "prodNo": prod_no,
        "changeType": "LISTING_PUBLISH",
        "versionNo": version_no,
        "listingNo": listing_no,
    }
    for attempt in range(1, 4):
        try:
            await call_service(
                get_settings().svc_product,
                "/api.decp/ms09-01-002/data-product/update/v1",
                payload,
                headers=build_internal_headers(headers, role_code="OPS_MGR"),
                timeout=3.0,
            )
            return True
        except BizError as exc:
            logger.warning(
                "product publish writeback failed attempt=%s prodNo=%s code=%s",
                attempt,
                prod_no,
                exc.code,
            )
            await asyncio.sleep(2 * attempt)
    logger.error("product publish writeback dead-letter prodNo=%s listingNo=%s", prod_no, listing_no)
    return False


async def update_listing(
    session: AsyncSession, req: ListingUpdateRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-LIST-003 挂牌调价：仅 ACTIVE 可调，原因必填并留前后价格快照（R-LIST-004）。"""

    replay = await _replay(session, BIZ_LISTING_UPDATE, headers)
    if replay:
        return replay
    if (req.operate_type or "").upper() != "REPRICE":
        raise BizError("000400", message="本接口仅支持 REPRICE 调价")
    if not (req.reason or "").strip():
        raise BizError("091104")
    if req.new_price is None or req.new_price <= 0:
        raise BizError("091101")

    listing = await _listing(session, req.listing_no)
    if listing is None:
        raise BizError("000404", message="挂牌单不存在")
    if listing.STATUS != "ACTIVE":
        raise BizError("091103")

    before = to_snapshot(listing)
    old_price = listing.PRICE
    new_price = req.new_price.quantize(MONEY_STEP)
    listing.PRICE = new_price
    listing.UPD_USER = headers.user_no or identity.user_no
    listing.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=listing.LISTING_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(listing),
        headers=headers,
    )
    result = {
        "listingNo": listing.LISTING_NO,
        "status": listing.STATUS,
        "oldPrice": _money(old_price),
        "newPrice": _money(new_price),
        "priceSnapshot": f"{_money(old_price)}->{_money(new_price)}",
        "notifyCount": 0,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_LISTING_UPDATE, headers, listing.LISTING_NO, result)
    await _commit(session)
    await _cache(BIZ_LISTING_UPDATE, headers, result)
    return result


async def freeze_listing(
    session: AsyncSession, req: ListingFreezeRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-LIST-004 挂牌撤回：ACTIVE/PENDING 置 CANCELLED，其余 091103。"""

    replay = await _replay(session, BIZ_LISTING_FREEZE, headers)
    if replay:
        return replay
    listing = await _listing(session, req.listing_no)
    if listing is None:
        raise BizError("000404", message="挂牌单不存在")
    if listing.STATUS not in {"ACTIVE", "PENDING"}:
        raise BizError("091103")

    before = to_snapshot(listing)
    listing.STATUS = "CANCELLED"
    listing.VALID_FLAG = "0"
    listing.UPD_USER = headers.user_no or identity.user_no
    listing.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=listing.LISTING_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(listing),
        headers=headers,
    )
    result = {
        "listingNo": listing.LISTING_NO,
        "status": listing.STATUS,
        "reason": req.reason,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_LISTING_FREEZE, headers, listing.LISTING_NO, result)
    await _commit(session)
    await _cache(BIZ_LISTING_FREEZE, headers, result)
    return result


async def add_order(
    session: AsyncSession, req: OrderAddRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-ORDER-001 订单创建：挂牌 ACTIVE 守卫、服务端计价、禁自买自卖、reqID 幂等。"""

    replay = await _replay(session, BIZ_ORDER_ADD, headers)
    if replay:
        return replay
    if req.quantity is None or req.quantity <= 0:
        raise BizError("000400", message="购买数量必须大于0")
    if req.pay_channel and req.pay_channel.upper() not in PAY_CHANNELS:
        raise BizError("000400", message="支付渠道仅支持 WECHAT/ALIPAY/BANK")

    listing = await _listing(session, req.listing_no)
    if listing is None or listing.VALID_FLAG != "1" or listing.STATUS != "ACTIVE":
        raise BizError("091111")

    buyer_org = identity.org_no or (headers.org_no or "")
    supplier_org = listing.ORG_CODE
    if not buyer_org:
        raise BizError("000401")
    if buyer_org == supplier_org:
        raise BizError("091113")

    unit_price = decimal.Decimal(listing.PRICE)
    total_amount = (unit_price * req.quantity).quantize(MONEY_STEP)
    if req.total_amount is not None and decimal.Decimal(req.total_amount).quantize(MONEY_STEP) != total_amount:
        raise BizError("091112", detail={"serverAmount": _money(total_amount)})

    now = dt.datetime.now()
    order_no = await next_business_no("TO")
    order = TradeOrder(
        ID=next_id(),
        ORDER_NO=order_no,
        LISTING_NO=listing.LISTING_NO,
        PROD_NO=listing.PROD_NO,
        QUANTITY=req.quantity,
        UNIT_PRICE=unit_price,
        TOTAL_AMOUNT=total_amount,
        CURRENCY=(req.currency or listing.CURRENCY).upper(),
        BUYER_ORG=buyer_org,
        SUPPLIER_ORG=supplier_org,
        STATUS="PENDING_PAY",
        PAY_CHANNEL=req.pay_channel.upper() if req.pay_channel else None,
        DELAY_FLAG="0",
        ORG_CODE=buyer_org,
        MGT_ORG_CODE=buyer_org,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or identity.user_no,
        CRT_TIME=now,
    )
    session.add(order)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=order_no,
        action_type="ADD",
        before={},
        after=to_snapshot(order),
        headers=headers,
    )
    result = {
        "orderNo": order_no,
        "listingNo": listing.LISTING_NO,
        "prodNo": listing.PROD_NO,
        "quantity": req.quantity,
        "unitPrice": _money(unit_price),
        "totalAmount": _money(total_amount),
        "currency": order.CURRENCY,
        "status": "PENDING_PAY",
        "payChannel": order.PAY_CHANNEL,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_ORDER_ADD, headers, order_no, result)
    await _commit(session)
    await _cache(BIZ_ORDER_ADD, headers, result)
    return result


async def update_order(
    session: AsyncSession, req: OrderUpdateRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-ORDER-002 订单取消/退款与交付状态推进。"""

    replay = await _replay(session, BIZ_ORDER_UPDATE, headers)
    if replay:
        return replay
    action = (req.action or "").upper()
    order = await _order(session, req.order_no)
    if order is None:
        raise BizError("000404", message="订单不存在")

    before = to_snapshot(order)
    now = dt.datetime.now()
    result: dict = {"orderNo": order.ORDER_NO, "action": action}
    operator = headers.user_no or identity.user_no

    if action == "CANCEL":
        if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.BUYER_ORG != identity.org_no:
            raise BizError("010007", message="仅需方可取消本组织订单")
        if order.STATUS != "PENDING_PAY":
            raise BizError("091114")
        order.STATUS = "CANCELLED"
        order.CANCEL_REASON = req.reason or "用户取消"
        result.update({"status": order.STATUS, "cancelReason": order.CANCEL_REASON})
    elif action == "REFUND":
        if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.BUYER_ORG != identity.org_no:
            raise BizError("010007", message="仅需方可申请本组织订单退款")
        if order.STATUS != "PAID":
            raise BizError("091114")
        if (req.refund_method or "").upper() != "ORIGINAL":
            raise BizError("091116")
        if not (req.refund_reason or "").strip():
            raise BizError("000400", message="退款原因必填")
        original_flow = await session.scalar(
            select(PaymentFlow)
            .where(
                PaymentFlow.ORDER_NO == order.ORDER_NO,
                PaymentFlow.FLOW_TYPE == "PAY",
                PaymentFlow.STATUS == "SUCCESS",
            )
            .order_by(PaymentFlow.FLOW_TIME.desc())
        )
        if original_flow is None:
            raise BizError("091116", message="原支付流水缺失，无法原路退回")
        refund_amount = (
            decimal.Decimal(req.refund_amount).quantize(MONEY_STEP)
            if req.refund_amount is not None
            else decimal.Decimal(order.TOTAL_AMOUNT)
        )
        if refund_amount <= 0 or refund_amount > order.TOTAL_AMOUNT:
            raise BizError("000400", message="退款金额超出订单金额")

        refund_no = await next_business_no("RF")
        refund_flow_no = await next_business_no("PF")
        session.add(
            Refund(
                ID=next_id(),
                REFUND_NO=refund_no,
                ORDER_NO=order.ORDER_NO,
                ORIGINAL_FLOW_NO=original_flow.FLOW_NO,
                REFUND_AMOUNT=refund_amount,
                CURRENCY=order.CURRENCY,
                REFUND_METHOD="ORIGINAL",
                REFUND_REASON=req.refund_reason,
                STATUS="SUCCESS",
                REFUND_TIME=now,
                ORG_CODE=order.BUYER_ORG,
                VALID_FLAG="1",
                CRT_USER=operator,
                CRT_TIME=now,
            )
        )
        session.add(
            PaymentFlow(
                ID=next_id(),
                FLOW_NO=refund_flow_no,
                ORDER_NO=order.ORDER_NO,
                FLOW_TYPE="REFUND",
                AMOUNT=refund_amount,
                CURRENCY=order.CURRENCY,
                CHANNEL=original_flow.CHANNEL,
                CHANNEL_FLOW_NO=None,
                FLOW_TIME=now,
                STATUS="SUCCESS",
                ORG_CODE=order.BUYER_ORG,
                VALID_FLAG="1",
                CRT_USER=operator,
                CRT_TIME=now,
            )
        )
        order.STATUS = "REFUNDED"
        result.update(
            {
                "status": order.STATUS,
                "refundNo": refund_no,
                "refundFlowNo": refund_flow_no,
                "originalFlowNo": original_flow.FLOW_NO,
                "refundAmount": _money(refund_amount),
            }
        )
    elif action == "DELIVERING":
        if order.STATUS != "PAID":
            raise BizError("091114")
        order.STATUS = "DELIVERING"
        result.update({"status": order.STATUS, "voucherNo": req.voucher_no})
    elif action == "FINISHED":
        if order.STATUS != "DELIVERING":
            raise BizError("091114")
        order.STATUS = "FINISHED"
        result.update({"status": order.STATUS, "voucherNo": req.voucher_no})
    elif action == "DELAY":
        if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"}:
            raise BizError("010007", message="仅运营管理岗可置交付催办标志")
        order.DELAY_FLAG = "1"
        result.update({"status": order.STATUS, "delayFlag": order.DELAY_FLAG})
    else:
        raise BizError("000400", message="action 仅支持 CANCEL/REFUND/DELIVERING/FINISHED/DELAY")

    order.UPD_USER = operator
    order.UPD_TIME = now
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=order.ORDER_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(order),
        headers=headers,
    )
    result["auditLogNo"] = log_no
    await _remember(session, BIZ_ORDER_UPDATE, headers, order.ORDER_NO, result)
    await _commit(session)
    await _cache(BIZ_ORDER_UPDATE, headers, result)
    return result


async def commit_payment(
    session: AsyncSession, req: PaymentCommitRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-ORDER-003 支付提交：PENDING_PAY 才可发起，写 PROCESSING 流水并调渠道。"""

    replay = await _replay(session, BIZ_PAYMENT_COMMIT, headers)
    if replay:
        return replay
    channel = (req.pay_channel or "").upper()
    if channel not in PAY_CHANNELS:
        raise BizError("000400", message="支付渠道仅支持 WECHAT/ALIPAY/BANK")

    order = await _order(session, req.order_no)
    if order is None:
        raise BizError("000404", message="订单不存在")
    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.BUYER_ORG != identity.org_no:
        raise BizError("010007", message="仅需方可支付本组织订单")
    if order.STATUS != "PENDING_PAY":
        raise BizError("091114")

    now = dt.datetime.now()
    flow_no = await next_business_no("PF")
    flow = PaymentFlow(
        ID=next_id(),
        FLOW_NO=flow_no,
        ORDER_NO=order.ORDER_NO,
        FLOW_TYPE="PAY",
        AMOUNT=order.TOTAL_AMOUNT,
        CURRENCY=order.CURRENCY,
        CHANNEL=channel,
        FLOW_TIME=now,
        STATUS="PROCESSING",
        ORG_CODE=order.BUYER_ORG,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or identity.user_no,
        CRT_TIME=now,
    )
    order.PAY_CHANNEL = channel
    order.UPD_USER = headers.user_no or identity.user_no
    order.UPD_TIME = now
    session.add(flow)
    await session.flush()

    try:
        pay_params = await clients.channel_unified_order(
            order_no=order.ORDER_NO, channel=channel, amount=decimal.Decimal(order.TOTAL_AMOUNT)
        )
    except Exception as exc:  # noqa: BLE001 - 渠道不可用转 091115
        flow.STATUS = "FAILED"
        await session.flush()
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=order.ORDER_NO,
            action_type="PAY",
            before={},
            after=to_snapshot(flow),
            headers=headers,
            result=False,
        )
        await _commit(session)
        raise BizError("091115", detail=str(exc)) from exc

    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=order.ORDER_NO,
        action_type="PAY",
        before={},
        after=to_snapshot(flow),
        headers=headers,
    )
    result = {
        "orderNo": order.ORDER_NO,
        "payFlowNo": flow_no,
        "payChannel": channel,
        "amount": _money(decimal.Decimal(order.TOTAL_AMOUNT)),
        "status": "PROCESSING",
        "payParams": pay_params,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_PAYMENT_COMMIT, headers, order.ORDER_NO, result)
    await _commit(session)
    await _cache(BIZ_PAYMENT_COMMIT, headers, result)
    return result


async def sync_payment_callback(session: AsyncSession, req: PaymentCallbackRequest) -> dict:
    """I-ORDER-004 支付回调：先落回调日志再处理，渠道流水号唯一防重（R-ORDER-006）。"""

    channel = (req.channel or "").upper()
    if channel not in PAY_CHANNELS:
        raise BizError("000400", message="支付渠道仅支持 WECHAT/ALIPAY/BANK")
    if not req.channel_flow_no:
        raise BizError("000400", message="渠道流水号必填")

    existing = await session.scalar(
        select(PayCallbackLog).where(
            PayCallbackLog.CHANNEL == channel,
            PayCallbackLog.CHANNEL_FLOW_NO == req.channel_flow_no,
        )
    )
    if existing is not None:
        order = await _order(session, req.order_no)
        return {
            "orderNo": req.order_no,
            "status": order.STATUS if order else None,
            "duplicate": True,
            "processStatus": existing.PROCESS_STATUS,
        }

    now = dt.datetime.now()
    log = PayCallbackLog(
        ID=next_id(),
        CHANNEL=channel,
        CHANNEL_FLOW_NO=req.channel_flow_no,
        CALLBACK_BODY=req.callback_body or "",
        RECEIVE_TIME=now,
        PROCESS_STATUS="RECEIVED",
    )
    session.add(log)
    await session.flush()

    order = await _order(session, req.order_no)
    if order is None:
        raise BizError("000404", message="订单不存在")

    flow = await session.scalar(
        select(PaymentFlow)
        .where(PaymentFlow.ORDER_NO == order.ORDER_NO, PaymentFlow.FLOW_TYPE == "PAY")
        .order_by(PaymentFlow.FLOW_TIME.desc())
    )

    if decimal.Decimal(req.amount).quantize(MONEY_STEP) != decimal.Decimal(order.TOTAL_AMOUNT):
        log.PROCESS_STATUS = "PROCESSED"
        if flow is not None:
            flow.STATUS = "FAILED"
            flow.UPD_TIME = now
        await session.flush()
        await _commit(session)
        raise BizError("091112", detail={"orderAmount": _money(order.TOTAL_AMOUNT)})

    if not req.success:
        log.PROCESS_STATUS = "PROCESSED"
        if flow is not None:
            flow.STATUS = "FAILED"
            flow.UPD_TIME = now
        await session.flush()
        await _commit(session)
        return {"orderNo": order.ORDER_NO, "status": order.STATUS, "callbackStatus": "FAILED"}

    if order.STATUS == "PAID":
        log.PROCESS_STATUS = "PROCESSED"
        await session.flush()
        await _commit(session)
        return {"orderNo": order.ORDER_NO, "status": order.STATUS, "duplicate": True}
    if order.STATUS != "PENDING_PAY":
        raise BizError("091114")

    if flow is None:
        flow = PaymentFlow(
            ID=next_id(),
            FLOW_NO=await next_business_no("PF"),
            ORDER_NO=order.ORDER_NO,
            FLOW_TYPE="PAY",
            AMOUNT=order.TOTAL_AMOUNT,
            CURRENCY=order.CURRENCY,
            CHANNEL=channel,
            FLOW_TIME=now,
            STATUS="SUCCESS",
            ORG_CODE=order.BUYER_ORG,
            VALID_FLAG="1",
            CRT_USER="SYSTEM",
            CRT_TIME=now,
        )
        session.add(flow)
    flow.STATUS = "SUCCESS"
    flow.CHANNEL_FLOW_NO = req.channel_flow_no
    flow.UPD_TIME = now

    order.STATUS = "PAID"
    order.PAY_TIME = now
    order.PAY_CHANNEL = channel
    order.CHANNEL_FLOW_NO = req.channel_flow_no
    order.UPD_USER = "SYSTEM"
    order.UPD_TIME = now
    log.PROCESS_STATUS = "PROCESSED"
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=order.ORDER_NO,
        action_type="PAY",
        before={},
        after=to_snapshot(order),
        oper_user="SYSTEM",
        oper_org=order.BUYER_ORG,
    )
    result = {
        "orderNo": order.ORDER_NO,
        "payFlowNo": flow.FLOW_NO,
        "status": order.STATUS,
        "payTime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "channelFlowNo": req.channel_flow_no,
        "auditLogNo": log_no,
    }
    await DbIdempotencyStore.save(
        session,
        biz_type=BIZ_PAY_CALLBACK,
        req_id=req.channel_flow_no,
        biz_no=order.ORDER_NO,
        response=result,
    )
    try:
        await _commit(session)
    except BizError as exc:
        if exc.code != "000409":
            raise
        order = await _order(session, req.order_no)
        return {
            "orderNo": req.order_no,
            "status": order.STATUS if order else None,
            "duplicate": True,
        }

    await publisher.publish(
        TOPIC_ORDER_PAID,
        {
            "reqID": req.channel_flow_no,
            "orderNo": order.ORDER_NO,
            "amount": _money(decimal.Decimal(order.TOTAL_AMOUNT)),
            "buyerOrg": order.BUYER_ORG,
            "supplierOrg": order.SUPPLIER_ORG,
            "payChannel": channel,
            "payTime": now.strftime("%Y-%m-%d %H:%M:%S"),
        },
        key=order.ORDER_NO,
    )
    await idempotency.save(BIZ_PAY_CALLBACK, req.channel_flow_no, result)
    return result


async def add_contract(
    session: AsyncSession, req: ContractAddRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-CONT-001 合同创建：仅 ≥10 万 PAID 订单，金额一致、日期不倒置。"""

    replay = await _replay(session, BIZ_CONTRACT_ADD, headers)
    if replay:
        return replay
    order = await _order(session, req.order_no)
    if order is None:
        raise BizError("000404", message="订单不存在")
    if order.STATUS != "PAID":
        raise BizError("091114")
    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.BUYER_ORG != identity.org_no:
        raise BizError("010007", message="仅需方可创建本组织订单合同")
    if decimal.Decimal(order.TOTAL_AMOUNT) < LARGE_AMOUNT_THRESHOLD:
        raise BizError("000400", message="订单金额未达10万元，无需签署合同")
    if decimal.Decimal(req.contract_amount).quantize(MONEY_STEP) != decimal.Decimal(order.TOTAL_AMOUNT):
        raise BizError("091124")
    if req.expire_date < req.effective_date:
        raise BizError("091122")

    now = dt.datetime.now()
    contract_no = await next_business_no("TC")
    contract = TradeContract(
        ID=next_id(),
        CONTRACT_NO=contract_no,
        ORDER_NO=order.ORDER_NO,
        CONTRACT_AMOUNT=decimal.Decimal(req.contract_amount).quantize(MONEY_STEP),
        CURRENCY=(req.currency or order.CURRENCY).upper(),
        EFFECTIVE_DATE=req.effective_date,
        EXPIRE_DATE=req.expire_date,
        SIGN_A_FLAG="0",
        SIGN_B_FLAG="0",
        CONTRACT_FILE_PATH=req.contract_file_path,
        STATUS="DRAFT",
        ORG_CODE=order.BUYER_ORG,
        MGT_ORG_CODE=order.MGT_ORG_CODE,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or identity.user_no,
        CRT_TIME=now,
    )
    session.add(contract)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=contract_no,
        action_type="ADD",
        before={},
        after=to_snapshot(contract),
        headers=headers,
    )
    result = {
        "contractNo": contract_no,
        "orderNo": order.ORDER_NO,
        "contractAmount": _money(contract.CONTRACT_AMOUNT),
        "currency": contract.CURRENCY,
        "effectiveDate": contract.EFFECTIVE_DATE.isoformat(),
        "expireDate": contract.EXPIRE_DATE.isoformat(),
        "status": contract.STATUS,
        "signAFlag": contract.SIGN_A_FLAG,
        "signBFlag": contract.SIGN_B_FLAG,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_CONTRACT_ADD, headers, contract_no, result)
    await _commit(session)
    await _cache(BIZ_CONTRACT_ADD, headers, result)
    return result


async def commit_contract(
    session: AsyncSession, req: ContractCommitRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-CONT-002 合同签署：双签齐备才 SIGNED（R-CONT-002）。"""

    replay = await _replay(session, BIZ_CONTRACT_COMMIT, headers)
    if replay:
        return replay
    side = (req.sign_side or "").upper()
    if side not in {"A", "B"}:
        raise BizError("000400", message="signSide 仅支持 A/B")

    contract = await session.scalar(
        select(TradeContract)
        .where(TradeContract.CONTRACT_NO == req.contract_no)
        .execution_options(skip_org_scope=True)
    )
    if contract is None:
        raise BizError("000404", message="合同不存在")
    if contract.STATUS not in {"DRAFT", "PENDING"}:
        raise BizError("091123")

    if side == "A" and identity.role_code not in {"BUYER_STAFF", "SYS_ADMIN", "OPS_MGR"}:
        raise BizError("010007", message="仅需方（甲方）可签署")
    if side == "B" and identity.role_code not in {"SUPPLIER_STAFF", "SYS_ADMIN", "OPS_MGR"}:
        raise BizError("010007", message="仅供方（乙方）可签署")

    before = to_snapshot(contract)
    sign_time = req.sign_time or dt.datetime.now()
    if side == "A":
        if contract.SIGN_A_FLAG == "1":
            raise BizError("091123", message="甲方已签署")
        contract.SIGN_A_FLAG = "1"
        contract.SIGN_A_TIME = sign_time
    else:
        if contract.SIGN_B_FLAG == "1":
            raise BizError("091123", message="乙方已签署")
        contract.SIGN_B_FLAG = "1"
        contract.SIGN_B_TIME = sign_time

    contract.STATUS = "SIGNED" if contract.SIGN_A_FLAG == "1" and contract.SIGN_B_FLAG == "1" else "PENDING"
    contract.UPD_USER = headers.user_no or identity.user_no
    contract.UPD_TIME = dt.datetime.now()
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=contract.CONTRACT_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(contract),
        headers=headers,
    )
    result = {
        "contractNo": contract.CONTRACT_NO,
        "orderNo": contract.ORDER_NO,
        "status": contract.STATUS,
        "signSide": side,
        "signAFlag": contract.SIGN_A_FLAG,
        "signBFlag": contract.SIGN_B_FLAG,
        "signTime": sign_time.strftime("%Y-%m-%d %H:%M:%S"),
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_CONTRACT_COMMIT, headers, contract.CONTRACT_NO, result)
    await _commit(session)
    await _cache(BIZ_CONTRACT_COMMIT, headers, result)
    return result


async def finish_order_by_settlement(order_no: str) -> None:
    """消费 o-decp-settlement-paid：订单置 FINISHED（幂等）。"""

    from decp_common.db import session_scope

    async with session_scope() as session:
        order = await _order(session, order_no)
        if order is None or order.STATUS == "FINISHED":
            return
        if order.STATUS not in {"PAID", "DELIVERING"}:
            logger.info("settlement-paid skip order=%s status=%s", order_no, order.STATUS)
            return
        order.STATUS = "FINISHED"
        order.UPD_USER = "SYSTEM"
        order.UPD_TIME = dt.datetime.now()
        await record_audit(
            session,
            biz_domain=BIZ_DOMAIN,
            biz_no=order.ORDER_NO,
            action_type="UPDATE",
            before={},
            after=to_snapshot(order),
            oper_user="SYSTEM",
            oper_org=order.ORG_CODE,
        )
        await session.flush()


async def cancel_timeout_orders() -> None:
    """每分钟扫描：建单超 30 分钟未支付自动取消（R-ORDER-003）。"""

    from decp_common.db import session_scope

    cutoff = dt.datetime.now() - dt.timedelta(minutes=ORDER_TIMEOUT_MINUTES)
    async with session_scope() as session:
        rows = (
            await session.scalars(
                select(TradeOrder)
                .where(
                    TradeOrder.STATUS == "PENDING_PAY",
                    TradeOrder.VALID_FLAG == "1",
                    TradeOrder.CRT_TIME <= cutoff,
                )
                .order_by(TradeOrder.CRT_TIME.asc())
                .limit(200)
                .execution_options(skip_org_scope=True)
            )
        ).all()
        for order in rows:
            order.STATUS = "CANCELLED"
            order.CANCEL_REASON = "超时未支付自动取消"
            order.UPD_USER = "SYSTEM"
            order.UPD_TIME = dt.datetime.now()
            await session.flush()
            await record_audit(
                session,
                biz_domain=BIZ_DOMAIN,
                biz_no=order.ORDER_NO,
                action_type="UPDATE",
                before={},
                after=to_snapshot(order),
                oper_user="SYSTEM",
                oper_org=order.ORG_CODE,
            )


async def cleanup_idempotent_keys() -> None:
    """每日 03:00 清理过期幂等键，分批 1000（MD01 §三）。"""

    from decp_common.db import session_scope

    while True:
        async with session_scope() as session:
            ids = (
                await session.scalars(
                    select(PayIdempotent.ID)
                    .where(PayIdempotent.EXPIRE_TIME < dt.datetime.now())
                    .limit(1000)
                )
            ).all()
            if not ids:
                return
            await session.execute(delete(PayIdempotent).where(PayIdempotent.ID.in_(ids)))
