"""Test plans (rounds): CRUD, case snapshot, assignment, dashboard, export."""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    after_this_request,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from ..db import db
from ..models import (
    PLAN_DRAFT,
    PLAN_IN_PROGRESS,
    PLAN_STATUSES,
    PlanItem,
    Tag,
    TestCase,
    TestPlan,
)
from ..security import ROLE_ADMIN, ROLE_LEAD
from ..services import assigner, exporter, importer, plans as plan_service, stats
from ..services.access import (
    can_manage_plan,
    can_view_plan,
    get_plan_or_404,
    group_members,
    require_plan_manager,
)
from ..services.audit import record
from ..timeutil import local_today

plans_bp = Blueprint("plans", __name__, url_prefix="/plans")


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


_add_cases_to_plan = plan_service.add_cases_to_plan


@plans_bp.route("/")
@login_required
def index():
    status = (request.args.get("status") or "").strip()
    if current_user.role == ROLE_ADMIN:
        stmt = select(TestPlan)
    else:
        stmt = select(TestPlan).where(TestPlan.group_id == current_user.group_id)
    if status in PLAN_STATUSES:
        stmt = stmt.where(TestPlan.status == status)
    tag_id = request.args.get("tag", type=int)
    if tag_id:
        stmt = stmt.where(TestPlan.tags.any(Tag.id == tag_id))
    plans = db.session.execute(stmt.order_by(TestPlan.created_at.desc())).scalars().unique().all()
    rows = stats.plans_overview(None if current_user.role == ROLE_ADMIN else [current_user.group_id])
    by_id = {row["plan"].id: row for row in rows}
    return render_template(
        "plans/list.html",
        plans=plans,
        by_id=by_id,
        status=status,
        statuses=PLAN_STATUSES,
        tag_id=tag_id or 0,
        all_tags=list(db.session.execute(select(Tag).order_by(Tag.name)).scalars()),
        today=local_today(),
    )


@plans_bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if current_user.role not in (ROLE_ADMIN, ROLE_LEAD):
        abort(403)
    from ..models import Group

    groups = db.session.execute(select(Group).order_by(Group.name)).scalars().all()
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        group_id = request.form.get("group_id", type=int)
        due = _parse_date(request.form.get("due_date"))
        notes = (request.form.get("notes") or "").strip()
        errors = []
        if not title:
            errors.append("Title is required.")
        if not group_id:
            errors.append("Choose a test group.")
        if current_user.role == ROLE_LEAD and group_id != current_user.group_id:
            errors.append("You can only create plans for your own group.")
        if request.form.get("due_date") and due is None:
            errors.append("Due date must be YYYY-MM-DD.")
        if errors:
            for message in errors:
                flash(message, "danger")
            return render_template("plans/form.html", plan=None, groups=groups), 400

        plan = TestPlan(
            title=title[:128],
            group_id=group_id,
            due_date=due,
            notes=notes or None,
            status=PLAN_DRAFT,
            created_by=current_user.id,
        )
        db.session.add(plan)
        db.session.flush()
        record("plan.create", target=f"plan:{plan.id}", detail=plan.title, ip=request.remote_addr)
        db.session.commit()
        flash("Plan created. Add cases next.", "success")
        return redirect(url_for("plans.detail", plan_id=plan.id))
    return render_template("plans/form.html", plan=None, groups=groups)


