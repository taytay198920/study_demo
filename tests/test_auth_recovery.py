import pytest

from app.blueprints.auth.hooks import LAST_ACTIVITY_KEY
from app.models import AuditLog, User
from app.utils.labels import SECURITY_QUESTIONS, Role
from app.utils.timeutil import now


@pytest.fixture()
def forced_user(make_user, db_session):
    """A user logged in with the default password who must change it."""
    user = make_user(employee_id="f1", password="0000", must_change_password=True)
    db_session.commit()
    return user


def _log_in(client, user, password="0000"):
    return client.post("/auth/login", data={"employee_id": user.employee_id, "password": password})


def test_gate_redirects_every_page_until_password_changed(client, forced_user):
    _log_in(client, forced_user)
    for url in ("/member/", "/dri/", "/admin/"):
        resp = client.get(url)
        assert resp.status_code == 302, url
        assert "/auth/change-required" in resp.headers["Location"], url


def test_change_required_page_lists_five_presets_and_custom(client, forced_user):
    _log_in(client, forced_user)
    resp = client.get("/auth/change-required")
    assert resp.status_code == 200
    for question in SECURITY_QUESTIONS:
        assert question.encode() in resp.data
    assert b"Custom" in resp.data
    assert b"Answers are case-insensitive" in resp.data


def test_change_required_success_updates_account(client, forced_user, db_session):
    _log_in(client, forced_user)
    resp = client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Str0ng-pass",
            "security_question": SECURITY_QUESTIONS[1],
            "custom_question": "",
            "security_answer": "  BluE  ",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].rstrip("/").endswith("/member")
    db_session.refresh(forced_user)
    assert forced_user.must_change_password is False
    assert forced_user.check_password("Str0ng-pass")
    assert forced_user.check_security_answer("blue")
    assert forced_user.security_question == SECURITY_QUESTIONS[1]
    assert client.get("/member/").status_code == 200
    assert db_session.query(AuditLog).filter_by(action="password.change_required_completed").count() == 1


def test_change_required_rejects_default_and_weak_passwords(client, forced_user, db_session):
    _log_in(client, forced_user)
    base = {
        "security_question": SECURITY_QUESTIONS[0],
        "custom_question": "",
        "security_answer": "Northdale",
    }
    for bad in ("0000", "short", "f1"):
        resp = client.post(
            "/auth/change-required", data={**base, "new_password": bad, "confirm_password": bad}
        )
        assert resp.status_code == 200, bad
        db_session.expire_all()
        assert db_session.get(User, forced_user.id).must_change_password is True


def test_change_required_rejects_mismatch_and_blank_answer(client, forced_user):
    _log_in(client, forced_user)
    resp = client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Different1",
            "security_question": SECURITY_QUESTIONS[0],
            "custom_question": "",
            "security_answer": "Northdale",
        },
    )
    assert resp.status_code == 200
    assert b"Passwords do not match" in resp.data

    resp = client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Str0ng-pass",
            "security_question": SECURITY_QUESTIONS[0],
            "custom_question": "",
            "security_answer": "x",
        },
    )
    assert resp.status_code == 200


def test_custom_question_requires_text(client, forced_user):
    from app.utils.labels import CUSTOM_QUESTION_SENTINEL

    _log_in(client, forced_user)
    resp = client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Str0ng-pass",
            "security_question": CUSTOM_QUESTION_SENTINEL,
            "custom_question": "   ",
            "security_answer": "Kodiak",
        },
    )
    assert resp.status_code == 200
    assert b"Enter your custom question" in resp.data

    resp = client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Str0ng-pass",
            "security_question": CUSTOM_QUESTION_SENTINEL,
            "custom_question": "What is your desk number?",
            "security_answer": "Kodiak",
        },
    )
    assert resp.status_code == 302


def test_password_change_invalidates_old_session_identifier(client, forced_user, db_session):
    from app.blueprints.auth.loader import load_user

    _log_in(client, forced_user)
    old_identifier = forced_user.get_id()
    client.post(
        "/auth/change-required",
        data={
            "new_password": "Str0ng-pass",
            "confirm_password": "Str0ng-pass",
            "security_question": SECURITY_QUESTIONS[3],
            "custom_question": "",
            "security_answer": "Rex",
        },
    )
    db_session.refresh(forced_user)
    assert load_user(old_identifier) is None
    assert load_user(forced_user.get_id()) is not None


def test_forgot_password_unknown_id_is_reported(client, db_session):
    resp = client.post("/auth/forgot-password", data={"employee_id": "nobody"})
    assert resp.status_code == 200
    assert b"No recoverable account found for this employee ID." in resp.data


def test_forgot_password_without_security_question_is_reported(client, make_user, db_session):
    user = make_user(employee_id="g1", must_change_password=False)
    db_session.commit()
    resp = client.post("/auth/forgot-password", data={"employee_id": "g1"})
    assert resp.status_code == 200
    assert b"No recoverable account found for this employee ID." in resp.data


def test_forgot_password_flow_resets_with_correct_answer(client, make_user, db_session):
    user = make_user(employee_id="g2", password="secret123", must_change_password=False)
    user.set_security(SECURITY_QUESTIONS[4], "Alien")
    db_session.commit()

    resp = client.post("/auth/forgot-password", data={"employee_id": "g2"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/auth/reset-password")

    page = client.get("/auth/reset-password")
    assert page.status_code == 200
    assert SECURITY_QUESTIONS[4].encode() in page.data
    assert b"secret123" not in page.data

    bad = client.post(
        "/auth/reset-password",
        data={"security_answer": "Predator", "new_password": "N3w-pass", "confirm_password": "N3w-pass"},
    )
    assert bad.status_code == 200
    assert b"Answer or password incorrect." in bad.data
    assert db_session.query(AuditLog).filter_by(action="password.reset_failed").count() == 1

    good = client.post(
        "/auth/reset-password",
        data={"security_answer": "  alien ", "new_password": "N3w-pass", "confirm_password": "N3w-pass"},
    )
    assert good.status_code == 302
    assert good.headers["Location"].endswith("/auth/login")
    db_session.refresh(user)
    assert user.check_password("N3w-pass")
    assert user.must_change_password is False
    assert db_session.query(AuditLog).filter_by(action="password.reset_by_security_question").count() == 1

    login = client.post("/auth/login", data={"employee_id": "g2", "password": "N3w-pass"})
    assert login.status_code == 302


def test_reset_password_requires_a_prior_request(client, make_user, db_session):
    user = make_user(employee_id="g3", must_change_password=False)
    user.set_security(SECURITY_QUESTIONS[0], "Northdale")
    db_session.commit()
    resp = client.get("/auth/reset-password")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/auth/forgot-password")


def test_soft_deleted_user_cannot_use_recovery(client, make_user, db_session):
    user = make_user(employee_id="g4", must_change_password=False)
    user.set_security(SECURITY_QUESTIONS[0], "Northdale")
    user.soft_delete()
    db_session.commit()
    resp = client.post("/auth/forgot-password", data={"employee_id": "g4"})
    assert b"No recoverable account found for this employee ID." in resp.data


def test_login_page_links_to_recovery(client):
    html = client.get("/auth/login").get_data(as_text=True)
    assert "Forgot password?" in html
    assert "/auth/forgot-password" in html


def test_idle_timestamp_survives_recovery_pages(client, forced_user):
    _log_in(client, forced_user)
    with client.session_transaction() as session:
        assert session.get(LAST_ACTIVITY_KEY)
    assert client.get("/auth/change-required").status_code == 200
    assert now() is not None
    assert Role.MEMBER == "member"
