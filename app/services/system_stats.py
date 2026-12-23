"""Aggregate counters for the admin overview (spec §M5 admin home)."""

from __future__ import annotations

from app.extensions import db
from app.models import AuditLog, Group, Task, User
from app.utils.labels import TaskStatus


def overview() -> dict[str, int]:
    def count(stmt) -> int:
        return int(db.session.execute(stmt).scalar_one())

    return {
        "users": count(db.select(db.func.count(User.id))),
        "deleted_users": count(db.select(db.func.count(User.id)).where(User.deleted_at.is_not(None))),
        "active_users": count(
            db.select(db.func.count(User.id)).where(User.deleted_at.is_(None), User.is_active.is_(True))
        ),
        "groups": count(db.select(db.func.count(Group.id))),
        "groups_without_dri": count(db.select(db.func.count(Group.id)).where(Group.dri_id.is_(None))),
        "tasks": count(db.select(db.func.count(Task.id))),
        "open_tasks": count(db.select(db.func.count(Task.id)).where(Task.status.in_(TaskStatus.OPEN))),
        "audit_entries": count(db.select(db.func.count(AuditLog.id))),
    }
