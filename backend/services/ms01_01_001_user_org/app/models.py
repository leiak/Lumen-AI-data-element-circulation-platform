"""基座域 ORM 模型（MD02 §一）。"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import DATE, BigInteger, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class User(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """用户档案（BM010001）。"""

    __tablename__ = "P_USER"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    USER_NO: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    USER_NAME: Mapped[str] = mapped_column(String(100), nullable=False)
    USER_TYPE: Mapped[str] = mapped_column(String(10), nullable=False)
    ID_CARD_NO_ENCRYPT: Mapped[str | None] = mapped_column(String(500), unique=True)
    ID_CARD_NO_MASK: Mapped[str | None] = mapped_column(String(50))
    MOBILE_ENCRYPT: Mapped[str | None] = mapped_column(String(500))
    MOBILE_MASK: Mapped[str | None] = mapped_column(String(20))
    EMAIL: Mapped[str | None] = mapped_column(String(100))
    PWD_HASH: Mapped[str] = mapped_column(String(200), nullable=False)
    PWD_EXPIRE_TIME: Mapped[dt.date | None] = mapped_column(DATE)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")
    LOCK_REASON: Mapped[str | None] = mapped_column(String(500))
    LAST_LOGIN_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)
    LAST_LOGIN_IP: Mapped[str | None] = mapped_column(String(50))


class Org(Base, AuditFieldsMixin, SoftDeleteMixin):
    """组织档案（BM010002），层级不超过 5 级。"""

    __tablename__ = "P_ORG"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    ORG_NAME: Mapped[str] = mapped_column(String(200), nullable=False)
    ORG_TYPE: Mapped[str] = mapped_column(String(10), nullable=False)
    PARENT_ORG_CODE: Mapped[str | None] = mapped_column(String(20))
    ORG_LEVEL: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    USCC_ENCRYPT: Mapped[str | None] = mapped_column(String(500))
    USCC_MASK: Mapped[str | None] = mapped_column(String(50))
    CONTACT_MOBILE_ENCRYPT: Mapped[str | None] = mapped_column(String(500))
    CONTACT_MOBILE_MASK: Mapped[str | None] = mapped_column(String(20))
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")


class Role(Base, AuditFieldsMixin, SoftDeleteMixin):
    """角色档案（BM010003）。"""

    __tablename__ = "P_ROLE"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ROLE_CODE: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    ROLE_NAME: Mapped[str] = mapped_column(String(100), nullable=False)
    ROLE_DESC: Mapped[str | None] = mapped_column(String(500))
    MUTEX_ROLE_CODE: Mapped[str | None] = mapped_column(String(30))
    DATA_SCOPE: Mapped[str] = mapped_column(String(10), nullable=False, default="ORG")
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")


class UserRole(Base, AuditFieldsMixin, SoftDeleteMixin):
    """用户-角色-组织三元授权（BM010003 附属）。"""

    __tablename__ = "P_USER_ROLE"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    USER_NO: Mapped[str] = mapped_column(String(20), nullable=False)
    ROLE_CODE: Mapped[str] = mapped_column(String(30), nullable=False)
    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)
    GRANT_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    GRANT_TIME: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now)


class StdCode(Base, AuditFieldsMixin, SoftDeleteMixin):
    """标准代码字典（BM080003）。"""

    __tablename__ = "P_STD_CODE"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    CODE_TYPE: Mapped[str] = mapped_column(String(50), nullable=False)
    CODE_VALUE: Mapped[str] = mapped_column(String(50), nullable=False)
    CODE_NAME: Mapped[str] = mapped_column(String(200), nullable=False)
    SORT_NO: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")
    REMARK: Mapped[str | None] = mapped_column(String(500))
