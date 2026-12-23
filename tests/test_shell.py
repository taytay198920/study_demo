import pytest

from app.utils.labels import Role


@pytest.fixture()
def logged(client, make_user, make_group, db_session):
    def _log(role=Role.MEMBER, name_en="Loren", employee_id="s1", group=None):
        user = make_user(
            employee_id=employee_id,
            name_en=name_en,
            role=role,
            group=group,
            password="secret123",
            must_change_password=False,
        )
        db_session.commit()
        client.post("/auth/login", data={"employee_id": employee_id, "password": "secret123"})
        return user

    return _log


def test_navbar_shows_circular_avatar_and_welcome(client, logged):
    logged(role=Role.DRI, name_en="Loren Zhang", employee_id="d1")
    html = client.get("/dri/").get_data(as_text=True)
    assert "Welcome, Loren Zhang" in html
    assert "rounded-circle" in html or "avatar-initials" in html
    assert "LZ" in html  # initials fallback when no avatar is uploaded
    assert 'lang="en"' in html


def test_navbar_is_role_aware(client, logged):
    logged(role=Role.MEMBER, name_en="Amy", employee_id="m1")
    member_html = client.get("/member/").get_data(as_text=True)
    assert ">Home<" in member_html
    assert ">Groups<" not in member_html
    assert ">Users<" not in member_html
    client.post("/auth/logout")

    logged(role=Role.DRI, name_en="Tom", employee_id="d2")
    dri_html = client.get("/dri/").get_data(as_text=True)
    assert ">Home<" in dri_html
    assert ">Groups<" not in dri_html


def test_admin_nav_lists_registered_endpoints_only(client, logged):
    """nav_items() filters by what is actually registered, so links appear as tasks land.

    Task 7: nothing registered. Task 9 adds Groups. Task 10 adds Users.
    Task 11 adds Audit. Phase 2 will add All Tasks.
    """
    logged(role=Role.ADMIN, name_en="Admin", employee_id="a1")
    html = client.get("/admin/").get_data(as_text=True)
    assert "Welcome, Admin" in html
    assert ">Groups<" in html and ">Users<" in html and ">Audit<" in html
    assert ">All Tasks<" not in html  # admin.tasks arrives in Phase 2


def test_every_navbar_link_resolves(app, client, logged):
    dri = logged(role=Role.DRI, name_en="Tom", employee_id="a2")
    from app.utils.web import nav_items

    with app.test_request_context("/"):  # nav_items calls url_for()
        items = nav_items(dri)
    assert [item["endpoint"] for item in items] == ["dri.home"]  # Phase 2 adds the rest
    for item in items:
        assert client.get(item["url"]).status_code != 404, item


def test_nav_items_skips_unregistered_endpoints(app, logged):
    from app.utils.web import NAV_BY_ROLE, nav_items

    user = logged(role=Role.ADMIN, name_en="Admin", employee_id="a3")
    with app.test_request_context("/"):
        items = nav_items(user)
    endpoints = {item["endpoint"] for item in items}
    assert endpoints <= {endpoint for _, endpoint in NAV_BY_ROLE[Role.ADMIN]}
    assert "admin.tasks" not in endpoints  # Phase 2


def test_member_home_is_blank_placeholder(client, logged):
    logged(role=Role.MEMBER, employee_id="m2")
    html = client.get("/member/").get_data(as_text=True)
    assert "Coming soon" in html
    assert "<table" not in html


def test_flash_partial_renders_categories(client, logged):
    logged(role=Role.MEMBER, employee_id="m3")
    client.post("/auth/logout")
    html = client.get("/auth/login").get_data(as_text=True)
    assert "You have been logged out." in html
    assert "alert-info" in html


def test_static_assets_are_served_and_local(client):
    for path in (
        "/static/css/bootstrap.min.css",
        "/static/js/bootstrap.bundle.min.js",
        "/static/icons/font/bootstrap-icons.min.css",
        "/static/css/app.css",
        "/static/js/app.js",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
    html = client.get("/auth/login").get_data(as_text=True)
    assert "https://" not in html.split("<form")[0]  # no CDN references in head


def test_app_css_defines_avatar_styles(client):
    css = client.get("/static/css/app.css").get_data(as_text=True)
    assert ".avatar-initials" in css
    assert ".app-avatar" in css


def test_pagination_partial_renders(app):
    from flask import render_template_string

    with app.test_request_context("/?page=2"):
        html = render_template_string(
            '{% from "partials/_pagination.html" import pagination %}'
            '{{ pagination(page=2, pages=5, endpoint="member.home") }}'
        )
    assert "Previous" in html and "Next" in html and "page=3" in html


def test_403_page_uses_shell_for_authenticated_user(client, logged):
    logged(role=Role.MEMBER, employee_id="m4")
    resp = client.get("/admin/")
    assert resp.status_code == 403
    assert b"navbar" in resp.data


def test_profile_page_renders_for_every_role(client, logged):
    user = logged(role=Role.MEMBER, name_en="Amy Lin", employee_id="m5")
    resp = client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Amy Lin" in html and user.employee_id in html
