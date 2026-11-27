"""ms09-03-002 交易域 ORM 模型（MD03 §一 交易表、§二 支付支撑表）。

本服务拥有 P_LISTING、P_TRADE_ORDER、P_TRADE_CONTRACT、P_PAYMENT_FLOW、
P_REFUND、P_PAY_CALLBACK_LOG 的写权限；P_COMPLIANCE_REVIEW、P_DATA_PRODUCT
为跨服务只读映射，仅用于申请挂牌时的先审后挂守卫。
P_PAY_IDEMPOTENT 复用 decp_common.models.PayIdempotent。
"""

from __future__ import annotations

import datetime as dt
import decimal

from sqlalchemy import CHAR, DATE, BigInteger, DateTime, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class Listing(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """数据产品挂牌单（BM091101）。"""

    __tablename__ = "P_LISTING"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    LISTING_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    PRICE: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    VALID_DAYS: Mapped[int] = mapped_column(Integer, nullable=False)
    LISTING_DATE: Mapped[dt.date | None] = mapped_column(DATE)
    EXPIRE_DATE: Mapped[dt.date | None] = mapped_column(DATE)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")
    AUDIT_USER: Mapped[str | None] = mapped_column(String(20))
    AUDIT_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)


class TradeOrder(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """交易订单（BM091102）。"""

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
    """交易合同（BM091103）。"""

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


class PaymentFlow(Base, AuditFieldsMixin, SoftDeleteMixin):
    """支付退款流水（MD03 §2.1）。"""

    __tablename__ = "P_PAYMENT_FLOW"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    FLOW_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    FLOW_TYPE: Mapped[str] = mapped_column(String(10), nullable=False)
    AMOUNT: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    CHANNEL: Mapped[str] = mapped_column(String(20), nullable=False)
    CHANNEL_FLOW_NO: Mapped[str | None] = mapped_column(String(64))
    FLOW_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PROCESSING")
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)


class Refund(Base, AuditFieldsMixin, SoftDeleteMixin):
    """退款单（MD03 §2.4），仅允许原路退回。"""

    __tablename__ = "P_REFUND"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    REFUND_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    ORIGINAL_FLOW_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    REFUND_AMOUNT: Mapped[decimal.Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    REFUND_METHOD: Mapped[str] = mapped_column(String(10), nullable=False, default="ORIGINAL")
    REFUND_REASON: Mapped[str] = mapped_column(String(500), nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PROCESSING")
    REFUND_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)


class PayCallbackLog(Base):
    """支付回调防重日志（MD03 §2.3），CHANNEL+CHANNEL_FLOW_NO 唯一。"""

    __tablename__ = "P_PAY_CALLBACK_LOG"
    __table_args__ = (UniqueConstraint("CHANNEL", "CHANNEL_FLOW_NO", name="UK_CALLBACK"),)

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    CHANNEL: Mapped[str] = mapped_column(String(20), nullable=False)
    CHANNEL_FLOW_NO: Mapped[str] = mapped_column(String(64), nullable=False)
    CALLBACK_BODY: Mapped[str] = mapped_column(Text, nullable=False)
    RECEIVE_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now)
    PROCESS_STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="RECEIVED")


class ComplianceReview(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """合规审查单（MD02 §2.4，跨服务只读）。"""

    __tablename__ = "P_COMPLIANCE_REVIEW"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    REVIEW_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    APPLICANT_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    REVIEWER_USER: Mapped[str | None] = mapped_column(String(20))
    SUBMIT_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING")
    CONCLUSION: Mapped[str | None] = mapped_column(String(10))
    REJECT_REASON: Mapped[str | None] = mapped_column(String(1000))
    REVIEW_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    ESCALATED_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")


class DataProduct(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """数据产品档案（MD02 §3.1，跨服务只读）。"""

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
