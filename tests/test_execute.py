"""Result submission: the hot path 200 engineers use."""

from __future__ import annotations

import pytest

from tsm.db import db
from tsm.models import AuditLog, PlanItem


def _payload(item, result="pass", notes=None, version=None):
    body = {"result": result, "notes": notes}
    if version is not None:
        body["version"] = version
    return body


def _item(seeded, key="member"):
    user = seeded["users"][key]
    return next(i for i in seeded["items"] if i.assignee_id == user.id)


def test_submit_pass(client, login, seeded):
    login("member")
    item = _item(seeded)
    # The test client shares the request's db.session, so snapshot the version
    # before posting: after the commit the ORM object is refreshed in place.
    initial_version = item.version
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", version=initial_version))
    assert resp.status_code == 200, resp.data
    body = resp.get_json()
    assert body["ok"] is True
    assert body["version"] == initial_version + 1
    db.session.expire_all()
    fresh = db.session.get(PlanItem, item.id)
    assert fresh.result == "pass"
    assert fresh.executed_at is not None


def test_fail_requires_notes(client, login, seeded):
    login("member")
    item = _item(seeded)
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "fail", None, item.version))
    assert resp.status_code == 400
    assert b"requires notes" in resp.data
    db.session.expire_all()
    assert db.session.get(PlanItem, item.id).result is None


def test_fail_with_notes_is_saved(client, login, seeded):
    login("member")
    item = _item(seeded)
    resp = client.post(
        f"/api/items/{item.id}/result", json=_payload(item, "fail", "device not enumerated after hot-plug", item.version)
    )
    assert resp.status_code == 200
    db.session.expire_all()
    assert db.session.get(PlanItem, item.id).result == "fail"


def test_unknown_result_rejected(client, login, seeded):
    login("member")
    item = _item(seeded)
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "skipped", None, item.version))
    assert resp.status_code == 400


def test_stale_version_returns_409(client, login, seeded):
    login("member")
    item = _item(seeded)
    stale = item.version
    assert client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", None, stale)).status_code == 200
    # same version again -> someone else moved on
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "fail", "late write", stale))
    assert resp.status_code == 409
    assert resp.get_json()["current_version"] == stale + 1


def test_result_can_be_cleared(client, login, seeded):
    login("member")
    item = _item(seeded)
    client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", None, item.version))
    db.session.expire_all()
    fresh = db.session.get(PlanItem, item.id)
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(fresh, "", None, fresh.version))
    assert resp.status_code == 200
    db.session.expire_all()
    after = db.session.get(PlanItem, item.id)
    assert after.result is None
    assert after.executed_at is None


def test_member_cannot_write_someone_elses_case(client, login, seeded):
    login("member2")
    item = _item(seeded, "member")
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", None, item.version))
    assert resp.status_code == 403


def test_lead_can_record_on_behalf_and_is_audited(client, login, seeded):
    login("lead")
    item = _item(seeded, "member")
    resp = client.post(f"/api/items/{item.id}/result", json=_payload(item, "blocked", "hub not available", item.version))
    assert resp.status_code == 200
    entries = db.session.query(AuditLog).filter(AuditLog.action == "item.result.proxy").all()
    assert len(entries) == 1
    assert f"item:{item.id}" in entries[0].target


def test_admin_can_record_any_case(client, login, seeded):
    login("admin")
    item = _item(seeded, "member")
    assert client.post(f"/api/items/{item.id}/result", json=_payload(item, "na", None, item.version)).status_code == 200


def test_other_group_lead_is_rejected(client, login, seeded):
    login("outsider")
    item = _item(seeded, "member")
    assert client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", None, item.version)).status_code == 403


def test_unknown_item_404(client, login, seeded):
    login("member")
    resp = client.post("/api/items/999999/result", json={"result": "pass"})
    assert resp.status_code == 404


def test_summary_is_returned(client, login, seeded):
    login("member")
    item = _item(seeded)
    body = client.post(f"/api/items/{item.id}/result", json=_payload(item, "pass", None, item.version)).get_json()
    assert body["summary"]["executed"] >= 1
    assert body["summary"]["pass"] >= 1


def test_html_form_submit(client, login, seeded):
    login("member")
    item = _item(seeded)
    resp = client.post(
        f"/my-work/items/{item.id}/result",
        data={"result": "pass", "notes": ""},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    db.session.expire_all()
    assert db.session.get(PlanItem, item.id).result == "pass"


def test_my_work_page_lists_only_my_cases(client, login, seeded):
    login("member")
    resp = client.get("/my-work?state=all")
    assert resp.status_code == 200
    mine = [i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id]
    assert resp.data.count(b"js-result") == len(mine)


def test_anonymous_api_call_redirects_to_login(client, seeded):
    resp = client.post(f"/api/items/{seeded['items'][0].id}/result", json={"result": "pass"})
    assert resp.status_code in (302, 401)
