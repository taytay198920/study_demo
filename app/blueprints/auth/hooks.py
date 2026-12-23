"""Request hooks: idle timeout (Task 5) and the forced password change gate (Task 6)."""

from __future__ import annotations

from datetime import datetime

from flask import Flask, current_app, flash, redirect, request, session, url_for
from flask_login import current_user, logout_user

from app.utils.timeutil import now

IDLE_EXEMPT_KEY = "idle_exempt"
LAST_ACTIVITY_KEY = "last_activity"

_IDLE_EXEMPT_ENDPOINTS = {"static", "health.healthz", "auth.login", "auth.logout"}

CHANGE_REQUIRED_EXEMPT = frozenset(
    {
        "static",
        "health.healthz",
        "auth.login",
        "auth.logout",
        "auth.change_required",
        "auth.forgot_password",
        "auth.reset_password",
    }
)


def register_auth_hooks(app: Flask) -> None:
    @app.before_request
    def enforce_idle_timeout():
        if request.endpoint in _IDLE_EXEMPT_ENDPOINTS:
            return None
        if not current_user.is_authenticated:
            session.pop(LAST_ACTIVITY_KEY, None)
            return None
        if session.get(IDLE_EXEMPT_KEY):
            session[LAST_ACTIVITY_KEY] = now().isoformat()
            return None

        raw = session.get(LAST_ACTIVITY_KEY)
        if raw:
            try:
                last_seen = datetime.fromisoformat(raw)
            except ValueError:
                last_seen = None
            if last_seen is not None and now() - last_seen > current_app.config["IDLE_TIMEOUT"]:
                logout_user()
                session.clear()
                flash("Session expired due to inactivity.", "warning")
                return redirect(url_for("auth.login"))

        session[LAST_ACTIVITY_KEY] = now().isoformat()
        return None

    @app.before_request
    def enforce_password_change():
        if not current_user.is_authenticated or not current_user.must_change_password:
            return None
        if request.endpoint in CHANGE_REQUIRED_EXEMPT:
            return None
        if request.method == "GET" and request.endpoint == "profile.index":
            return None  # spec §M0 allows read-only profile access
        return redirect(url_for("auth.change_required"))
