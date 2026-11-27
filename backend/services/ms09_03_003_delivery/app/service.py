"""ms09-03-003 业务实现（DD03 §3.2.5）。

事务约定：凭证落库与审计同事务；o-decp-delivery-confirmed 在提交后发送；
订单状态由 ms09-03-002 经 I-ORDER-002 推进，本服务不写交易主表业务状态。
"""

from __future__ import annotations

import datetime as dt
import decimal
import hashlib
import logging

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.audit import record_audit, to_snapshot
from decp_common.auth import Identity
from decp_common.errors import BizError
from decp_common.events import TOPIC_DELIVERY_CONFIRMED, publisher
from decp_common.headers import DecpHeaders
from decp_common.idempotency import DbIdempotencyStore, idempotency
from decp_common.ids import next_business_no, next_id
from decp_common.storage import get_storage

from . import clients
from .models import DataProduct, DeliveryVoucher, TradeContract, TradeOrder
from .schemas import DeliveryAddRequest, DeliveryApproveRequest, DeliveryCommitRequest

logger = logging.getLogger("ms09-03-003")

BIZ_DOMAIN = "09"
LARGE_AMOUNT_THRESHOLD = decimal.Decimal("100000.00")
AUTO_CONFIRM_HOURS = 168  # 交付后 7 日未确认自动确认（R-DELIV-003）
REMIND_DAYS = 3  # 支付后 3 个工作日未交付催办（R-DELIV-002）
MASK_REQUIRED_GRADES = {"L3", "L4"}
MAX_DELIVERY_BYTES = 200 * 1024 * 1024  # 单个交付文件上限 200MB

BIZ_DELIVERY_ADD = "DELIVERY_ADD"
BIZ_DELIVERY_COMMIT = "DELIVERY_COMMIT"
BIZ_DELIVERY_APPROVE = "DELIVERY_APPROVE"


def _money(value: decimal.Decimal | None) -> str | None:
    """金额统一输出两位小数字符串。"""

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
    """幂等重放：先 Redis 热点层，再 P_PAY_IDEMPOTENT 权威层。"""

    if not headers.req_id:
        return None
    hit = await idempotency.get(biz_type, headers.req_id)
    if hit:
        return hit
    return await DbIdempotencyStore.get(session, biz_type, headers.req_id)


async def _remember(
    session: AsyncSession, biz_type: str, headers: DecpHeaders, biz_no: str, result: dict
) -> None:
    """同事务写幂等记录，保证重复请求重放首次应答。"""

    await DbIdempotencyStore.save(
        session, biz_type=biz_type, req_id=headers.req_id or "", biz_no=biz_no, response=result
    )


async def _cache(biz_type: str, headers: DecpHeaders, result: dict) -> None:
    """提交后写 Redis 幂等缓存。"""

    await idempotency.save(biz_type, headers.req_id or "", result)


async def _order(session: AsyncSession, order_no: str) -> TradeOrder | None:
    """按订单号取订单（跨组织可见，权限由调用方校验）。"""

    return await session.scalar(
        select(TradeOrder)
        .where(TradeOrder.ORDER_NO == order_no)
        .execution_options(skip_org_scope=True)
    )


