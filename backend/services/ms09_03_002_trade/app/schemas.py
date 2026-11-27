"""ms09-03-002 请求/响应 DTO（字段与 DD03 §3.2.1~§3.2.3 一致）。"""

from __future__ import annotations

import datetime as dt
import decimal

from pydantic import BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    """统一 camelCase 入参。"""

    model_config = ConfigDict(populate_by_name=True)


class ListingApplyRequest(_Camel):
    prod_no: str = Field(alias="prodNo", max_length=30)
    price: decimal.Decimal = Field(alias="price")
    currency: str = Field(default="CNY", alias="currency", max_length=3)
    valid_days: int = Field(alias="validDays")


class ListingAuditRequest(_Camel):
    listing_no: str = Field(alias="listingNo", max_length=30)
    audit_result: str = Field(alias="auditResult", max_length=10)
    reject_reason: str | None = Field(default=None, alias="rejectReason", max_length=500)


class ListingUpdateRequest(_Camel):
    listing_no: str = Field(alias="listingNo", max_length=30)
    operate_type: str = Field(default="REPRICE", alias="operateType", max_length=10)
    new_price: decimal.Decimal | None = Field(default=None, alias="newPrice")
    reason: str | None = Field(default=None, alias="reason", max_length=500)


class ListingFreezeRequest(_Camel):
    listing_no: str = Field(alias="listingNo", max_length=30)
    reason: str | None = Field(default=None, alias="reason", max_length=500)


class OrderAddRequest(_Camel):
    listing_no: str = Field(alias="listingNo", max_length=30)
    quantity: int = Field(default=1, alias="quantity")
    pay_channel: str | None = Field(default=None, alias="payChannel", max_length=20)
    total_amount: decimal.Decimal | None = Field(default=None, alias="totalAmount")
    currency: str | None = Field(default=None, alias="currency", max_length=3)


class OrderUpdateRequest(_Camel):
    order_no: str = Field(alias="orderNo", max_length=30)
    action: str = Field(alias="action", description="CANCEL/REFUND/DELIVERING/FINISHED/DELAY")
    voucher_no: str | None = Field(default=None, alias="voucherNo", max_length=30)
    refund_reason: str | None = Field(default=None, alias="refundReason", max_length=500)
    refund_amount: decimal.Decimal | None = Field(default=None, alias="refundAmount")
    refund_method: str = Field(default="ORIGINAL", alias="refundMethod", max_length=10)
    reason: str | None = Field(default=None, alias="reason", max_length=500)


class PaymentCommitRequest(_Camel):
    order_no: str = Field(alias="orderNo", max_length=30)
    pay_channel: str = Field(alias="payChannel", max_length=20)


class PaymentCallbackRequest(_Camel):
    channel: str = Field(alias="channel", max_length=20)
    channel_flow_no: str = Field(alias="channelFlowNo", max_length=64)
    order_no: str = Field(alias="orderNo", max_length=30)
    amount: decimal.Decimal = Field(alias="amount")
    callback_body: str | None = Field(default=None, alias="callbackBody")
    success: bool = Field(default=True, alias="success")


class ContractAddRequest(_Camel):
    order_no: str = Field(alias="orderNo", max_length=30)
    contract_amount: decimal.Decimal = Field(alias="contractAmount")
    effective_date: dt.date = Field(alias="effectiveDate")
    expire_date: dt.date = Field(alias="expireDate")
    currency: str = Field(default="CNY", alias="currency", max_length=3)
    contract_file_path: str | None = Field(default=None, alias="contractFilePath", max_length=500)


class ContractCommitRequest(_Camel):
    contract_no: str = Field(alias="contractNo", max_length=30)
    sign_side: str = Field(alias="signSide", max_length=1, description="A 甲方需方 / B 乙方供方")
    sign_time: dt.datetime | None = Field(default=None, alias="signTime")
