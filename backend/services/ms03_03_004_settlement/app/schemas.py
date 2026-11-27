"""结算分账请求/响应 DTO（DD04 §3.2.1~§3.2.3）。"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    """驼峰别名基类。"""

    model_config = ConfigDict(populate_by_name=True)


class SettlementAddRequest(_Camel):
    """I-SETTLE-001 结算单生成入参。"""

    voucher_no: str = Field(alias="voucherNo", min_length=1, max_length=30)
    order_no: str = Field(alias="orderNo", min_length=1, max_length=30)
    settle_date: str | None = Field(default=None, alias="settleDate", max_length=10)
    batch_flag: str = Field(default="0", alias="batchFlag", pattern=r"^[01]$")


class SplitCallRequest(_Camel):
    """I-SETTLE-002 分账执行入参。"""

    settle_no: str = Field(alias="settleNo", min_length=1, max_length=30)


class SettlementAuditRequest(_Camel):
    """I-SETTLE-003 结算复核入参。"""

    settle_no: str = Field(alias="settleNo", min_length=1, max_length=30)
    audit_result: str = Field(alias="auditResult", pattern=r"^(APPROVED|REJECTED)$")
    reject_reason: str | None = Field(default=None, alias="rejectReason", max_length=500)
    audited_user: str | None = Field(default=None, alias="auditedUser", max_length=20)


class SettlementCommitRequest(_Camel):
    """I-SETTLE-004 结算付账入参。"""

    settle_no: str = Field(alias="settleNo", min_length=1, max_length=30)


class SplitRuleAddRequest(_Camel):
    """I-SETTLE-005 分账规则新增入参。"""

    rule_name: str = Field(alias="ruleName", min_length=1, max_length=100)
    supplier_ratio: Decimal = Field(alias="supplierRatio", ge=0, le=1)
    platform_ratio: Decimal = Field(alias="platformRatio", ge=0, le=1)
    effective_date: str = Field(alias="effectiveDate", max_length=10)
    expire_date: str = Field(alias="expireDate", max_length=10)
    status: str = Field(default="ACTIVE", alias="status", pattern=r"^(DRAFT|ACTIVE)$")


class SplitRuleUpdateRequest(_Camel):
    """I-SETTLE-006 分账规则修改入参（INVALID 仅置状态，保留备查）。"""

    rule_code: str = Field(alias="ruleCode", min_length=1, max_length=30)
    action: str = Field(default="UPDATE", alias="action", pattern=r"^(UPDATE|INVALID)$")
    rule_name: str | None = Field(default=None, alias="ruleName", max_length=100)
    supplier_ratio: Decimal | None = Field(default=None, alias="supplierRatio", ge=0, le=1)
    platform_ratio: Decimal | None = Field(default=None, alias="platformRatio", ge=0, le=1)
    effective_date: str | None = Field(default=None, alias="effectiveDate", max_length=10)
    expire_date: str | None = Field(default=None, alias="expireDate", max_length=10)
    status: str | None = Field(default=None, alias="status", pattern=r"^(DRAFT|ACTIVE|INVALID)$")


class SplitDetailItem(_Camel):
    """分账明细回显。"""

    payee_org: str = Field(alias="payeeOrg")
    payee_role: str = Field(alias="payeeRole")
    ratio: str
    amount: str
    status: str


class SplitCallResponse(_Camel):
    """分账执行出参，ratioSum 恒 1.0000。"""

    settle_no: str = Field(alias="settleNo")
    split_details: list[SplitDetailItem] = Field(alias="splitDetails")
    ratio_sum: str = Field(alias="ratioSum")
    settle_status: str = Field(alias="settleStatus")
