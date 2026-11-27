"""ms03-04-001 HTTP 接口（AD01 §六 I-RECON-001~004）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers
from decp_common.response import envelope

from . import service
from .schemas import ReconCallRequest, ReconQueryRequest, TradeStatRequest

router = APIRouter(prefix="/api.decp/ms03-04-001", tags=["对账统计"])


@router.post("/recon/call/v1", summary="I-RECON-001 对账执行")
async def recon_call(
    req: ReconCallRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "SYS_ADMIN")),
) -> Any:
    headers.require_write()
    data, warning = await service.run_recon(session, req, headers)
    if warning:
        # 差异超阈仍视为成功，返回警告码 030012（HTTP 200）
        return envelope("030012", "对账差异超阈", data)
    return data


@router.post("/recon/query/v1", summary="I-RECON-002 对账结果查询")
async def recon_query(
    req: ReconQueryRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(
        require_roles("FIN_MGR", "FIN_STAFF", "AUDIT_VIEWER", "OPS_MGR", "SYS_ADMIN")
    ),
) -> dict:
    return await service.query_reports(session, req)


@router.post("/trade-stat/query/v1", summary="I-RECON-003 交易统计查询")
async def trade_stat_query(
    req: TradeStatRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    return await service.trade_stat(session, req)


@router.post("/trade-stat/export/v1", summary="I-RECON-004 统计报表导出")
async def trade_stat_export(
    req: TradeStatRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.export_trade_stat(session, req, headers)
