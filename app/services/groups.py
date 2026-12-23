"""Test group administration (spec §M1)."""

from __future__ import annotations

from app.extensions import db
from app.models import Group, Task, User
from app.services.audit import record
from app.utils.labels import Role


class GroupError(Exception):
    """Message is shown to the user verbatim (English)."""


def list_groups(*, search: str | None = None, page: int = 1, per_page: int = 20):
    stmt = db.select(Group).order_by(Group.name)
    if search and search.strip():
        stmt = stmt.where(Group.name.ilike(f"%{search.strip()}%"))
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def member_count(group: Group) -> int:
    stmt = db.select(db.func.count(User.id)).where(User.group_id == group.id, User.deleted_at.is_(None))
    return int(db.session.execute(stmt).scalar_one())


def task_count(group: Group) -> int:
    stmt = db.select(db.func.count(Task.id)).where(Task.group_id == group.id)
    return int(db.session.execute(stmt).scalar_one())


def _name_taken(name: str, exclude_id: int | None = None) -> bool:
    query = db.select(Group).where(db.func.lower(Group.name) == name.strip().lower())
    if exclude_id is not None:
        query = query.where(Group.id != exclude_id)
    return db.session.execute(query).scalars().first() is not None


def create_group(*, name: str, description: str | None = None, actor: User) -> Group:
    clean = (name or "").strip()
    if not clean:
        raise GroupError("Group name is required.")
    if len(clean) > 64:
        raise GroupError("Group name must be 64 characters or fewer.")
    if _name_taken(clean):
        raise GroupError(f"A group named {clean} already exists.")
    group = Group(name=clean, description=(description or "").strip() or None)
    db.session.add(group)
    db.session.flush()
    record("group.created", entity_type="group", entity_id=group.id, detail={"name": clean}, actor=actor)
    return group


def update_group(group: Group, *, name: str, description: str | None = None, actor: User) -> Group:
    clean = (name or "").strip()
    if not clean:
        raise GroupError("Group name is required.")
    if _name_taken(clean, exclude_id=group.id):
        raise GroupError(f"A group named {clean} already exists.")
    old_name = group.name
    group.name = clean
    group.description = (description or "").strip() or None
    record("group.updated", entity_type="group", entity_id=group.id,
           detail={"name": {"old": old_name, "new": clean}}, actor=actor)
    return group


def deletion_blockers(group: Group) -> list[str]:
    """Spec §M1/D21: any member or any task blocks deletion."""
    blockers: list[str] = []
    members = member_count(group)
    tasks = task_count(group)
    if members:
        blockers.append(f"Move all members to another group first ({members} member(s)).")
    if tasks:
        blockers.append(f"Transfer or delete all tasks first ({tasks} task(s)).")
    return blockers


def delete_group(group: Group, *, actor: User) -> None:
    blockers = deletion_blockers(group)
    if blockers:
        raise GroupError(" ".join(blockers))
    name = group.name
    db.session.delete(group)
    record("group.deleted", entity_type="group", entity_id=group.id, detail={"name": name}, actor=actor)


def dri_candidates(group: Group) -> list[User]:
    """Members of this group plus DRIs that are not serving another group."""
    serving = db.select(Group.dri_id).where(Group.dri_id.is_not(None), Group.id != group.id)
    stmt = (
        db.select(User)
        .where(
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            User.role.in_([Role.DRI, Role.MEMBER]),
            db.or_(
                User.group_id == group.id,
                db.and_(User.role == Role.DRI, User.id.not_in(serving)),
            ),
        )
        .order_by(User.employee_id)
    )
    return list(db.session.execute(stmt).scalars())


def assign_dri(group: Group, *, user: User, actor: User) -> dict:
    """Make `user` the DRI of `group`, promoting or demoting as needed (spec §M1/D20)."""
    if user.role == Role.ADMIN:
        raise GroupError("An administrator cannot be a DRI.")
    if user.is_deleted or not user.is_active:
        raise GroupError("That user is not active.")

    promoted = None
    if user.role == Role.MEMBER:
        user.role = Role.DRI
        promoted = user
        record("user.role_promoted", entity_type="user", entity_id=user.id,
               detail={"group_id": group.id}, actor=actor)
    else:
        serving = db.session.execute(
            db.select(Group).where(Group.dri_id == user.id, Group.id != group.id)
        ).scalars().first()
        if serving is not None:
            raise GroupError(f"{user.name_en} is still the DRI of {serving.name}. Reassign that group first.")

    previous_group_id = user.group_id
    user.group_id = group.id

    demoted: list[User] = []
    if group.dri_id and group.dri_id != user.id:
        old = db.session.get(User, group.dri_id)
        if old is not None:
            old.role = Role.MEMBER
            demoted.append(old)
            record("user.role_demoted", entity_type="user", entity_id=old.id,
                   detail={"group_id": group.id}, actor=actor)

    group.dri_id = user.id
    record("group.dri_assigned", entity_type="group", entity_id=group.id,
           detail={"dri_id": user.id, "previous_group_id": previous_group_id,
                   "promoted": bool(promoted), "demoted": [u.id for u in demoted]}, actor=actor)
    return {"promoted": promoted, "demoted": demoted}
