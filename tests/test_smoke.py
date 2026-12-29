"""Every page renders for every role, and SQLite really is in WAL mode."""

from __future__ import annotations

import pytest

from tsm.db import sqlite_status

PAGES_MEMBER = ["/", "/my-work", "/plans/", "/cases/", "/account/", "/healthz"]
PAGES_LEAD = ["/", "/my-work", "/plans/", "/cases/", "/cases/import", "/plans/new", "/account/"]
PAGES_ADMIN = ["/", "/admin/", "/admin/users", "/admin/groups", "/admin/audit", "/admin/system", "/plans/", "/cases/"]


def test_sqlite_is_configured_for_concurrency(client, seeded):
    status = sqlite_status()
    assert status["journal_mode"] == "wal"
    assert int(status["busy_timeout"]) >= 5000
    assert int(status["foreign_keys"]) == 1


@pytest.mark.parametrize("path", PAGES_MEMBER)
def test_member_pages(client, login, seeded, path):
    login("member")
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", PAGES_LEAD)
def test_lead_pages(client, login, seeded, path):
    login("lead")
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", PAGES_ADMIN)
def test_admin_pages(client, login, seeded, path):
    login("admin")
    assert client.get(path).status_code == 200


def test_plan_pages(client, login, seeded):
    login("lead")
    plan_id = seeded["plan"].id
    for path in (f"/plans/{plan_id}", f"/plans/{plan_id}/dashboard"):
        resp = client.get(path)
        assert resp.status_code == 200, path


def test_member_cannot_open_admin(client, login, seeded):
    login("member")
    assert client.get("/admin/").status_code == 403


def test_anonymous_is_redirected_to_login(client, seeded):
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login?next=%2F")


def test_bad_login_is_rejected(client, seeded):
    resp = client.post("/login", data={"employee_id": "admin", "password": "wrong"})
    assert resp.status_code == 401
