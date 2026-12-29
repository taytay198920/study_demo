"""Role-aware home page (dashboard)."""

from __future__ import annotations

from flask import Blueprint, render_template
from flask_login import current_user, login_required
from sqlalchemy import func, select

from ..db import db
from ..models import PLAN_ARCHIVED, PLAN_COMPLETED, Group, TestCase, TestPlan, User
from ..security import ROLE_ADMIN, ROLE_LEAD
from ..services import stats
from ..timeutil import local_today

main_bp = Blueprint("main", __name__)


def _counts_admin() -> dict[str, int]:
    return {
        "users": int(db.session.execute(select(func.count(User.id))).scalar_one()),
        "active_users": int(
            db.session.execute(select(func.count(User.id)).where(User.is_active.is_(True))).scalar_one()
        ),
        "groups": int(db.session.execute(select(func.count(Group.id))).scalar_one()),
        "cases": int(db.session.execute(select(func.count(TestCase.id))).scalar_one()),
        "plans": int(db.session.execute(select(func.count(TestPlan.id))).scalar_one()),
        "open_plans": int(
            db.session.execute(
                select(func.count(TestPlan.id)).where(TestPlan.status.notin_([PLAN_COMPLETED, PLAN_ARCHIVED]))
            ).scalar_one()
        ),
    }


@main_bp.route("/")
@login_required
def index():
    today = local_today()
    my = stats.my_summary(current_user.id)

    if current_user.role == ROLE_ADMIN:
        return render_template(
            "dashboard_admin.html", rows=stats.plans_overview(None), my=my, totals=_counts_admin(), today=today
        )

    group_ids = [current_user.group_id] if current_user.group_id else []
    rows = stats.plans_overview(group_ids)
    if current_user.role != ROLE_LEAD:
        rows = [row for row in rows if row["plan"].status not in (PLAN_COMPLETED, PLAN_ARCHIVED)]
    return render_template("dashboard.html", rows=rows, my=my, today=today)
