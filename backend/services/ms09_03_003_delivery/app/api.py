"""ms09-03-003 HTTP 接口（AD01 §六 I-DELIV-001~004）。"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.errors import BizError
from decp_common.headers import DecpHeaders, get_headers
from decp_common.storage import get_storage

from . import service
from .schemas import DeliveryAddRequest, DeliveryApproveRequest, DeliveryCommitRequest

router = APIRouter(prefix="/api.decp/ms09-03-003", tags=["数据交付"])


@router.post("/delivery-voucher/add/v1", summary="I-DELIV-001 交付发起")
async def delivery_voucher_add(
    req: DeliveryAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_voucher(session, req, headers, identity)


@router.post("/delivery-voucher/commit/v1", summary="I-DELIV-002 交付完成提交")
async def delivery_voucher_commit(
    req: DeliveryCommitRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.commit_voucher(session, req, headers, identity)


@router.post("/delivery-voucher/upload/v1", summary="I-DELIV-002 交付文件上传")
async def delivery_voucher_upload(
    voucher_no: str = Form(alias="voucherNo"),
    file: UploadFile = File(...),
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.upload_voucher_file(session, voucher_no, file, headers, identity)


@router.post("/delivery-voucher/approve/v1", summary="I-DELIV-003 交付确认")
async def delivery_voucher_approve(
    req: DeliveryApproveRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("BUYER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.approve_voucher(session, req, headers, identity)


@router.get("/delivery-voucher/download/v1", summary="I-DELIV-004 交付数据下载")
async def delivery_voucher_download(
    voucher_no: str = Query(alias="voucherNo", max_length=30),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(
        require_roles("BUYER_STAFF", "SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN", "AUDIT_VIEWER")
    ),
) -> Response:
    voucher, _, key = await service.download_voucher_info(session, voucher_no, identity)
    storage = get_storage()
    if storage.backend == "minio":
        # MinIO 返回 302 预签名限时地址
        return RedirectResponse(await storage.url(key), status_code=302)
    path = storage.local_path(key)
    if not path or not os.path.exists(path):
        raise BizError("030013")
    return FileResponse(path, filename=f"{voucher.VOUCHER_NO}.bin", media_type="application/octet-stream")
