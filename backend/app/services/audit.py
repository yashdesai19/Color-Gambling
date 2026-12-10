"""Admin audit trail ("who did what"), owned by Chat 1. Call inside the same transaction as the change."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def record(
    session: AsyncSession, *, admin_id: int, action: str, target: str = "", details: dict[str, Any] | None = None,
    ip: str = "",
) -> None:
    session.add(AuditLog(admin_id=admin_id, action=action, target=target, details=details or {}, ip=ip))
