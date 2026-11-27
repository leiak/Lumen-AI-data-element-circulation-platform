"""基座域请求/响应 DTO（字段与 DD01 §3.2 一致）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from decp_common.pagination import PageQuery


class _Camel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class RegisterRequest(_Camel):
    user_name: str = Field(alias="userName", min_length=2, max_length=50)
    id_card_no: str = Field(alias="idCardNo", min_length=18, max_length=18)
    mobile: str = Field(alias="mobile", pattern=r"^1\d{10}$")
    org_code: str = Field(alias="orgCode", max_length=20)
    password: str = Field(alias="password", min_length=8, max_length=20)
    email: str | None = Field(default=None, alias="email", max_length=100)
    user_type: str = Field(default="EXTERNAL", alias="userType")


class RegisterResponse(_Camel):
    user_no: str = Field(alias="userNo")
    status: str
    mask_id_card: str | None = Field(alias="maskIdCard")
    crt_time: str = Field(alias="crtTime")


class UserQueryRequest(PageQuery):
    user_name: str | None = Field(default=None, alias="userName")
    org_code: str | None = Field(default=None, alias="orgCode")
    status: str | None = Field(default=None, alias="status")


class OrgAddRequest(_Camel):
    org_code: str = Field(alias="orgCode", max_length=20)
    org_name: str = Field(alias="orgName", max_length=200)
    org_type: str = Field(alias="orgType")
    parent_org_code: str | None = Field(default=None, alias="parentOrgCode")
    uscc: str | None = Field(default=None, alias="uscc", max_length=18)
    contact_mobile: str | None = Field(default=None, alias="contactMobile", max_length=11)


class OrgUpdateRequest(_Camel):
    org_code: str = Field(alias="orgCode", max_length=20)
    action: str = Field(alias="action", description="UPDATE/SUSPEND/ACTIVE/INVALID")
    org_name: str | None = Field(default=None, alias="orgName", max_length=200)
    contact_mobile: str | None = Field(default=None, alias="contactMobile", max_length=11)
    reason: str | None = Field(default=None, alias="reason", max_length=500)


class UserRoleAddRequest(_Camel):
    user_no: str = Field(alias="userNo", max_length=20)
    role_code: str = Field(alias="roleCode", max_length=30)
    org_code: str | None = Field(default=None, alias="orgCode", max_length=20)


class RoleUpdateRequest(_Camel):
    role_code: str = Field(alias="roleCode", max_length=30)
    action: str = Field(alias="action", description="CREATE/UPDATE/INVALID")
    role_name: str | None = Field(default=None, alias="roleName", max_length=100)
    role_desc: str | None = Field(default=None, alias="roleDesc", max_length=500)
    mutex_role_code: str | None = Field(default=None, alias="mutexRoleCode", max_length=30)
    data_scope: str | None = Field(default=None, alias="dataScope")


class StdCodeUpdateRequest(_Camel):
    code_type: str = Field(alias="codeType", max_length=50)
    code_value: str = Field(alias="codeValue", max_length=50)
    code_name: str = Field(alias="codeName", max_length=200)
    sort_no: int = Field(default=0, alias="sortNo")
    status: str = Field(default="ACTIVE", alias="status")
    remark: str | None = Field(default=None, alias="remark", max_length=500)


class TokenApplyRequest(_Camel):
    user_no: str = Field(alias="userNo", max_length=20)
    password: str = Field(alias="password", min_length=1, max_length=64)
    channel_code: str = Field(default="20", alias="channelCode")
    sms_code: str | None = Field(default=None, alias="smsCode", max_length=6)


class TokenRefreshRequest(_Camel):
    refresh_token: str = Field(alias="refreshToken")


class TokenResponse(_Camel):
    access_token: str = Field(alias="accessToken")
    refresh_token: str = Field(alias="refreshToken")
    expires_in: int = Field(alias="expiresIn")
    pwd_expire_flag: str = Field(alias="pwdExpireFlag")
    user_no: str = Field(alias="userNo")
    org_no: str = Field(alias="orgNo")
    role_code: str = Field(alias="roleCode")


class OperationResult(_Camel):
    operate_result: str = Field(alias="operateResult")
    audit_log_no: str = Field(alias="auditLogNo")
    affected_count: int = Field(alias="affectedCount")
    effective_time: str = Field(alias="effectiveTime")
    biz_no: str | None = Field(default=None, alias="bizNo")
