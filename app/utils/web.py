"""Small request-scoped helpers shared by blueprints."""

from __future__ import annotations

from urllib.parse import urlparse

from flask import flash, request, url_for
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
