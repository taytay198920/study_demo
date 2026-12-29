"""Append-only audit trail.

Audit rows are written inside the caller's transaction: one commit for the
business change + its audit entry, which keeps the write lock hold time minimal
and guarantees the log can never disagree with the data.
"""

from __future__ import annotations

from flask import has_request_context
from flask_login import current_user

from ..db import db
from ..models import AuditLog


def record(action: str, target: str = "", detail: str | None = None, ip: str | None = None) -> AuditLog:
    """Append an audit row to the current transaction.

    Works outside a request context too (CLI scripts, worker threads), where the
    actor is recorded as "system".
    """
    actor_id, actor_name = None, "system"
    if has_request_context() and current_user.is_authenticated:
        actor_id, actor_name = current_user.id, current_user.name or "system"

    entry = AuditLog(
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        target=target[:128],
        detail=detail,
        ip=ip,
    )
    db.session.add(entry)
    return entry


def flush() -> None:
    """Write pending changes; callers decide when to commit."""
    db.session.flush()
