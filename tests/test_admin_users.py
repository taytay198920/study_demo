import pytest

from app.models import User
from app.utils.labels import Role


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_users_page_lists_people(admin_client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/users").get_data(as_text=True)
    assert "Loren" in html and "1001" in html and "Docking" in html


def test_users_page_requires_admin(client, make_user, db_session):
    make_user(employee_id="m1", password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    assert client.get("/admin/users").status_code == 403


def test_create_user_shows_default_password_hint(admin_client, make_group, db_session):
    group = make_group(name="Docking")
    db_session.commit()
    resp = admin_client.post("/admin/users/new", data={"employee_id": "1001", "name_en": "Loren",
                                                       "role": Role.MEMBER, "group_id": str(group.id)},
                             follow_redirects=True)
    assert resp.status_code == 200
    user = db_session.query(User).filter_by(employee_id="1001").one()
    assert user.check_password("0000")
    assert user.must_change_password is True
    assert b"Initial password is 0000" in resp.data


def test_create_user_validation_errors(admin_client, db_session):
    resp = admin_client.post("/admin/users/new", data={"employee_id": "", "name_en": "",
                                                       "role": Role.MEMBER, "group_id": "0"},
                             follow_redirects=True)
    assert db_session.query(User).filter_by(employee_id="").count() == 0
    assert resp.status_code == 200


def test_edit_user_changes_role_and_group(admin_client, make_user, make_group, db_session):
    group_a = make_group(name="A")
    group_b = make_group(name="B")
    user = make_user(employee_id="1001", name_en="Loren", group=group_a, must_change_password=False)
    db_session.commit()
    admin_client.post(f"/admin/users/{user.id}/edit",
                      data={"name_en": "Loren Zhang", "role": Role.DRI, "group_id": str(group_b.id),
                            "is_active": "y"})
    db_session.expire_all()
    assert user.name_en == "Loren Zhang" and user.role == Role.DRI and user.group_id == group_b.id


def test_reset_password_route(admin_client, make_user, db_session):
    user = make_user(employee_id="1001", name_en="Loren", password="secret123", must_change_password=False)
    db_session.commit()
    resp = admin_client.post(f"/admin/users/{user.id}/reset-password", data={}, follow_redirects=True)
    assert b"0000" in resp.data
    db_session.expire_all()
    assert user.check_password("0000") and user.must_change_password is True


def test_delete_page_shows_history_counts(admin_client, make_user, make_group, make_task,
                                          make_case, make_assignment, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    task = make_task(group=group, creator=user)
    case = make_case(task=task)
    make_assignment(task, case, assignee=user)
    db_session.commit()
    html = admin_client.get(f"/admin/users/{user.id}/delete").get_data(as_text=True)
    assert "Loren" in html
    assert "Historical test records are kept" in html


def test_delete_requires_typed_confirmation(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    resp = admin_client.post(f"/admin/users/{user.id}/delete",
                             data={"confirm_employee_id": "wrong", "unfinished": "unassign"},
                             follow_redirects=True)
    assert b"does not match" in resp.data
    db_session.expire_all()
    assert user.is_deleted is False

    resp = admin_client.post(f"/admin/users/{user.id}/delete",
                             data={"confirm_employee_id": "1001", "unfinished": "unassign"},
                             follow_redirects=True)
    db_session.expire_all()
    assert user.is_deleted is True
    assert b"deactivated" in resp.data


def test_deleted_users_hidden_by_default_and_restorable(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    # follow_redirects=True so the "Loren was deactivated" flash is consumed by
    # this response; otherwise the next GET renders it and the name assertion
    # below would match the flash instead of the (correctly hidden) table row.
    admin_client.post(f"/admin/users/{user.id}/delete",
                      data={"confirm_employee_id": "1001", "unfinished": "unassign"},
                      follow_redirects=True)

    assert "Loren" not in admin_client.get("/admin/users").get_data(as_text=True)
    deleted_html = admin_client.get("/admin/users?status=deleted").get_data(as_text=True)
    assert "Loren" in deleted_html and "Restore" in deleted_html

    admin_client.post(f"/admin/users/{user.id}/restore", data={})
    db_session.expire_all()
    assert user.is_deleted is False


def test_admin_cannot_delete_self(admin_client, db_session):
    admin = db_session.query(User).filter_by(employee_id="a1").one()
    resp = admin_client.post(f"/admin/users/{admin.id}/delete",
                             data={"confirm_employee_id": "a1", "unfinished": "unassign"},
                             follow_redirects=True)
    assert b"own account" in resp.data
    db_session.expire_all()
    assert admin.is_deleted is False


def test_search_and_pagination(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    for index in range(25):
        make_user(employee_id=f"10{index:02d}", name_en=f"Person{index}", group=group,
                  must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/users").get_data(as_text=True)
    assert "Person0" in html
    assert "Next" in html
    page2 = admin_client.get("/admin/users?page=2").get_data(as_text=True)
    assert "Person20" in page2 or "Person21" in page2
    found = admin_client.get("/admin/users?search=1003").get_data(as_text=True)
    assert "Person3" in found
