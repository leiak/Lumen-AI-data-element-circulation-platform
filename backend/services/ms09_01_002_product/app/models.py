"""数据资产卷 ORM 模型（MD02 §三）。

表名与列名严格对齐 DDL：P_DATA_PRODUCT / P_PRODUCT_CATEGORY / P_DATA_GRADE_POLICY。
其中后两张表无 ORG_CODE/MGT_ORG_CODE 列，故不混入 OrgScopeMixin。
P_ORG 仅作供方实名只读守卫（ms01-01-001 无组织查询接口，不跨服务写库）。
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CHAR, DATE, BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from decp_common.db import AuditFieldsMixin, Base, OrgScopeMixin, SoftDeleteMixin


class DataProduct(Base, OrgScopeMixin, AuditFieldsMixin, SoftDeleteMixin):
    """数据产品档案（BM090501，MD02 §3.1）。"""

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


class ProductCategory(Base, AuditFieldsMixin, SoftDeleteMixin):
    """产品分类树（BM090502，MD02 §3.2），产品只挂叶子节点。"""

    __tablename__ = "P_PRODUCT_CATEGORY"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    CATEGORY_CODE: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    CATEGORY_NAME: Mapped[str] = mapped_column(String(100), nullable=False)
    PARENT_CODE: Mapped[str | None] = mapped_column(String(20))
    LEAF_FLAG: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="1")
    SORT_NO: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="ACTIVE")


class DataGradePolicy(Base, AuditFieldsMixin, SoftDeleteMixin):
    """分级脱敏策略（BM090503，MD02 §3.3）。"""

    __tablename__ = "P_DATA_GRADE_POLICY"

    ID: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    POLICY_CODE: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    GRADE: Mapped[str] = mapped_column(String(2), nullable=False)
    MASK_RULE: Mapped[str] = mapped_column(String(1000), nullable=False)
    DELIVERY_MODE_LIMIT: Mapped[str] = mapped_column(String(10), nullable=False, default="ALL")
    APPROVAL_REQUIRED: Mapped[str] = mapped_column(CHAR(1), nullable=False, default="0")
    EFFECTIVE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    EXPIRE_DATE: Mapped[dt.date] = mapped_column(DATE, nullable=False)
    STATUS: Mapped[str] = mapped_column(String(10), nullable=False, default="DRAFT")


class OrgRef(Base, AuditFieldsMixin, SoftDeleteMixin):
    """组织只读视图（P_ORG），仅用于供方实名守卫，不跨服务写库。"""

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
