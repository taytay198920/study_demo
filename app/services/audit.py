"""Write audit rows. Callers own the transaction (this never commits)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from app.extensions import db
from app.models import AuditLog

if TYPE_CHECKING:  # pragma: no cover
    from app.models import User


def record(
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    detail: dict[str, Any] | None = None,
    actor: "User | None" = None,
    ip: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        detail=None if detail is None else json.dumps(detail, ensure_ascii=False, default=str),
        ip=ip,
    )
    db.session.add(entry)
    return entry
