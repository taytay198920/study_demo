"""History, per-case page, tags, group membership and pagination."""

from __future__ import annotations

from tsm.db import db
from tsm.models import Group, PlanItem, ResultLog, Tag, TestPlan, User


# --- execution history ------------------------------------------------------


def test_api_write_creates_history(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    assert client.post(f"/api/items/{item.id}/result", json={"result": "pass", "version": version}).status_code == 200

    logs = db.session.query(ResultLog).filter(ResultLog.item_id == item.id).all()
    assert len(logs) == 1
    assert logs[0].result == "pass"
    assert logs[0].previous_result is None
    assert logs[0].source == "api"
    assert logs[0].actor_name == "Mia Member"


def test_history_tracks_previous_value_and_source(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "pass", "version": version})
    db.session.expire_all()
    item = db.session.get(PlanItem, item.id)
    client.post("/my-work/items/%d/result" % item.id, data={"result": "fail", "notes": "dead port"})

    logs = db.session.query(ResultLog).filter(ResultLog.item_id == item.id).order_by(ResultLog.id).all()
    assert [log.result for log in logs] == ["pass", "fail"]
    assert logs[1].previous_result == "pass"
    assert logs[1].source == "form"
    assert logs[1].notes == "dead port"


def test_proxy_write_is_attributed_to_the_actor(client, login, seeded):
    login("lead")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "blocked", "notes": "no hub", "version": version})
    log = db.session.query(ResultLog).filter(ResultLog.item_id == item.id).one()
    assert log.actor_name == "Leo Lead"


def test_item_page_shows_case_and_history(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "fail", "notes": "s999", "version": version})
    resp = client.get(f"/items/{item.id}")
    assert resp.status_code == 200
    assert b"s999" in resp.data
    assert b"History" in resp.data


def test_item_page_denies_other_groups(client, login, seeded):
    login("outsider")
    resp = client.get(f"/items/{seeded['items'][0].id}")
    assert resp.status_code == 403


def test_history_page_scoping(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "pass", "version": version})

    mine = client.get("/history")
    assert mine.status_code == 200
    assert b"Result history" in mine.data

    login("member2")
    # member2 must not see member's entries even with scope=group
    resp = client.get("/history?scope=group")
    assert resp.status_code == 200
    assert b"Mia Member" not in resp.data


def test_lead_sees_group_history(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "pass", "version": version})

    login("lead")
    resp = client.get("/history?scope=group")
    assert resp.status_code == 200
    assert b"Mia Member" in resp.data


# --- tags -------------------------------------------------------------------


def test_lead_can_create_tags_and_admin_can_delete(client, login, seeded):
    login("lead")
    assert client.post("/tags/", data={"name": "TB5", "color": "#2f5bd7"}).status_code == 302
    assert db.session.query(Tag).filter(Tag.name == "TB5").count() == 1

    # duplicate + bad colour are rejected
    assert client.post("/tags/", data={"name": "TB5", "color": "#2f5bd7"}).status_code == 302
    assert db.session.query(Tag).filter(Tag.name == "TB5").count() == 1
    assert client.post("/tags/", data={"name": "Bad", "color": "red"}).status_code == 302
    assert db.session.query(Tag).filter(Tag.name == "Bad").count() == 0

    tag_id = db.session.query(Tag).filter(Tag.name == "TB5").one().id
    assert client.post(f"/tags/{tag_id}/delete").status_code == 403  # leads cannot delete

    login("admin")
    assert client.post(f"/tags/{tag_id}/delete").status_code == 302
    assert db.session.query(Tag).count() == 0


def test_members_cannot_manage_tags(client, login, seeded):
    login("member")
    assert client.get("/tags/").status_code == 403