@plans_bp.route("/<int:plan_id>")
@login_required
def detail(plan_id: int):
    plan = get_plan_or_404(plan_id)
    if not can_view_plan(current_user, plan):
        abort(403)

    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 25
    result = (request.args.get("result") or "").strip()
    assignee = request.args.get("assignee", type=int)
    q = (request.args.get("q") or "").strip()

    stmt = (
        select(PlanItem)
        .where(PlanItem.plan_id == plan.id)
    )
    if result == "pending":
        stmt = stmt.where(PlanItem.result.is_(None))
    elif result in ("pass", "fail", "blocked", "na"):
        stmt = stmt.where(PlanItem.result == result)
    if assignee == -1:
        stmt = stmt.where(PlanItem.assignee_id.is_(None))
    elif assignee:
        stmt = stmt.where(PlanItem.assignee_id == assignee)
    if q:
        like = f"%{q}%"
        stmt = stmt.join(TestCase, TestCase.id == PlanItem.case_id).where(
            or_(TestCase.code.ilike(like), TestCase.unit.ilike(like), TestCase.steps.ilike(like),
                TestCase.category.ilike(like), TestCase.usb_port.ilike(like))
        )

    total = db.session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.session.execute(stmt.order_by(PlanItem.id).limit(per_page).offset((page - 1) * per_page))
        .scalars()
        .unique()
        .all()
    )
    summary = stats.plan_summary(plan.id)
    members = group_members(plan.group_id)
    categories = [
        c
        for (c,) in db.session.execute(
            select(TestCase.category).where(TestCase.category != "").distinct().order_by(TestCase.category)
        ).all()
    ]
    return render_template(
        "plans/detail.html",
        plan=plan,
        items=items,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        per_page=per_page,
        summary=summary,
        members=members,
        categories=categories,
        can_manage=can_manage_plan(current_user, plan),
        filters={"result": result, "assignee": assignee or 0, "q": q},
        endpoint="plans.detail",
        plan_id=plan.id,
        today=local_today(),
        strategies=assigner.STRATEGIES,
        case_count=db.session.execute(select(func.count(TestCase.id))).scalar_one(),
        all_tags=list(db.session.execute(select(Tag).order_by(Tag.name)).scalars()),
    )


