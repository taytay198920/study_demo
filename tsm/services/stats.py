"""Progress / dashboard aggregation.

Every function issues ONE grouped SQL statement (no ORM loops, no N+1) so a
dashboard render stays cheap even while 200 engineers are writing results.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case as sa_case
from sqlalchemy import func, select

from ..db import db
from ..models import (
    RESULT_BLOCKED,
    RESULT_FAIL,
    RESULT_NA,
    RESULT_PASS,
    PlanItem,
    TestCase,
    User,
)
from ..timeutil import local_today


def _count_if(condition, value=1):
    return func.sum(sa_case((condition, value), else_=0))


def plan_summary(plan_id: int) -> dict[str, Any]:
    """Totals for one plan: counts by result + estimate-based progress."""
    executed = PlanItem.result.isnot(None)
    row = (
        db.session.execute(
            select(
                func.count(PlanItem.id),
                _count_if(PlanItem.assignee_id.isnot(None)),
                _count_if(executed),
                _count_if(PlanItem.result == RESULT_PASS),
                _count_if(PlanItem.result == RESULT_FAIL),
                _count_if(PlanItem.result == RESULT_BLOCKED),
                _count_if(PlanItem.result == RESULT_NA),
                func.coalesce(func.sum(TestCase.estimate_minutes), 0.0),
                func.coalesce(func.sum(sa_case((executed, TestCase.estimate_minutes), else_=0.0)), 0.0),
            )
            .join(TestCase, TestCase.id == PlanItem.case_id)
            .where(PlanItem.plan_id == plan_id)
        )
    ).one()

    total, assigned, done, passed, failed, blocked, na, est_total, est_done = row
    total = total or 0
    return {
        "total": total,
        "assigned": assigned or 0,
        "unassigned": total - (assigned or 0),
        "executed": done or 0,
        "pending": total - (done or 0),
        "pass": passed or 0,
        "fail": failed or 0,
        "blocked": blocked or 0,
        "na": na or 0,
        "completed_pct": round((done or 0) * 100.0 / total, 1) if total else 0.0,
        "pass_rate": round((passed or 0) * 100.0 / (done or 0), 1) if (done or 0) else 0.0,
        "estimate_total": float(est_total or 0.0),
        "estimate_done": float(est_done or 0.0),
        "estimate_pct": round(float(est_done or 0) * 100.0 / float(est_total), 1) if float(est_total or 0) else 0.0,
    }


def member_rows(plan_id: int, include_unassigned_pool: bool = False) -> list[dict[str, Any]]:
    """Per-member status for the plan dashboard (Unassigned/In Progress/Completed)."""
    executed = PlanItem.result.isnot(None)
    stmt = (
        select(
            User.id,
            User.employee_id,
            User.name,
            User.role,
            User.is_active,
            func.count(PlanItem.id),
            _count_if(executed),
            _count_if(PlanItem.result == RESULT_PASS),
            _count_if(PlanItem.result == RESULT_FAIL),
            _count_if(PlanItem.result == RESULT_BLOCKED),
            _count_if(PlanItem.result == RESULT_NA),
            func.coalesce(func.sum(TestCase.estimate_minutes), 0.0),
            func.coalesce(func.sum(sa_case((executed, TestCase.estimate_minutes), else_=0.0)), 0.0),
            func.max(PlanItem.executed_at),
        )
        .select_from(User)
        .join(PlanItem, PlanItem.assignee_id == User.id)
        .join(TestCase, TestCase.id == PlanItem.case_id)
        .where(PlanItem.plan_id == plan_id)
        .group_by(User.id)
        .order_by(func.count(PlanItem.id).desc(), User.name)
    )
    rows = []
    for r in db.session.execute(stmt):
        total, done = r[5] or 0, r[6] or 0
        est_total, est_done = float(r[11] or 0.0), float(r[12] or 0.0)
        if total == 0:
            status = "unassigned"
        elif done >= total:
            status = "completed"
        elif done > 0:
            status = "in_progress"
        else:
            status = "not_started"
        rows.append(
            {
                "user_id": r[0],
                "employee_id": r[1],
                "name": r[2],
                "role": r[3],
                "is_active": r[4],
                "total": total,
                "executed": done,
                "pending": total - done,
                "pass": r[7] or 0,
                "fail": r[8] or 0,
                "blocked": r[9] or 0,
                "na": r[10] or 0,
                "pct": round(done * 100.0 / total, 1) if total else 0.0,
                "estimate_total": est_total,
                "estimate_done": est_done,
                "estimate_pct": round(est_done * 100.0 / est_total, 1) if est_total else 0.0,
                "last_activity": r[13],
                "status": status,
            }
        )
    if include_unassigned_pool:
        assigned_ids = {row["user_id"] for row in rows}
        pool = db.session.execute(
            select(User.id, User.employee_id, User.name, User.role)
            .where(User.is_active.is_(True))
            .order_by(User.name)
        ).all()
        for uid, emp, name, role in pool:
            if uid not in assigned_ids:
                rows.append(
                    {
                        "user_id": uid, "employee_id": emp, "name": name, "role": role,
                        "is_active": True, "total": 0, "executed": 0, "pending": 0,
                        "pass": 0, "fail": 0, "blocked": 0, "na": 0, "pct": 0.0,
                        "estimate_total": 0.0, "estimate_done": 0.0, "estimate_pct": 0.0,
                        "last_activity": None, "status": "no_items",
                    }
                )
    return rows


def unassigned_count(plan_id: int) -> int:
    return int(
        db.session.execute(
            select(func.count(PlanItem.id)).where(
                PlanItem.plan_id == plan_id, PlanItem.assignee_id.is_(None)
            )
        ).scalar_one()
    )


def my_summary(user_id: int) -> dict[str, Any]:
    """Counts for the "My work" header."""
    executed = PlanItem.result.isnot(None)
    row = db.session.execute(
        select(
            func.count(PlanItem.id),
            _count_if(executed),
            _count_if(PlanItem.result == RESULT_PASS),
            _count_if(PlanItem.result == RESULT_FAIL),
            _count_if(PlanItem.result == RESULT_BLOCKED),
            _count_if(PlanItem.result == RESULT_NA),
        ).where(PlanItem.assignee_id == user_id)
    ).one()
    total, done = row[0] or 0, row[1] or 0
    return {
        "total": total,
        "executed": done,
        "pending": total - done,
        "pass": row[2] or 0,
        "fail": row[3] or 0,
        "blocked": row[4] or 0,
        "na": row[5] or 0,
        "pct": round(done * 100.0 / total, 1) if total else 0.0,
    }


def plans_overview(group_ids: list[int] | None = None) -> list[dict[str, Any]]:
    """Plan list with inline progress (single grouped query for all plans)."""
    executed = PlanItem.result.isnot(None)
    stmt = (
        select(
            PlanItem.plan_id,
            func.count(PlanItem.id),
            _count_if(executed),
            _count_if(PlanItem.result == RESULT_FAIL),
            _count_if(PlanItem.assignee_id.is_(None)),
        )
        .group_by(PlanItem.plan_id)
    )
    if group_ids is not None:
        from ..models import TestPlan

        stmt = stmt.join(TestPlan, TestPlan.id == PlanItem.plan_id).where(TestPlan.group_id.in_(group_ids))
    progress = {r[0]: r for r in db.session.execute(stmt)}

    from ..models import TestPlan

    plan_stmt = select(TestPlan).order_by(TestPlan.created_at.desc())
    if group_ids is not None:
        plan_stmt = plan_stmt.where(TestPlan.group_id.in_(group_ids))
    today = local_today()
    out = []
    for plan in db.session.execute(plan_stmt).scalars():
        p = progress.get(plan.id)
        total = int(p[1] or 0) if p else 0
        done = int(p[2] or 0) if p else 0
        out.append(
            {
                "plan": plan,
                "total": total,
                "executed": done,
                "fail": int(p[3] or 0) if p else 0,
                "unassigned": int(p[4] or 0) if p else 0,
                "pct": round(done * 100.0 / total, 1) if total else 0.0,
                "overdue": bool(plan.due_date and plan.due_date < today and plan.status not in ("completed", "archived")),
            }
        )
    return out
