import io

import pytest
from PIL import Image

from app.models import AuditLog
from app.utils.labels import SECURITY_QUESTIONS, Role


@pytest.fixture()
def me(client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    dri = make_user(employee_id="d1", name_en="Tom", role=Role.DRI, group=group,
                    password="secret123", must_change_password=False)
    group.dri_id = dri.id
    user = make_user(employee_id="m1", name_en="Loren", role=Role.MEMBER, group=group,
                     password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    return user


def _png_bytes(width=320, height=160):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (10, 120, 200)).save(buffer, "PNG")
    buffer.seek(0)
    return buffer


def test_profile_shows_readonly_employee_id_and_group(client, me):
    html = client.get("/profile").get_data(as_text=True)
    assert "Loren" in html and "m1" in html and "Docking" in html
    assert "Tom" in html  # the member's DRI
    assert 'name="employee_id"' not in html


def test_update_details_persists_and_audits(client, me, db_session):
    resp = client.post("/profile/details", data={"name_en": "Loren Zhang"}, follow_redirects=True)
    assert resp.status_code == 200
    db_session.refresh(me)
    assert me.name_en == "Loren Zhang"
    assert db_session.query(AuditLog).filter_by(action="user.profile_updated").count() == 1


def test_update_details_rejects_blank_name(client, me, db_session):
    client.post("/profile/details", data={"name_en": "   "}, follow_redirects=True)
    db_session.refresh(me)
    assert me.name_en == "Loren"


def test_avatar_upload_and_serving(client, me, app, db_session):
    resp = client.post("/profile/avatar", data={"avatar": (_png_bytes(), "me.png")},
                       content_type="multipart/form-data", follow_redirects=True)
    assert resp.status_code == 200
    db_session.refresh(me)
    assert me.avatar_path and me.avatar_path.endswith(".webp")
    assert (app.config["AVATAR_DIR"] / me.avatar_path).exists()

    fetched = client.get(f"/profile/avatar/{me.avatar_path}")
    assert fetched.status_code == 200
    assert fetched.mimetype == "image/webp"

    html = client.get("/profile").get_data(as_text=True)
    assert "app-avatar" in html and me.avatar_path in html


def test_avatar_upload_rejects_gif(client, me, db_session):
    resp = client.post("/profile/avatar", data={"avatar": (io.BytesIO(b"GIF89a\x00\x00"), "anim.gif")},
                       content_type="multipart/form-data", follow_redirects=True)
    assert b"Unsupported file type" in resp.data
    db_session.refresh(me)
    assert me.avatar_path is None


def test_avatar_remove_clears_field_and_file(client, me, app, db_session):
    client.post("/profile/avatar", data={"avatar": (_png_bytes(), "me.png")},
                content_type="multipart/form-data", follow_redirects=True)
    db_session.refresh(me)
    stored = app.config["AVATAR_DIR"] / me.avatar_path
    assert stored.exists()
    client.post("/profile/avatar/remove", data={}, follow_redirects=True)
    db_session.refresh(me)
    assert me.avatar_path is None
    assert not stored.exists()


def test_change_password_requires_current_and_forces_relogin(client, me, db_session):
    bad = client.post("/profile/password", data={"current_password": "wrong",
                                                 "new_password": "N3w-pass",
                                                 "confirm_password": "N3w-pass"},
                      follow_redirects=True)
    assert b"Current password is incorrect." in bad.data

    old_identifier = me.get_id()
    resp = client.post("/profile/password", data={"current_password": "secret123",
                                                  "new_password": "N3w-pass",
                                                  "confirm_password": "N3w-pass"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/auth/login")
    assert client.get("/profile").status_code == 302  # logged out

    db_session.refresh(me)
    assert me.check_password("N3w-pass")
    from app.blueprints.auth.loader import load_user

    assert load_user(old_identifier) is None
    assert db_session.query(AuditLog).filter_by(action="password.self_changed").count() == 1


def test_change_password_rejects_default_value(client, me, db_session):
    resp = client.post("/profile/password", data={"current_password": "secret123",
                                                  "new_password": "0000",
                                                  "confirm_password": "0000"},
                       follow_redirects=True)
    assert b"default password" in resp.data
    db_session.refresh(me)
    assert me.check_password("secret123")


def test_update_security_question(client, me, db_session):
    resp = client.post("/profile/security", data={"current_password": "secret123",
                                                  "security_question": SECURITY_QUESTIONS[2],
                                                  "custom_question": "",
                                                  "security_answer": "Shanghai"},
                       follow_redirects=True)
    assert resp.status_code == 200
    db_session.refresh(me)
    assert me.security_question == SECURITY_QUESTIONS[2]
    assert me.check_security_answer("shanghai")
    assert db_session.query(AuditLog).filter_by(action="security.updated").count() == 1


def test_update_security_requires_current_password(client, me, db_session):
    client.post("/profile/security", data={"current_password": "nope",
                                           "security_question": SECURITY_QUESTIONS[0],
                                           "custom_question": "",
                                           "security_answer": "Northdale"},
                follow_redirects=True)
    db_session.refresh(me)
    assert me.security_question is None


def test_dri_profile_hides_dri_row_and_shows_group(client, make_user, make_group, db_session):
    group = make_group(name="Card Reader")
    dri = make_user(employee_id="d9", name_en="Dana", role=Role.DRI, group=group,
                    password="secret123", must_change_password=False)
    group.dri_id = dri.id
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "d9", "password": "secret123"})
    html = client.get("/profile").get_data(as_text=True)
    assert "Card Reader" in html
    assert "Your DRI" not in html


def test_forced_change_user_may_read_profile_but_not_post(client, make_user, db_session):
    user = make_user(employee_id="f9", password="0000", must_change_password=True)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "f9", "password": "0000"})
    assert client.get("/profile").status_code == 200
    resp = client.post("/profile/details", data={"name_en": "New Name"})
    assert resp.status_code == 302
    assert "/auth/change-required" in resp.headers["Location"]
