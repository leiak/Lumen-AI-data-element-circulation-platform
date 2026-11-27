"""ms01-03-001 HTTP 接口（AD01 §六 I-COMP-001/002）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers

from . import service
from .schemas import ReviewAddRequest, ReviewAuditRequest

router = APIRouter(prefix="/api.decp/ms01-03-001", tags=["合规审查"])


@router.post("/compliance-review/add/v1", summary="I-COMP-001 审查单创建")
async def review_add(
    req: ReviewAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF")),
) -> dict:
    headers.require_write()
    return await service.create_review(session, req, headers)


@router.post("/compliance-review/audit/v1", summary="I-COMP-002 审查结论提交")
async def review_audit(
    req: ReviewAuditRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("COMP_OFFICER")),
) -> dict:
    headers.require_write()
    return await service.audit_review(session, req, headers)
