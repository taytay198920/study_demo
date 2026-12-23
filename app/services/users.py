"""User account administration (spec §M2). Soft delete only."""

from __future__ import annotations

from typing import Any

from app.extensions import db
from app.models import Assignment, Group, User
from app.services.audit import record
from app.utils.labels import DEFAULT_PASSWORD, ROLE_LABELS, AssignedMode, CaseStatus, Role

UNSET: Any = object()
UNFINISHED_UNASSIGN = "unassign"
UNFINISHED_REASSIGN = "reassign"
STATUS_CHOICES = ("active", "inactive", "deleted", "all")


class UserError(Exception):
    """Message is shown to the user verbatim (English)."""


def active_admin_count() -> int:
    stmt = db.select(db.func.count(User.id)).where(
        User.role == Role.ADMIN, User.deleted_at.is_(None), User.is_active.is_(True)
    )
    return int(db.session.execute(stmt).scalar_one())


def list_users(
    *,
    search: str | None = None,
    role: str | None = None,
    group_id: int | None = None,
    status: str = "active",
    page: int = 1,
    per_page: int = 20,
):
    stmt = db.select(User)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        stmt = stmt.where(db.or_(User.employee_id.ilike(needle), User.name_en.ilike(needle)))
    if role in Role.ALL:
        stmt = stmt.where(User.role == role)
    if group_id:
        stmt = stmt.where(User.group_id == group_id)
    if status == "active":
        stmt = stmt.where(User.deleted_at.is_(None), User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.deleted_at.is_(None), User.is_active.is_(False))
    elif status == "deleted":
        stmt = stmt.where(User.deleted_at.is_not(None))
    stmt = stmt.order_by(User.employee_id)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def group_choices(*, include_blank: bool = True) -> list[tuple[int, str]]:
    groups = db.session.execute(db.select(Group).order_by(Group.name)).scalars().all()
    choices: list[tuple[int, str]] = [(0, "— No group —")] if include_blank else []
    return choices + [(group.id, group.name) for group in groups]


def role_choices() -> list[tuple[str, str]]:
    return [(role, ROLE_LABELS[role]) for role in Role.ALL]


def create_user(
    *,
    employee_id: str,
    name_en: str,
    role: str,
    group_id: int | None = None,
    actor: User | None = None,
) -> User:
    employee = (employee_id or "").strip()
    name = (name_en or "").strip()
    if not employee:
        raise UserError("Employee ID is required.")
    if len(employee) > 32:
        raise UserError("Employee ID must be 32 characters or fewer.")
    if not name:
        raise UserError("English name is required.")
    if len(name) > 64:
        raise UserError("English name must be 64 characters or fewer.")
    if role not in Role.ALL:
        raise UserError("Unknown role.")
    if role in (Role.MEMBER, Role.DRI) and not group_id:
        raise UserError("A group is required for members and DRIs.")
    if group_id and db.session.get(Group, group_id) is None:
        raise UserError("That group does not exist.")

    existing = db.session.execute(
        db.select(User).where(User.employee_id == employee, User.deleted_at.is_(None))
    ).scalars().first()
    if existing is not None:
        raise UserError(f"Employee ID {employee} already exists.")

    user = User(employee_id=employee, name_en=name, role=role, group_id=group_id or None)
    user.set_password(DEFAULT_PASSWORD)
    user.must_change_password = True
    db.session.add(user)
    db.session.flush()
    record("user.created", entity_type="user", entity_id=user.id,
           detail={"employee_id": employee, "role": role, "group_id": group_id}, actor=actor)
    return user


def update_user(
    user: User,
    *,
    name_en: str | None = None,
    role: str | None = None,
    group_id: Any = UNSET,
    is_active: bool | None = None,
    actor: User | None = None,
) -> User:
    changes: dict[str, Any] = {}
    if name_en is not None:
        clean = name_en.strip()
        if not clean:
            raise UserError("English name is required.")
        if clean != user.name_en:
            changes["name_en"] = {"old": user.name_en, "new": clean}
            user.name_en = clean
    if role is not None and role in Role.ALL and role != user.role:
        if role == Role.ADMIN:
            user.group_id = None
            changes["group_id"] = {"old": user.group_id, "new": None}
        changes["role"] = {"old": user.role, "new": role}
        user.role = role
        user.bump_token_version()
        record("user.role_changed", entity_type="user", entity_id=user.id,
               detail=changes["role"], actor=actor)
    if group_id is not UNSET and group_id != user.group_id:
        changes["group_id"] = {"old": user.group_id, "new": group_id}
        user.group_id = group_id
        record("user.group_changed", entity_type="user", entity_id=user.id,
               detail=changes["group_id"], actor=actor)
    if is_active is not None and bool(is_active) != user.is_active:
        changes["is_active"] = {"old": user.is_active, "new": bool(is_active)}
        user.is_active = bool(is_active)
        user.bump_token_version()
    if changes:
        record("user.updated", entity_type="user", entity_id=user.id, detail=changes, actor=actor)
    return user


