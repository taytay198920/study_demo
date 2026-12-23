from datetime import timedelta

from app.models import AuditLog
from app.utils.timeutil import now


def _member(make_user, db_session, **kw):
    kw.setdefault("must_change_password", False)
    user = make_user(password="secret123", **kw)
    db_session.commit()
    return user


def test_protected_homes_redirect_anonymous_to_login(client):
    for url in ("/admin/", "/dri/", "/member/"):
        resp = client.get(url)
        assert resp.status_code == 302, url
        assert "/auth/login" in resp.headers["Location"], url


def test_login_page_renders_remember_me(client):
    resp = client.get("/auth/login")
    assert resp.status_code == 200
    assert b"Remember me" in resp.data
    assert b"Only check this on your own device" in resp.data


def test_login_success_redirects_to_member_home(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m1")
    resp = login(user, password="secret123")
    assert resp.status_code == 302
    assert resp.headers["Location"].rstrip("/").endswith("/member")
    assert client.get("/member/").status_code == 200


def test_login_records_last_login_and_audit(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m2")
    assert user.last_login_at is None
    login(user, password="secret123")
    db_session.refresh(user)
    assert user.last_login_at is not None
    assert db_session.query(AuditLog).filter_by(action="auth.login").count() == 1


def test_login_with_wrong_password_is_rejected(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m3")
    resp = login(user, password="nope")
    assert resp.status_code == 200
    assert b"Invalid employee ID or password" in resp.data
    assert client.get("/member/").status_code == 302
    assert db_session.query(AuditLog).filter_by(action="auth.login_failed").count() == 1


def test_unknown_employee_id_is_rejected(client, db_session):
    resp = client.post("/auth/login", data={"employee_id": "9999", "password": "x"})
    assert resp.status_code == 200
    assert b"Invalid employee ID or password" in resp.data


def test_soft_deleted_user_cannot_log_in(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m4")
    user.soft_delete()
    db_session.commit()
    resp = login(user, password="secret123")
    assert b"Invalid employee ID or password" in resp.data


def test_inactive_user_cannot_log_in(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m5", is_active=False)
    resp = login(user, password="secret123")
    assert b"Invalid employee ID or password" in resp.data


def test_must_change_password_redirects_to_change_required(client, login, make_user, db_session):
    user = make_user(employee_id="m6", password="0000", must_change_password=True)
    db_session.commit()
    resp = login(user, password="0000")
    assert resp.status_code == 302
    assert "/auth/change-required" in resp.headers["Location"]


def test_remember_me_sets_permanent_session_and_cookie(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m7")
    resp = login(user, password="secret123", remember=True)
    # Flask-Login's default REMEMBER_COOKIE_NAME is "remember_token" (no underscore).
    cookies = resp.headers.getlist("Set-Cookie")
    assert any(c.startswith("remember_token=") for c in cookies)
    with client.session_transaction() as session:
        assert session.get("idle_exempt") is True
        assert session.get("_user_id") == user.get_id()


def test_without_remember_me_no_cookie_and_no_idle_exemption(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m8")
    resp = login(user, password="secret123")
    assert not any(c.startswith("remember_token=") for c in resp.headers.getlist("Set-Cookie"))
    with client.session_transaction() as session:
        assert not session.get("idle_exempt")
        assert session.get("last_activity")


def test_next_parameter_is_sanitised(client, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m9")
    resp = client.post(
        "/auth/login?next=https://evil.example.com/x",
        data={"employee_id": user.employee_id, "password": "secret123"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].rstrip("/").endswith("/member")

    # Log out first: an already-authenticated client is redirected home before
    # the form is even parsed, which would mask the next= handling.
    client.post("/auth/logout")
    resp = client.post(
        "/auth/login?next=/profile",
        data={"employee_id": user.employee_id, "password": "secret123"},
    )
    assert resp.headers["Location"].endswith("/profile")


def test_authenticated_user_is_redirected_away_from_login(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m10")
    login(user, password="secret123")
    resp = client.get("/auth/login")
    assert resp.status_code == 302
    assert resp.headers["Location"].rstrip("/").endswith("/member")


def test_idle_timeout_logs_out_after_eight_hours(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m11")
    login(user, password="secret123")
    stale = (now() - timedelta(hours=9)).isoformat()
    with client.session_transaction() as session:
        session["last_activity"] = stale
    resp = client.get("/member/")
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]
    follow = client.get("/auth/login", follow_redirects=True)
    assert b"Session expired due to inactivity." in follow.data


def test_idle_activity_is_refreshed_within_window(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m12")
    login(user, password="secret123")
    with client.session_transaction() as session:
        session["last_activity"] = (now() - timedelta(hours=1)).isoformat()
    assert client.get("/member/").status_code == 200
    with client.session_transaction() as session:
        refreshed = session["last_activity"]
    assert refreshed > (now() - timedelta(minutes=1)).isoformat()


def test_remembered_user_is_exempt_from_idle_timeout(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m13")
    login(user, password="secret123", remember=True)
    with client.session_transaction() as session:
        session["last_activity"] = (now() - timedelta(hours=20)).isoformat()
    assert client.get("/member/").status_code == 200


def test_logout_clears_session_and_redirects(client, login, make_user, db_session):
    user = _member(make_user, db_session, employee_id="m14")
    login(user, password="secret123")
    resp = client.post("/auth/logout")
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]
    assert client.get("/member/").status_code == 302
    assert db_session.query(AuditLog).filter_by(action="auth.logout").count() == 1


def test_idle_timeout_config_is_eight_hours(app):
    assert app.config["IDLE_TIMEOUT"] == timedelta(hours=8)
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(days=30)
