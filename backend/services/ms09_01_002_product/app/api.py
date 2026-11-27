"""ms09-01-002 HTTP 接口（AD01 §六 I-PROD-001~009）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers

from . import service
from .schemas import (
    CategoryAddRequest,
    CategoryUpdateRequest,
    PolicyAddRequest,
    PolicyUpdateRequest,
    ProductAddRequest,
    ProductFreezeRequest,
    ProductQueryRequest,
    ProductUpdateRequest,
)

router = APIRouter(prefix="/api.decp/ms09-01-002", tags=["数据产品档案"])


@router.post("/data-product/add/v1", summary="I-PROD-001 产品登记")
async def product_add(
    req: ProductAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.register_product(session, req, headers)


@router.post("/data-product/upload/v1", summary="I-PROD-002 样本上传")
async def product_upload(
    prod_no: str | None = Form(default=None, alias="prodNo"),
    file: UploadFile = File(...),
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.upload_sample(session, prod_no, file, headers)


@router.post("/data-product/query/v1", summary="I-PROD-003 产品目录检索")
async def product_query(
    req: ProductQueryRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(
        # 合规审查岗需检索待审产品（BM03 §角色职责矩阵：COMP_OFFICER 查 ✓）
        require_roles(
            "BUYER_STAFF",
            "SUPPLIER_STAFF",
            "OPS_MGR",
            "SYS_ADMIN",
            "AUDIT_VIEWER",
            "COMP_OFFICER",
        )
    ),
) -> dict:
    return await service.query_products(session, req, identity)


@router.post("/data-product/update/v1", summary="I-PROD-004 产品变更")
async def product_update(
    req: ProductUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_product(session, req, headers)


@router.post("/data-product/freeze/v1", summary="I-PROD-005 产品下架归档")
async def product_freeze(
    req: ProductFreezeRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SUPPLIER_STAFF", "OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.freeze_product(session, req, headers, identity)


@router.post("/product-category/add/v1", summary="I-PROD-006 分类新增")
async def category_add(
    req: CategoryAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_category(session, req, headers)


@router.post("/product-category/update/v1", summary="I-PROD-007 分类修改")
async def category_update(
    req: CategoryUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("OPS_MGR", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_category(session, req, headers)


@router.post("/grade-policy/add/v1", summary="I-PROD-008 分级策略新增")
async def policy_add(
    req: PolicyAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("OPS_MGR", "COMP_OFFICER", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_policy(session, req, headers, identity)


@router.post("/grade-policy/update/v1", summary="I-PROD-009 分级策略修改")
async def policy_update(
    req: PolicyUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("OPS_MGR", "COMP_OFFICER", "SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_policy(session, req, headers, identity)
