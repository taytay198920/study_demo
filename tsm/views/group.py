"""Group member management for test leads (and admins).

A lead manages only their own group: add engineers from the unassigned pool,
move someone out (their recorded results are kept), and promote/demote the lead.
"""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import case as sa_case
from sqlalchemy import func, select

from ..db import db
from ..models import Group, PlanItem, User
from ..security import ROLE_ADMIN, ROLE_LEAD
from ..services.access import can_manage_group
from ..services.audit import record

group_bp = Blueprint("group", __name__, url_prefix="/group")


def _target_group_id() -> int | None:
    """Admins may pick a group via ?group_id=; leads are pinned to their own."""
    requested = request.args.get("group_id", type=int) or request.form.get("group_id", type=int)
    if current_user.role == ROLE_ADMIN and requested:
        return requested
    return current_user.group_id


@group_bp.route("/")
@login_required
def index():
    if current_user.role not in (ROLE_ADMIN, ROLE_LEAD):
        abort(403)
    group_id = _target_group_id()
    group = db.session.get(Group, group_id) if group_id else None
    if group is None or not can_manage_group(current_user, group.id):
        if current_user.role == ROLE_LEAD:
            abort(403)
        return render_template("group/index.html", group=None, members=[], pool=[], all_groups=_all_groups(), workload={})

    members = list(
        db.session.execute(
            select(User).where(User.group_id == group.id).order_by(User.role.desc(), User.name)
        ).scalars()
    )
    pool = list(
        db.session.execute(
            select(User).where(User.is_active.is_(True), User.group_id.is_(None)).order_by(User.name)
        ).scalars()
    )
    return render_template(
        "group/index.html",
        group=group,
        members=members,
        pool=pool,
        all_groups=_all_groups(),
        workload=_workload([m.id for m in members]),
    )


def _all_groups() -> list[Group]:
    if current_user.role != ROLE_ADMIN:
        return []
    return list(db.session.execute(select(Group).order_by(Group.name)).scalars())


def _workload(user_ids: list[int]) -> dict[int, dict[str, int]]:
    """Open vs done case counts per member, in one grouped query."""
    if not user_ids:
        return {}
    rows = db.session.execute(
        select(
            PlanItem.assignee_id,
            func.count(PlanItem.id),
            func.sum(sa_case((PlanItem.result.isnot(None), 1), else_=0)),
        )
        .where(PlanItem.assignee_id.in_(user_ids))
        .group_by(PlanItem.assignee_id)
    ).all()
    return {int(r[0]): {"total": int(r[1] or 0), "done": int(r[2] or 0)} for r in rows}


@group_bp.route("/members/add", methods=["POST"])
@login_required
def add_member():
    group_id = _target_group_id()
    group = db.session.get(Group, group_id) if group_id else None
    if group is None or not can_manage_group(current_user, group.id):
        abort(403)

    user = db.session.get(User, request.form.get("user_id", type=int) or 0)
    if user is None or not user.is_active:
        flash("That account does not exist or is disabled.", "danger")
        return redirect(url_for("group.index"))
    if user.group_id == group.id:
        flash(f"{user.name} is already in {group.name}.", "info")
        return redirect(url_for("group.index"))
    if user.role == ROLE_ADMIN:
        flash("Administrators are not group members.", "danger")
        return redirect(url_for("group.index"))

    previous_group = user.group_id
    user.group_id = group.id
    record(
        "group.member.add",
        target=user.employee_id,
        detail=f"group={group.name} from_group={previous_group}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(f"Added {user.display_name} to {group.name}.", "success")
    return redirect(url_for("group.index"))


@group_bp.route("/members/<int:user_id>/remove", methods=["POST"])
@login_required
def remove_member(user_id: int):
    group_id = _target_group_id()
    group = db.session.get(Group, group_id) if group_id else None
    if group is None or not can_manage_group(current_user, group.id):
        abort(403)

    user = db.session.get(User, user_id)
    if user is None or user.group_id != group.id:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot remove yourself from your own group.", "danger")
        return redirect(url_for("group.index"))

    open_items = db.session.execute(
        select(func.count(PlanItem.id)).where(
            PlanItem.assignee_id == user.id, PlanItem.result.is_(None)
        )
    ).scalar_one()

    user.group_id = None  # -> the unassigned pool; recorded results are kept
    if group.lead_id == user.id:
        group.lead_id = None
    record(
        "group.member.remove",
        target=user.employee_id,
        detail=f"group={group.name} open_items={open_items}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(
        f"Moved {user.display_name} to the unassigned pool ({open_items} open case(s) still assigned to them).",
        "warning",
    )
    return redirect(url_for("group.index"))