@plans_bp.route("/<int:plan_id>/status", methods=["POST"])
@login_required
def set_status(plan_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)
    status = request.form.get("status")
    if status not in PLAN_STATUSES:
        abort(400)
    plan.status = status
    record("plan.status", target=f"plan:{plan.id}", detail=status, ip=request.remote_addr)
    db.session.commit()
    flash(f"Plan status set to {status.replace('_', ' ')}.", "success")
    return redirect(url_for("plans.detail", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/cases", methods=["POST"])
@login_required
def add_cases(plan_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)

    mode = request.form.get("mode", "all")
    stmt = select(TestCase.id).where(TestCase.is_archived.is_(False))
    if mode == "category":
        category = (request.form.get("category") or "").strip()
        if not category:
            flash("Pick a category first.", "warning")
            return redirect(url_for("plans.detail", plan_id=plan.id))
        stmt = stmt.where(TestCase.category == category)
    elif mode == "query":
        q = (request.form.get("q") or "").strip()
        like = f"%{q}%"
        stmt = stmt.where(
            or_(TestCase.code.ilike(like), TestCase.unit.ilike(like), TestCase.steps.ilike(like))
        )
    elif mode == "ids":
        ids = [int(v) for v in request.form.getlist("case_ids") if v.isdigit()]
        stmt = stmt.where(TestCase.id.in_(ids)) if ids else stmt.where(False)

    case_ids = [int(cid) for (cid,) in db.session.execute(stmt).all()]
    added = _add_cases_to_plan(plan.id, case_ids)
    if added:
        plan.status = PLAN_IN_PROGRESS if plan.status == PLAN_DRAFT else plan.status
    record("plan.add_cases", target=f"plan:{plan.id}", detail=f"mode={mode} added={added}", ip=request.remote_addr)
    db.session.commit()
    flash(f"Added {added} case(s) to the plan.", "success" if added else "info")
    return redirect(url_for("plans.detail", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/import", methods=["POST"])
@login_required
def import_into_plan(plan_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        flash("Choose a .csv or .xlsx file first.", "warning")
        return redirect(url_for("plans.detail", plan_id=plan.id))

    try:
        parsed = importer.parse_upload(upload.filename, upload.read())
    except importer.ImportError_ as exc:
        flash(str(exc), "danger")
        return redirect(url_for("plans.detail", plan_id=plan.id))

    if parsed.errors:
        flash(f"Import aborted: {len(parsed.errors)} row(s) invalid.", "danger")
        return redirect(url_for("plans.import_errors", plan_id=plan.id))

    outcome = importer.create_cases(parsed.rows, current_user.id, upload.filename)
    added = _add_cases_to_plan(plan.id, [c.id for c in outcome.created])
    record(
        "plan.import",
        target=f"plan:{plan.id}",
        detail=f"file={upload.filename} created={len(outcome.created)} added={added}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(f"Imported {len(outcome.created)} case(s) and added {added} to this plan.", "success")
    return redirect(url_for("plans.detail", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/import-errors")
@login_required
def import_errors(plan_id: int):
    get_plan_or_404(plan_id)
    flash("Re-upload the corrected file from the plan page.", "info")
    return redirect(url_for("plans.detail", plan_id=plan_id))


@plans_bp.route("/<int:plan_id>/assign", methods=["POST"])
@login_required
def auto_assign(plan_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)

    member_ids = [int(v) for v in request.form.getlist("member_ids") if v.isdigit()]
    strategy = request.form.get("strategy", assigner.STRATEGY_BALANCED)
    only_unassigned = request.form.get("only_unassigned") == "1"
    try:
        outcome = assigner.auto_assign(plan.id, member_ids, strategy=strategy, only_unassigned=only_unassigned)
    except assigner.AssignError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("plans.detail", plan_id=plan.id))

    record(
        "plan.assign",
        target=f"plan:{plan.id}",
        detail=f"strategy={strategy} assigned={outcome.assigned}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(outcome.message, "success")
    return redirect(url_for("plans.dashboard", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/items/<int:item_id>/assign", methods=["POST"])
@login_required
def assign_item(plan_id: int, item_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)
    item = db.session.get(PlanItem, item_id)
    if item is None or item.plan_id != plan.id:
        abort(404)
    raw = request.form.get("assignee_id") or ""
    user_id = int(raw) if raw.isdigit() else None
    try:
        assigner.set_assignee(item.id, user_id)
    except assigner.AssignError as exc:
        flash(str(exc), "danger")
        return redirect(request.referrer or url_for("plans.detail", plan_id=plan.id))
    record(
        "item.assign",
        target=f"item:{item.id}",
        detail=f"assignee={user_id}",
        ip=request.remote_addr,
    )
    db.session.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        return {"ok": True, "item_id": item.id, "assignee_id": user_id, "version": item.version}
    return redirect(request.referrer or url_for("plans.detail", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/tags", methods=["POST"])
@login_required
def set_tags(plan_id: int):
    plan = get_plan_or_404(plan_id)
    require_plan_manager(current_user, plan)
    tag_ids = [int(v) for v in request.form.getlist("tag_ids") if v.isdigit()]
    tags = list(db.session.execute(select(Tag).where(Tag.id.in_(tag_ids))).scalars()) if tag_ids else []
    plan.tags = tags
    record(
        "plan.tags",
        target=f"plan:{plan.id}",
        detail=",".join(t.name for t in tags),
        ip=request.remote_addr,
    )
    db.session.commit()
    flash("Tags updated.", "success")
    return redirect(url_for("plans.detail", plan_id=plan.id))


@plans_bp.route("/<int:plan_id>/dashboard")
@login_required
def dashboard(plan_id: int):
    plan = get_plan_or_404(plan_id)
    if not can_view_plan(current_user, plan):
        abort(403)
    return render_template(
        "plans/dashboard.html",
        plan=plan,
        summary=stats.plan_summary(plan.id),
        rows=stats.member_rows(plan.id, include_unassigned_pool=can_manage_plan(current_user, plan)),
        can_manage=can_manage_plan(current_user, plan),
        today=local_today(),
    )


@plans_bp.route("/<int:plan_id>/export.<fmt>")
@login_required
def export(plan_id: int, fmt: str):
    """Download the full report for one plan as .numbers, .xlsx or .csv."""
    plan = get_plan_or_404(plan_id)
    if not can_view_plan(current_user, plan):
        abort(403)
    if fmt not in exporter.FORMATS:
        abort(404)

    try:
        if fmt == "numbers":
            path, filename = exporter.export_numbers(plan.id)

            @after_this_request
            def _cleanup(response):
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:  # pragma: no cover
                    current_app.logger.warning("could not remove temp report %s", path)
                return response

            record(
                "plan.export",
                target=f"plan:{plan.id}",
                detail=f"fmt=numbers file={filename}",
                ip=request.remote_addr,
            )
            db.session.commit()
            return send_file(
                path,
                mimetype="application/x-iwork-numbers-sffnumbers",
                as_attachment=True,
                download_name=filename,
            )

        payload, filename = exporter.FORMATS[fmt](plan.id)
    except exporter.ReportError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("plans.detail", plan_id=plan.id))

    record(
        "plan.export",
        target=f"plan:{plan.id}",
        detail=f"fmt={fmt} file={filename}",
        ip=request.remote_addr,
    )
    db.session.commit()
    mime = "text/csv; charset=utf-8" if fmt == "csv" else (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return send_file(io.BytesIO(payload), mimetype=mime, as_attachment=True, download_name=filename)
