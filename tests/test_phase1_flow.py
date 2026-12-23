"""End-to-end walk of every Phase 1 capability through the HTTP layer."""

from app.models import Group, User
from app.utils.labels import SECURITY_QUESTIONS, Role


def _login(client, employee_id, password):
    return client.post("/auth/login", data={"employee_id": employee_id, "password": password})


def test_phase1_end_to_end(app, client, db_session):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["init-db", "--admin-id", "0000", "--admin-name", "Admin"]).exit_code == 0

    # 1. admin first login is forced to change the password and set a security question
    resp = _login(client, "0000", "0000")
    assert "/auth/change-required" in resp.headers["Location"]
    resp = client.post("/auth/change-required", data={
        "new_password": "Adm1n-pass", "confirm_password": "Adm1n-pass",
        "security_question": SECURITY_QUESTIONS[1], "custom_question": "", "security_answer": "Green",
    })
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/admin")
    admin = db_session.query(User).filter_by(employee_id="0000").one()
    assert admin.must_change_password is False and admin.check_security_answer("green")

    # 2. admin creates a group, two members, and promotes one of them to DRI
    client.post("/admin/groups/new", data={"name": "Docking", "description": "Docks and hubs"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    client.post("/admin/users/new", data={"employee_id": "1001", "name_en": "Loren",
                                          "role": Role.MEMBER, "group_id": str(group.id)})
    client.post("/admin/users/new", data={"employee_id": "1002", "name_en": "Tom",
                                          "role": Role.MEMBER, "group_id": str(group.id)})
    loren = db_session.query(User).filter_by(employee_id="1001").one()
    client.post(f"/admin/groups/{group.id}/dri", data={"dri_id": str(loren.id)})
    db_session.expire_all()
    assert group.dri_id == loren.id and loren.role == Role.DRI

    # 3. the new DRI logs in with the default password and completes onboarding
    client.post("/auth/logout")
    resp = _login(client, "1001", "0000")
    assert "/auth/change-required" in resp.headers["Location"]
    client.post("/auth/change-required", data={
        "new_password": "L0ren-pass", "confirm_password": "L0ren-pass",
        "security_question": "__custom__", "custom_question": "What is your desk number?",
        "security_answer": "A-12",
    })
    db_session.expire_all()
    assert loren.security_question == "What is your desk number?"

    # 4. the DRI sees the placeholder home; a member sees the blank home
    assert client.get("/dri/").status_code == 200
    assert b"No in-progress tasks" in client.get("/dri/").data

    client.post("/auth/logout")
    _login(client, "1002", "0000")
    client.post("/auth/change-required", data={
        "new_password": "T0m-pass", "confirm_password": "T0m-pass",
        "security_question": SECURITY_QUESTIONS[3], "custom_question": "", "security_answer": "Rex",
    })
    html = client.get("/member/").get_data(as_text=True)
    assert "Coming soon" in html and "Welcome, Tom" in html

    # 5. the member updates their profile but cannot reach admin pages
    client.post("/profile/details", data={"name_en": "Tom Lee"})
    assert client.get("/admin/").status_code == 403

    # 6. the member forgets their password and recovers with the security answer
    client.post("/auth/logout")
    resp = client.post("/auth/forgot-password", data={"employee_id": "1002"})
    assert resp.headers["Location"].endswith("/auth/reset-password")
    resp = client.post("/auth/reset-password", data={"security_answer": "rex",
                                                     "new_password": "R3set-pass",
                                                     "confirm_password": "R3set-pass"})
    assert resp.headers["Location"].endswith("/auth/login")
    assert _login(client, "1002", "R3set-pass").status_code == 302

    # 7. admin soft-deletes and then restores the member
    client.post("/auth/logout")
    _login(client, "0000", "Adm1n-pass")
    tom = db_session.query(User).filter_by(employee_id="1002").one()
    client.post(f"/admin/users/{tom.id}/delete", data={"confirm_employee_id": "1002",
                                                       "unfinished": "unassign"},
                follow_redirects=True)
    db_session.expire_all()
    assert tom.is_deleted is True
    client.post("/auth/logout")
    assert b"Invalid employee ID or password" in _login(client, "1002", "R3set-pass").data

    _login(client, "0000", "Adm1n-pass")
    client.post(f"/admin/users/{tom.id}/restore", data={}, follow_redirects=True)
    db_session.expire_all()
    assert tom.is_deleted is False and tom.must_change_password is True

    # 8. the audit trail recorded the whole journey
    audit_html = client.get("/admin/audit").get_data(as_text=True)
    for action in ("user.created", "group.created", "group.dri_assigned",
                   "user.soft_deleted", "user.restored"):
        assert action in audit_html, action
