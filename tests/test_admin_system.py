import pytest

from app.models import AuditLog, User
from app.services.audit import distinct_actions, list_logs, record
from app.services.system_stats import overview
from app.utils.labels import Role, TaskStatus


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_overview_counts(admin_client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    gone = make_user(employee_id="1002", name_en="Tom", group=group, must_change_password=False)
    gone.soft_delete()
    db_session.commit()

    data = overview()
    assert data["users"] == 3            # admin + Loren + Tom
    assert data["active_users"] == 2
    assert data["deleted_users"] == 1
    assert data["groups"] == 1
    assert data["groups_without_dri"] == 1
    assert data["tasks"] == 0
    assert data["open_tasks"] == 0


def test_overview_counts_open_tasks(admin_client, make_user, make_group, make_task, db_session):
    group = make_group(name="Docking")
    dri = make_user(employee_id="d1", role=Role.DRI, group=group, must_change_password=False)
    group.dri_id = dri.id
    make_task(group=group, creator=dri, status=TaskStatus.IN_PROGRESS)
    make_task(group=group, creator=dri, status=TaskStatus.ARCHIVED, title="Old round")
    db_session.commit()
    data = overview()
    assert data["tasks"] == 2 and data["open_tasks"] == 1 and data["groups_without_dri"] == 0


def test_admin_home_renders_overview(admin_client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/").get_data(as_text=True)
    assert "System overview" in html
    assert "Groups" in html
    assert ">Audit<" in html


def test_admin_home_requires_admin(client, make_user, db_session):
    make_user(employee_id="m1", password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    assert client.get("/admin/").status_code == 403


def test_list_logs_orders_newest_first_and_filters(db_session, make_user):
    actor = make_user(employee_id="a1", must_change_password=False)
    for index in range(5):
        record(f"test.action{index}", entity_type="user", entity_id=index, actor=actor)
    record("other.action", entity_type="group", entity_id=9, actor=actor)
    db_session.commit()

    page = list_logs(page=1, per_page=3)
    assert page.total == 6
    assert page.items[0].action == "other.action"
    assert len(page.items) == 3

    filtered = list_logs(action="test.action1")
    assert filtered.total == 1
    assert filtered.items[0].entity_id == "1"

    by_actor = list_logs(actor_id=actor.id)
    assert by_actor.total == 6
    assert distinct_actions() == sorted({"other.action", *(f"test.action{i}" for i in range(5))})


def test_audit_page_lists_entries(admin_client, db_session):
    from app.services.groups import create_group

    admin = db_session.query(User).filter_by(employee_id="a1").one()
    create_group(name="Docking", actor=admin)
    db_session.commit()

    html = admin_client.get("/admin/audit").get_data(as_text=True)
    assert "group.created" in html
    assert "Docking" in html


def test_audit_page_filters_by_action(admin_client, db_session):
    record("user.created", entity_type="user", entity_id=1)
    record("group.deleted", entity_type="group", entity_id=2)
    db_session.commit()
    html = admin_client.get("/admin/audit?action=group.deleted").get_data(as_text=True)
    # The filter <select> lists every action, so assert on the rendered table rows
    # (wrapped in <code>) rather than on bare substrings.
    assert "<code>group.deleted</code>" in html
    assert "<code>user.created</code>" not in html


def test_audit_log_model_exposes_detail(db_session):
    entry = record("x.y", detail={"a": 1})
    db_session.commit()
    assert db_session.get(AuditLog, entry.id).detail_data == {"a": 1}