async def _voucher(session: AsyncSession, voucher_no: str) -> DeliveryVoucher | None:
    """按凭证号取交付凭证。"""

    return await session.scalar(
        select(DeliveryVoucher)
        .where(DeliveryVoucher.VOUCHER_NO == voucher_no, DeliveryVoucher.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )


async def _publish_confirmed(voucher: DeliveryVoucher, amount: decimal.Decimal, req_id: str) -> None:
    """提交后发送交付确认事件（voucherNo 幂等）。"""

    await publisher.publish(
        TOPIC_DELIVERY_CONFIRMED,
        {
            "reqID": req_id,
            "voucherNo": voucher.VOUCHER_NO,
            "orderNo": voucher.ORDER_NO,
            "amount": _money(amount),
            "status": voucher.STATUS,
            "confirmType": voucher.CONFIRM_TYPE,
            "confirmTime": voucher.CONFIRM_TIME.strftime("%Y-%m-%d %H:%M:%S")
            if voucher.CONFIRM_TIME
            else None,
        },
        key=voucher.VOUCHER_NO,
    )


async def _assert_supplier(order: TradeOrder, identity: Identity) -> None:
    """交付发起/完成仅限供方本组织，运营与系统管理岗例外。"""

    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.SUPPLIER_ORG != identity.org_no:
        raise BizError("010007", message="仅供方可发起本组织订单交付")


async def _assert_buyer(order: TradeOrder, identity: Identity) -> None:
    """交付确认仅限需方本组织，运营与系统管理岗例外。"""

    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR"} and order.BUYER_ORG != identity.org_no:
        raise BizError("010007", message="仅需方可确认本组织订单交付")


async def add_voucher(
    session: AsyncSession, req: DeliveryAddRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-DELIV-001 交付发起：订单 PAID、大额合同 SIGNED（R-DELIV-001、R-CONT-001）。"""

    replay = await _replay(session, BIZ_DELIVERY_ADD, headers)
    if replay:
        return replay
    mode = (req.delivery_mode or "").upper()
    if mode not in {"API", "FILE"}:
        raise BizError("000400", message="deliveryMode 仅支持 API/FILE")

    order = await _order(session, req.order_no)
    if order is None:
        raise BizError("000404", message="订单不存在")
    if order.STATUS != "PAID":
        raise BizError("091131")
    await _assert_supplier(order, identity)

    if decimal.Decimal(order.TOTAL_AMOUNT) >= LARGE_AMOUNT_THRESHOLD:
        signed = await session.scalar(
            select(TradeContract.CONTRACT_NO)
            .where(
                TradeContract.ORDER_NO == order.ORDER_NO,
                TradeContract.STATUS == "SIGNED",
                TradeContract.VALID_FLAG == "1",
            )
            .execution_options(skip_org_scope=True)
        )
        if signed is None:
            raise BizError("091121")

    now = dt.datetime.now()
    voucher_no = await next_business_no("DV")
    voucher = DeliveryVoucher(
        ID=next_id(),
        VOUCHER_NO=voucher_no,
        ORDER_NO=order.ORDER_NO,
        DELIVERY_MODE=mode,
        DATA_HASH=req.data_hash,
        MASK_FLAG=req.mask_flag or "0",
        STATUS="DELIVERING",
        ORG_CODE=order.SUPPLIER_ORG,
        MGT_ORG_CODE=order.SUPPLIER_ORG,
        VALID_FLAG="1",
        CRT_USER=headers.user_no or identity.user_no,
        CRT_TIME=now,
    )
    session.add(voucher)
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=voucher_no,
        action_type="ADD",
        before={},
        after=to_snapshot(voucher),
        headers=headers,
    )
    result = {
        "voucherNo": voucher_no,
        "orderNo": order.ORDER_NO,
        "deliveryMode": mode,
        "dataHash": voucher.DATA_HASH,
        "maskFlag": voucher.MASK_FLAG,
        "status": voucher.STATUS,
        "deliveryTime": None,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_DELIVERY_ADD, headers, voucher_no, result)
    await _commit(session)
    await clients.advance_order(order_no=order.ORDER_NO, target_status="DELIVERING", voucher_no=voucher_no)
    await _cache(BIZ_DELIVERY_ADD, headers, result)
    return result


async def commit_voucher(
    session: AsyncSession, req: DeliveryCommitRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-DELIV-002 交付完成提交：指纹必填、分级脱敏校验、写交付时间。"""

    replay = await _replay(session, BIZ_DELIVERY_COMMIT, headers)
    if replay:
        return replay
    data_hash = (req.data_hash or "").strip()
    if not data_hash:
        raise BizError("091133")
    if len(data_hash) != 64:
        raise BizError("091133", message="交付指纹须为 64 位 SHA-256")

    voucher = await _voucher(session, req.voucher_no)
    if voucher is None:
        raise BizError("000404", message="交付凭证不存在")
    if voucher.STATUS != "DELIVERING":
        raise BizError("091132")

    order = await _order(session, voucher.ORDER_NO)
    if order is None:
        raise BizError("000404", message="订单不存在")
    await _assert_supplier(order, identity)

    product = await session.scalar(
        select(DataProduct)
        .where(DataProduct.PROD_NO == order.PROD_NO, DataProduct.VALID_FLAG == "1")
        .execution_options(skip_org_scope=True)
    )
    mask_flag = req.mask_flag or voucher.MASK_FLAG
    if product is not None and product.GRADE in MASK_REQUIRED_GRADES and mask_flag != "1":
        raise BizError("090504", message="L3及以上交付数据必须脱敏后方可出域")

    before = to_snapshot(voucher)
    now = dt.datetime.now()
    voucher.DATA_HASH = data_hash
    voucher.MASK_FLAG = "1" if mask_flag == "1" else "0"
    voucher.DELIVERY_TIME = now
    voucher.UPD_USER = headers.user_no or identity.user_no
    voucher.UPD_TIME = now
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=voucher.VOUCHER_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(voucher),
        headers=headers,
    )
    result = {
        "voucherNo": voucher.VOUCHER_NO,
        "orderNo": voucher.ORDER_NO,
        "dataHash": voucher.DATA_HASH,
        "maskFlag": voucher.MASK_FLAG,
        "status": voucher.STATUS,
        "deliveryTime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_DELIVERY_COMMIT, headers, voucher.VOUCHER_NO, result)
    await _commit(session)
    await _publish_confirmed(voucher, decimal.Decimal(order.TOTAL_AMOUNT), headers.req_id or voucher.VOUCHER_NO)
    await _cache(BIZ_DELIVERY_COMMIT, headers, result)
    return result


async def upload_voucher_file(
    session: AsyncSession,
    voucher_no: str,
    file: UploadFile,
    headers: DecpHeaders,
    identity: Identity,
) -> dict:
    """交付数据文件入库，供 I-DELIV-004 下载。

    DD03 的设计是「交付大文件走 MinIO 直传，应用侧只处理指纹与凭证」，
    但直传需要供方系统持有存储凭据；本机演示没有供方直传通道，
    这里由服务端中转落私有存储（local 模式为共享卷，MinIO 模式为私有桶），
    对象键与下载接口期望的键一致：delivery/{orderNo}/{voucherNo}。
    """

    voucher = await _voucher(session, voucher_no)
    if voucher is None:
        raise BizError("000404", message="交付凭证不存在")
    if voucher.STATUS != "DELIVERING":
        raise BizError("091132")
    order = await _order(session, voucher.ORDER_NO)
    if order is None:
        raise BizError("000404", message="订单不存在")
    await _assert_supplier(order, identity)

    content = await file.read()
    if not content:
        raise BizError("091132", message="交付文件内容为空")
    if len(content) > MAX_DELIVERY_BYTES:
        raise BizError(
            "091132", message=f"交付文件超过 {MAX_DELIVERY_BYTES // (1024 * 1024)}MB 限制"
        )

    digest = hashlib.sha256(content).hexdigest()
    if voucher.DATA_HASH and voucher.DATA_HASH.lower() != digest:
        raise BizError("091133", message="交付文件与已登记指纹不一致")

    object_key = f"delivery/{voucher.ORDER_NO}/{voucher.VOUCHER_NO}"
    try:
        await get_storage().put(
            content, key=object_key, content_type=file.content_type or "application/octet-stream"
        )
    except Exception as exc:  # noqa: BLE001 - 存储失败统一按 030013 暴露
        raise BizError("030013", detail=str(exc)) from exc

    result = {
        "voucherNo": voucher.VOUCHER_NO,
        "orderNo": voucher.ORDER_NO,
        "fileName": file.filename or f"{voucher.VOUCHER_NO}.bin",
        "fileSize": len(content),
        "dataHash": digest,
        "uploadTime": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=voucher.VOUCHER_NO,
        action_type="UPLOAD",
        before={},
        after={
            "fileName": result["fileName"],
            "fileSize": result["fileSize"],
            "dataHash": result["dataHash"],
        },
        headers=headers,
    )
    await _commit(session)
    return result


async def approve_voucher(
    session: AsyncSession, req: DeliveryApproveRequest, headers: DecpHeaders, identity: Identity
) -> dict:
    """I-DELIV-003 交付确认：DISPUTED 禁止确认，DELIVERING 才可置 CONFIRMED。"""

    replay = await _replay(session, BIZ_DELIVERY_APPROVE, headers)
    if replay:
        return replay
    voucher = await _voucher(session, req.voucher_no)
    if voucher is None:
        raise BizError("000404", message="交付凭证不存在")
    if voucher.STATUS == "DISPUTED":
        raise BizError("091134")
    if voucher.STATUS != "DELIVERING":
        raise BizError("091132")

    order = await _order(session, voucher.ORDER_NO)
    if order is None:
        raise BizError("000404", message="订单不存在")
    await _assert_buyer(order, identity)

    before = to_snapshot(voucher)
    now = dt.datetime.now()
    voucher.STATUS = "CONFIRMED"
    voucher.CONFIRM_TYPE = "MANUAL"
    voucher.CONFIRM_USER = headers.user_no or identity.user_no
    voucher.CONFIRM_TIME = now
    voucher.UPD_USER = headers.user_no or identity.user_no
    voucher.UPD_TIME = now
    await session.flush()
    log_no = await record_audit(
        session,
        biz_domain=BIZ_DOMAIN,
        biz_no=voucher.VOUCHER_NO,
        action_type="UPDATE",
        before=before,
        after=to_snapshot(voucher),
        headers=headers,
    )
    result = {
        "voucherNo": voucher.VOUCHER_NO,
        "orderNo": voucher.ORDER_NO,
        "status": voucher.STATUS,
        "confirmType": voucher.CONFIRM_TYPE,
        "confirmTime": now.strftime("%Y-%m-%d %H:%M:%S"),
        "confirmUser": voucher.CONFIRM_USER,
        "auditLogNo": log_no,
    }
    await _remember(session, BIZ_DELIVERY_APPROVE, headers, voucher.VOUCHER_NO, result)
    await _commit(session)
    await clients.advance_order(order_no=order.ORDER_NO, target_status="FINISHED", voucher_no=voucher.VOUCHER_NO)
    await _publish_confirmed(voucher, decimal.Decimal(order.TOTAL_AMOUNT), headers.req_id or voucher.VOUCHER_NO)
    await _cache(BIZ_DELIVERY_APPROVE, headers, result)
    return result


async def download_voucher_info(
    session: AsyncSession, voucher_no: str, identity: Identity
) -> tuple[DeliveryVoucher, TradeOrder, str]:
    """I-DELIV-004 下载前校验：订单已支付、凭证存在且已完成交付。"""

    voucher = await _voucher(session, voucher_no)
    if voucher is None:
        raise BizError("000404", message="交付凭证不存在")
    order = await _order(session, voucher.ORDER_NO)
    if order is None:
        raise BizError("000404", message="订单不存在")
    if order.STATUS not in {"PAID", "DELIVERING", "FINISHED"} or order.PAY_TIME is None:
        raise BizError("091131")
    if identity.role_code not in {"SYS_ADMIN", "OPS_MGR", "AUDIT_VIEWER"} and identity.org_no not in {
        order.BUYER_ORG,
        order.SUPPLIER_ORG,
    }:
        raise BizError("010007", message="仅交易双方可下载交付数据")
    if not voucher.DATA_HASH:
        raise BizError("091132", message="交付未完成，暂无可下载数据")
    return voucher, order, f"delivery/{voucher.ORDER_NO}/{voucher.VOUCHER_NO}"


async def remind_overdue_delivery() -> None:
    """每日 09:30：支付超 3 日未交付置 DELAY_FLAG=1 并留痕（R-DELIV-002）。

    订单标志只能由 ms09-03-002 写入，本任务经 I-ORDER-002 的 DELAY 动作回写。
    """

    from decp_common.db import session_scope

    cutoff = dt.datetime.now() - dt.timedelta(days=REMIND_DAYS)
    overdue: list[str] = []
    async with session_scope() as session:
        orders = (
            await session.scalars(
                select(TradeOrder)
                .where(
                    TradeOrder.STATUS.in_(("PAID", "DELIVERING")),
                    TradeOrder.PAY_TIME.is_not(None),
                    TradeOrder.PAY_TIME <= cutoff,
                    TradeOrder.DELAY_FLAG == "0",
                    TradeOrder.VALID_FLAG == "1",
                )
                .limit(200)
                .execution_options(skip_org_scope=True)
            )
        ).all()
        for order in orders:
            confirmed = await session.scalar(
                select(DeliveryVoucher.ID)
                .where(
                    DeliveryVoucher.ORDER_NO == order.ORDER_NO,
                    DeliveryVoucher.STATUS == "CONFIRMED",
                    DeliveryVoucher.VALID_FLAG == "1",
                )
                .execution_options(skip_org_scope=True)
            )
            if confirmed is None:
                overdue.append(order.ORDER_NO)

    for order_no in overdue:
        await clients.advance_order(order_no=order_no, target_status="DELAY", voucher_no="")


async def auto_confirm_vouchers() -> None:
    """每小时：交付超 7 日未确认自动确认并发送事件（R-DELIV-003）。"""

    from decp_common.db import session_scope

    cutoff = dt.datetime.now() - dt.timedelta(hours=AUTO_CONFIRM_HOURS)
    confirmed: list[tuple[DeliveryVoucher, decimal.Decimal]] = []
    async with session_scope() as session:
        vouchers = (
            await session.scalars(
                select(DeliveryVoucher)
                .where(
                    DeliveryVoucher.STATUS == "DELIVERING",
                    DeliveryVoucher.DELIVERY_TIME.is_not(None),
                    DeliveryVoucher.DELIVERY_TIME <= cutoff,
                    DeliveryVoucher.VALID_FLAG == "1",
                )
                .limit(200)
                .execution_options(skip_org_scope=True)
            )
        ).all()
        for voucher in vouchers:
            order = await _order(session, voucher.ORDER_NO)
            if order is None:
                continue
            now = dt.datetime.now()
            voucher.STATUS = "CONFIRMED"
            voucher.CONFIRM_TYPE = "AUTO"
            voucher.CONFIRM_USER = "SYSTEM"
            voucher.CONFIRM_TIME = now
            voucher.UPD_USER = "SYSTEM"
            voucher.UPD_TIME = now
            await session.flush()
            await record_audit(
                session,
                biz_domain=BIZ_DOMAIN,
                biz_no=voucher.VOUCHER_NO,
                action_type="UPDATE",
                before={},
                after=to_snapshot(voucher),
                oper_user="SYSTEM",
                oper_org=voucher.ORG_CODE,
            )
            confirmed.append((voucher, decimal.Decimal(order.TOTAL_AMOUNT)))
    for voucher, amount in confirmed:
        await _publish_confirmed(voucher, amount, voucher.VOUCHER_NO)


async def handle_order_paid(payload: dict) -> None:
    """消费 o-decp-order-paid：记录支付事件，交付待办由供方按需发起。"""

    order_no = payload.get("orderNo")
    logger.info(
        "order paid event received orderNo=%s amount=%s supplierOrg=%s",
        order_no,
        payload.get("amount"),
        payload.get("supplierOrg"),
    )
