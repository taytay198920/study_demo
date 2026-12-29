"""Result execution: "My work" page plus the JSON endpoint 200 users hammer.

Concurrency contract for `POST /api/items/<id>/result`
------------------------------------------------------
* one SELECT (indexed PK) for authorisation + current version
* one single-row UPDATE guarded by `version` (optimistic lock)
* one COMMIT -- the SQLite write lock is held for well under a millisecond
* `busy_timeout` absorbs writer/writer races; `with_write_retry` covers the
  pathological case of a long-running import holding the lock
"""

from __future__ import annotations

from dataclasses import dataclass

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from ..db import db, with_write_retry, write_section
from ..models import RESULTS, PlanItem, ResultLog, TestPlan, User
from ..services import stats
from ..services.access import can_manage_plan, can_view_plan
from ..services.audit import record
from ..timeutil import fmt_dt, local_today, utcnow

execute_bp = Blueprint("execute", __name__)


class NotFound_(LookupError):
    pass


class Conflict_(RuntimeError):
    def __init__(self, current_version: int | None):
        super().__init__("stale version")
        self.current_version = current_version


class Permission_(PermissionError):
    pass


@dataclass
class SubmitResult:
    item_id: int
    result: str | None
    notes: str | None
    version: int
    executed_at: str


def _authorise(user: User, item_row) -> None:
    """item_row: (id, assignee_id, version, plan_id, group_id)"""
    is_assignee = item_row.assignee_id is not None and item_row.assignee_id == user.id
    if is_assignee:
        return
    if user.role == "admin":
        return
    if user.role == "lead" and item_row.group_id == user.group_id:
        return
    raise Permission_()


@with_write_retry
def _submit(
    actor: User,
    item_id: int,
    result: str | None,
    notes: str | None,
    expected_version: int | None,
    ip: str | None,
    source: str = "api",
) -> SubmitResult:
    with write_section():
        return _submit_locked(actor, item_id, result, notes, expected_version, ip, source)


def _submit_locked(
    actor: User,
    item_id: int,
    result: str | None,
    notes: str | None,
    expected_version: int | None,
    ip: str | None,
    source: str = "api",
) -> SubmitResult:
    """Read-modify-write for one row; runs inside the process write section."""
    row = db.session.execute(
        select(
            PlanItem.id,
            PlanItem.assignee_id,
            PlanItem.version,
            PlanItem.plan_id,
            PlanItem.result,
            TestPlan.group_id,
            TestPlan.status,  # carried along so no extra round-trip is needed
        )
        .join(TestPlan, TestPlan.id == PlanItem.plan_id)
        .where(PlanItem.id == item_id)
    ).first()
    if row is None:
        raise NotFound_()

    _authorise(actor, row)

    # The version predicate is only applied when the client sent a version: the
    # UI always does (stale form -> 409 -> reload). Without one the caller asks
    # for "last write wins" (scripts, bulk corrections, the HTML fallback form).
    if expected_version is not None:
        if int(expected_version) != int(row.version):
            raise Conflict_(int(row.version))
        conditions = [PlanItem.id == item_id, PlanItem.version == int(row.version)]
    else:
        conditions = [PlanItem.id == item_id]

    executed_at = utcnow() if result else None
    res = db.session.execute(
        update(PlanItem)
        .where(*conditions)
        .values(
            result=result,
            notes=notes,
            executed_at=executed_at,
            updated_at=executed_at or utcnow(),
            version=PlanItem.version + 1,
        )
    )
    if res.rowcount != 1:  # lost the race against another writer
        raise Conflict_(None)

    db.session.add(
        ResultLog(
            item_id=item_id,
            plan_id=row.plan_id,
            actor_id=actor.id,
            actor_name=actor.name,
            result=result,
            previous_result=row.result,
            notes=notes,
            source=source,
        )
    )

    if row.assignee_id != actor.id:
        record(
            "item.result.proxy",
            target=f"item:{item_id}",
            detail=f"result={result} by={actor.employee_id}",
            ip=ip,
        )

    if row.status == "draft":  # first result flips the plan to in_progress
        db.session.execute(
            update(TestPlan).where(TestPlan.id == row.plan_id).values(status="in_progress")
        )

    db.session.commit()
    return SubmitResult(item_id, result, notes, int(row.version) + 1, fmt_dt(executed_at))


def _validate_payload(raw_result, raw_notes) -> tuple[str | None, str | None, str | None]:
    result = (raw_result or "").strip().lower() or None
    notes = (raw_notes or "").strip() or None
    if result is not None and result not in RESULTS:
        return None, None, f"Unknown result {raw_result!r}. Use one of: {', '.join(RESULTS)}."
    if result == "fail" and not notes:
        return None, None, "A Fail result requires notes describing the failure."
    if notes and len(notes) > 5000:
        return None, None, "Notes are too long (max 5000 characters)."
    return result, notes, None


