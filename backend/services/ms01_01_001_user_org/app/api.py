"""ms01-01-001 HTTP 接口（AD01 §六 I-USER-001~009）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from decp_common.auth import Identity, require_roles
from decp_common.db import get_db
from decp_common.headers import DecpHeaders, get_headers

from . import service
from .schemas import (
    OrgAddRequest,
    OrgUpdateRequest,
    RegisterRequest,
    RoleUpdateRequest,
    StdCodeUpdateRequest,
    TokenApplyRequest,
    TokenRefreshRequest,
    UserQueryRequest,
    UserRoleAddRequest,
)

router = APIRouter(prefix="/api.decp/ms01-01-001", tags=["用户组织档案"])


@router.post("/user/add/v1", summary="I-USER-001 用户注册")
async def user_add(
    req: RegisterRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await service.register(session, req, headers)


@router.post("/user/query/v1", summary="I-USER-002 用户查询")
async def user_query(
    req: UserQueryRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN", "OPS_MGR", "AUDIT_VIEWER")),
) -> dict:
    return await service.query_users(session, req)


@router.post("/org/add/v1", summary="I-USER-003 组织新增")
async def org_add(
    req: OrgAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.add_org(session, req, headers)


@router.post("/org/update/v1", summary="I-USER-004 组织修改")
async def org_update(
    req: OrgUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN", "OPS_MGR")),
) -> dict:
    headers.require_write()
    return await service.update_org(session, req, headers)


@router.post("/user-role/add/v1", summary="I-USER-005 角色授权")
async def user_role_add(
    req: UserRoleAddRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.grant_user_role(session, req, headers)


@router.post("/token/apply/v1", summary="I-USER-006 登录令牌申请")
async def token_apply(
    req: TokenApplyRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await service.apply_token(session, req, headers)


@router.post("/token/update/v1", summary="I-USER-007 令牌刷新")
async def token_update(
    req: TokenRefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await service.refresh_token(session, req)


@router.post("/role/update/v1", summary="I-USER-008 角色修改")
async def role_update(
    req: RoleUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_role(session, req, headers)


@router.post("/std-code/update/v1", summary="I-USER-009 字典维护")
async def std_code_update(
    req: StdCodeUpdateRequest,
    headers: DecpHeaders = Depends(get_headers),
    session: AsyncSession = Depends(get_db),
    identity: Identity = Depends(require_roles("SYS_ADMIN")),
) -> dict:
    headers.require_write()
    return await service.update_std_code(session, req, headers)
