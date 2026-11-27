"""审计模型：P_AUDIT_LOG / P_AUDIT_LOG_HIS 由 decp_common 共享，直接复用不重复定义。"""

from __future__ import annotations

from decp_common.models import AuditLog, AuditLogHis

__all__ = ["AuditLog", "AuditLogHis"]
