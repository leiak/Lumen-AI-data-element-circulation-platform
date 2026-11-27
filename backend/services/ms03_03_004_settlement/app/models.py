"""结算分账域 ORM 模型（MD03 §1.2、§1.4、§3.1~§3.3）。

P_SETTLEMENT / P_SPLIT_RULE / P_SPLIT_DETAIL 为本服务写模型；
P_DELIVERY_VOUCHER / P_TRADE_ORDER 为只读取数模型。
列名与 MD03 完全一致，不新增表或列。
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import CHAR, DATE, BigInteger, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class Settlement(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """结算单（BM030001，一单一结）。"""

    __tablename__ = "P_SETTLEMENT"
    # 对账服务存在同名只读映射，同进程联调时允许共享表定义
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


class SplitRule(Base, AuditFieldsMixin, SoftDeleteMixin):
    """分账规则（BM030002，同期间唯一 ACTIVE）。"""

    __tablename__ = "P_SPLIT_RULE"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    RULE_CODE: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    RULE_NAME: Mapped[str] = mapped_column(String(100), nullable=False)
    SUPPLIER_RATIO: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    PLATFORM_RATIO: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    EFFECTIVE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    EXPIRE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")


class SplitDetail(Base, AuditFieldsMixin, SoftDeleteMixin):
    """分账明细（P_SPLIT_DETAIL，结算单+收款角色唯一）。"""

    __tablename__ = "P_SPLIT_DETAIL"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    SETTLE_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    PAYEE_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    PAYEE_ROLE: Mapped[str] = mapped_column(String(10), nullable=False)
    RATIO: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    AMOUNT: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    CURRENCY: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING")
    PAID_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)


class DeliveryVoucher(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """交付凭证只读模型（MD03 §1.4），仅用于确认态取数。"""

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
    """交易订单只读模型（MD03 §1.2），仅用于金额与供需组织取数。"""

    __tablename__ = "P_TRADE_ORDER"
    # 对账服务存在同名只读映射，同进程联调时允许共享表定义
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

