import pytest

from app.models import User
from app.utils.labels import Role

# NOTE: the "anonymous users are redirected to the login page" test lives in
# tests/test_auth_login.py (Task 5), because Flask-Login resolves login_view
# ("auth.login") with url_for() and that endpoint does not exist until Task 5.


@pytest.fixture()
def logged_in(app, make_user, db_session):
    """Return a helper that logs a freshly built user in through the real loader."""

    def _login(user: User):
        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = user.get_id()
            session["_fresh"] = True
        return client

    return _login


def test_admin_home_allows_admin_only(logged_in, make_user, db_session):
    admin = make_user(employee_id="a1", role=Role.ADMIN, must_change_password=False)
    dri = make_user(employee_id="d1", role=Role.DRI, must_change_password=False)
    member = make_user(employee_id="m1", role=Role.MEMBER, must_change_password=False)
    db_session.commit()

    assert logged_in(admin).get("/admin/").status_code == 200
    assert logged_in(dri).get("/admin/").status_code == 403
    assert logged_in(member).get("/admin/").status_code == 403


def test_dri_home_allows_dri_and_admin(logged_in, make_user, make_group, db_session):
    group = make_group()
    dri = make_user(employee_id="d1", role=Role.DRI, group=group, must_change_password=False)
    group.dri_id = dri.id
    admin = make_user(employee_id="a1", role=Role.ADMIN, must_change_password=False)
    member = make_user(employee_id="m1", role=Role.MEMBER, group=group, must_change_password=False)
    db_session.commit()

    assert logged_in(dri).get("/dri/").status_code == 200
    assert logged_in(admin).get("/dri/").status_code == 200
    assert logged_in(member).get("/dri/").status_code == 403


def test_member_home_allows_every_authenticated_role(logged_in, make_user, db_session):
    member = make_user(employee_id="m1", must_change_password=False)
    db_session.commit()
    assert logged_in(member).get("/member/").status_code == 200


def test_loader_rejects_stale_token_version(app, make_user, db_session):
    from app.blueprints.auth.loader import load_user

    user = make_user(employee_id="t1", must_change_password=False)
    db_session.commit()
    assert load_user(user.get_id()).id == user.id

    user.bump_token_version()
    db_session.commit()
    assert load_user(f"{user.id}-0") is None
    assert load_user(user.get_id()).id == user.id


def test_loader_rejects_soft_deleted_and_inactive(app, make_user, db_session):
    from app.blueprints.auth.loader import load_user

    deleted = make_user(employee_id="t2", must_change_password=False)
    db_session.commit()
    deleted.soft_delete()
    db_session.commit()
    assert load_user(deleted.get_id()) is None

    inactive = make_user(employee_id="t3", must_change_password=False, is_active=False)
    db_session.commit()
    assert load_user(inactive.get_id()) is None


def test_loader_rejects_malformed_identifier(app):
    from app.blueprints.auth.loader import load_user

    assert load_user("not-a-number") is None
    assert load_user("") is None
    assert load_user("999999-0") is None


def test_error_pages_render(client):
    resp = client.get("/definitely-not-a-page")
    assert resp.status_code == 404
    assert b"Page not found" in resp.data


def test_safe_next_blocks_external_redirects(app):
    from app.utils.web import safe_next

    with app.test_request_context("/"):
        assert safe_next("https://evil.example.com/x", "/admin/") == "/admin/"
        assert safe_next("//evil.example.com", "/admin/") == "/admin/"
        assert safe_next("/profile", "/admin/") == "/profile"
        assert safe_next(None, "/admin/") == "/admin/"


def test_home_url_maps_roles(app, make_user, db_session):
    from app.utils.web import home_url

    admin = make_user(employee_id="h1", role=Role.ADMIN, must_change_password=False)
    dri = make_user(employee_id="h2", role=Role.DRI, must_change_password=False)
    member = make_user(employee_id="h3", role=Role.MEMBER, must_change_password=False)
    db_session.commit()
    with app.test_request_context("/"):  # url_for needs a request context
        assert home_url(admin).rstrip("/") == "/admin"
        assert home_url(dri).rstrip("/") == "/dri"
        assert home_url(member).rstrip("/") == "/member"
