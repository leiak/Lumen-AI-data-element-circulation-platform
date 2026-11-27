"""合规域 ORM 模型（MD02 §2.1）。"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CHAR, BigInteger, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class ComplianceReview(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """合规审查单（BM010004），审查人≠申请人由 CHECK 与应用层双校验。"""

    __tablename__ = "P_COMPLIANCE_REVIEW"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    REVIEW_NO: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    PROD_NO: Mapped[str] = mapped_column(String(30), nullable=False)
    APPLICANT_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    REVIEWER_USER: Mapped[str | None] = mapped_column(String(20))
    SUBMIT_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING")
    CONCLUSION: Mapped[str | None] = mapped_column(String(10))
    REJECT_REASON: Mapped[str | None] = mapped_column(String(1000))
    REVIEW_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    ESCALATED_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
