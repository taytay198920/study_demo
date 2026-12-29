"""Plan-level operations shared by views, CLI and seeding scripts."""

from __future__ import annotations

from datetime import date

from sqlalchemy import insert, select

from ..db import db
from ..models import PLAN_DRAFT, PlanItem, TestCase, TestPlan


def add_cases_to_plan(plan_id: int, case_ids: list[int]) -> int:
    """Snapshot library cases into a plan; skips cases already present.

    One transaction, batched executemany inserts - 5000 rows stay well under a
    second and the write lock is held once, not 5000 times.
    """
    ids = list(dict.fromkeys(int(cid) for cid in case_ids))  # de-dupe, keep order
    if not ids:
        return 0
    existing = set(
        db.session.execute(
            select(PlanItem.case_id).where(PlanItem.plan_id == plan_id, PlanItem.case_id.in_(ids))
        ).scalars()
    )
    payloads = [{"plan_id": plan_id, "case_id": cid} for cid in ids if cid not in existing]
    for i in range(0, len(payloads), 500):
        db.session.execute(insert(PlanItem), payloads[i : i + 500])
    db.session.flush()
    return len(payloads)


def create_plan(
    title: str,
    group_id: int,
    created_by: int | None,
    due_date: date | None = None,
    notes: str | None = None,
) -> TestPlan:
    plan = TestPlan(
        title=title[:128],
        group_id=group_id,
        created_by=created_by,
        due_date=due_date,
        notes=notes,
        status=PLAN_DRAFT,
    )
    db.session.add(plan)
    db.session.flush()
    return plan


def case_ids_by_category(category: str | None = None) -> list[int]:
    stmt = select(TestCase.id).where(TestCase.is_archived.is_(False))
    if category:
        stmt = stmt.where(TestCase.category == category)
    return [int(cid) for (cid,) in db.session.execute(stmt).all()]
