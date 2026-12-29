"""Admin console: users, groups, audit log, system/SQLite status."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from ..db import db, sqlite_status
from ..models import AuditLog, Group, PlanItem, TestCase, TestPlan, User
from ..security import DEFAULT_PASSWORD, ROLE_ADMIN, ROLE_LABELS, ROLES, password_problem
from ..services.audit import record
from ..services.stats import plan_summary

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.before_request
@login_required
def _guard():
    if current_user.role != ROLE_ADMIN:
        abort(403)


@admin_bp.route("/")
def index():
    return render_template(
        "admin/home.html",
        totals={
            "users": db.session.execute(select(func.count(User.id))).scalar_one(),
            "active": db.session.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one(),
            "groups": db.session.execute(select(func.count(Group.id))).scalar_one(),
            "cases": db.session.execute(select(func.count(TestCase.id))).scalar_one(),
            "plans": db.session.execute(select(func.count(TestPlan.id))).scalar_one(),
            "items": db.session.execute(select(func.count(PlanItem.id))).scalar_one(),
            "executed": db.session.execute(
                select(func.count(PlanItem.id)).where(PlanItem.result.isnot(None))
            ).scalar_one(),
        },
        sqlite=sqlite_status(),
    )


# --- users ------------------------------------------------------------------


@admin_bp.route("/users")
def users():
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 20
    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    state = (request.args.get("state") or "active").strip()

    stmt = select(User)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(User.employee_id.ilike(like), User.name.ilike(like)))
    if role in ROLES:
        stmt = stmt.where(User.role == role)
    if state == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif state == "disabled":
        stmt = stmt.where(User.is_active.is_(False))
    if state != "all":
        pass

    total = db.session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.session.execute(
            stmt.order_by(User.name).limit(per_page).offset((page - 1) * per_page)
        )
        .scalars()
        .all()
    )
    groups = db.session.execute(select(Group).order_by(Group.name)).scalars().all()
    return render_template(
        "admin/users.html",
        users=rows,
        groups=groups,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        q=q,
        role=role,
        state=state,
        roles=ROLES,
        role_labels=ROLE_LABELS,
        default_password=DEFAULT_PASSWORD,
        endpoint="admin.users",
    )


@admin_bp.route("/users/new", methods=["GET", "POST"])
def user_new():
    groups = db.session.execute(select(Group).order_by(Group.name)).scalars().all()
    if request.method == "POST":
        employee_id = (request.form.get("employee_id") or "").strip()[:32]
        name = (request.form.get("name") or "").strip()[:64]
        role = request.form.get("role") or "member"
        group_id = request.form.get("group_id", type=int) or None
        password = request.form.get("password") or DEFAULT_PASSWORD

        errors = []
        if not employee_id:
            errors.append("Employee ID is required.")
        if not name:
            errors.append("Name is required.")
        if role not in ROLES:
            errors.append("Unknown role.")
        if (problem := password_problem(password)):
            errors.append(problem)
        if employee_id and db.session.execute(
            select(User.id).where(User.employee_id == employee_id)
        ).first():
            errors.append(f"Employee ID {employee_id} already exists.")
        if errors:
            for message in errors:
                flash(message, "danger")
            return render_template("admin/user_form.html", user=None, groups=groups, form=request.form), 400

        user = User(employee_id=employee_id, name=name, role=role, group_id=group_id)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        record("user.create", target=user.employee_id, detail=f"role={role}", ip=request.remote_addr)
        db.session.commit()
        flash(f"Created {user.display_name}.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", user=None, groups=groups, form={})


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
def user_edit(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    groups = db.session.execute(select(Group).order_by(Group.name)).scalars().all()
    if request.method == "POST":
        user.name = (request.form.get("name") or user.name).strip()[:64]
        role = request.form.get("role") or user.role
        if role not in ROLES:
            flash("Unknown role.", "danger")
            return render_template("admin/user_form.html", user=user, groups=groups, form=request.form), 400
        user.role = role
        user.group_id = request.form.get("group_id", type=int) or None
        record(
            "user.update",
            target=user.employee_id,
            detail=f"role={role} group={user.group_id}",
            ip=request.remote_addr,
        )
        db.session.commit()
        flash(f"Updated {user.display_name}.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", user=user, groups=groups, form={})


@admin_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
def user_toggle(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot disable your own account.", "danger")
        return redirect(url_for("admin.users"))
    user.is_active = not user.is_active
    record(
        "user.toggle",
        target=user.employee_id,
        detail=f"active={user.is_active}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(f"{'Enabled' if user.is_active else 'Disabled'} {user.display_name}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/reset-password", methods=["POST"])
def user_reset_password(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    user.set_password(DEFAULT_PASSWORD)
    record("user.reset_password", target=user.employee_id, ip=request.remote_addr)
    db.session.commit()
    flash(f"Password for {user.display_name} reset to the default.", "warning")
    return redirect(url_for("admin.users"))


# --- groups -----------------------------------------------------------------


@admin_bp.route("/groups", methods=["GET", "POST"])
def groups():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()[:64]
        description = (request.form.get("description") or "").strip()
        lead_id = request.form.get("lead_id", type=int) or None
        if not name:
            flash("Group name is required.", "danger")
        elif db.session.execute(select(Group.id).where(Group.name == name)).first():
            flash(f"Group {name} already exists.", "danger")
        else:
            group = Group(name=name, description=description or None, lead_id=lead_id)
            db.session.add(group)
            db.session.flush()
            record("group.create", target=group.name, ip=request.remote_addr)
            db.session.commit()
            flash(f"Created group {group.name}.", "success")
        return redirect(url_for("admin.groups"))

    rows = db.session.execute(select(Group).order_by(Group.name)).scalars().all()
    leads = db.session.execute(
        select(User).where(User.is_active.is_(True)).order_by(User.name)
    ).scalars().all()
    counts = dict(
        db.session.execute(select(User.group_id, func.count(User.id)).group_by(User.group_id)).all()
    )
    return render_template("admin/groups.html", groups=rows, leads=leads, counts=counts)


@admin_bp.route("/groups/<int:group_id>/edit", methods=["POST"])
def group_edit(group_id: int):
    group = db.session.get(Group, group_id)
    if group is None:
        abort(404)
    group.name = (request.form.get("name") or group.name).strip()[:64]
    group.description = (request.form.get("description") or "").strip() or None
    group.lead_id = request.form.get("lead_id", type=int) or None
    record("group.update", target=group.name, ip=request.remote_addr)
    db.session.commit()
    flash("Group updated.", "success")
    return redirect(url_for("admin.groups"))


# --- audit log --------------------------------------------------------------


@admin_bp.route("/audit")
def audit():
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 50
    action = (request.args.get("action") or "").strip()
    actor = (request.args.get("actor") or "").strip()

    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor:
        stmt = stmt.where(AuditLog.actor_name.ilike(f"%{actor}%"))
    total = db.session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.session.execute(
            stmt.order_by(AuditLog.id.desc()).limit(per_page).offset((page - 1) * per_page)
        )
        .scalars()
        .all()
    )
    actions = [a for (a,) in db.session.execute(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()]
    return render_template(
        "admin/audit.html",
        logs=rows,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        action=action,
        actor=actor,
        actions=actions,
        endpoint="admin.audit",
    )


@admin_bp.route("/system")
def system():
    return render_template("admin/system.html", sqlite=sqlite_status(), plans=_plan_health())


def _plan_health() -> list[dict]:
    out = []
    for plan in db.session.execute(select(TestPlan).order_by(TestPlan.id.desc()).limit(10)).scalars():
        summary = plan_summary(plan.id)
        out.append({"plan": plan, **summary})
    return out