def test_plan_tagging_and_filter(client, login, seeded):
    login("lead")
    client.post("/tags/", data={"name": "X123a", "color": "#1a7f4b"})
    tag = db.session.query(Tag).filter(Tag.name == "X123a").one()
    plan_id = seeded["plan"].id

    assert client.post(f"/plans/{plan_id}/tags", data={"tag_ids": [str(tag.id)]}).status_code == 302
    plan = db.session.get(TestPlan, plan_id)
    assert [t.name for t in plan.tags] == ["X123a"]

    assert client.get(f"/plans/?tag={tag.id}").status_code == 200
    assert plan.title.encode() in client.get(f"/plans/?tag={tag.id}").data

    other = Group(name="Nope")
    db.session.add(other)
    db.session.flush()
    other_plan = TestPlan(title="Untagged plan", group_id=other.id, created_by=None)
    db.session.add(other_plan)
    db.session.commit()
    login("admin")
    assert b"Untagged plan" not in client.get(f"/plans/?tag={tag.id}").data


def test_member_cannot_tag_a_plan(client, login, seeded):
    login("member")
    assert client.post(f"/plans/{seeded['plan'].id}/tags", data={"tag_ids": []}).status_code == 403


# --- group membership -------------------------------------------------------


def test_lead_manages_own_group(client, login, seeded):
    login("lead")
    resp = client.get("/group/")
    assert resp.status_code == 200
    assert b"Mia Member" in resp.data


def test_member_cannot_open_group_page(client, login, seeded):
    login("member")
    assert client.get("/group/").status_code == 403


def test_add_from_pool_and_remove_keeps_results(client, login, seeded):
    pool_user = User(employee_id="POOL1", name="Pool Person", role="member", group_id=None)
    pool_user.set_password("tsm12345")
    db.session.add(pool_user)
    db.session.commit()
    pool_id = pool_user.id

    login("lead")
    assert client.post("/group/members/add", data={"user_id": pool_id}).status_code == 302
    assert db.session.get(User, pool_id).group_id == seeded["group"].id

    # remove again -> back to the pool
    assert client.post(f"/group/members/{pool_id}/remove", data={}).status_code == 302
    assert db.session.get(User, pool_id).group_id is None


def test_removed_member_keeps_recorded_results(client, login, seeded):
    login("member")
    item = next(i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id)
    version = item.version
    client.post(f"/api/items/{item.id}/result", json={"result": "pass", "version": version})

    login("lead")
    member_id = seeded["users"]["member"].id
    assert client.post(f"/group/members/{member_id}/remove", data={}).status_code == 302
    assert db.session.get(User, member_id).group_id is None
    db.session.expire_all()
    assert db.session.get(PlanItem, item.id).result == "pass"
    assert db.session.query(ResultLog).filter(ResultLog.item_id == item.id).count() == 1


def test_lead_cannot_remove_self(client, login, seeded):
    login("lead")
    resp = client.post(f"/group/members/{seeded['users']['lead'].id}/remove", data={}, follow_redirects=True)
    assert b"cannot remove yourself" in resp.data
    assert db.session.get(User, seeded["users"]["lead"].id).group_id == seeded["group"].id


def test_lead_cannot_touch_another_group(client, login, seeded):
    login("outsider")
    assert client.get("/group/").status_code == 200  # their own (empty) group page
    member_id = seeded["users"]["member"].id
    resp = client.post(f"/group/members/{member_id}/remove", data={})
    assert resp.status_code in (403, 404)


def test_admin_can_switch_groups(client, login, seeded):
    login("admin")
    other = seeded["other_group"]
    resp = client.get(f"/group/?group_id={other.id}")
    assert resp.status_code == 200
    member_id = seeded["users"]["member"].id
    assert client.post("/group/members/add", data={"user_id": member_id, "group_id": other.id}).status_code == 302
    assert db.session.get(User, member_id).group_id == other.id


# --- pagination -------------------------------------------------------------


def test_my_work_paginates(client, login, seeded):
    login("member")
    resp = client.get("/my-work?state=all")
    assert resp.status_code == 200
    mine = [i for i in seeded["items"] if i.assignee_id == seeded["users"]["member"].id]
    assert resp.data.count(b"js-result") == len(mine)  # below the page size
    assert b"Page 1 of 1" not in resp.data or len(mine) > 0
