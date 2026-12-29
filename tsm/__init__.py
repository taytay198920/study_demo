"""TSM - Test Management System application factory."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Mapping

from flask import Flask, render_template
from flask_login import LoginManager
from flask_wtf import CSRFProtect

from .config import get_config
from .db import db, init_db, retry_stats, sqlite_status

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "warning"

csrf = CSRFProtect()


def _ensure_dirs(app: Flask) -> None:
    for key in ("UPLOAD_DIR", "LOG_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)


def _configure_logging(app: Flask) -> None:
    if app.config.get("TESTING"):
        return
    handler = RotatingFileHandler(
        Path(app.config["LOG_DIR"]) / "tsm.log", maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def _register_blueprints(app: Flask) -> None:
    from .views.account import account_bp
    from .views.admin import admin_bp
    from .views.auth import auth_bp
    from .views.cases import cases_bp
    from .views.execute import execute_bp
    from .views.group import group_bp
    from .views.main import main_bp
    from .views.plans import plans_bp
    from .views.tags import tags_bp

    for bp in (main_bp, auth_bp, account_bp, cases_bp, plans_bp, execute_bp, group_bp, tags_bp, admin_bp):
        app.register_blueprint(bp)


def _query_string(**overrides) -> str:
    """Current query string with `overrides` merged in (for pagination links)."""
    from urllib.parse import urlencode

    from flask import request

    args = request.args.to_dict(flat=True)
    args.update({k: v for k, v in overrides.items() if v is not None})
    return urlencode({k: v for k, v in args.items() if v not in ("", None)})


def _register_template_helpers(app: Flask) -> None:
    from .models import PLAN_STATUS_LABELS, RESULT_LABELS
    from .security import ROLE_LABELS
    from .timeutil import fmt_date, fmt_dt

    app.jinja_env.filters.update(
        fmt_dt=fmt_dt,
        fmt_date=fmt_date,
        result_label=lambda v: RESULT_LABELS.get(v, v or ""),
        plan_status_label=lambda v: PLAN_STATUS_LABELS.get(v, v or ""),
        role_label=lambda v: ROLE_LABELS.get(v, v or ""),
    )
    app.jinja_env.globals.update(sqlite_status=sqlite_status, qs=_query_string)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors.html", code=403, message="You do not have access to this page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors.html", code=404, message="Page not found."), 404

    @app.errorhandler(409)
    def conflict(e):
        return render_template("errors.html", code=409, message=getattr(e, "description", "Conflict.")), 409

    @app.errorhandler(500)
    def server_error(_e):
        return render_template("errors.html", code=500, message="Internal server error."), 500


def create_app(config_name: str = "dev", overrides: Mapping[str, Any] | None = None) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(get_config(config_name))
    if overrides:
        app.config.update(overrides)

    _ensure_dirs(app)
    _configure_logging(app)
    init_db(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from . import models  # noqa: F401  (register mappers / create_all)

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(models.User, int(user_id))

    _register_template_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)

    @app.route("/healthz")
    def healthz():
        return {"status": "ok", "database": sqlite_status(), "write_retries": retry_stats()}

    return app
