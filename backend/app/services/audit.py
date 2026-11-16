"""Registro de auditoría de acciones relevantes."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog


def log_action(
    db: Session,
    user_id: int | None,
    action: str,
    entity: str,
    entity_id: str | int | None = None,
    detail: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=detail,
    )
    db.add(entry)
    return entry
