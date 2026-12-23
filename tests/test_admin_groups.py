import pytest

from app.models import Group
from app.utils.labels import Role


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_group_routes_require_admin(client, make_user, db_session):
    """One shared test client cannot hold two identities at once.

    login() redirects an already-authenticated session straight home without
    checking credentials (see test_authenticated_user_is_redirected_away_from_login),
    so switch identities explicitly: log in, assert, log out, log in as the other role.
    """
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    make_user(employee_id="m1", name_en="Amy", role=Role.MEMBER,
              password="secret123", must_change_password=False)
    db_session.commit()

    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    for url in ("/admin/groups", "/admin/groups/new"):
        assert client.get(url).status_code == 200, url

    client.post("/auth/logout")
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    for url in ("/admin/groups", "/admin/groups/new"):
        assert client.get(url).status_code == 403, url


def test_navbar_shows_groups_link_once_registered(admin_client):
    html = admin_client.get("/admin/").get_data(as_text=True)
    assert ">Groups<" in html
    assert "/admin/groups" in html


def test_create_group_through_ui(admin_client, db_session):
    resp = admin_client.post("/admin/groups/new", data={"name": "Docking", "description": "Docks"},
                             follow_redirects=True)
    assert resp.status_code == 200
    assert db_session.query(Group).filter_by(name="Docking").count() == 1
    assert b"Docking" in resp.data


def test_create_group_duplicate_shows_error(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    resp = admin_client.post("/admin/groups/new", data={"name": "Docking"}, follow_redirects=True)
    assert b"already exists" in resp.data
    assert db_session.query(Group).filter_by(name="Docking").count() == 1


def test_create_group_requires_name(admin_client, db_session):
    resp = admin_client.post("/admin/groups/new", data={"name": "   "}, follow_redirects=True)
    assert db_session.query(Group).count() == 0
    assert resp.status_code == 200


def test_edit_group(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    admin_client.post(f"/admin/groups/{group.id}/edit", data={"name": "Thunderbolt", "description": "TB5"})
    db_session.expire_all()
    assert db_session.get(Group, group.id).name == "Thunderbolt"


def test_delete_empty_group(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    resp = admin_client.post(f"/admin/groups/{group.id}/delete", data={}, follow_redirects=True)
    assert resp.status_code == 200
    assert db_session.get(Group, group.id) is None


def test_delete_group_with_member_is_blocked(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    make_user(employee_id="m9", group=group)
    db_session.commit()
    resp = admin_client.post(f"/admin/groups/{group.id}/delete", data={}, follow_redirects=True)
    assert b"cannot be deleted" in resp.data
    assert db_session.get(Group, group.id) is not None


def test_assign_dri_page_and_submit(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    member = make_user(employee_id="m9", name_en="Tom", group=group, must_change_password=False)
    db_session.commit()

    page = admin_client.get(f"/admin/groups/{group.id}/dri")
    assert page.status_code == 200
    assert b"Tom" in page.data

    resp = admin_client.post(f"/admin/groups/{group.id}/dri", data={"dri_id": str(member.id)},
                             follow_redirects=True)
    assert resp.status_code == 200
    db_session.expire_all()
    assert group.dri_id == member.id
    assert member.role == Role.DRI


def test_group_list_shows_counts_and_unassigned_dri(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    make_user(employee_id="m9", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/groups").get_data(as_text=True)
    assert "Docking" in html
    assert "Unassigned" in html   # no DRI assigned yet
    assert ">1<" in html          # the member count column


def test_unknown_group_returns_404(admin_client):
    assert admin_client.get("/admin/groups/9999/edit").status_code == 404
    assert admin_client.get("/admin/groups/9999/dri").status_code == 404
