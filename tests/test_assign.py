"""Assignment strategies: LPT balance, round robin, permissions."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from tsm.db import db
from tsm.models import PlanItem, TestCase, User
from tsm.services import assigner
from tsm.services import plans as plan_service


def _make_plan_with_estimates(seeded, estimates: list[float]) -> int:
    cases = [
        TestCase(
            code=f"TC-A{n:04d}",
            unit="X1",
            category="Hub",
            usb_port=f"USB-A #{n}",
            cable_dongle="/",
            steps=f"assignment fixture {n}",
            estimate_minutes=est,
            fingerprint=f"assign-fp-{n}",
            source_file="fixture",
            created_by=None,
        )
        for n, est in enumerate(estimates, start=1)
    ]
    db.session.add_all(cases)
    db.session.flush()
    plan = plan_service.create_plan(title="Assign plan", group_id=seeded["group"].id, created_by=None)
    plan_service.add_cases_to_plan(plan.id, [c.id for c in cases])
    db.session.commit()
    return plan.id


def test_lpt_keeps_workload_spread_within_one_case(app, seeded):
    estimates = [120, 90, 60, 45, 30, 25, 20, 15, 10, 5, 3, 1]
    plan_id = _make_plan_with_estimates(seeded, estimates)
    members = [seeded["users"]["lead"].id, seeded["users"]["member"].id, seeded["users"]["member2"].id]

    outcome = assigner.auto_assign(plan_id, members, strategy=assigner.STRATEGY_BALANCED)
    db.session.commit()

    assert outcome.assigned == len(estimates)
    loads = sorted(v["minutes"] for v in outcome.per_member.values())
    assert loads[0] == pytest.approx(loads[-1], abs=max(estimates))
    assert sum(loads) == pytest.approx(sum(estimates))


def test_round_robin_equalises_counts(app, seeded):
    plan_id = _make_plan_with_estimates(seeded, [10] * 9)
    members = [seeded["users"]["lead"].id, seeded["users"]["member"].id, seeded["users"]["member2"].id]
    outcome = assigner.auto_assign(plan_id, members, strategy=assigner.STRATEGY_ROUND_ROBIN)
    db.session.commit()
    counts = sorted(v["count"] for v in outcome.per_member.values())
    assert counts == [3, 3, 3]


def test_only_unassigned_leaves_existing_work_alone(app, seeded):
    plan_id = _make_plan_with_estimates(seeded, [10, 20, 30])
    members = [seeded["users"]["member"].id, seeded["users"]["member2"].id]
    first = assigner.auto_assign(plan_id, members, only_unassigned=True)
    db.session.commit()
    assert first.assigned == 3

    second = assigner.auto_assign(plan_id, members, only_unassigned=True)
    db.session.commit()
    assert second.assigned == 0  # nothing left to do

    third = assigner.auto_assign(plan_id, members, only_unassigned=False)
    db.session.commit()
    assert third.assigned == 3  # re-shuffles everything


def test_zero_estimates_fall_back_to_median(app, seeded):
    plan_id = _make_plan_with_estimates(seeded, [0, 0, 100, 0])
    members = [seeded["users"]["member"].id, seeded["users"]["member2"].id]
    outcome = assigner.auto_assign(plan_id, members)
    db.session.commit()
    assert outcome.assigned == 4
    assert all(v["count"] == 2 for v in outcome.per_member.values())


def test_empty_member_list_is_an_error(app, seeded):
    plan_id = _make_plan_with_estimates(seeded, [10])
    with pytest.raises(assigner.AssignError):
        assigner.auto_assign(plan_id, [])


def test_inactive_members_are_filtered_out(app, seeded):
    plan_id = _make_plan_with_estimates(seeded, [10])
    ghost = User(employee_id="GHOST", name="Ghost", role="member", group_id=seeded["group"].id, is_active=False)
    ghost.set_password("tsm12345")
    db.session.add(ghost)
    db.session.commit()
    with pytest.raises(assigner.AssignError):
        assigner.auto_assign(plan_id, [ghost.id])


def test_set_assignee_and_unassign(app, seeded):
    item = seeded["items"][0]
    before = item.version
    assigner.set_assignee(item.id, seeded["users"]["member2"].id)
    db.session.commit()
    assert item.assignee_id == seeded["users"]["member2"].id
    assert item.version == before + 1
    assigner.set_assignee(item.id, None)
    db.session.commit()
    assert item.assignee_id is None


def test_member_cannot_auto_assign(client, login, seeded):
    login("member")
    resp = client.post(f"/plans/{seeded['plan'].id}/assign", data={"member_ids": [seeded["users"]["member"].id]})
    assert resp.status_code == 403


def test_other_group_lead_cannot_assign(client, login, seeded):
    login("outsider")
    resp = client.post(f"/plans/{seeded['plan'].id}/assign", data={"member_ids": [seeded["users"]["member"].id]})
    assert resp.status_code == 403


def test_lead_can_auto_assign_over_http(client, login, seeded):
    login("lead")
    plan_id = seeded["plan"].id
    # free everything first
    db.session.execute(
        PlanItem.__table__.update().where(PlanItem.__table__.c.plan_id == plan_id).values(assignee_id=None)
    )
    db.session.commit()
    resp = client.post(
        f"/plans/{plan_id}/assign",
        data={
            "member_ids": [seeded["users"]["member"].id, seeded["users"]["member2"].id],
            "strategy": "balanced",
            "only_unassigned": "1",
        },
    )
    assert resp.status_code == 302
    assigned = db.session.execute(
        select(func.count(PlanItem.id)).where(PlanItem.plan_id == plan_id, PlanItem.assignee_id.isnot(None))
    ).scalar_one()
    assert assigned == len(seeded["items"])
