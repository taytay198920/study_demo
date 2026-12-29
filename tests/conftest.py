"""Shared fixtures: a file-backed SQLite DB (so WAL is exercised for real)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Must be set before tsm.security is imported: cheap hashes keep the suite fast.
os.environ.setdefault("TSM_PBKDF2_ITERATIONS", "1000")

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tsm import create_app  # noqa: E402
from tsm.db import db as _db  # noqa: E402
from tsm.models import Group, PlanItem, TestCase, TestPlan, User  # noqa: E402
from tsm.security import ROLE_ADMIN, ROLE_LEAD, ROLE_MEMBER  # noqa: E402
from tsm.services import plans as plan_service  # noqa: E402

PASSWORD = "tsm12345"


@pytest.fixture()
def app(tmp_path):
    db_path = tmp_path / "tsm-test.db"
    application = create_app(
        "test",
        overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "UPLOAD_DIR": tmp_path / "uploads",
            "LOG_DIR": tmp_path / "logs",
            "REPORT_TEMPLATE_PATH": tmp_path / "assets" / "report_template.numbers",
        },
    )
    with application.app_context():
        _db.create_all()
        yield application
        # No drop_all(): users<->groups is a circular FK and every test already
        # gets a fresh tmp_path database file.
        _db.session.remove()
        _db.engine.dispose()


@pytest.fixture()
def db(app):
    return _db


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def seeded(app, db):
    """group + admin/lead/2 members + 6 cases + 1 plan with assigned items."""
    group = Group(name="USB Test", description="fixture group")
    db.session.add(group)
    db.session.flush()

    users = {}
    for key, employee_id, name, role in (
        ("admin", "admin", "Ada Admin", ROLE_ADMIN),
        ("lead", "lead01", "Leo Lead", ROLE_LEAD),
        ("member", "E0001", "Mia Member", ROLE_MEMBER),
        ("member2", "E0002", "Max Member", ROLE_MEMBER),
        ("outsider", "E9999", "Other Lead", ROLE_LEAD),
    ):
        user = User(employee_id=employee_id, name=name, role=role, group_id=None if role == ROLE_ADMIN else group.id)
        user.set_password(PASSWORD)
        db.session.add(user)
        users[key] = user
    db.session.flush()
    group.lead_id = users["lead"].id
    other_group = Group(name="Other Group", description=None)
    db.session.add(other_group)
    db.session.flush()
    users["outsider"].group_id = other_group.id

    cases = [
        TestCase(
            code=f"TC-{n:05d}",
            unit="X123a:BIO",
            category="Docking Station" if n % 2 else "Card Reader",
            usb_port=f"USB-C #{n}",
            cable_dongle="/",
            steps=f"r10000{n}(bench case {n}) enumerate, hot-plug, throughput check",
            estimate_minutes=float(10 * (n + 1)),
            fingerprint=f"fp-{n}",
            source_file="fixture",
            created_by=users["admin"].id,
        )
        for n in range(1, 7)
    ]
    db.session.add_all(cases)
    db.session.flush()

    plan = plan_service.create_plan(title="Round 1", group_id=group.id, created_by=users["lead"].id)
    plan_service.add_cases_to_plan(plan.id, [c.id for c in cases])
    items = db.session.query(PlanItem).filter(PlanItem.plan_id == plan.id).order_by(PlanItem.id).all()
    for idx, item in enumerate(items):
        item.assignee_id = users["member"].id if idx % 2 == 0 else users["member2"].id
    db.session.commit()

    return {"group": group, "other_group": other_group, "users": users, "cases": cases, "plan": plan, "items": items}


@pytest.fixture()
def login(client, seeded):
    def _login(key: str = "member"):
        user = seeded["users"][key]
        # /login redirects authenticated users straight home, so sign out first
        # when a test switches identities mid-way.
        client.post("/logout")
        resp = client.post("/login", data={"employee_id": user.employee_id, "password": PASSWORD}, follow_redirects=False)
        assert resp.status_code == 302, resp.data[:400]
        return user

    return _login