@execute_bp.post("/api/items/<int:item_id>/result")
@login_required
def api_submit_result(item_id: int):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="Expected a JSON body."), 400

    result, notes, error = _validate_payload(payload.get("result"), payload.get("notes"))
    if error:
        return jsonify(ok=False, error=error), 400

    expected_version = payload.get("version")
    if expected_version is not None and not str(expected_version).isdigit():
        return jsonify(ok=False, error="version must be an integer."), 400

    try:
        submitted = _submit(
            current_user._get_current_object(),
            item_id,
            result,
            notes,
            int(expected_version) if expected_version is not None else None,
            request.remote_addr,
        )
    except NotFound_:
        return jsonify(ok=False, error="Item not found."), 404
    except Permission_:
        return jsonify(ok=False, error="This case is not assigned to you."), 403
    except Conflict_ as exc:
        return (
            jsonify(
                ok=False,
                error="Someone else saved this case first. Reload to see the latest value.",
                current_version=exc.current_version,
            ),
            409,
        )

    return jsonify(
        ok=True,
        item_id=submitted.item_id,
        result=submitted.result,
        notes=submitted.notes,
        version=submitted.version,
        executed_at=submitted.executed_at,
        summary=stats.my_summary(current_user.id),
    )


@execute_bp.route("/my-work")
@login_required
def my_work():
    plan_id = request.args.get("plan_id", type=int)
    state = (request.args.get("state") or "pending").strip()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 25

    stmt = select(PlanItem).where(PlanItem.assignee_id == current_user.id)
    if plan_id:
        stmt = stmt.where(PlanItem.plan_id == plan_id)
    if state == "all":
        pass
    elif state in RESULTS:
        stmt = stmt.where(PlanItem.result == state)
    else:  # default: still pending
        stmt = stmt.where(PlanItem.result.is_(None))

    total = db.session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.session.execute(
            stmt.options(selectinload(PlanItem.case), selectinload(PlanItem.plan))
            .order_by(PlanItem.plan_id, PlanItem.id)
            .limit(per_page)
            .offset((page - 1) * per_page)
        )
        .scalars()
        .unique()
        .all()
    )
    my_plans = db.session.execute(
        select(TestPlan)
        .join(PlanItem, PlanItem.plan_id == TestPlan.id)
        .where(PlanItem.assignee_id == current_user.id)
        .group_by(TestPlan.id)
        .order_by(TestPlan.created_at.desc())
    ).scalars().all()

    return render_template(
        "execute/my_work.html",
        items=items,
        my_plans=my_plans,
        summary=stats.my_summary(current_user.id),
        results=RESULTS,
        state=state if state in ("pending", "all", *RESULTS) else "pending",
        plan_id=plan_id or 0,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        per_page=per_page,
        endpoint="execute.my_work",
        today=local_today(),
    )


@execute_bp.route("/items/<int:item_id>")
@login_required
def item_detail(item_id: int):
    """One case: full steps, result form and the complete edit history."""
    item = db.session.get(PlanItem, item_id)
    if item is None:
        abort(404)
    plan = db.session.get(TestPlan, item.plan_id)
    if plan is None or not can_view_plan(current_user, plan):
        abort(403)

    history = db.session.execute(
        select(ResultLog)
        .where(ResultLog.item_id == item.id)
        .order_by(ResultLog.id.desc())
        .limit(200)
    ).scalars().all()

    can_edit = item.assignee_id == current_user.id or can_manage_plan(current_user, plan)
    return render_template(
        "execute/item.html",
        item=item,
        plan=plan,
        history=history,
        results=RESULTS,
        can_edit=can_edit,
        today=local_today(),
    )


@execute_bp.route("/history")
@login_required
def history():
    """Recent result changes: own for members, whole group for leads/admins."""
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 50
    scope = (request.args.get("scope") or "mine").strip()
    result = (request.args.get("result") or "").strip()

    stmt = select(ResultLog)
    if current_user.role == "member" or scope == "mine":
        stmt = stmt.join(PlanItem, PlanItem.id == ResultLog.item_id).where(
            PlanItem.assignee_id == current_user.id
        )
    elif current_user.role == "lead":
        stmt = stmt.join(TestPlan, TestPlan.id == ResultLog.plan_id).where(
            TestPlan.group_id == current_user.group_id
        )
    if result in RESULTS:
        stmt = stmt.where(ResultLog.result == result)

    total = db.session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    logs = (
        db.session.execute(
            stmt.order_by(ResultLog.id.desc()).limit(per_page).offset((page - 1) * per_page)
        )
        .scalars()
        .unique()
        .all()
    )
    return render_template(
        "execute/history.html",
        logs=logs,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        per_page=per_page,
        scope=scope,
        result=result,
        results=RESULTS,
        endpoint="execute.history",
        is_lead=current_user.role in ("lead", "admin"),
    )


@execute_bp.post("/my-work/items/<int:item_id>/result")
@login_required
def submit_result_form(item_id: int):
    result, notes, error = _validate_payload(request.form.get("result"), request.form.get("notes"))
    if error:
        flash(error, "danger")
        return redirect(request.referrer or url_for("execute.my_work"))
    try:
        _submit(
            current_user._get_current_object(),
            item_id,
            result,
            notes,
            None,
            request.remote_addr,
            source="form",
        )
    except NotFound_:
        abort(404)
    except Permission_:
        abort(403)
    except Conflict_:
        flash("That case changed while you were editing it. Reload and try again.", "warning")
    else:
        flash("Result saved.", "success")
    return redirect(request.referrer or url_for("execute.my_work"))
