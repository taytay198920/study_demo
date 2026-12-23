"""Application factory for the Test Management System."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Mapping

from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine

from .config import get_config
from .extensions import csrf, db, login_manager, migrate

_PRAGMA_INSTALLED = False


def _install_sqlite_pragmas() -> None:
    """Enable foreign keys, WAL and a busy timeout on every sqlite connection."""
    global _PRAGMA_INSTALLED
    if _PRAGMA_INSTALLED:
        return

    @event.listens_for(Engine, "connect")
    def _set_pragmas(dbapi_connection, connection_record):  # noqa: ANN001
        if not isinstance(dbapi_connection, sqlite3.Connection):
            return
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    _PRAGMA_INSTALLED = True


def _ensure_runtime_dirs(app: Flask) -> None:
    for key in ("AVATAR_DIR", "IMPORT_TMP_DIR", "LOG_DIR", "ASSET_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)


def _configure_logging(app: Flask) -> None:
    """Rotating file log in LOG_DIR plus the app logger (spec §7)."""
    import logging
    from logging.handlers import RotatingFileHandler

    if app.config.get("TESTING"):
        return
    handler = RotatingFileHandler(
        Path(app.config["LOG_DIR"]) / "app.log", maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def _register_blueprints(app: Flask) -> None:
    from .blueprints.admin import admin_bp
    from .blueprints.auth import auth_bp
    from .blueprints.dri import dri_bp
    from .blueprints.health import health_bp
    from .blueprints.member import member_bp
    from .blueprints.profile import profile_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(dri_bp)
    app.register_blueprint(member_bp)
    app.register_blueprint(profile_bp)


def _register_error_handlers(app: Flask) -> None:
    from flask import render_template

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("errors/500.html"), 500


def _register_template_helpers(app: Flask) -> None:
    from .utils.labels import CASE_RESULT_LABELS, CASE_STATUS_LABELS, ROLE_LABELS, TASK_STATUS_LABELS
    from .utils.timeutil import fmt_date, fmt_dt
    from .utils.web import home_url, nav_items

    app.jinja_env.globals.update(home_url=home_url, nav_items=nav_items, fmt_dt=fmt_dt, fmt_date=fmt_date)
    app.jinja_env.filters.update(
        result_label=lambda value: CASE_RESULT_LABELS.get(value, value or ""),
        case_status_label=lambda value: CASE_STATUS_LABELS.get(value, value or ""),
        task_status_label=lambda value: TASK_STATUS_LABELS.get(value, value or ""),
        role_label=lambda value: ROLE_LABELS.get(value, value or ""),
    )


def create_app(config_name: str = "dev", overrides: Mapping[str, Any] | None = None) -> Flask:
    app = Flask(
        __name__,
        static_folder="../static",
        static_url_path="/static",
        template_folder="templates",
    )
    app.config.from_object(get_config(config_name))
    if overrides:
        app.config.update(overrides)

    _install_sqlite_pragmas()
    _ensure_runtime_dirs(app)
    _configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    from . import models  # noqa: F401  (registers mappers for Alembic/create_all)

    _register_template_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)

    from .blueprints.auth.hooks import register_auth_hooks
    from .cli import register_cli

    register_auth_hooks(app)
    register_cli(app)
    return app
