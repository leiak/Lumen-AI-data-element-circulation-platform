"""跨服务共享的表模型：审计日志与幂等记录。

P_AUDIT_LOG / P_AUDIT_LOG_HIS 由 ms08-05-001 对外提供查询，
其他服务在同事务内直接追加写入，保证业务与审计强一致。
P_PAY_IDEMPOTENT 由交易/结算类写操作共用，DB 为幂等权威。
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CHAR, JSON, BigInteger, DateTime, String, Text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AuditLog(Base):
    """审计日志（INSERT-only，UPDATE/DELETE 由触发器与权限拒绝）。"""

    __tablename__ = "P_AUDIT_LOG"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    LOG_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    BIZ_DOMAIN: Mapped[str] = mapped_column(String(2), nullable=False)
    BIZ_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    ACTION_TYPE: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_TIME: Mapped[dt.datetime] = mapped_column(DATETIME(fsp=3), nullable=False, default=dt.datetime.now)
    OPER_IP: Mapped[str | None] = mapped_column(String(50))
    BEFORE_VALUE: Mapped[dict | None] = mapped_column(JSON)
    AFTER_VALUE: Mapped[dict | None] = mapped_column(JSON)
    RESULT_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="1")
    TRACE_ID: Mapped[str | None] = mapped_column(String(64))


class AuditLogHis(Base):
    """审计归档表（只读）。"""

    __tablename__ = "P_AUDIT_LOG_HIS"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    LOG_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    BIZ_DOMAIN: Mapped[str] = mapped_column(String(2), nullable=False)
    BIZ_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    ACTION_TYPE: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_ORG: Mapped[str] = mapped_column(String(20), nullable=False)
    OPER_TIME: Mapped[dt.datetime] = mapped_column(DATETIME(fsp=3), nullable=False)
    OPER_IP: Mapped[str | None] = mapped_column(String(50))
    BEFORE_VALUE: Mapped[dict | None] = mapped_column(JSON)
    AFTER_VALUE: Mapped[dict | None] = mapped_column(JSON)
    RESULT_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False)
    TRACE_ID: Mapped[str | None] = mapped_column(String(64))
    ARCHIVE_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now)


class PayIdempotent(Base):
    """写操作幂等记录（reqID 或业务单号唯一）。"""

    __tablename__ = "P_PAY_IDEMPOTENT"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    IDEMPOTENT_KEY: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    BIZ_TYPE: Mapped[str] = mapped_column(String(30), nullable=False)
    BIZ_NO: Mapped[str | None] = mapped_column(String(30))
    RESPONSE_BODY: Mapped[str | None] = mapped_column(Text)
    CRT_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now)
    EXPIRE_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
