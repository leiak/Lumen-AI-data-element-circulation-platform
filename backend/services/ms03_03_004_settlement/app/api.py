"""ms03-03-004 HTTP 接口（AD01 §六 I-SETTLE-001~006）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers

from . import service
from .schemas import (
    SettlementAddRequest,
    SettlementAuditRequest,
    SettlementCommitRequest,
    SplitCallRequest,
    SplitRuleAddRequest,
    SplitRuleUpdateRequest,
)

router = APIRouter(prefix="/api.decp/ms03-03-004", tags=["结算分账"])


@router.post("/settlement/add/v1", summary="I-SETTLE-001 结算单生成")
async def settlement_add(
    req: SettlementAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_STAFF", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_settlement(session, req, headers)


@router.post("/split/call/v1", summary="I-SETTLE-002 分账执行")
async def split_call(
    req: SplitCallRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_STAFF", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.split_call(session, req, headers)


@router.post("/settlement/audit/v1", summary="I-SETTLE-003 结算复核")
async def settlement_audit(
    req: SettlementAuditRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.audit_settlement(session, req, headers)


@router.post("/settlement/commit/v1", summary="I-SETTLE-004 结算付账")
async def settlement_commit(
    req: SettlementCommitRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_STAFF", "FIN_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.commit_settlement(session, req, headers)


@router.post("/split-rule/add/v1", summary="I-SETTLE-005 分账规则新增")
async def split_rule_add(
    req: SplitRuleAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_split_rule(session, req, headers)


@router.post("/split-rule/update/v1", summary="I-SETTLE-006 分账规则修改")
async def split_rule_update(
    req: SplitRuleUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("FIN_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_split_rule(session, req, headers)
