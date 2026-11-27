"""对账统计域 ORM 模型（MD03 §1.2、§2.1、§3.1、§4.1）。

P_RECON_REPORT 为本服务写模型；P_PAYMENT_FLOW / P_TRADE_ORDER / P_SETTLEMENT
为只读取数模型，列名与 MD03 完全一致。
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import CHAR, DATE, BigInteger, DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class ReconReport(Base, AuditFieldsMixin, SoftDeleteMixin):
    """日终对账报表（BM030003，账务日期+渠道唯一）。"""

    __tablename__ = "P_RECON_REPORT"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    RECON_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    RECON_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    CHANNEL: Mapped[str] = mapped_column(String(20), nullable=False)
    SYSTEM_COUNT: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    CHANNEL_COUNT: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    SYSTEM_AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    CHANNEL_AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    DIFF_AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    DIFF_COUNT: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="BALANCED")
    HANDLE_USER: Mapped[str | None] = mapped_column(String(20))
    HANDLE_NOTE: Mapped[str | None] = mapped_column(String(1000))


class PaymentFlow(Base, AuditFieldsMixin, SoftDeleteMixin):
    """支付退款流水只读模型（MD03 §2.1，对账系统侧依据）。"""

    __tablename__ = "P_PAYMENT_FLOW"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    FLOW_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    FLOW_TYPE: Mapped[str] = mapped_column(String(10), nullable=False)
    AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    CHANNEL: Mapped[str] = mapped_column(String(20), nullable=False)
    CHANNEL_FLOW_NO: Mapped[str | None] = mapped_column(String(64))
    FLOW_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PROCESSING")
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)


class TradeOrder(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """交易订单只读模型（MD03 §1.2，交易统计取数）。"""

    __tablename__ = "P_TRADE_ORDER"
    # 结算分账服务存在同名只读映射，同进程联调时允许共享表定义
    __table_args__ = {"extend_existing": True}

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    LISTING_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    QUANTITY: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    UNIT_PRICE: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    TOTAL_AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    BUYER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    SUPPLIER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING_PAY")
    PAY_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    PAY_CHANNEL: Mapped[str | None] = mapped_column(String(20))
    CHANNEL_FLOW_NO: Mapped[str | None] = mapped_column(String(64))
    DELAY_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    CANCEL_REASON: Mapped[str | None] = mapped_column(String(500))


class Settlement(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """结算单只读模型（MD03 §3.1，对账口径与冻结数取数）。"""

    __tablename__ = "P_SETTLEMENT"
    # 结算分账服务存在同名只读映射，同进程联调时允许共享表定义
    __table_args__ = {"extend_existing": True}

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    SETTLE_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ORDER_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    VOUCHER_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    TOTAL_AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    SETTLE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    PREPARED_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    AUDITED_USER: Mapped[str | None] = mapped_column(String(20))
    AUDIT_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    PAY_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    FREEZE_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")
