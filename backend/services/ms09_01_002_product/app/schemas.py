"""数据产品档案 DTO（字段与 DD02 §3.2 输入/输出一致）。"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    """允许驼峰别名与下划线双写。"""

    model_config = ConfigDict(populate_by_name=True)


class ProductAddRequest(_Camel):
    """I-PROD-001 产品登记入参（五要素）。"""

    prod_name: str = Field(alias="prodName", max_length=200)
    category_code: str = Field(alias="categoryCode", max_length=20)
    grade: str = Field(alias="grade", max_length=2)
    source_desc: str = Field(alias="sourceDesc", max_length=2000)
    sample_path: str | None = Field(default=None, alias="samplePath", max_length=500)
    prod_form: str = Field(alias="prodForm", max_length=10)


class ProductQueryRequest(_Camel):
    """I-PROD-003 产品目录检索入参。"""

    keyword: str | None = Field(default=None, alias="keyword", max_length=100)
    prod_no: str | None = Field(default=None, alias="prodNo", max_length=30)
    category_code: str | None = Field(default=None, alias="categoryCode", max_length=20)
    prod_form: str | None = Field(default=None, alias="prodForm", max_length=10)
    grade: str | None = Field(default=None, alias="grade", max_length=2)
    status: str | None = Field(default=None, alias="status", max_length=10)
    supplier_org: str | None = Field(default=None, alias="supplierOrg", max_length=20)
    page_num: int = Field(default=1, ge=1, alias="pageNum")
    page_size: int = Field(default=20, ge=1, le=100, alias="pageSize")


class ProductUpdateRequest(_Camel):
    """I-PROD-004 产品变更入参（版本乐观锁）。"""

    prod_no: str = Field(alias="prodNo", max_length=30)
    change_type: str = Field(alias="changeType", max_length=20)
    prod_name: str | None = Field(default=None, alias="prodName", max_length=200)
    source_desc: str | None = Field(default=None, alias="sourceDesc", max_length=2000)
    category_code: str | None = Field(default=None, alias="categoryCode", max_length=20)
    grade: str | None = Field(default=None, alias="grade", max_length=2)
    prod_form: str | None = Field(default=None, alias="prodForm", max_length=10)
    sample_path: str | None = Field(default=None, alias="samplePath", max_length=500)
    version_no: int = Field(alias="versionNo", ge=1)


class ProductFreezeRequest(_Camel):
    """I-PROD-005 下架/恢复/归档入参。"""

    prod_no: str = Field(alias="prodNo", max_length=30)
    operate_type: str = Field(alias="operateType", max_length=10)
    reason: str = Field(alias="reason", max_length=500)
    approve_flag: str | None = Field(default=None, alias="approveFlag", max_length=1)


class CategoryAddRequest(_Camel):
    """I-PROD-006 分类新增入参。"""

    category_code: str = Field(alias="categoryCode", max_length=20)
    category_name: str = Field(alias="categoryName", max_length=100)
    parent_code: str | None = Field(default=None, alias="parentCode", max_length=20)
    sort_no: int = Field(default=0, alias="sortNo", ge=0)


class CategoryUpdateRequest(_Camel):
    """I-PROD-007 分类修改入参。"""

    category_code: str = Field(alias="categoryCode", max_length=20)
    category_name: str | None = Field(default=None, alias="categoryName", max_length=100)
    sort_no: int | None = Field(default=None, alias="sortNo", ge=0)
    status: str | None = Field(default=None, alias="status", max_length=10)


class PolicyAddRequest(_Camel):
    """I-PROD-008 分级策略新增入参。"""

    policy_code: str | None = Field(default=None, alias="policyCode", max_length=30)
    grade: str = Field(alias="grade", max_length=2)
    mask_rule: str = Field(alias="maskRule", max_length=1000)
    delivery_mode_limit: str = Field(default="ALL", alias="deliveryModeLimit", max_length=10)
    approval_required: str = Field(default="0", alias="approvalRequired", max_length=1)
    effective_date: dt.date = Field(alias="effectiveDate")
    expire_date: dt.date = Field(alias="expireDate")
    status: str = Field(default="DRAFT", alias="status", max_length=10)


class PolicyUpdateRequest(_Camel):
    """I-PROD-009 分级策略修改入参。"""

    policy_code: str = Field(alias="policyCode", max_length=30)
    mask_rule: str | None = Field(default=None, alias="maskRule", max_length=1000)
    delivery_mode_limit: str | None = Field(default=None, alias="deliveryModeLimit", max_length=10)
    approval_required: str | None = Field(default=None, alias="approvalRequired", max_length=1)
    effective_date: dt.date | None = Field(default=None, alias="effectiveDate")
    expire_date: dt.date | None = Field(default=None, alias="expireDate")
    status: str | None = Field(default=None, alias="status", max_length=10)
