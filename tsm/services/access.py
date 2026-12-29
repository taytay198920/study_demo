"""Permission helpers shared by the blueprints."""

from __future__ import annotations

from flask import abort

from ..db import db
from ..models import Group, PlanItem, TestPlan, User
from ..security import ROLE_ADMIN, ROLE_LEAD


def can_manage_plan(user: User, plan: TestPlan) -> bool:
    if user.role == ROLE_ADMIN:
        return True
    return user.role == ROLE_LEAD and plan.group_id == user.group_id


def can_manage_group(user: User, group_id: int | None) -> bool:
    if user.role == ROLE_ADMIN:
        return True
    return user.role == ROLE_LEAD and group_id is not None and user.group_id == group_id


def get_plan_or_404(plan_id: int) -> TestPlan:
    plan = db.session.get(TestPlan, plan_id)
    if plan is None:
        abort(404)
    return plan


def get_item_or_404(item_id: int) -> PlanItem:
    item = db.session.get(PlanItem, item_id)
    if item is None:
        abort(404)
    return item


def require_plan_manager(user: User, plan: TestPlan) -> None:
    if not can_manage_plan(user, plan):
        abort(403)


def can_view_plan(user: User, plan: TestPlan) -> bool:
    if can_manage_plan(user, plan):
        return True
    return plan.group_id == user.group_id


def managed_group_ids(user: User) -> list[int]:
    if user.role == ROLE_ADMIN:
        return [int(gid) for (gid,) in db.session.query(Group.id).all()]
    return [user.group_id] if user.group_id else []


def group_members(group_id: int | None) -> list[User]:
    if not group_id:
        return []
    return list(
        db.session.query(User)
        .filter(User.group_id == group_id, User.is_active.is_(True))
        .order_by(User.name)
        .all()
    )
