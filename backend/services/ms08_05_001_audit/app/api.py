"""ms08-05-001 HTTP 接口（AD01 §六 I-AUDIT-001/002，AUDIT_VIEWER 专属）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, current_identity
from decp_common.db import get_db
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders, get_headers

from . import service
from .schemas import AuditExportRequest, AuditQueryRequest

router = APIRouter(prefix="/api.decp/ms08-05-001", tags=["审计日志"])


def require_audit_viewer(identity: Identity = Depends(current_identity)) -> Identity:
    """审计查阅岗专属校验，越权返回 080002（DD01 §3.2.5.5）。"""

    if identity.role_code != "AUDIT_VIEWER":
        raise BizError("080002", detail={"required": ["AUDIT_VIEWER"], "actual": identity.role_code})
    return identity


@router.post("/audit-log/query/v1", summary="I-AUDIT-001 审计日志查询")
async def audit_log_query(
    req: AuditQueryRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_audit_viewer),
) -> dict:
    return await service.query_logs(session, req)


@router.post("/audit-log/export/v1", summary="I-AUDIT-002 审计日志导出")
async def audit_log_export(
    req: AuditExportRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_audit_viewer),
) -> dict:
    headers.require_write()
    return await service.export_logs(session, req, headers)
