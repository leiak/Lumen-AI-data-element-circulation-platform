"""ms09-03-002 HTTP 接口（AD01 §六 I-LIST-001~004、I-ORDER-001~004、I-CONT-001~002）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers

from . import service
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

router = APIRouter(prefix="/api.decp/ms09-03-002", tags=["挂牌交易"])


@router.post("/listing/apply/v1", summary="I-LIST-001 挂牌申请")
async def listing_apply(
    req: ListingApplyRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF")),
) -> dict:
    headers.require_write()
    return await service.apply_listing(session, req, headers, identity)


@router.post("/listing/audit/v1", summary="I-LIST-002 挂牌审核")
async def listing_audit(
    req: ListingAuditRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("OPS_MGR")),
) -> dict:
    headers.require_write()
    return await service.audit_listing(session, req, headers, identity)


@router.post("/listing/update/v1", summary="I-LIST-003 挂牌调价")
async def listing_update(
    req: ListingUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR")),
) -> dict:
    headers.require_write()
    return await service.update_listing(session, req, headers, identity)


@router.post("/listing/freeze/v1", summary="I-LIST-004 挂牌撤回")
async def listing_freeze(
    req: ListingFreezeRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR")),
) -> dict:
    headers.require_write()
    return await service.freeze_listing(session, req, headers, identity)


@router.post("/trade-order/add/v1", summary="I-ORDER-001 订单创建")
async def trade_order_add(
    req: OrderAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF")),
) -> dict:
    headers.require_write()
    return await service.add_order(session, req, headers, identity)


@router.post("/trade-order/update/v1", summary="I-ORDER-002 订单取消与退款")
async def trade_order_update(
    req: OrderUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF", "SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_order(session, req, headers, identity)


@router.post("/payment/commit/v1", summary="I-ORDER-003 支付提交")
async def payment_commit(
    req: PaymentCommitRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF")),
) -> dict:
    headers.require_write()
    return await service.commit_payment(session, req, headers, identity)


@router.post("/payment-callback/sync/v1", summary="I-ORDER-004 支付回调")
async def payment_callback_sync(
    req: PaymentCallbackRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    # 渠道回调走验签而非 JWT，不校验业务报文头与角色
    return await service.sync_payment_callback(session, req)


@router.post("/trade-contract/add/v1", summary="I-CONT-001 合同创建")
async def trade_contract_add(
    req: ContractAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_contract(session, req, headers, identity)


@router.post("/trade-contract/commit/v1", summary="I-CONT-002 合同签署")
async def trade_contract_commit(
    req: ContractCommitRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF", "SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.commit_contract(session, req, headers, identity)
