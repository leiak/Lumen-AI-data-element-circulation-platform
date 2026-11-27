"""ms09-03-003 交付域 ORM 模型（MD03 §1.4 交付凭证 + 跨服务只读表）。

本服务仅写 P_DELIVERY_VOUCHER；P_TRADE_ORDER、P_TRADE_CONTRACT、
P_DATA_PRODUCT 为同库跨服务只读映射，不执行跨库写。
"""

from __future__ import annotations

import datetime as dt
import decimal

from sqlalchemy import CHAR, DATE, BigInteger, DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class DeliveryVoucher(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """数据交付凭证（BM091104）。"""

    __tablename__ = "P_DELIVERY_VOUCHER"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    VOUCHER_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    DELIVERY_MODE: Mapped[str] = mapped_column(String(10), nullable=False)
    DATA_HASH: Mapped[str | None] = mapped_column(String(64))
    MASK_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    DELIVERY_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    CONFIRM_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    CONFIRM_TYPE: Mapped[str | None] = mapped_column(String(10))
    CONFIRM_USER: Mapped[str | None] = mapped_column(String(20))
    DISPUTE_REASON: Mapped[str | None] = mapped_column(String(1000))
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DELIVERING")


class TradeOrder(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """交易订单（MD03 §1.2，跨服务只读，状态推进与催办标志经 I-ORDER-002 回写）。"""

    __tablename__ = "P_TRADE_ORDER"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    LISTING_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    QUANTITY: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    UNIT_PRICE: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    TOTAL_AMOUNT: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    BUYER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    SUPPLIER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING_PAY")
    PAY_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    PAY_CHANNEL: Mapped[str | None] = mapped_column(String(20))
    CHANNEL_FLOW_NO: Mapped[str | None] = mapped_column(String(64))
    DELAY_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    CANCEL_REASON: Mapped[str | None] = mapped_column(String(500))


class TradeContract(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """交易合同（MD03 §1.3，跨服务只读，用于大额交付守卫）。"""

    __tablename__ = "P_TRADE_CONTRACT"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    CONTRACT_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    CONTRACT_AMOUNT: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    EFFECTIVE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    EXPIRE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    SIGN_A_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    SIGN_B_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    SIGN_A_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    SIGN_B_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    CONTRACT_FILE_PATH: Mapped[str | None] = mapped_column(String(500))
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")


class DataProduct(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """数据产品档案（MD02 §3.1，跨服务只读，用于分级脱敏校验）。"""

    __tablename__ = "P_DATA_PRODUCT"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    PROD_NAME: Mapped[str] = mapped_column(String(200), nullable=False)
    PROD_FORM: Mapped[str] = mapped_column(String(10), nullable=False)
    CATEGORY_CODE: Mapped[str] = mapped_column(String(20), nullable=False)
    GRADE: Mapped[str] = mapped_column(String(2), nullable=False)
    SOURCE_DESC: Mapped[str] = mapped_column(String(2000), nullable=False)
    SAMPLE_PATH: Mapped[str | None] = mapped_column(String(500))
    MASK_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    VERSION_NO: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")
    SUPPLIER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