def reset_password(user: User, *, actor: User | None = None) -> str:
    user.set_password(DEFAULT_PASSWORD)
    user.must_change_password = True
    user.bump_token_version()
    record("user.password_reset", entity_type="user", entity_id=user.id, actor=actor)
    return DEFAULT_PASSWORD


def history_counts(user: User) -> dict[str, int]:
    assignments = int(db.session.execute(
        db.select(db.func.count(Assignment.id)).where(Assignment.assignee_id == user.id)
    ).scalar_one())
    tasks = int(db.session.execute(
        db.select(db.func.count(db.distinct(Assignment.task_id))).where(Assignment.assignee_id == user.id)
    ).scalar_one())
    return {"assignments": assignments, "tasks": tasks}


def delete_blockers(actor: User | None, target: User) -> list[str]:
    blockers: list[str] = []
    if actor is not None and actor.id == target.id:
        blockers.append("You cannot delete your own account.")
    if target.role == Role.ADMIN and not target.is_deleted and active_admin_count() <= 1:
        blockers.append("At least one administrator must remain.")
    return blockers


def reassign_candidates(user: User) -> list[User]:
    """Active, non-deleted members of the same group (excluding the user)."""
    conditions = [User.id != user.id, User.deleted_at.is_(None), User.is_active.is_(True)]
    conditions.append(User.group_id == user.group_id if user.group_id else db.false())
    stmt = db.select(User).where(*conditions).order_by(User.name_en)
    return list(db.session.execute(stmt).scalars())


def _unfinished_assignments(user: User) -> list[Assignment]:
    stmt = db.select(Assignment).where(
        Assignment.assignee_id == user.id, Assignment.status != CaseStatus.COMPLETED
    )
    return list(db.session.execute(stmt).scalars())


def soft_delete_user(
    user: User,
    *,
    unfinished: str = UNFINISHED_UNASSIGN,
    reassign_to: User | None = None,
    actor: User | None = None,
) -> dict[str, int]:
    blockers = delete_blockers(actor, user)
    if blockers:
        raise UserError(" ".join(blockers))
    if user.is_deleted:
        raise UserError("That user is already deleted.")

    unfinished_rows = _unfinished_assignments(user)
    if unfinished == UNFINISHED_REASSIGN:
        if reassign_to is None:
            raise UserError("Choose a user to receive the unfinished cases.")
        if reassign_to.id == user.id:
            raise UserError("Unfinished cases cannot be reassigned to the same user.")
        for assignment in unfinished_rows:
            assignment.assignee_id = reassign_to.id
            assignment.assigned_mode = AssignedMode.MANUAL
        record("assignment.reassigned_bulk", entity_type="user", entity_id=user.id,
               detail={"to": reassign_to.id, "count": len(unfinished_rows)}, actor=actor)
    else:
        for assignment in unfinished_rows:
            db.session.delete(assignment)
        record("assignment.unassigned_bulk", entity_type="user", entity_id=user.id,
               detail={"count": len(unfinished_rows)}, actor=actor)

    for group in db.session.execute(db.select(Group).where(Group.dri_id == user.id)).scalars():
        group.dri_id = None
        record("group.dri_cleared", entity_type="group", entity_id=group.id,
               detail={"previous_dri_id": user.id}, actor=actor)

    user.soft_delete()
    record("user.soft_deleted", entity_type="user", entity_id=user.id,
           detail={"unfinished_policy": unfinished, "affected": len(unfinished_rows)}, actor=actor)
    return {"affected": len(unfinished_rows)}


def restore_user(user: User, *, actor: User | None = None) -> None:
    if not user.is_deleted:
        raise UserError("That user is not deleted.")
    user.restore()
    record("user.restored", entity_type="user", entity_id=user.id, actor=actor)
