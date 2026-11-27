"""数据库会话、模型基类与组织隔离。

- 引擎按需创建，进程退出时释放。
- 所有 SELECT 自动追加组织范围过滤（ORG_CODE / MGT_ORG_CODE），
  可用 execution_options(skip_org_scope=True) 显式跳过（如登录、统计）。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import CHAR, DateTime, String, event, func, or_
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, with_loader_criteria

from .config import get_settings
from .context import org_scope

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类。"""


class AuditFieldsMixin:
    """审计四件套（业务表必含）。"""

    CRT_USER: Mapped[str] = mapped_column(String(20), nullable=False)
    # 同时给出 Python 端默认值：MySQL 不支持 INSERT ... RETURNING，若只依赖
    # server_default，flush 后访问该属性会触发惰性 SELECT，在异步上下文外执行
    # 导致 MissingGreenlet。数据库端仍保留 server_default 作为直写 SQL 的兜底。
    CRT_TIME: Mapped[dt.datetime] = mapped_column(
        DateTime, default=dt.datetime.now, server_default=func.now(), nullable=False
    )
    UPD_USER: Mapped[str | None] = mapped_column(String(20))
    UPD_TIME: Mapped[dt.datetime | None] = mapped_column(DateTime)


class SoftDeleteMixin:
    """软删除标志。"""

    VALID_FLAG: Mapped[str] = mapped_column(CHAR(1), default="1", nullable=False)


class OrgScopeMixin:
    """多组织双字段。"""

    ORG_CODE: Mapped[str] = mapped_column(String(20), nullable=False)
    MGT_ORG_CODE: Mapped[str] = mapped_column(String(4000), nullable=False)


def get_engine() -> AsyncEngine:
    """获取（或创建）异步引擎。"""

    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.db_url,
            echo=settings.db_echo,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_recycle=1800,
        )
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    """获取会话工厂。"""

    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """显式事务作用域：成功提交，异常回滚。"""

    session = session_factory()()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：请求级会话（异常回滚，提交由业务显式控制）。"""

    session = session_factory()()
    try:
        yield session
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def dispose_engine() -> None:
    """释放连接池。"""

    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


@event.listens_for(Session, "do_orm_execute")
def _apply_org_scope(execute_state: Any) -> None:
    """组织隔离事件钩子：按 ORG_CODE / MGT_ORG_CODE 自动过滤 SELECT。"""

    if not execute_state.is_select:
        return
    if execute_state.execution_options.get("skip_org_scope"):
        return
    scope = org_scope()
    if not scope:
        return
    org_no, _ = scope
    for cls in _org_mappers(execute_state):
        criteria = or_(
            cls.ORG_CODE == org_no,  # type: ignore[attr-defined]
            cls.MGT_ORG_CODE.like(f"%{org_no}%"),  # type: ignore[attr-defined]
        )
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(cls, criteria, include_aliases=True)
        )


def _org_mappers(execute_state: Any) -> list[type]:
    """取本次查询涉及的、带组织双字段的实体类。"""

    result: list[type] = []
    for mapper in execute_state.all_mappers:
        cls = mapper.class_
        if hasattr(cls, "ORG_CODE") and hasattr(cls, "MGT_ORG_CODE") and cls not in result:
            result.append(cls)
    return result
