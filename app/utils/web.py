"""Small request-scoped helpers shared by blueprints."""

from __future__ import annotations

from urllib.parse import urlparse

from flask import current_app, flash, request, url_for
from wtforms import Form

from app.utils.labels import Role


def request_ip() -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or "")[:64] or None


def flash_errors(form: Form) -> None:
    """Flash every field error as an English danger message."""
    for field_errors in form.errors.values():
        for error in field_errors:
            flash(str(error), "danger")


def safe_next(target: str | None, default: str) -> str:
    """Allow only same-origin relative redirects (open-redirect guard)."""
    if not target:
        return default
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return default
    if not target.startswith("/") or target.startswith("//"):
        return default
    return target


def home_endpoint(user) -> str:
    """Landing endpoint for a role (spec §M0 login redirect)."""
    return {Role.ADMIN: "admin.home", Role.DRI: "dri.home"}.get(user.role, "member.home")


def home_url(user) -> str:
    return url_for(home_endpoint(user))


NAV_BY_ROLE: dict[str, tuple[tuple[str, str], ...]] = {
    Role.ADMIN: (
        ("Groups", "admin.groups"),
        ("Users", "admin.users"),
        ("All Tasks", "admin.tasks"),
        ("Audit", "admin.audit"),
    ),
    Role.DRI: (
        ("Home", "dri.home"),
        ("Members", "dri.members"),
        ("Tasks", "dri.tasks"),
        ("Dashboard", "dri.dashboard"),
        ("History", "dri.history"),
        ("Reports", "dri.reports"),
    ),
    Role.MEMBER: (
        ("Home", "member.home"),
        ("My Tasks", "member.my_tasks"),
    ),
}


def registered_endpoints() -> set[str]:
    return {rule.endpoint for rule in current_app.url_map.iter_rules()}


def nav_items(user) -> list[dict]:
    """Nav links for the user's role, skipping endpoints that do not exist yet.

    Must be called inside a request (or app.test_request_context) because it uses
    request.endpoint and url_for.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return []
    available = registered_endpoints()
    items: list[dict] = []
    for label, endpoint in NAV_BY_ROLE.get(user.role, ()):
        if endpoint not in available:
            continue
        items.append(
            {
                "label": label,
                "endpoint": endpoint,
                "url": url_for(endpoint),
                "active": request.endpoint == endpoint or endpoint.split(".")[0] == request.blueprint,
            }
        )
    return items
