"""Case assignment strategies.

`balanced` is LPT (longest-processing-time-first): sort cases by estimated
minutes descending, hand each one to the currently least-loaded engineer. That
keeps max-min workload spread within one case's estimate.
"""

from __future__ import annotations

import heapq
import statistics
from dataclasses import dataclass, field

from sqlalchemy import func, select, update

from ..db import db
from ..models import PlanItem, TestCase, User
from ..timeutil import utcnow

STRATEGY_BALANCED = "balanced"
STRATEGY_ROUND_ROBIN = "round_robin"
STRATEGIES = (STRATEGY_BALANCED, STRATEGY_ROUND_ROBIN)


class AssignError(ValueError):
    pass


@dataclass
class AssignOutcome:
    assigned: int = 0
    per_member: dict[int, dict[str, float]] = field(default_factory=dict)

    @property
    def message(self) -> str:
        if not self.assigned:
            return "Nothing to assign."
        return f"Assigned {self.assigned} case(s) to {len(self.per_member)} engineer(s)."


def _member_loads(plan_id: int, member_ids: list[int]) -> dict[int, float]:
    rows = db.session.execute(
        select(PlanItem.assignee_id, func.coalesce(func.sum(TestCase.estimate_minutes), 0.0))
        .join(TestCase, TestCase.id == PlanItem.case_id)
        .where(PlanItem.plan_id == plan_id, PlanItem.assignee_id.in_(member_ids))
        .group_by(PlanItem.assignee_id)
    ).all()
    loads = {mid: 0.0 for mid in member_ids}
    for assignee_id, minutes in rows:
        loads[int(assignee_id)] = float(minutes or 0.0)
    return loads


def auto_assign(
    plan_id: int,
    member_ids: list[int],
    strategy: str = STRATEGY_BALANCED,
    only_unassigned: bool = True,
) -> AssignOutcome:
    members = [int(m) for m in member_ids if m]
    if not members:
        raise AssignError("Select at least one engineer to assign cases to.")
    if strategy not in STRATEGIES:
        raise AssignError(f"Unknown strategy {strategy!r}.")

    existing = db.session.execute(select(User.id).where(User.id.in_(members), User.is_active.is_(True))).scalars().all()
    if not existing:
        raise AssignError("None of the selected engineers are active accounts.")
    members = [int(m) for m in existing]

    item_stmt = (
        select(PlanItem.id, TestCase.estimate_minutes)
        .join(TestCase, TestCase.id == PlanItem.case_id)
        .where(PlanItem.plan_id == plan_id)
    )
    if only_unassigned:
        item_stmt = item_stmt.where(PlanItem.assignee_id.is_(None))
    items = [(int(i), float(e or 0.0)) for i, e in db.session.execute(item_stmt)]
    if not items:
        return AssignOutcome()

    if not only_unassigned:
        db.session.execute(
            update(PlanItem).where(PlanItem.plan_id == plan_id).values(assignee_id=None, assigned_at=None)
        )
        loads = {mid: 0.0 for mid in members}
    else:
        loads = _member_loads(plan_id, members)

    known = [e for _, e in items if e > 0]
    fallback = statistics.median(known) if known else 1.0
    effective = [(item_id, est if est > 0 else fallback) for item_id, est in items]

    outcome = AssignOutcome()
    per_member_counts: dict[int, int] = {mid: 0 for mid in members}
    per_member_minutes: dict[int, float] = {mid: 0.0 for mid in members}

    if strategy == STRATEGY_ROUND_ROBIN:
        buckets: dict[int, list[int]] = {mid: [] for mid in members}
        for idx, (item_id, est) in enumerate(effective):
            mid = members[idx % len(members)]
            buckets[mid].append(item_id)
            per_member_counts[mid] += 1
            per_member_minutes[mid] += est
    else:
        buckets = {mid: [] for mid in members}
        heap = [(loads.get(mid, 0.0), mid) for mid in members]
        heapq.heapify(heap)
        for item_id, est in sorted(effective, key=lambda pair: pair[1], reverse=True):
            load, mid = heapq.heappop(heap)
            buckets[mid].append(item_id)
            per_member_counts[mid] += 1
            per_member_minutes[mid] += est
            heapq.heappush(heap, (load + est, mid))

    now = utcnow()
    for mid, item_ids in buckets.items():
        for i in range(0, len(item_ids), 500):
            chunk = item_ids[i : i + 500]
            db.session.execute(
                update(PlanItem).where(PlanItem.id.in_(chunk)).values(assignee_id=mid, assigned_at=now)
            )
        outcome.assigned += len(item_ids)
        outcome.per_member[mid] = {"count": per_member_counts[mid], "minutes": round(per_member_minutes[mid], 2)}
    return outcome


def set_assignee(item_id: int, user_id: int | None) -> PlanItem:
    item = db.session.get(PlanItem, item_id)
    if item is None:
        raise AssignError("Case not found in this plan.")
    if user_id is not None:
        user = db.session.get(User, int(user_id))
        if user is None or not user.is_active:
            raise AssignError("Target engineer does not exist or is disabled.")
        item.assignee_id = user.id
        item.assigned_at = utcnow()
    else:
        item.assignee_id = None
        item.assigned_at = None
    item.version += 1
    db.session.flush()
    return item
