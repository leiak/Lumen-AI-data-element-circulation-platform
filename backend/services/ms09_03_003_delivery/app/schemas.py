"""ms09-03-003 请求/响应 DTO（字段与 DD03 §3.2.5 一致）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Camel(BaseModel):
    """统一 camelCase 入参。"""

    model_config = ConfigDict(populate_by_name=True)


class DeliveryAddRequest(_Camel):
    order_no: str = Field(alias="orderNo", max_length=30)
    delivery_mode: str = Field(alias="deliveryMode", max_length=10, description="API/FILE")
    data_hash: str | None = Field(default=None, alias="dataHash", max_length=64)
    mask_flag: str | None = Field(default=None, alias="maskFlag", max_length=1)


class DeliveryCommitRequest(_Camel):
    voucher_no: str = Field(alias="voucherNo", max_length=30)
    data_hash: str = Field(alias="dataHash", max_length=64)
    mask_flag: str | None = Field(default=None, alias="maskFlag", max_length=1)


class DeliveryApproveRequest(_Camel):
    voucher_no: str = Field(alias="voucherNo", max_length=30)
    remark: str | None = Field(default=None, alias="remark", max_length=500)
