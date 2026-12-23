# Phase 1 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the runnable skeleton of the Test Management System: app factory, configuration, complete data model with an Alembic baseline, authentication (login / Remember me / forced password change with security question / self-service reset), role-based access control, the Bootstrap 5 shell with role-aware navbar, profile management, and admin management of test groups and user accounts (soft delete + restore).

**Architecture:** Flask server-rendered monolith (spec §2 "方案 A"). One `app/` package: `models/` (SQLAlchemy), `services/` (pure business logic, no request context), `blueprints/` (routes, thin), `forms/` (WTForms), `utils/` (decorators, labels, time), `templates/` (Jinja2 + Bootstrap 5). SQLite in `instance/app.db` behind Flask-SQLAlchemy + Flask-Migrate. Every service function is unit-testable without a browser; routes are tested with the Flask test client.

**Tech Stack:** Python 3.13.13 · Flask 3.1.3 · Flask-Login 0.6.3 · Flask-SQLAlchemy 3.1.1 · Flask-Migrate 4.1.0 (alembic 1.20.1) · Flask-WTF 1.3.0 · SQLAlchemy 2.1.10 · Pillow 13.0.0 · pytest 9.2.0 · vendored Bootstrap 5 + Bootstrap Icons font.

**Spec:** `/Users/taylor/Desktop/study_demo/docs/superpowers/specs/2026-12-23-test-management-system-design.md` — read §2, §3, §4, §5, §6 (M0–M3, M10, M11), §7, §8 before starting. §M4–M9 are Phase 2–4 and are **not** implemented here (Phase 1 only creates their tables and placeholder home pages).

**Scope of this plan:** Phase 1 only (spec §9 row "P1 地基"). Phases 2–4 get their own plans after this one is verified.

## Global Constraints

Every task inherits these. Exact values are copied from the spec.

- **Runtime**: always use the repo venv — `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/flask`. Never `python3` from PATH, never install packages without asking.
- **Pinned versions** (write exactly these into `requirements.txt`): `Flask==3.1.3`, `Werkzeug==3.1.9`, `Jinja2==3.1.6`, `MarkupSafe==3.0.4`, `itsdangerous==2.2.0`, `click==8.5.1`, `blinker==1.9.0`, `Flask-Login==0.6.3`, `Flask-SQLAlchemy==3.1.1`, `Flask-Migrate==4.1.0`, `Flask-WTF==1.3.0`, `WTForms==3.3.2`, `SQLAlchemy==2.1.10`, `alembic==1.20.1`, `numbers-parser==4.23.2`, `openpyxl==3.1.5`, `pillow==13.0.0`, `pytest==9.2.0`, `iniconfig==2.3.1`, `pluggy==1.7.0`. `pandas`/`numpy` are installed but **not** used (spec §2: import path uses openpyxl directly).
- **UI language**: every user-facing string is **English** (spec §7). Design comments may be Chinese; flash messages, labels, buttons, table headers, error text, `alt`/`title` attributes must be English.
- **No CDN, no external network**: CSS/JS/icons come only from the vendored `static/` tree (`static/css/bootstrap.min.css`, `static/js/bootstrap.bundle.min.js`, `static/icons/font/bootstrap-icons.min.css`). No Google Fonts, no unpkg, no `<script src="https://...">`.
- **Datetimes**: always `from app.utils.timeutil import now, today`. These return **naive local time in `Asia/Shanghai`**. Never call `datetime.utcnow()` or `datetime.now()` directly, never store tz-aware datetimes (SQLite column is plain `DateTime`).
- **Passwords**: `generate_password_hash(raw, method="pbkdf2:sha256", salt_length=16)`; verify with `check_password_hash`. Default password for new/reset accounts is exactly `0000` (spec §M2) and `must_change_password=True`.
- **Session invalidation**: `User.get_id()` returns `f"{self.id}-{self.token_version}"`; bump `token_version` on self password change, admin reset, security reset, soft delete, and role change (spec D25).
- **Users are soft-deleted only** (`deleted_at`, `is_active=False`) — never `db.session.delete(user)` (spec D4).
- **Membership is single-group**: `users.group_id` is a single nullable FK; `NULL` means "unassigned pool" (spec M11).
- **CSRF**: `CSRFProtect` is global. Every form posts a CSRF token (`{{ form.hidden_tag() }}` or `{{ csrf_token() }}`); JSON endpoints read the `X-CSRFToken` header.
- **SQLite pragmas** on every connect: `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000` (spec §4.3).
- **File size**: keep every source file under ~250 lines. If a file would grow past that, split it by responsibility (spec §3).
- **TDD**: for each behaviour, write the failing test first, run it, then implement. No implementation step without a test except pure markup/config, which gets a render or smoke test.
- **Commits**: Conventional Commits (`feat:`, `test:`, `chore:`, `docs:`). One commit at the end of each task, containing exactly that task's files. Never commit `.venv/`, `instance/`, `uploads/`, `.DS_Store`, `__pycache__/`.
- **Verification before claiming done**: run `.venv/bin/pytest -q` at the end of every task and paste the summary line into the task log. A task is not finished until the whole suite is green.
- **Git sandbox note**: `.git` is read-only in the Codex sandbox; `git add`/`git commit` need an approval prompt. Batch the task's files into one commit to minimise prompts.

## File Structure (Phase 1)

New files, and the single responsibility of each:

| Path | Responsibility |
|---|---|
| `requirements.txt` | Pinned runtime + test dependencies |
| `run.py` | WSGI/dev entrypoint: `create_app(os.environ.get("TMS_CONFIG", "dev"))` |
| `README.md` | Setup, init-db, run, test instructions (English UI, Chinese notes allowed) |
| `pytest.ini` | pytest config: `testpaths = tests`, filterwarnings |
| `app/__init__.py` | `create_app(config_name, overrides)`; extension init, blueprint registration, template helpers, request hooks, error handlers, CLI registration, sqlite pragmas |
| `app/config.py` | `Config`/`DevConfig`/`TestConfig`/`ProdConfig`, `get_config()`, secret-key file handling |
| `app/extensions.py` | `db`, `migrate`, `login_manager`, `csrf` singletons + login manager wiring |
| `app/utils/labels.py` | Role/status/result constants, display labels, `SECURITY_QUESTIONS`, `DEFAULT_PASSWORD` |
| `app/utils/timeutil.py` | `now()`, `today()`, `fmt_dt()`, `fmt_date()` in Asia/Shanghai |
| `app/utils/decorators.py` | `roles_required(*roles)`, `dri_or_admin` |
| `app/utils/web.py` | `request_ip()`, `flash_errors(form)`, `next_url()` safe-redirect helper |
| `app/models/user.py` | `User` (auth, role, group link, soft delete, token_version, security question) |
| `app/models/group.py` | `Group` (name, description, `dri_id`) |
| `app/models/catalog.py` | `Tag`, `Task`, `task_tags`, `TestCase`, `ImportBatch` (tables only in P1; used from P2) |
| `app/models/assignment.py` | `Assignment` (execution record; tables only in P1, used from P3) |
| `app/models/audit.py` | `AuditLog` |
| `app/models/__init__.py` | Re-export every model so Alembic and `db.create_all()` see them |
| `app/services/security.py` | Password/answer hashing + normalisation + password rule validation |
| `app/services/audit.py` | `record(...)` writes an `AuditLog` row (no commit) |
| `app/services/avatars.py` | Validate + centre-crop + resize to 256×256 webp, delete old file |
| `app/services/groups.py` | Group CRUD, deletion blockers, DRI assignment with promote/demote |
| `app/services/users.py` | User CRUD, search/filter/paginate, reset password, soft delete + unfinished-assignment policy, restore |
| `app/forms/auth.py` | `LoginForm`, `ChangeRequiredForm`, `ForgotIdForm`, `ForgotResetForm` |
| `app/forms/profile.py` | `ProfileForm`, `AvatarForm`, `PasswordForm`, `SecurityQuestionForm` |
| `app/forms/admin.py` | `GroupForm`, `AssignDriForm`, `UserCreateForm`, `UserEditForm`, `DeleteUserForm`, `UserFilterForm` |
| `app/blueprints/health.py` | `GET /healthz` liveness probe |
| `app/blueprints/auth/` | `routes.py`, `hooks.py` (idle timeout + must-change-password gate) |
| `app/blueprints/profile/` | `routes.py` |
| `app/blueprints/admin/` | `groups.py`, `users.py`, `system.py` (home + audit), `__init__.py` exporting `admin_bp` |
| `app/blueprints/dri/` | `__init__.py` exporting `dri_bp`; P1 renders a placeholder home |
| `app/blueprints/member/` | `__init__.py` exporting `member_bp`; blank home per spec M5 |
| `app/cli.py` | `flask init-db`, `flask create-user`, `flask make-report-template` |
| `app/templates/base.html` | Shell: head, navbar (avatar + `Welcome, {name}`), flash, content block, scripts |
| `app/templates/partials/_flash.html`, `_pagination.html`, `_avatar.html`, `_empty.html` | Reusable fragments |
| `app/templates/auth/login.html`, `change_required.html`, `forgot_password.html`, `forgot_reset.html` | Auth pages |
| `app/templates/profile/index.html` | Profile: details, avatar, password, security question |
| `app/templates/admin/home.html`, `groups.html`, `group_form.html`, `users.html`, `user_form.html`, `audit.html` | Admin pages |
| `app/templates/dri/home.html`, `member/home.html` | Role home pages (P1 placeholders) |
| `app/templates/errors/403.html`, `404.html`, `500.html` | Error pages |
| `app/static/css/app.css` | Avatar circle, status colours, layout tweaks (new files live under root `static/`) |
| `app/static/js/app.js` | Confirm-dialog wiring, auto-save helper stub, navbar tweaks |
| `tests/conftest.py` | `app`, `client`, `db_session`, factories, `login_as` |
| `tests/test_*.py` | One test module per task |
| `migrations/` | Alembic environment + baseline revision (generated, then hand-checked) |
| `assets/report_template.numbers` | Header-only report template generated by `flask make-report-template` (P4 consumes it) |

**Static files location**: the vendored Bootstrap tree stays at the repo root `static/`. New app-owned assets go to the **same** root tree (`static/css/app.css`, `static/js/app.js`) so there is exactly one `static/` folder; `create_app` points Flask at `../static`. Do **not** create `app/static/`.

---

## Task 1: Project scaffold, configuration and app factory

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `run.py`, `app/__init__.py`, `app/config.py`, `app/extensions.py`, `app/blueprints/health.py`, `app/templates/health.txt` (not needed — healthz returns JSON from the view)
- Test: `tests/conftest.py`, `tests/test_app_factory.py`

**Interfaces:**
- Produces:
  - `create_app(config_name: str = "dev", overrides: Mapping[str, Any] | None = None) -> Flask`
  - `app.config` keys: `SECRET_KEY`, `SQLALCHEMY_DATABASE_URI`, `MAX_CONTENT_LENGTH`, `PERMANENT_SESSION_LIFETIME`, `IDLE_TIMEOUT`, `AVATAR_DIR` (`Path`), `IMPORT_TMP_DIR` (`Path`), `ASSET_DIR` (`Path`), `LOG_DIR` (`Path`), `REPORT_TEMPLATE_PATH` (`Path`), `WTF_CSRF_ENABLED`, `TESTING`, `DEBUG`
  - `get_config(name: str) -> type[Config]`
  - `app.extensions.db`, `.migrate`, `.login_manager`, `.csrf`
  - `GET /healthz` → `200` JSON `{"status": "ok"}`
- Consumes: nothing (first task)

- [ ] **Step 1: Write `requirements.txt`**

```
Flask==3.1.3
Werkzeug==3.1.9
Jinja2==3.1.6
MarkupSafe==3.0.4
itsdangerous==2.2.0
click==8.5.1
blinker==1.9.0
Flask-Login==0.6.3
Flask-SQLAlchemy==3.1.1
Flask-Migrate==4.1.0
Flask-WTF==1.3.0
WTForms==3.3.2
SQLAlchemy==2.1.10
alembic==1.20.1
numbers-parser==4.23.2
openpyxl==3.1.5
pillow==13.0.0
pytest==9.2.0
iniconfig==2.3.1
pluggy==1.7.0
```

- [ ] **Step 2: Write `pytest.ini`**

```ini
[pytest]
testpaths = tests
addopts = -q
```

> Deprecation warnings are not turned into errors (third-party libraries emit their own). Before each release run `.venv/bin/pytest -q -W error::DeprecationWarning` manually and fix anything that originates in `app/`.

- [ ] **Step 3: Write the failing test file `tests/test_app_factory.py`**

```python
from pathlib import Path

from app import create_app
from app.config import TestConfig, get_config


def test_get_config_returns_known_configs():
    assert get_config("test") is TestConfig


def test_create_applies_overrides(tmp_path):
    app = create_app("test", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path/'o.db'}"})
    assert app.config["SQLALCHEMY_DATABASE_URI"] == f"sqlite:///{tmp_path/'o.db'}"


def test_healthz_returns_ok(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_static_folder_points_at_repo_root(app):
    assert Path(app.static_folder).resolve().name == "static"
    assert (Path(app.static_folder) / "css" / "bootstrap.min.css").exists()


def test_sqlite_pragmas_are_enabled(app):
    from sqlalchemy import text

    with app.app_context():
        from app.extensions import db

        fk = db.session.execute(text("PRAGMA foreign_keys")).scalar()
        journal = db.session.execute(text("PRAGMA journal_mode")).scalar()
        timeout = db.session.execute(text("PRAGMA busy_timeout")).scalar()
    assert fk == 1
    assert str(journal).lower() == "wal"
    assert int(timeout) == 5000


def test_runtime_dirs_are_created(app):
    for key in ("AVATAR_DIR", "IMPORT_TMP_DIR", "LOG_DIR"):
        assert app.config[key].is_dir(), key


def test_logging_is_disabled_under_testing(app):
    import logging

    assert app.config["TESTING"] is True
    assert not [h for h in app.logger.handlers if isinstance(h, logging.FileHandler)]


def test_logging_writes_file_outside_tests(tmp_path):
    from app import create_app

    application = create_app(
        "test",
        {
            "TESTING": False,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'log.db'}",
            "LOG_DIR": tmp_path / "logs",
            "AVATAR_DIR": tmp_path / "avatars",
            "IMPORT_TMP_DIR": tmp_path / "imports",
            "ASSET_DIR": tmp_path / "assets",
        },
    )
    application.logger.info("hello from the test")
    for handler in application.logger.handlers:
        handler.flush()
    assert (tmp_path / "logs" / "app.log").exists()


def test_secret_key_file_is_created_when_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("TMS_SECRET_KEY", raising=False)
    from app.config import _load_secret_key

    instance = tmp_path / "instance"
    first = _load_secret_key(instance)
    assert (instance / "secret_key").exists()
    assert _load_secret_key(instance) == first
    assert len(first) >= 32
```

- [ ] **Step 4: Write `tests/conftest.py`**

```python
import pytest

from app import create_app
from app.extensions import db as _db


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        "test",
        {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "AVATAR_DIR": tmp_path / "avatars",
            "IMPORT_TMP_DIR": tmp_path / "imports",
            "LOG_DIR": tmp_path / "logs",
            "ASSET_DIR": tmp_path / "assets",
            "REPORT_TEMPLATE_PATH": tmp_path / "assets" / "report_template.numbers",
        },
    )
    # Flask-Login caches the resolved user on `g` (flask_login/utils.py:_get_user),
    # and `g` belongs to the *app* context, not the request context. This fixture
    # keeps one app context open for the whole test, so nested test-client requests
    # would otherwise all see the first user that was loaded. Clearing the cache on
    # every request keeps `current_user` honest. Test-support code only.
    from flask import g

    @application.before_request
    def _reset_flask_login_cache():
        g.pop("_login_user", None)

    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        # No drop_all(): groups.dri_id uses use_alter=True, so the users<->groups FK
        # cycle makes DROP TABLE users fail under PRAGMA foreign_keys=ON. Each test
        # already gets its own throwaway sqlite file via tmp_path, so teardown only
        # needs to return the session to the pool.


> **Test-harness gotcha (found while executing Task 4).** `flask_login.utils._get_user()` caches the resolved user in `g._login_user`, and `g` is scoped to the *app* context. Because the `app` fixture holds one app context open for the whole test, every nested test-client request would reuse the first user it saw — so a second `logged_in(other_user)` client still appeared as the first user and role guards silently passed. The `before_request` hook above clears that cache per request. Keep it; without it, `tests/test_rbac.py` fails with `assert 200 == 403`.

@pytest.fixture()
def db_session(app):
    from app.extensions import db

    yield db.session


@pytest.fixture()
def client(app):
    return app.test_client()
```

- [ ] **Step 5: Run the tests to verify they fail**

Run: `.venv/bin/pytest tests/test_app_factory.py -q`
Expected: collection error / `ModuleNotFoundError: No module named 'app'`.

- [ ] **Step 6: Write `app/config.py`**

```python
"""Application configuration. Sensitive values come from the environment."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"


def _load_secret_key(instance_dir: Path) -> str:
    """Return SECRET_KEY from env, else read/create instance/secret_key (0600)."""
    env_value = os.environ.get("TMS_SECRET_KEY")
    if env_value:
        return env_value
    instance_dir.mkdir(parents=True, exist_ok=True)
    key_file = instance_dir / "secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    token = secrets.token_urlsafe(48)
    key_file.write_text(token, encoding="utf-8")
    os.chmod(key_file, 0o600)
    return token


class Config:
    """Shared defaults for every environment."""

    SECRET_KEY: str = ""
    SQLALCHEMY_DATABASE_URI: str = f"sqlite:///{INSTANCE_DIR / 'app.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS: dict[str, Any] = {"connect_args": {"timeout": 15}}

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB upload cap (spec §M4)
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    IDLE_TIMEOUT = timedelta(hours=8)

    AVATAR_DIR: Path = BASE_DIR / "uploads" / "avatars"
    IMPORT_TMP_DIR: Path = INSTANCE_DIR / "tmp"
    LOG_DIR: Path = INSTANCE_DIR / "logs"
    ASSET_DIR: Path = BASE_DIR / "assets"
    REPORT_TEMPLATE_PATH: Path = BASE_DIR / "assets" / "report_template.numbers"
    AVATAR_MAX_BYTES = 2 * 1024 * 1024
    AVATAR_SIZE = 256
    AVATAR_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
    PER_PAGE_USERS = 20
    PER_PAGE_GROUPS = 20


class DevConfig(Config):
    DEBUG = True
    TESTING = False
    SECRET_KEY = _load_secret_key(INSTANCE_DIR)
    SESSION_COOKIE_SECURE = False


class TestConfig(Config):
    DEBUG = False
    TESTING = True
    SECRET_KEY = "test-secret-key"
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    AVATAR_DIR = Path("/tmp/tms-test/avatars")
    IMPORT_TMP_DIR = Path("/tmp/tms-test/imports")
    LOG_DIR = Path("/tmp/tms-test/logs")
    ASSET_DIR = Path("/tmp/tms-test/assets")
    REPORT_TEMPLATE_PATH = Path("/tmp/tms-test/assets/report_template.numbers")


class ProdConfig(Config):
    DEBUG = False
    TESTING = False
    SECRET_KEY = _load_secret_key(INSTANCE_DIR)
    SESSION_COOKIE_SECURE = os.environ.get("TMS_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


_CONFIGS: dict[str, type[Config]] = {"dev": DevConfig, "test": TestConfig, "prod": ProdConfig}


def get_config(name: str) -> type[Config]:
    try:
        return _CONFIGS[name]
    except KeyError:
        raise ValueError(f"Unknown config name: {name!r}. Use one of {sorted(_CONFIGS)}.") from None
```

- [ ] **Step 7: Write `app/extensions.py`**

```python
"""Flask extension singletons. Imported by models and blueprints."""

from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"
```

- [ ] **Step 8: Write `app/blueprints/health.py` and `app/blueprints/__init__.py`**

`app/blueprints/__init__.py`:

```python
"""Blueprint package. Individual blueprints are imported by app.create_app."""
```

`app/blueprints/health.py`:

```python
from flask import Blueprint, jsonify

health_bp = Blueprint("health", __name__)


@health_bp.get("/healthz")
def healthz():
    return jsonify(status="ok")
```

- [ ] **Step 9: Write `app/__init__.py`**

```python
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
    """Rotating file log in LOG_DIR plus the app logger (spec §7 可运维性)."""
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
    from .blueprints.health import health_bp

    app.register_blueprint(health_bp)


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

    # NOTE: use a relative import. `import app.models` would rebind the local name
    # `app` to the package module and shadow the Flask instance created above.
    from . import models  # noqa: F401  (registers mappers for Alembic/create_all)

    _register_blueprints(app)
    return app
```

`app/models/__init__.py` (empty placeholder for now — Task 3 fills it):

```python
"""Model package. Importing this module registers every mapper."""
```

- [ ] **Step 10: Write `run.py`**

```python
"""Development/WSGI entrypoint: flask --app run.py run --port 5001"""

import os

from app import create_app

app = create_app(os.environ.get("TMS_CONFIG", "dev"))

if __name__ == "__main__":
    app.run(host=os.environ.get("TMS_HOST", "127.0.0.1"), port=int(os.environ.get("TMS_PORT", "5001")))
```

- [ ] **Step 11: Run the tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — 10 tests green, no errors.

- [ ] **Step 12: Commit**

```bash
git add requirements.txt pytest.ini run.py app tests
git commit -m "feat: add app factory, configuration and health probe"
```

---

## Task 2: Constants, time helpers and the security service

**Files:**
- Create: `app/utils/__init__.py`, `app/utils/labels.py`, `app/utils/timeutil.py`, `app/services/__init__.py`, `app/services/security.py`
- Test: `tests/test_labels.py`, `tests/test_timeutil.py`, `tests/test_security_service.py`

**Interfaces:**
- Produces:
  - `app.utils.labels`: `Role` (`ADMIN`/`DRI`/`MEMBER`/`ALL`), `ROLE_LABELS`, `TaskStatus` (`DRAFT`/`IN_PROGRESS`/`COMPLETED`/`ARCHIVED`/`ALL`/`OPEN`), `TASK_STATUS_LABELS`, `CaseStatus` (`PENDING`/`IN_PROGRESS`/`COMPLETED`), `CASE_STATUS_LABELS`, `CaseResult` (`PASS`/`FAIL`/`BLOCKED`/`NA`/`ALL`), `CASE_RESULT_LABELS`, `AssignedMode` (`AUTO`/`MANUAL`/`AI`), `SECURITY_QUESTIONS: tuple[str, ...]` (5 entries), `CUSTOM_QUESTION_SENTINEL = "__custom__"`, `DEFAULT_PASSWORD = "0000"`, `PASSWORD_MIN_LENGTH = 6`, `ANSWER_MIN_LENGTH = 2`
  - `app.utils.timeutil`: `LOCAL_TZ`, `now() -> datetime`, `today() -> date`, `fmt_dt(value, fmt="%Y-%m-%d %H:%M") -> str`, `fmt_date(value) -> str`
  - `app.services.security`: `hash_password(raw: str) -> str`, `verify_password(raw: str, hashed: str | None) -> bool`, `normalize_answer(raw: str) -> str`, `hash_answer(raw: str) -> str`, `verify_answer(raw: str, hashed: str | None) -> bool`, `password_problems(raw: str, *, employee_id: str | None = None, name_en: str | None = None) -> list[str]`
- Consumes: nothing

- [ ] **Step 1: Write the failing tests**

`tests/test_labels.py`:

```python
from app.utils import labels


def test_roles_are_stable_strings():
    assert (labels.Role.ADMIN, labels.Role.DRI, labels.Role.MEMBER) == ("admin", "dri", "member")
    assert labels.ROLE_LABELS["dri"] == "DRI"


def test_result_labels_match_report_template():
    assert labels.CASE_RESULT_LABELS == {"pass": "Pass", "fail": "Fail", "blocked": "Blocked", "na": "N/A"}


def test_five_preset_security_questions():
    assert len(labels.SECURITY_QUESTIONS) == 5
    assert "What is your favorite color?" in labels.SECURITY_QUESTIONS
    assert all(len(q) <= 255 for q in labels.SECURITY_QUESTIONS)


def test_open_task_statuses():
    assert labels.TaskStatus.OPEN == (labels.TaskStatus.DRAFT, labels.TaskStatus.IN_PROGRESS)
```

`tests/test_timeutil.py`:

```python
from datetime import date, datetime

from app.utils.timeutil import fmt_date, fmt_dt, now, today


def test_now_is_naive_local_time():
    value = now()
    assert isinstance(value, datetime)
    assert value.tzinfo is None


def test_today_matches_now():
    assert today() == now().date()


def test_formatters_handle_none():
    assert fmt_dt(None) == ""
    assert fmt_date(None) == ""
    assert fmt_dt(datetime(2026, 12, 24, 9, 5)) == "2026-12-24 09:05"
    assert fmt_date(date(2026, 12, 24)) == "2026-12-24"
```

`tests/test_security_service.py`:

```python
from app.services.security import (
    hash_answer,
    hash_password,
    normalize_answer,
    password_problems,
    verify_answer,
    verify_password,
)


def test_password_hash_roundtrip_and_salt_uniqueness():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)
    assert hash_password("secret123") != hashed  # unique salt


def test_verify_password_with_missing_hash_is_false():
    assert verify_password("x", None) is False


def test_normalize_answer_collapses_case_and_whitespace():
    assert normalize_answer("  The   MATRIX ") == "the matrix"
    assert normalize_answer("RED") == normalize_answer("red")


def test_answer_roundtrip_is_case_insensitive():
    hashed = hash_answer("  Budy  ")
    assert verify_answer("budy", hashed)
    assert verify_answer("BUDY", hashed)
    assert not verify_answer("buddy", hashed)
    assert verify_answer("x", None) is False


def test_password_problems_rejects_weak_values():
    problems = password_problems("0000", employee_id="12345", name_en="Loren")
    assert any("0000" in p for p in problems)

    assert password_problems("short", employee_id="12345", name_en="Loren")
    assert password_problems("12345", employee_id="12345", name_en="Loren")
    assert password_problems("loren", employee_id="12345", name_en="Loren")
    assert password_problems("Loren", employee_id="12345", name_en="Loren")


def test_password_problems_accepts_strong_value():
    assert password_problems("Str0ng-pass", employee_id="12345", name_en="Loren") == []


def test_password_problems_rejects_overlong_value():
    problems = password_problems("a" * 129, employee_id="12345", name_en="Loren")
    assert any("128 characters or fewer" in p for p in problems)
    assert password_problems("a" * 128, employee_id="12345", name_en="Loren") == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/pytest tests/test_labels.py tests/test_timeutil.py tests/test_security_service.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.utils'`.

- [ ] **Step 3: Write `app/utils/__init__.py`**

```python
"""Helper package: constants, time and web utilities."""
```

- [ ] **Step 4: Write `app/utils/labels.py`**

```python
"""Domain constants and English display labels (spec §7 UI consistency)."""

from __future__ import annotations


class Role:
    ADMIN = "admin"
    DRI = "dri"
    MEMBER = "member"
    ALL = (ADMIN, DRI, MEMBER)


ROLE_LABELS = {Role.ADMIN: "Admin", Role.DRI: "DRI", Role.MEMBER: "Member"}


class TaskStatus:
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"
    ALL = (DRAFT, IN_PROGRESS, COMPLETED, ARCHIVED)
    OPEN = (DRAFT, IN_PROGRESS)


TASK_STATUS_LABELS = {
    TaskStatus.DRAFT: "Draft",
    TaskStatus.IN_PROGRESS: "In Progress",
    TaskStatus.COMPLETED: "Completed",
    TaskStatus.ARCHIVED: "Archived",
}


class CaseStatus:
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ALL = (PENDING, IN_PROGRESS, COMPLETED)


CASE_STATUS_LABELS = {
    CaseStatus.PENDING: "Not Started",
    CaseStatus.IN_PROGRESS: "In Progress",
    CaseStatus.COMPLETED: "Completed",
}


class CaseResult:
    PASS = "pass"
    FAIL = "fail"
    BLOCKED = "blocked"
    NA = "na"
    ALL = (PASS, FAIL, BLOCKED, NA)


CASE_RESULT_LABELS = {
    CaseResult.PASS: "Pass",
    CaseResult.FAIL: "Fail",
    CaseResult.BLOCKED: "Blocked",
    CaseResult.NA: "N/A",
}

RESULT_CSS = {
    CaseResult.PASS: "text-bg-success",
    CaseResult.FAIL: "text-bg-danger",
    CaseResult.BLOCKED: "text-bg-warning",
    CaseResult.NA: "text-bg-secondary",
}


class AssignedMode:
    AUTO = "auto"
    MANUAL = "manual"
    AI = "ai"


ASSIGNED_MODE_LABELS = {AssignedMode.AUTO: "Auto", AssignedMode.MANUAL: "Manual", AssignedMode.AI: "AI"}

# Spec §M0 / D24: five preset questions plus a custom option.
SECURITY_QUESTIONS: tuple[str, ...] = (
    "What was the name of your first school?",
    "What is your favorite color?",
    "What city were you born in?",
    "What is the name of your first pet?",
    "What is your favorite movie?",
)
CUSTOM_QUESTION_SENTINEL = "__custom__"

DEFAULT_PASSWORD = "0000"
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 128
ANSWER_MIN_LENGTH = 2
```

- [ ] **Step 5: Write `app/utils/timeutil.py`**

```python
"""Single source of truth for timestamps: naive local time in Asia/Shanghai."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Shanghai")


def now() -> datetime:
    """Current local time as a naive datetime (safe for SQLite DateTime columns)."""
    return datetime.now(LOCAL_TZ).replace(tzinfo=None)


def today() -> date:
    return now().date()


def fmt_dt(value: datetime | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return value.strftime(fmt) if value else ""


def fmt_date(value: date | None) -> str:
    return value.strftime("%Y-%m-%d") if value else ""
```

- [ ] **Step 6: Write `app/services/__init__.py` and `app/services/security.py`**

`app/services/__init__.py`:

```python
"""Service layer: pure business logic, no Flask request context required."""
```

`app/services/security.py`:

```python
"""Password and security-answer hashing plus password policy checks (spec §M0)."""

from __future__ import annotations

import re

from werkzeug.security import check_password_hash, generate_password_hash

from app.utils.labels import DEFAULT_PASSWORD, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_HASH_METHOD = "pbkdf2:sha256"
_SALT_LENGTH = 16
_WHITESPACE = re.compile(r"\s+")


def hash_password(raw: str) -> str:
    return generate_password_hash(raw, method=_HASH_METHOD, salt_length=_SALT_LENGTH)


def verify_password(raw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return check_password_hash(hashed, raw)


def normalize_answer(raw: str) -> str:
    """Case-insensitive, whitespace-insensitive comparison form (spec §M0)."""
    return _WHITESPACE.sub(" ", (raw or "").strip()).lower()


def hash_answer(raw: str) -> str:
    return hash_password(normalize_answer(raw))


def verify_answer(raw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return verify_password(normalize_answer(raw), hashed)


def password_problems(
    raw: str,
    *,
    employee_id: str | None = None,
    name_en: str | None = None,
) -> list[str]:
    """Return English validation messages; empty list means the password is acceptable."""
    problems: list[str] = []
    value = raw or ""
    if len(value) < PASSWORD_MIN_LENGTH:
        problems.append(f"Password must be at least {PASSWORD_MIN_LENGTH} characters.")
    if len(value) > PASSWORD_MAX_LENGTH:
        problems.append(f"Password must be {PASSWORD_MAX_LENGTH} characters or fewer.")
    if value == DEFAULT_PASSWORD:
        problems.append("Password must not be the default password 0000.")
    if employee_id and value.lower() == str(employee_id).strip().lower():
        problems.append("Password must not be your employee ID.")
    if name_en and value.lower() == name_en.strip().lower():
        problems.append("Password must not be your English name.")
    return problems
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: all previous tests plus the new ones pass (`18 passed`).

- [ ] **Step 8: Commit**

```bash
git add app/utils app/services tests
git commit -m "feat: add domain labels, local time helpers and security service"
```

---

## Task 3: Data model and Alembic baseline

**Files:**
- Create: `app/models/user.py`, `app/models/group.py`, `app/models/catalog.py`, `app/models/assignment.py`, `app/models/audit.py`
- Modify: `app/models/__init__.py`, `tests/conftest.py`
- Generated: `migrations/` (Alembic env + one baseline revision)
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: `app.extensions.db`, `app.utils.labels.Role/TaskStatus/CaseStatus/CaseResult/AssignedMode`, `app.utils.timeutil.now`, `app.services.security.hash_password/verify_password/hash_answer/verify_answer`
- Produces (used by every later task):
  - `User` with columns `id, employee_id, name_en, password_hash, role, group_id, avatar_path, security_question, security_answer_hash, must_change_password, password_changed_at, token_version, is_active, deleted_at, created_at, updated_at, last_login_at`; methods `set_password(raw: str) -> None`, `check_password(raw: str) -> bool`, `set_security(question: str, answer: str) -> None`, `check_security_answer(raw: str) -> bool`, `bump_token_version() -> None`, `soft_delete() -> None`, `restore() -> None`; properties `is_deleted -> bool`, `initials -> str`, `display_role -> str`, `get_id() -> str`
  - `Group` with `id, name, description, dri_id, created_at, updated_at`; relationships `dri -> User`, `members -> list[User]`, `tasks -> list[Task]`
  - `Tag(id, name, color, sort_order, created_by, created_at)`
  - `Task(id, title, group_id, created_by, status, due_date, notes, source_filename, case_count, estimate_total, created_at, updated_at)`; relationships `group`, `creator`, `tags`, `cases`, `assignments`
  - `TestCase(id, task_id, row_no, unit, cable_dongle, category, usb_port, schedule_test, tstt_estimate, fingerprint, extra_json, import_batch_id, created_at)`
  - `Assignment(id, task_id, test_case_id, assignee_id, status, result, radar_notes, internal_note, time_spent, assigned_by, assigned_mode, assigned_at, started_at, completed_at, created_at, updated_at)`
  - `ImportBatch(id, task_id, filename, kind, row_count, ok_count, error_count, error_log, created_by, created_at)`
  - `AuditLog(id, actor_id, action, entity_type, entity_id, detail, ip, created_at)` with property `detail_data -> dict`
  - test fixtures `make_user`, `make_group`, `make_task`, `make_case`, `make_assignment`

- [ ] **Step 1: Write the failing tests `tests/test_models.py`**

```python
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Assignment, Group, Tag, Task, TestCase, User
from app.utils.labels import CaseResult, CaseStatus, Role, TaskStatus
from app.utils.timeutil import now


def test_partial_unique_index_exists(app):
    with app.app_context():
        rows = db.session.execute(
            text("SELECT name, sql FROM sqlite_master WHERE type='index' AND name='uq_users_employee_id_active'")
        ).all()
    assert len(rows) == 1
    assert "deleted_at IS NULL" in rows[0][1]


def test_employee_id_unique_for_active_users(make_user, db_session):
    make_user(employee_id="1001")
    db_session.commit()
    with pytest.raises(IntegrityError):
        make_user(employee_id="1001", name_en="Other")
        db_session.commit()
    db_session.rollback()


def test_soft_deleted_employee_id_can_be_reused(make_user, db_session):
    first = make_user(employee_id="1001")
    first.soft_delete()
    db_session.commit()
    assert first.is_deleted is True and first.is_active is False

    second = make_user(employee_id="1001", name_en="Reuse")
    db_session.commit()
    assert second.id != first.id

    second.restore()
    db_session.commit()
    assert second.is_deleted is False and second.must_change_password is True


def test_password_and_answer_helpers(make_user):
    user = make_user(password="secret123")
    assert user.password_hash != "secret123"
    assert user.check_password("secret123")
    assert not user.check_password("nope")

    user.set_security("What is your favorite color?", "  BluE ")
    assert user.check_security_answer("blue")
    assert not user.check_security_answer("red")


def test_get_id_includes_token_version(make_user, db_session):
    user = make_user()
    db_session.commit()
    assert user.get_id() == f"{user.id}-0"
    user.bump_token_version()
    db_session.commit()
    assert user.get_id() == f"{user.id}-1"


def test_group_relationships(make_group, make_user, db_session):
    dri = make_user(employee_id="d1", role=Role.DRI)
    group = make_group(name="Docking", dri=dri)
    member = make_user(employee_id="m1", group=group)
    db_session.commit()
    assert group.dri is dri
    assert member in group.members
    assert member.group is group


def test_task_tag_and_case_relationships(make_group, make_user, make_task, make_case, db_session):
    group = make_group()
    creator = make_user(employee_id="d1", role=Role.DRI, group=group)
    tag = Tag(name="USB4")
    task = make_task(group=group, creator=creator, tags=[tag])
    case = make_case(task=task, row_no=1, unit="X1:BIO", schedule_test="r1(...)", tstt_estimate=99)
    db_session.commit()
    assert task.tags == [tag]
    assert task.cases == [case]
    assert case.task is task
    assert task.group is group


def test_assignment_unique_per_task_and_case(make_group, make_user, make_task, make_case, db_session):
    group = make_group()
    member = make_user(group=group)
    task = make_task(group=group, creator=member)
    case = make_case(task=task)
    db.session.add(Assignment(task_id=task.id, test_case_id=case.id, assignee_id=member.id))
    db_session.commit()
    with pytest.raises(IntegrityError):
        db.session.add(Assignment(task_id=task.id, test_case_id=case.id, assignee_id=member.id))
        db_session.commit()
    db_session.rollback()


def test_defaults_are_english_label_friendly(make_task, make_case, make_group, make_user, db_session):
    task = make_task(group=make_group(), creator=make_user(role=Role.DRI))
    case = make_case(task=task)
    assignment = Assignment(task_id=task.id, test_case_id=case.id)
    db_session.add(assignment)
    db_session.commit()
    assert task.status == TaskStatus.DRAFT
    assert case.row_no == 1
    assert assignment.status == CaseStatus.PENDING
    assert CaseResult.PASS == "pass"
    assert assignment.result is None
    assert task.created_at <= now()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_models.py -q`
Expected: FAIL — `ImportError: cannot import name 'Assignment' from 'app.models'`.

- [ ] **Step 3: Write `app/models/user.py`**

```python
"""User account: authentication, role, group link, soft delete, security question."""

from __future__ import annotations

from flask_login import UserMixin

from app.extensions import db
from app.services.security import hash_answer, hash_password, verify_answer, verify_password
from app.utils.labels import ROLE_LABELS, Role
from app.utils.timeutil import now


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.Index(
            "uq_users_employee_id_active",
            "employee_id",
            unique=True,
            sqlite_where=db.text("deleted_at IS NULL"),
            postgresql_where=db.text("deleted_at IS NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(32), nullable=False, index=True)
    name_en = db.Column(db.String(64), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default=Role.MEMBER)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=True, index=True)
    avatar_path = db.Column(db.String(255), nullable=True)
    security_question = db.Column(db.String(255), nullable=True)
    security_answer_hash = db.Column(db.String(255), nullable=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=True)
    password_changed_at = db.Column(db.DateTime, nullable=True)
    token_version = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)
    last_login_at = db.Column(db.DateTime, nullable=True)

    group = db.relationship("Group", foreign_keys=[group_id], back_populates="members")

    # --- Flask-Login -----------------------------------------------------
    def get_id(self) -> str:
        """Identifier carries token_version so password changes kill old sessions."""
        return f"{self.id}-{self.token_version}"

    # --- password / security question ------------------------------------
    def set_password(self, raw: str) -> None:
        self.password_hash = hash_password(raw)
        self.password_changed_at = now()

    def check_password(self, raw: str) -> bool:
        return verify_password(raw, self.password_hash)

    def set_security(self, question: str, answer: str) -> None:
        self.security_question = (question or "").strip()[:255]
        self.security_answer_hash = hash_answer(answer)

    def check_security_answer(self, raw: str) -> bool:
        return verify_answer(raw, self.security_answer_hash)

    @property
    def has_security_question(self) -> bool:
        return bool(self.security_question and self.security_answer_hash)

    # --- lifecycle --------------------------------------------------------
    def bump_token_version(self) -> None:
        self.token_version = (self.token_version or 0) + 1

    def soft_delete(self) -> None:
        self.deleted_at = now()
        self.is_active = False
        self.bump_token_version()

    def restore(self) -> None:
        self.deleted_at = None
        self.is_active = True
        self.must_change_password = True
        self.bump_token_version()

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_dri(self) -> bool:
        return self.role == Role.DRI

    @property
    def initials(self) -> str:
        parts = [p for p in (self.name_en or "?").split() if p]
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    @property
    def display_role(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User {self.employee_id} {self.name_en} {self.role}>"
```

- [ ] **Step 4: Write `app/models/group.py`**

```python
"""Test group. One group has at most one DRI; one user belongs to at most one group."""

from __future__ import annotations

from app.extensions import db
from app.utils.timeutil import now


class Group(db.Model):
    __tablename__ = "groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    # use_alter breaks the users<->groups FK cycle for create_all/Alembic.
    dri_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", use_alter=True, name="fk_groups_dri_id"),
        nullable=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    dri = db.relationship("User", foreign_keys=[dri_id], post_update=True)
    members = db.relationship("User", foreign_keys="User.group_id", back_populates="group")
    tasks = db.relationship("Task", back_populates="group")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Group {self.name}>"
```

- [ ] **Step 5: Write `app/models/catalog.py`**

```python
"""Tags, tasks (test rounds), imported test cases and import batches."""

from __future__ import annotations

from app.extensions import db
from app.utils.labels import TaskStatus
from app.utils.timeutil import now

task_tags = db.Table(
    "task_tags",
    db.Column("task_id", db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Tag(db.Model):
    __tablename__ = "tags"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    color = db.Column(db.String(16), nullable=False, default="#6c757d")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Tag {self.name}>"


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (db.Index("ix_tasks_group_status", "group_id", "status"),)

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(128), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(16), nullable=False, default=TaskStatus.DRAFT)
    due_date = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    source_filename = db.Column(db.String(255), nullable=True)
    case_count = db.Column(db.Integer, nullable=False, default=0)
    estimate_total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    group = db.relationship("Group", back_populates="tasks")
    creator = db.relationship("User", foreign_keys=[created_by])
    tags = db.relationship("Tag", secondary=task_tags, lazy="selectin")
    cases = db.relationship("TestCase", back_populates="task", cascade="all, delete-orphan")
    assignments = db.relationship("Assignment", back_populates="task", cascade="all, delete-orphan")
    batches = db.relationship("ImportBatch", back_populates="task", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Task {self.id} {self.title!r} {self.status}>"


class ImportBatch(db.Model):
    __tablename__ = "import_batches"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(16), nullable=False)  # csv | xlsx
    row_count = db.Column(db.Integer, nullable=False, default=0)
    ok_count = db.Column(db.Integer, nullable=False, default=0)
    error_count = db.Column(db.Integer, nullable=False, default=0)
    error_log = db.Column(db.Text, nullable=True)  # JSON array
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    task = db.relationship("Task", back_populates="batches")


class TestCase(db.Model):
    """One imported test case inside one task (spec §4.1). Columns mirror the template."""

    __tablename__ = "test_cases"
    __table_args__ = (
        db.Index("ix_test_cases_task_row", "task_id", "row_no"),
        db.Index("ix_test_cases_task_fp", "task_id", "fingerprint"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    row_no = db.Column(db.Integer, nullable=False, default=1)
    unit = db.Column(db.String(64), nullable=False)
    cable_dongle = db.Column(db.String(64), nullable=True)
    category = db.Column(db.String(64), nullable=True)
    usb_port = db.Column(db.String(64), nullable=True)
    schedule_test = db.Column(db.Text, nullable=False)
    tstt_estimate = db.Column(db.Numeric(8, 2), nullable=True)  # minutes (spec D14)
    fingerprint = db.Column(db.String(64), nullable=True)
    extra_json = db.Column(db.Text, nullable=True)
    import_batch_id = db.Column(db.Integer, db.ForeignKey("import_batches.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    task = db.relationship("Task", back_populates="cases")
    batch = db.relationship("ImportBatch")
    assignment = db.relationship(
        "Assignment", back_populates="test_case", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TestCase {self.task_id}#{self.row_no} {self.unit}>"
```

- [ ] **Step 6: Write `app/models/assignment.py`**

```python
"""Assignment: the single execution record per (task, test case)."""

from __future__ import annotations

from app.extensions import db
from app.utils.labels import CaseStatus
from app.utils.timeutil import now


class Assignment(db.Model):
    __tablename__ = "assignments"
    __table_args__ = (
        db.UniqueConstraint("task_id", "test_case_id", name="uq_assignments_task_case"),
        db.Index("ix_assignments_task_assignee", "task_id", "assignee_id"),
        db.Index("ix_assignments_assignee_status", "assignee_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    test_case_id = db.Column(db.Integer, db.ForeignKey("test_cases.id"), nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    status = db.Column(db.String(16), nullable=False, default=CaseStatus.PENDING)
    result = db.Column(db.String(8), nullable=True)  # pass | fail | blocked | na
    radar_notes = db.Column(db.Text, nullable=True)
    internal_note = db.Column(db.Text, nullable=True)
    time_spent = db.Column(db.Numeric(8, 2), nullable=True)
    assigned_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    assigned_mode = db.Column(db.String(8), nullable=True)  # auto | manual | ai
    assigned_at = db.Column(db.DateTime, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    task = db.relationship("Task", back_populates="assignments")
    test_case = db.relationship("TestCase", back_populates="assignment")
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    assigned_by_user = db.relationship("User", foreign_keys=[assigned_by])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Assignment task={self.task_id} case={self.test_case_id} {self.status}>"
```

- [ ] **Step 7: Write `app/models/audit.py`**

```python
"""Audit trail for sensitive operations (spec §7 可运维性)."""

from __future__ import annotations

import json

from app.extensions import db
from app.utils.timeutil import now


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(64), nullable=False, index=True)
    entity_type = db.Column(db.String(32), nullable=True)
    entity_id = db.Column(db.String(32), nullable=True)
    detail = db.Column(db.Text, nullable=True)  # JSON object
    ip = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now, index=True)

    actor = db.relationship("User", foreign_keys=[actor_id])

    @property
    def detail_data(self) -> dict:
        if not self.detail:
            return {}
        try:
            return json.loads(self.detail)
        except (TypeError, ValueError):  # pragma: no cover - corrupt row tolerance
            return {"raw": self.detail}

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AuditLog {self.action} {self.entity_type}:{self.entity_id}>"
```

- [ ] **Step 8: Write `app/models/__init__.py`**

```python
"""Import every model so mappers register for Alembic and db.create_all()."""

from app.models.assignment import Assignment
from app.models.audit import AuditLog
from app.models.catalog import ImportBatch, Tag, Task, TestCase, task_tags
from app.models.group import Group
from app.models.user import User

__all__ = [
    "Assignment",
    "AuditLog",
    "Group",
    "ImportBatch",
    "Tag",
    "Task",
    "TestCase",
    "User",
    "task_tags",
]
```

- [ ] **Step 9: Extend `tests/conftest.py` with factories**

Append to `tests/conftest.py`:

```python
@pytest.fixture()
def make_group(db_session):
    from app.models import Group

    def _make(name="Docking", description=None, dri=None):
        group = Group(name=name, description=description)
        db_session.add(group)
        db_session.flush()
        if dri is not None:
            group.dri_id = dri.id
            db_session.flush()
        return group

    return _make


@pytest.fixture()
def make_user(db_session):
    from app.models import User
    from app.utils.labels import Role

    def _make(
        employee_id="1001",
        name_en="Loren",
        role=Role.MEMBER,
        group=None,
        password="0000",
        must_change_password=True,
        **kwargs,
    ):
        user = User(
            employee_id=employee_id,
            name_en=name_en,
            role=role,
            group_id=group.id if group is not None else None,
            must_change_password=must_change_password,
            **kwargs,
        )
        user.set_password(password)
        db_session.add(user)
        db_session.flush()
        return user

    return _make


@pytest.fixture()
def make_task(db_session):
    from app.models import Task
    from app.utils.labels import TaskStatus

    def _make(group, creator=None, title="Round 1", status=TaskStatus.DRAFT, tags=None, due_date=None):
        task = Task(
            title=title,
            group_id=group.id,
            created_by=creator.id if creator is not None else None,
            status=status,
            due_date=due_date,
        )
        if tags:
            task.tags = list(tags)
        db_session.add(task)
        db_session.flush()
        return task

    return _make


@pytest.fixture()
def make_case(db_session):
    from app.models import TestCase

    def _make(task, row_no=1, unit="X1:BIO", schedule_test="r1(...)", tstt_estimate=99, **kwargs):
        case = TestCase(
            task_id=task.id,
            row_no=row_no,
            unit=unit,
            schedule_test=schedule_test,
            tstt_estimate=tstt_estimate,
            **kwargs,
        )
        db_session.add(case)
        db_session.flush()
        return case

    return _make


@pytest.fixture()
def make_assignment(db_session):
    from app.models import Assignment
    from app.utils.labels import CaseStatus

    def _make(task, case, assignee=None, status=CaseStatus.PENDING, result=None, **kwargs):
        assignment = Assignment(
            task_id=task.id,
            test_case_id=case.id,
            assignee_id=assignee.id if assignee is not None else None,
            status=status,
            result=result,
            **kwargs,
        )
        db_session.add(assignment)
        db_session.flush()
        return assignment

    return _make
```

Note: `Task.created_by` is `nullable=False`, so **every** `make_task(...)` call in tests must pass `creator=`; omitting it raises `IntegrityError` on flush.

- [ ] **Step 10: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 11: Generate the Alembic baseline**

```bash
.venv/bin/flask --app run.py db init
.venv/bin/flask --app run.py db migrate -m "baseline schema"
```

Then **hand-check** `migrations/versions/*_baseline_schema.py`:

1. It must contain `op.create_table` for `users`, `groups`, `tags`, `tasks`, `task_tags`, `test_cases`, `import_batches`, `assignments`, `audit_logs`.
2. `groups.dri_id` must be created with `sa.ForeignKeyConstraint([...], ['users.id'], use_alter=True, name='fk_groups_dri_id')` (or an equivalent `op.create_foreign_key` after both tables exist). If Alembic emitted it inline and `db upgrade` fails with a circular-dependency error, move it to a `op.create_foreign_key("fk_groups_dri_id", "groups", "users", ["dri_id"], ["id"])` line at the **end** of `upgrade()`.
3. **Partial index** — verified on alembic 1.20.1: autogenerate *does* emit it, inside the `batch_alter_table("users")` block:

```python
        batch_op.create_index('uq_users_employee_id_active', ['employee_id'], unique=True,
                              sqlite_where=sa.text('deleted_at IS NULL'),
                              postgresql_where=sa.text('deleted_at IS NULL'))
```

If your alembic version omits the `*_where` kwargs, add them by hand (a plain unique index would break employee-ID reuse after a soft delete). Then apply it and inspect:

```bash
.venv/bin/flask --app run.py db upgrade          # DevConfig -> instance/app.db (disposable in Phase 1)
sqlite3 instance/app.db "SELECT sql FROM sqlite_master WHERE name='uq_users_employee_id_active';"
sqlite3 instance/app.db "PRAGMA foreign_key_list('groups');"
```

Expected (verified): `CREATE UNIQUE INDEX uq_users_employee_id_active ON users (employee_id) WHERE deleted_at IS NULL`, plus a `groups.dri_id -> users.id` foreign key. Then prove the behaviour: insert two active rows with the same `employee_id` (second must fail with `UNIQUE constraint failed`), soft-delete the first, insert the same `employee_id` again (must succeed). A ready-made script for this is in the task log of the first execution run.

- [ ] **Step 12: Commit**

```bash
git add app/models tests migrations
git commit -m "feat: add data model and alembic baseline migration"
```

---

## Task 4: Audit service, RBAC decorators, error pages and session loader

**Files:**
- Create: `app/services/audit.py`, `app/utils/decorators.py`, `app/utils/web.py`, `app/blueprints/auth/__init__.py`, `app/blueprints/auth/loader.py`, `app/templates/base.html` (minimal shell), `app/templates/errors/403.html`, `app/templates/errors/404.html`, `app/templates/errors/500.html`, `app/blueprints/roles.py`
- Modify: `app/__init__.py` (register auth loader, role blueprint, error handlers)
- Test: `tests/test_audit_service.py`, `tests/test_rbac.py`

**Interfaces:**
- Consumes: `AuditLog`, `User`, `Role`, `login_manager`
- Produces:
  - `app.services.audit.record(action: str, *, entity_type: str | None = None, entity_id: str | int | None = None, detail: dict | None = None, actor: User | None = None, ip: str | None = None) -> AuditLog` (adds to the session, **does not commit**)
  - `app.utils.decorators.roles_required(*roles: str)` and `dri_or_admin` (both wrap `flask_login.login_required`)
  - `app.utils.web.request_ip() -> str`, `flash_errors(form: Form) -> None`, `safe_next(target: str | None, default: str) -> str`
  - `load_user(identifier: str) -> User | None` registered on `login_manager.user_loader`; returns `None` when the token_version part does not match, when the user is soft-deleted, or when `is_active` is false
  - Routes: `GET /admin/` (`admin.home`), `GET /dri/` (`dri.home`), `GET /member/` (`member.home`), each rendering `admin/home.html`, `dri/home.html`, `member/home.html`
  - Error handlers for 403 / 404 / 500 rendering `errors/*.html`

- [ ] **Step 1: Write the failing tests**

`tests/test_audit_service.py`:

```python
from app.models import AuditLog
from app.services.audit import record


def test_record_persists_json_detail(make_user, db_session):
    actor = make_user(employee_id="a1")
    entry = record(
        "user.created",
        entity_type="user",
        entity_id=42,
        detail={"employee_id": "1002", "role": "member"},
        actor=actor,
        ip="127.0.0.1",
    )
    db_session.commit()
    assert entry.id is not None
    stored = db_session.get(AuditLog, entry.id)
    assert stored.action == "user.created"
    assert stored.entity_id == "42"
    assert stored.detail_data == {"employee_id": "1002", "role": "member"}
    assert stored.actor is actor
    assert stored.ip == "127.0.0.1"


def test_record_without_actor_is_allowed(db_session):
    record("system.startup", detail={"version": "1.0"})
    db_session.commit()
    assert db_session.query(AuditLog).count() == 1
```

`tests/test_rbac.py`:

```python
import pytest
from flask_login import login_user

from app.models import User
from app.utils.labels import Role


@pytest.fixture()
def logged_in(app, make_user, db_session):
    """Return a helper that logs a freshly built user in through the real loader."""

    def _login(user: User):
        client = app.test_client()
        with client.session_transaction() as session:
            session["_user_id"] = user.get_id()
            session["_fresh"] = True
        return client

    return _login


# NOTE: the "anonymous users are redirected to the login page" test lives in
# tests/test_auth_login.py (Task 5), because Flask-Login resolves login_view
# ("auth.login") with url_for() and that endpoint does not exist until Task 5.


def test_admin_home_allows_admin_only(logged_in, make_user, db_session):
    admin = make_user(employee_id="a1", role=Role.ADMIN, must_change_password=False)
    dri = make_user(employee_id="d1", role=Role.DRI, must_change_password=False)
    member = make_user(employee_id="m1", role=Role.MEMBER, must_change_password=False)
    db_session.commit()

    assert logged_in(admin).get("/admin/").status_code == 200
    assert logged_in(dri).get("/admin/").status_code == 403
    assert logged_in(member).get("/admin/").status_code == 403


def test_dri_home_allows_dri_and_admin(logged_in, make_user, make_group, db_session):
    group = make_group()
    dri = make_user(employee_id="d1", role=Role.DRI, group=group, must_change_password=False)
    group.dri_id = dri.id
    admin = make_user(employee_id="a1", role=Role.ADMIN, must_change_password=False)
    member = make_user(employee_id="m1", role=Role.MEMBER, group=group, must_change_password=False)
    db_session.commit()

    assert logged_in(dri).get("/dri/").status_code == 200
    assert logged_in(admin).get("/dri/").status_code == 200
    assert logged_in(member).get("/dri/").status_code == 403


def test_member_home_allows_every_authenticated_role(logged_in, make_user, db_session):
    member = make_user(employee_id="m1", must_change_password=False)
    db_session.commit()
    assert logged_in(member).get("/member/").status_code == 200


def test_loader_rejects_stale_token_version(app, make_user, db_session):
    from app.blueprints.auth.loader import load_user

    user = make_user(employee_id="t1", must_change_password=False)
    db_session.commit()
    assert load_user(user.get_id()).id == user.id

    user.bump_token_version()
    db_session.commit()
    assert load_user(f"{user.id}-0") is None
    assert load_user(user.get_id()).id == user.id


def test_loader_rejects_soft_deleted_and_inactive(app, make_user, db_session):
    from app.blueprints.auth.loader import load_user

    deleted = make_user(employee_id="t2", must_change_password=False)
    db_session.commit()
    deleted.soft_delete()
    db_session.commit()
    assert load_user(deleted.get_id()) is None

    inactive = make_user(employee_id="t3", must_change_password=False, is_active=False)
    db_session.commit()
    assert load_user(inactive.get_id()) is None


def test_loader_rejects_malformed_identifier(app):
    from app.blueprints.auth.loader import load_user

    assert load_user("not-a-number") is None
    assert load_user("") is None
    assert load_user("999999-0") is None


def test_error_pages_render(client):
    resp = client.get("/definitely-not-a-page")
    assert resp.status_code == 404
    assert b"Page not found" in resp.data


def test_safe_next_blocks_external_redirects(app):
    from app.utils.web import safe_next

    with app.test_request_context("/"):
        assert safe_next("https://evil.example.com/x", "/admin/") == "/admin/"
        assert safe_next("//evil.example.com", "/admin/") == "/admin/"
        assert safe_next("/profile", "/admin/") == "/profile"
        assert safe_next(None, "/admin/") == "/admin/"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_audit_service.py tests/test_rbac.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.audit'`.

- [ ] **Step 3: Write `app/services/audit.py`**

```python
"""Write audit rows. Callers own the transaction (this never commits)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from app.extensions import db
from app.models import AuditLog

if TYPE_CHECKING:  # pragma: no cover
    from app.models import User


def record(
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    detail: dict[str, Any] | None = None,
    actor: "User | None" = None,
    ip: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        detail=None if detail is None else json.dumps(detail, ensure_ascii=False, default=str),
        ip=ip,
    )
    db.session.add(entry)
    return entry
```

- [ ] **Step 4: Write `app/utils/web.py`**

```python
"""Small request-scoped helpers shared by blueprints."""

from __future__ import annotations

from urllib.parse import urlparse

from flask import flash, request
from wtforms import Form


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
    from app.utils.labels import Role

    return {Role.ADMIN: "admin.home", Role.DRI: "dri.home"}.get(user.role, "member.home")


def home_url(user) -> str:
    from flask import url_for

    return url_for(home_endpoint(user))
```

- [ ] **Step 5: Write `app/utils/decorators.py`**

```python
"""Role guards. Every protected route must use one of these (spec §5)."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import abort
from flask_login import current_user, login_required

from app.utils.labels import Role


def roles_required(*roles: str) -> Callable:
    """Allow only the given roles; everyone else gets 403."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def dri_or_admin(view: Callable) -> Callable:
    """Allow admin and any DRI. Group scoping is checked inside the view."""

    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role not in (Role.ADMIN, Role.DRI):
            abort(403)
        return view(*args, **kwargs)

    return wrapper
```

- [ ] **Step 6: Write `app/blueprints/auth/__init__.py` and `app/blueprints/auth/loader.py`**

`app/blueprints/auth/__init__.py`:

```python
"""Auth blueprint. Importing this package registers the Flask-Login user loader."""

from flask import Blueprint

from . import loader  # noqa: F401  (registers @login_manager.user_loader)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

from . import routes  # noqa: E402,F401  (routes attach to auth_bp)
```

> Task 4 creates this file **without** the `from . import routes` line (routes arrive in Task 5). Add that line at the start of Task 5.

`app/blueprints/auth/loader.py`:

```python
"""Flask-Login user loader honouring token_version, soft delete and is_active."""

from __future__ import annotations

from flask_login import UserMixin

from app.extensions import db, login_manager
from app.models import User


@login_manager.user_loader
def load_user(identifier: str) -> User | None:
    if not identifier or "-" not in identifier:
        return None
    raw_id, _, raw_token = identifier.partition("-")
    try:
        user_id = int(raw_id)
        token_version = int(raw_token)
    except ValueError:
        return None
    user = db.session.get(User, user_id)
    if user is None or not user.is_active or user.is_deleted:
        return None
    if user.token_version != token_version:
        return None
    return user
```

Also create an empty `app/blueprints/auth/routes.py` placeholder so the package imports cleanly:

```python
"""Auth routes. Filled in by Task 5."""
```

- [ ] **Step 7: Write `app/blueprints/roles.py` (role home pages)**

```python
"""Role landing pages. Phase 1 renders placeholders; P2 replaces the DRI home."""

from flask import Blueprint, render_template

from app.utils.decorators import dri_or_admin, roles_required
from app.utils.labels import Role

# Blueprint() takes no strict_slashes argument (verified on Flask 3.1.3: passing it
# raises TypeError). The option belongs on each rule, so both /admin and /admin/
# resolve while url_for() keeps emitting the stable "/admin".
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
dri_bp = Blueprint("dri", __name__, url_prefix="/dri")
member_bp = Blueprint("member", __name__, url_prefix="/member")


@admin_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN)
def home():
    return render_template("admin/home.html")


@dri_bp.get("", strict_slashes=False)
@dri_or_admin
def home():
    return render_template("dri/home.html")


@member_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN, Role.DRI, Role.MEMBER)
def home():
    return render_template("member/home.html")
```

> Task 9/10/11 move `admin_bp` into `app/blueprints/admin/` and Task 7 fleshes out `member/home.html`. The blueprint **names** (`admin`, `dri`, `member`) and endpoint names (`admin.home`, `dri.home`, `member.home`) must not change, because templates and tests reference them.

- [ ] **Step 8: Write the minimal `app/templates/base.html`** (Task 7 replaces it with the full navbar shell)

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}Test Management System{% endblock %}</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='css/bootstrap.min.css') }}">
</head>
<body>
<main class="container py-4">
  {% block content %}{% endblock %}
</main>
<script src="{{ url_for('static', filename='js/bootstrap.bundle.min.js') }}"></script>
</body>
</html>
```

- [ ] **Step 9: Write the error templates and the three placeholder pages**

`app/templates/errors/403.html`:

```html
{% extends "base.html" %}
{% block title %}Forbidden{% endblock %}
{% block content %}
<div class="text-center py-5">
  <h1 class="display-5">403</h1>
  <p class="lead">You do not have permission to view this page.</p>
  <a class="btn btn-outline-secondary"
     href="{{ home_url(current_user) if current_user.is_authenticated else '/' }}">Go back</a>
</div>
{% endblock %}
```

`home_url` was added to `app/utils/web.py` in Step 4. Register it as a Jinja global now — in `create_app`, before `_register_blueprints(app)`:

```python
    from .utils.web import home_url

    app.jinja_env.globals["home_url"] = home_url
```

(Task 7 replaces this one-line registration with the full `_register_template_helpers`.)

Add this test to `tests/test_rbac.py`:

```python
def test_home_url_maps_roles(app, make_user, db_session):
    from app.utils.web import home_url

    admin = make_user(employee_id="h1", role=Role.ADMIN, must_change_password=False)
    dri = make_user(employee_id="h2", role=Role.DRI, must_change_password=False)
    member = make_user(employee_id="h3", role=Role.MEMBER, must_change_password=False)
    db_session.commit()
    with app.test_request_context("/"):   # url_for needs a request context
        assert home_url(admin).rstrip("/") == "/admin"
        assert home_url(dri).rstrip("/") == "/dri"
        assert home_url(member).rstrip("/") == "/member"
```

`app/templates/errors/404.html`:

```html
{% extends "base.html" %}
{% block title %}Page not found{% endblock %}
{% block content %}
<div class="text-center py-5">
  <h1 class="display-5">404</h1>
  <p class="lead">Page not found.</p>
</div>
{% endblock %}
```

`app/templates/errors/500.html`:

```html
{% extends "base.html" %}
{% block title %}Server error{% endblock %}
{% block content %}
<div class="text-center py-5">
  <h1 class="display-5">500</h1>
  <p class="lead">Something went wrong on our side. Please try again.</p>
</div>
{% endblock %}
```

`app/templates/admin/home.html`, `app/templates/dri/home.html`, `app/templates/member/home.html` (placeholders, replaced in Tasks 7 and 11):

```html
{% extends "base.html" %}
{% block title %}Admin Home{% endblock %}
{% block content %}<h1 class="h3">Admin Home</h1><p class="text-secondary">Overview arrives in Task 11.</p>{% endblock %}
```

```html
{% extends "base.html" %}
{% block title %}Home{% endblock %}
{% block content %}<h1 class="h3">Home</h1><p class="text-secondary">In-progress tasks grouped by tag arrive in Phase 2.</p>{% endblock %}
```

```html
{% extends "base.html" %}
{% block title %}Home{% endblock %}
{% block content %}<h1 class="h3">Home</h1><p class="text-secondary">This page is intentionally blank in v1.</p>{% endblock %}
```

- [ ] **Step 10: Wire everything into `app/__init__.py`**

Replace `_register_blueprints` and add error handlers:

```python
def _register_blueprints(app: Flask) -> None:
    from .blueprints.auth import auth_bp
    from .blueprints.health import health_bp
    from .blueprints.roles import admin_bp, dri_bp, member_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(dri_bp)
    app.register_blueprint(member_bp)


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
```

and call `_register_error_handlers(app)` from `create_app` right after `_register_blueprints(app)`.

- [ ] **Step 11: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 12: Commit**

```bash
git add app tests
git commit -m "feat: add audit service, RBAC guards, session loader and error pages"
```

---

## Task 5: Login, Remember me, idle timeout and logout

**Files:**
- Create: `app/forms/__init__.py`, `app/forms/auth.py`, `app/blueprints/auth/hooks.py`, `app/templates/auth/login.html`
- Modify: `app/blueprints/auth/routes.py` (replace placeholder), `app/blueprints/auth/__init__.py` (add `from . import routes`), `app/__init__.py` (call `register_auth_hooks`), `tests/conftest.py` (add `login` fixture)
- Test: `tests/test_auth_login.py`

**Interfaces:**
- Consumes: `User`, `record()`, `safe_next()`, `home_url()`, `now()`, `login_manager`
- Produces:
  - `LoginForm` with fields `employee_id: StringField`, `password: PasswordField`, `remember: BooleanField`, `submit: SubmitField`
  - Routes `auth.login` (`GET/POST /auth/login`), `auth.logout` (`POST /auth/logout`)
  - `app.blueprints.auth.hooks.register_auth_hooks(app: Flask) -> None`
  - Constants `IDLE_EXEMPT_KEY = "idle_exempt"`, `LAST_ACTIVITY_KEY = "last_activity"`
  - Session shape after login: `session["_user_id"] = "{id}-{token_version}"`, `session[IDLE_EXEMPT_KEY] = bool`, `session[LAST_ACTIVITY_KEY] = isoformat str`
  - `login` test fixture: `login(user, password="0000", remember=False) -> TestResponse`

- [ ] **Step 1: Add the `login` fixture to `tests/conftest.py`**

```python
@pytest.fixture()
def login(client):
    """POST the real login form. Returns the raw (non-followed) response."""

    def _login(user, password="0000", remember=False, next_url=None):
        data = {"employee_id": user.employee_id, "password": password}
        if remember:
            data["remember"] = "y"
        query = f"?next={next_url}" if next_url else ""
        return client.post(f"/auth/login{query}", data=data, follow_redirects=False)

    return _login
```

- [ ] **Step 2: Write the failing tests `tests/test_auth_login.py`**

```python
from datetime import timedelta

from app.models import AuditLog
from app.utils.labels import Role
from app.utils.timeutil import now


def _member(make_user, db_session, **kw):
    kw.setdefault("must_change_password", False)
    user = make_user(password="secret123", **kw)
    db_session.commit()
    return user


def test_protected_homes_redirect_anonymous_to_login(client):
    for url in ("/admin/", "/dri/", "/member/", "/profile"):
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
    assert resp.headers["Location"].endswith("/auth/login")
    follow = client.get("/member/", follow_redirects=True)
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
    assert resp.headers["Location"].endswith("/auth/login")
    assert client.get("/member/").status_code == 302
    assert db_session.query(AuditLog).filter_by(action="auth.logout").count() == 1


def test_idle_timeout_config_is_eight_hours(app):
    assert app.config["IDLE_TIMEOUT"] == timedelta(hours=8)
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(days=30)
    assert Role.MEMBER == "member"
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_auth_login.py -q`
Expected: FAIL — 404 on `/auth/login` (no routes yet).

- [ ] **Step 4: Write `app/forms/__init__.py` and `app/forms/auth.py`**

`app/forms/__init__.py`:

```python
"""WTForms form classes."""
```

`app/forms/auth.py`:

```python
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Length


class LoginForm(FlaskForm):
    employee_id = StringField(
        "Employee ID",
        validators=[DataRequired(message="Employee ID is required."), Length(max=32)],
        render_kw={"autofocus": True, "autocomplete": "username", "class": "form-control"},
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Password is required.")],
        render_kw={"autocomplete": "current-password", "class": "form-control"},
    )
    remember = BooleanField("Remember me", default=False, render_kw={"class": "form-check-input"})
    submit = SubmitField("Log in", render_kw={"class": "btn btn-primary w-100"})
```

- [ ] **Step 5: Write `app/blueprints/auth/hooks.py`**

```python
"""Request hooks: idle timeout (Task 5) and forced password change gate (Task 6)."""

from __future__ import annotations

from datetime import datetime

from flask import Flask, current_app, flash, redirect, request, session, url_for
from flask_login import current_user, logout_user

from app.utils.timeutil import now

IDLE_EXEMPT_KEY = "idle_exempt"
LAST_ACTIVITY_KEY = "last_activity"

_IDLE_EXEMPT_ENDPOINTS = {"static", "health.healthz", "auth.login", "auth.logout"}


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
```

- [ ] **Step 6: Write `app/blueprints/auth/routes.py`**

```python
"""Login and logout (spec §M0)."""

from __future__ import annotations

from datetime import timedelta

from flask import flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user

from app.blueprints.auth import auth_bp
from app.blueprints.auth.hooks import IDLE_EXEMPT_KEY, LAST_ACTIVITY_KEY
from app.extensions import db
from app.forms.auth import LoginForm
from app.models import User
from app.services.audit import record
from app.utils.timeutil import now
from app.utils.web import home_url, request_ip, safe_next


def _find_active_user(employee_id: str) -> User | None:
    return (
        db.session.execute(
            db.select(User).where(
                User.employee_id == employee_id.strip(),
                User.deleted_at.is_(None),
                User.is_active.is_(True),
            )
        )
        .scalars()
        .first()
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        user = _find_active_user(form.employee_id.data)
        if user is None or not user.check_password(form.password.data):
            record(
                "auth.login_failed",
                entity_type="user",
                detail={"employee_id": form.employee_id.data.strip()},
                ip=request_ip(),
            )
            db.session.commit()
            flash("Invalid employee ID or password.", "danger")
            return render_template("auth/login.html", form=form)

        remember = bool(form.remember.data)
        login_user(user, remember=remember, duration=timedelta(days=30))
        session.permanent = remember
        session[IDLE_EXEMPT_KEY] = remember
        session[LAST_ACTIVITY_KEY] = now().isoformat()
        user.last_login_at = now()
        record(
            "auth.login",
            entity_type="user",
            entity_id=user.id,
            detail={"remember": remember},
            actor=user,
            ip=request_ip(),
        )
        db.session.commit()

        destination = safe_next(request.args.get("next"), home_url(user))
        if user.must_change_password:
            return redirect(url_for("auth.change_required", next=destination))
        return redirect(destination)

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
def logout():
    if current_user.is_authenticated:
        record("auth.logout", entity_type="user", entity_id=current_user.id, actor=current_user, ip=request_ip())
        db.session.commit()
    session.pop(IDLE_EXEMPT_KEY, None)
    session.pop(LAST_ACTIVITY_KEY, None)
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
```

- [ ] **Step 7: Verify the Task 4 helpers are importable**

`app/utils/web.py` must already export `home_url`, `home_endpoint`, `safe_next`, `request_ip` and `flash_errors` (added in Task 4). Run:

```bash
.venv/bin/python -c "from app.utils.web import home_url, home_endpoint, safe_next, request_ip, flash_errors; print('ok')"
```

Expected: `ok`. The login route in Step 6 imports `home_url` from this module.

- [ ] **Step 8: Activate routes and hooks**

`app/blueprints/auth/__init__.py` becomes:

```python
"""Auth blueprint. Importing this package registers the user loader and routes."""

from flask import Blueprint

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

from . import loader  # noqa: E402,F401  (registers @login_manager.user_loader)
from . import routes  # noqa: E402,F401  (attaches routes to auth_bp)
```

In `app/__init__.py` add to `create_app`, after `_register_error_handlers(app)`:

```python
    from .blueprints.auth.hooks import register_auth_hooks

    register_auth_hooks(app)
```

- [ ] **Step 9: Write `app/templates/auth/login.html`**

```html
{% extends "base.html" %}
{% block title %}Log in{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-md-5 col-lg-4">
    <div class="card shadow-sm">
      <div class="card-body p-4">
        <h1 class="h4 mb-1 text-center">Test Management System</h1>
        <p class="text-secondary text-center mb-4">Sign in with your employee ID</p>
        <form method="post" novalidate>
          {{ form.hidden_tag() }}
          <div class="mb-3">
            {{ form.employee_id.label(class="form-label") }}
            {{ form.employee_id(class="form-control" + (" is-invalid" if form.employee_id.errors else "")) }}
            {% for error in form.employee_id.errors %}<div class="invalid-feedback">{{ error }}</div>{% endfor %}
          </div>
          <div class="mb-3">
            {{ form.password.label(class="form-label") }}
            {{ form.password(class="form-control" + (" is-invalid" if form.password.errors else "")) }}
            {% for error in form.password.errors %}<div class="invalid-feedback">{{ error }}</div>{% endfor %}
          </div>
          <div class="form-check mb-3">
            {{ form.remember(class="form-check-input", id="remember") }}
            <label class="form-check-label" for="remember">Remember me</label>
            <div class="form-text">Only check this on your own device.</div>
          </div>
          {{ form.submit() }}
        </form>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

> Flash messages are rendered once by `partials/_flash.html`, which `base.html` already includes — do **not** add a second `{% with messages %}` block here. The `Forgot password?` link is added in Task 6 Step 7, once `auth.forgot_password` exists (linking to an unregistered endpoint raises `BuildError`).

- [ ] **Step 10: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 11: Commit**

```bash
git add app tests
git commit -m "feat: add login with remember me, idle timeout and logout"
```

---

## Task 6: Forced password change, security question and self-service reset

> **Coupled with Task 5 — commit them together.** `login()` redirects to `auth.change_required` when `must_change_password` is set, so a Task-5-only tree raises `BuildError` in `test_must_change_password_redirects_to_change_required`. Likewise the `Forgot password?` link must not be added to `login.html` before `auth.forgot_password` exists. Verified during execution: implement both tasks, then make a single commit.

> **LocalProxy trap (found during execution).** Never pass `current_user` straight into `login_user()`; Flask-Login stores the argument in `g._login_user`, and storing the proxy makes every later `current_user` access recurse (`RecursionError` in `werkzeug/local.py`). Always resolve first: `user = current_user._get_current_object()`.

> **Remember-cookie name (found during execution).** Flask-Login's default `REMEMBER_COOKIE_NAME` is `remember_token` — no leading underscore. Assert on `remember_token=` in tests.

**Files:**
- Create: `app/templates/auth/change_required.html`, `app/templates/auth/forgot_password.html`, `app/templates/auth/forgot_reset.html`
- Modify: `app/forms/auth.py` (add 3 forms), `app/blueprints/auth/routes.py` (add 3 routes), `app/blueprints/auth/hooks.py` (add the change-required gate)
- Test: `tests/test_auth_recovery.py`

**Interfaces:**
- Consumes: `User.set_password/set_security/check_security_answer/bump_token_version`, `password_problems`, `normalize_answer`, `SECURITY_QUESTIONS`, `CUSTOM_QUESTION_SENTINEL`, `ANSWER_MIN_LENGTH`, `record()`
- Produces:
  - `ChangeRequiredForm(new_password, confirm_password, security_question, custom_question, security_answer, submit)`
  - `ForgotIdForm(employee_id, submit)`, `ForgotResetForm(security_answer, new_password, confirm_password, submit)`
  - Routes `auth.change_required` (`GET/POST /auth/change-required`), `auth.forgot_password` (`GET/POST /auth/forgot-password`), `auth.reset_password` (`GET/POST /auth/reset-password`)
  - Session keys `RESET_UID_KEY = "reset_uid"`, `CHANGE_REQUIRED_EXEMPT: frozenset[str]`
  - Audit actions: `password.change_required_completed`, `password.reset_requested`, `password.reset_by_security_question`, `password.reset_failed`

- [ ] **Step 1: Write the failing tests `tests/test_auth_recovery.py`**

```python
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
    for url in ("/member/", "/profile", "/dri/"):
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


def test_idle_timestamp_survives_recovery_pages(client, forced_user):
    _log_in(client, forced_user)
    with client.session_transaction() as session:
        assert session.get(LAST_ACTIVITY_KEY)
    assert client.get("/auth/change-required").status_code == 200
    assert now() is not None
    assert Role.MEMBER == "member"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_auth_recovery.py -q`
Expected: FAIL — 404/405 on `/auth/change-required`.

- [ ] **Step 3: Add the three forms to `app/forms/auth.py`**

```python
from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional

from app.utils.labels import ANSWER_MIN_LENGTH, CUSTOM_QUESTION_SENTINEL, SECURITY_QUESTIONS


def security_question_choices() -> list[tuple[str, str]]:
    return [(q, q) for q in SECURITY_QUESTIONS] + [(CUSTOM_QUESTION_SENTINEL, "Custom…")]


class ChangeRequiredForm(FlaskForm):
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems. A Length()
        # validator here would pre-empt it with a generic WTForms message and hide
        # the specific rules ("must not be the default password 0000", ...).
        validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    security_question = SelectField(
        "Security Question",
        choices=security_question_choices(),
        validators=[DataRequired()],
        render_kw={"class": "form-select"},
    )
    custom_question = StringField(
        "Custom Question",
        validators=[Optional(), Length(max=255)],
        render_kw={"class": "form-control", "placeholder": "Write your own question"},
    )
    security_answer = StringField(
        "Security Answer",
        validators=[DataRequired(), Length(min=ANSWER_MIN_LENGTH, max=255)],
        render_kw={"class": "form-control"},
    )
    submit = SubmitField("Save and continue", render_kw={"class": "btn btn-primary w-100"})


class ForgotIdForm(FlaskForm):
    employee_id = StringField(
        "Employee ID",
        validators=[DataRequired(), Length(max=32)],
        render_kw={"class": "form-control", "autofocus": True},
    )
    submit = SubmitField("Continue", render_kw={"class": "btn btn-primary w-100"})


class ForgotResetForm(FlaskForm):
    security_answer = StringField(
        "Your Answer",
        validators=[DataRequired(), Length(min=ANSWER_MIN_LENGTH, max=255)],
        render_kw={"class": "form-control"},
    )
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems. A Length()
        # validator here would pre-empt it with a generic WTForms message and hide
        # the specific rules ("must not be the default password 0000", ...).
        validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    submit = SubmitField("Reset password", render_kw={"class": "btn btn-primary w-100"})
```

> Keep the existing `LoginForm` in the same file; merge the import lines instead of duplicating them.

- [ ] **Step 4: Add the three routes to `app/blueprints/auth/routes.py`**

```python
from app.forms.auth import ChangeRequiredForm, ForgotIdForm, ForgotResetForm
from app.services.security import password_problems
from app.utils.labels import CUSTOM_QUESTION_SENTINEL

RESET_UID_KEY = "reset_uid"


def _resolve_question(form: ChangeRequiredForm) -> tuple[str | None, str | None]:
    """Return (question_text, error_message)."""
    if form.security_question.data == CUSTOM_QUESTION_SENTINEL:
        custom = (form.custom_question.data or "").strip()
        if not custom:
            return None, "Enter your custom question."
        return custom[:255], None
    return form.security_question.data, None


@auth_bp.route("/change-required", methods=["GET", "POST"])
@login_required
def change_required():
    # Resolve the LocalProxy to a real User: login_user() stores its argument in
    # g._login_user, and storing the proxy would make every later current_user
    # access recurse into itself.
    user = current_user._get_current_object()
    if not user.must_change_password:
        return redirect(home_url(user))

    form = ChangeRequiredForm()
    if form.validate_on_submit():
        question, question_error = _resolve_question(form)
        problems = password_problems(
            form.new_password.data, employee_id=user.employee_id, name_en=user.name_en
        )
        if question_error:
            form.custom_question.errors.append(question_error)
        for problem in problems:
            form.new_password.errors.append(problem)
        if not question_error and not problems:
            user.set_password(form.new_password.data)
            user.set_security(question, form.security_answer.data)
            user.must_change_password = False
            user.bump_token_version()
            record(
                "password.change_required_completed",
                entity_type="user",
                entity_id=user.id,
                actor=user,
                ip=request_ip(),
            )
            db.session.commit()
            login_user(user, remember=False)  # refresh session identifier after the bump
            session[LAST_ACTIVITY_KEY] = now().isoformat()
            session[IDLE_EXEMPT_KEY] = False
            flash("Password and security question saved.", "success")
            return redirect(safe_next(request.args.get("next"), home_url(user)))

    return render_template("auth/change_required.html", form=form, user=user)


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotIdForm()
    if form.validate_on_submit():
        employee_id = form.employee_id.data.strip()
        user = _find_active_user(employee_id)
        if user is None or not user.has_security_question:
            record("password.reset_requested", entity_type="user", detail={"employee_id": employee_id, "found": False}, ip=request_ip())
            db.session.commit()
            flash("No recoverable account found for this employee ID.", "danger")
            return render_template("auth/forgot_password.html", form=form)

        session[RESET_UID_KEY] = user.id
        record(
            "password.reset_requested",
            entity_type="user",
            entity_id=user.id,
            detail={"found": True},
            ip=request_ip(),
        )
        db.session.commit()
        return redirect(url_for("auth.reset_password"))

    return render_template("auth/forgot_password.html", form=form)


@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    user_id = session.get(RESET_UID_KEY)
    user = db.session.get(User, user_id) if user_id else None
    if user is None or user.is_deleted or not user.is_active or not user.has_security_question:
        session.pop(RESET_UID_KEY, None)
        return redirect(url_for("auth.forgot_password"))

    form = ForgotResetForm()
    if form.validate_on_submit():
        problems = password_problems(
            form.new_password.data, employee_id=user.employee_id, name_en=user.name_en
        )
        for problem in problems:
            form.new_password.errors.append(problem)
        if problems:
            return render_template("auth/forgot_reset.html", form=form, question=user.security_question)

        if not user.check_security_answer(form.security_answer.data):
            record(
                "password.reset_failed",
                entity_type="user",
                entity_id=user.id,
                detail={"reason": "wrong_answer"},
                ip=request_ip(),
            )
            db.session.commit()
            flash("Answer or password incorrect.", "danger")
            return render_template("auth/forgot_reset.html", form=form, question=user.security_question)

        user.set_password(form.new_password.data)
        user.must_change_password = False
        user.bump_token_version()
        record(
            "password.reset_by_security_question", entity_type="user", entity_id=user.id, actor=user, ip=request_ip()
        )
        db.session.commit()
        session.pop(RESET_UID_KEY, None)
        flash("Password reset. You can log in now.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_reset.html", form=form, question=user.security_question)
```

Add `login_required` to the imports from `flask_login` at the top of the file.

- [ ] **Step 5: Add the forced-change gate to `app/blueprints/auth/hooks.py`**

```python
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


def _register_change_required_gate() -> None:
    from flask import current_app  # noqa: F401  (kept for symmetry with the idle hook)

    @current_app.before_request
    def enforce_password_change():
        if not current_user.is_authenticated or not current_user.must_change_password:
            return None
        if request.endpoint in CHANGE_REQUIRED_EXEMPT:
            return None
        if request.method == "GET" and request.endpoint == "profile.index":
            return None  # spec §M0 allows read-only profile access
        return redirect(url_for("auth.change_required"))
```

Call `_register_change_required_gate()` at the end of `register_auth_hooks(app)` — but implement it as a nested function inside `register_auth_hooks` so `app` is in scope (do **not** rely on `current_app` at registration time). Final shape:

```python
def register_auth_hooks(app: Flask) -> None:
    @app.before_request
    def enforce_idle_timeout():
        ...  # as in Task 5

    @app.before_request
    def enforce_password_change():
        if not current_user.is_authenticated or not current_user.must_change_password:
            return None
        if request.endpoint in CHANGE_REQUIRED_EXEMPT:
            return None
        if request.method == "GET" and request.endpoint == "profile.index":
            return None
        return redirect(url_for("auth.change_required"))
```

- [ ] **Step 6: Write `app/templates/auth/change_required.html`**

```html
{% extends "base.html" %}
{% block title %}Set a new password{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-md-7 col-lg-6">
    <div class="card shadow-sm">
      <div class="card-body p-4">
        <h1 class="h4">Set a new password</h1>
        <p class="text-secondary">
          You are signed in with the default password. Choose a new password and a security
          question so you can recover the account later.
        </p>
        <div class="alert alert-info py-2">Answers are case-insensitive.</div>
        <form method="post" novalidate>
          {{ form.hidden_tag() }}
          <div class="mb-3">
            {{ form.new_password.label(class="form-label") }}
            {{ form.new_password(class="form-control" + (" is-invalid" if form.new_password.errors else "")) }}
            {% for error in form.new_password.errors %}<div class="invalid-feedback d-block">{{ error }}</div>{% endfor %}
          </div>
          <div class="mb-3">
            {{ form.confirm_password.label(class="form-label") }}
            {{ form.confirm_password(class="form-control" + (" is-invalid" if form.confirm_password.errors else "")) }}
            {% for error in form.confirm_password.errors %}<div class="invalid-feedback d-block">{{ error }}</div>{% endfor %}
          </div>
          <hr>
          <div class="mb-3">
            {{ form.security_question.label(class="form-label") }}
            {{ form.security_question(class="form-select") }}
          </div>
          <div class="mb-3" id="custom-question-wrapper" hidden>
            {{ form.custom_question.label(class="form-label") }}
            {{ form.custom_question(class="form-control" + (" is-invalid" if form.custom_question.errors else "")) }}
            {% for error in form.custom_question.errors %}<div class="invalid-feedback d-block">{{ error }}</div>{% endfor %}
          </div>
          <div class="mb-4">
            {{ form.security_answer.label(class="form-label") }}
            {{ form.security_answer(class="form-control" + (" is-invalid" if form.security_answer.errors else "")) }}
            {% for error in form.security_answer.errors %}<div class="invalid-feedback d-block">{{ error }}</div>{% endfor %}
          </div>
          {{ form.submit() }}
        </form>
        <form method="post" action="{{ url_for('auth.logout') }}" class="mt-3 text-center">
          <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
          <button type="submit" class="btn btn-link btn-sm text-secondary">Log out</button>
        </form>
      </div>
    </div>
  </div>
</div>
<script>
  (function () {
    var select = document.getElementById("security_question");
    var wrapper = document.getElementById("custom-question-wrapper");
    function toggle() { wrapper.hidden = select.value !== "__custom__"; }
    select.addEventListener("change", toggle);
    toggle();
  })();
</script>
{% endblock %}
```

- [ ] **Step 7: Write `app/templates/auth/forgot_password.html` and `auth/forgot_reset.html`**

```html
{% extends "base.html" %}
{% block title %}Forgot password{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-md-5 col-lg-4">
    <div class="card shadow-sm"><div class="card-body p-4">
      <h1 class="h4 mb-3">Forgot password</h1>
      <form method="post" novalidate>
        {{ form.hidden_tag() }}
        <div class="mb-3">
          {{ form.employee_id.label(class="form-label") }}
          {{ form.employee_id(class="form-control") }}
        </div>
        {{ form.submit() }}
      </form>
      <p class="text-center mt-3 mb-0"><a href="{{ url_for('auth.login') }}">Back to log in</a></p>
    </div></div>
  </div>
</div>
{% endblock %}
```

```html
{% extends "base.html" %}
{% block title %}Reset password{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-md-6 col-lg-5">
    <div class="card shadow-sm"><div class="card-body p-4">
      <h1 class="h4 mb-1">Reset password</h1>
      <p class="text-secondary mb-3">Answer your security question to set a new password.</p>
      <div class="alert alert-secondary py-2"><strong>Your question:</strong> {{ question }}</div>
      <form method="post" novalidate>
        {{ form.hidden_tag() }}
        <div class="mb-3">
          {{ form.security_answer.label(class="form-label") }}
          {{ form.security_answer(class="form-control") }}
          <div class="form-text">Answers are case-insensitive.</div>
        </div>
        <div class="mb-3">
          {{ form.new_password.label(class="form-label") }}
          {{ form.new_password(class="form-control" + (" is-invalid" if form.new_password.errors else "")) }}
          {% for error in form.new_password.errors %}<div class="invalid-feedback d-block">{{ error }}</div>{% endfor %}
        </div>
        <div class="mb-4">
          {{ form.confirm_password.label(class="form-label") }}
          {{ form.confirm_password(class="form-control") }}
        </div>
        {{ form.submit() }}
      </form>
      <p class="text-center mt-3 mb-0"><a href="{{ url_for('auth.login') }}">Back to log in</a></p>
    </div></div>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 8: Add the `Forgot password?` link to `app/templates/auth/login.html`**

Insert directly after the closing `</form>` inside the card body:

```html
        <p class="text-center mt-3 mb-0">
          <a href="{{ url_for('auth.forgot_password') }}">Forgot password?</a>
        </p>
```

and extend `tests/test_auth_recovery.py` with:

```python
def test_login_page_links_to_recovery(client):
    html = client.get("/auth/login").get_data(as_text=True)
    assert "Forgot password?" in html
    assert "/auth/forgot-password" in html
```

- [ ] **Step 9: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 10: Commit**

```bash
git add app tests
git commit -m "feat: add forced password change with security question and self-service reset"
```

---

## Task 7: Bootstrap shell, navbar, partials and role home pages

**Files:**
- Create: `app/templates/partials/_flash.html`, `app/templates/partials/_avatar.html`, `app/templates/partials/_pagination.html`, `app/templates/partials/_empty.html`, `static/css/app.css`, `static/js/app.js`, `app/blueprints/profile/__init__.py`, `app/blueprints/profile/routes.py` (skeleton), `app/templates/profile/index.html` (read-only skeleton)
- Modify: `app/templates/base.html` (replace the Task 4 minimal shell), `app/templates/member/home.html`, `app/templates/dri/home.html`, `app/utils/web.py` (add `nav_items`), `app/__init__.py` (register profile blueprint + template helpers)
- Test: `tests/test_shell.py`

**Interfaces:**
- Consumes: `current_user`, `Role`, `home_url`, `fmt_dt`, `fmt_date`
- Produces:
  - `nav_items(user) -> list[dict]` where each dict is `{"label": str, "endpoint": str, "url": str, "active": bool}`; endpoints that are not registered in `current_app.url_map` are skipped, so later phases light up automatically
  - `NAV_BY_ROLE: dict[str, tuple[tuple[str, str], ...]]`
  - Jinja globals `home_url`, `nav_items`, `fmt_dt`, `fmt_date`; Jinja macro `avatar(user, size=32)` in `partials/_avatar.html`
  - `profile_bp` (`url_prefix="/profile"`) with `profile.index` (`GET /profile`) and `profile.avatar_file` (`GET /profile/avatar/<filename>`) — `avatar_file` is added in Task 8; the macro only references it when `user.avatar_path` is set

- [ ] **Step 1: Write the failing tests `tests/test_shell.py`**

```python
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


def test_admin_nav_matches_spec_after_admin_pages_exist(client, logged):
    logged(role=Role.ADMIN, name_en="Admin", employee_id="a1")
    html = client.get("/admin/").get_data(as_text=True)
    assert ">Audit<" not in html  # Task 11 adds admin.audit; nav filters unregistered endpoints
    assert "Welcome, Admin" in html


def test_every_navbar_link_resolves(app, client, logged):
    # Use a DRI here: at Task 7 none of the admin nav endpoints exist yet, so an
    # admin's nav list is legitimately empty and the assertion would be vacuous.
    dri = logged(role=Role.DRI, name_en="Tom", employee_id="a2")
    from app.utils.web import nav_items

    with app.test_request_context("/"):   # nav_items calls url_for()
        items = nav_items(dri)
    assert [item["endpoint"] for item in items] == ["dri.home"]  # Phase 2 adds the rest
    for item in items:
        resp = client.get(item["url"])
        assert resp.status_code != 404, item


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
    for path in ("/static/css/bootstrap.min.css", "/static/js/bootstrap.bundle.min.js",
                 "/static/icons/font/bootstrap-icons.min.css", "/static/css/app.css",
                 "/static/js/app.js"):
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


def test_profile_page_renders_for_every_role(client, logged):
    user = logged(role=Role.MEMBER, name_en="Amy Lin", employee_id="m5")
    resp = client.get("/profile")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Amy Lin" in html and user.employee_id in html


def test_403_page_uses_shell_for_authenticated_user(client, logged):
    logged(role=Role.MEMBER, employee_id="m4")
    resp = client.get("/admin/")
    assert resp.status_code == 403
    assert b"navbar" in resp.data
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_shell.py -q`
Expected: FAIL — `ImportError: cannot import name 'nav_items'`.

- [ ] **Step 3: Add `nav_items` and `NAV_BY_ROLE` to `app/utils/web.py`**

The top of `app/utils/web.py` (Task 4) already has `from flask import flash, request`; extend that single line rather than adding a second Flask import:

```python
from flask import current_app, flash, request, url_for

from app.utils.labels import Role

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
    """Nav links for the user's role, skipping endpoints that do not exist yet."""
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
                "active": request.endpoint == endpoint
                or endpoint.split(".")[0] == request.blueprint,
            }
        )
    return items
```

`nav_items` must be called inside a request (or `app.test_request_context`) because it uses `request.endpoint` and `url_for`.

- [ ] **Step 4: Write `static/css/app.css`**

```css
/* App-owned styles. Bootstrap stays untouched; no external fonts or CDNs. */
:root {
  --tms-pass: #198754;
  --tms-fail: #dc3545;
  --tms-blocked: #fd7e14;
  --tms-na: #6c757d;
}

.app-avatar {
  object-fit: cover;
  border: 1px solid rgba(0, 0, 0, 0.08);
}

.avatar-initials {
  background-color: #0d6efd;
  color: #fff;
  font-weight: 600;
  line-height: 1;
  user-select: none;
}

.avatar-lg { width: 96px; height: 96px; font-size: 2rem; }
.avatar-md { width: 40px; height: 40px; font-size: 1rem; }
.avatar-sm { width: 32px; height: 32px; font-size: 0.8rem; }

.table-schedule-test {
  max-width: 420px;
  white-space: pre-wrap;
  word-break: break-word;
}

.row-overdue { border-left: 3px solid var(--tms-fail) !important; }
.badge-pass { background-color: var(--tms-pass); }
.badge-fail { background-color: var(--tms-fail); }
.badge-blocked { background-color: var(--tms-blocked); }
.badge-na { background-color: var(--tms-na); }

.empty-state { padding: 3rem 1rem; text-align: center; color: #6c757d; }
```

- [ ] **Step 5: Write `static/js/app.js`**

```javascript
// Small progressive-enhancement helpers. No frameworks, no external requests.
(function () {
  "use strict";

  // Confirm dialogs for destructive actions: <form data-confirm="Are you sure?">
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });

  // CSRF helper for fetch() calls used from Phase 3 onwards.
  window.tmsPost = function (url, payload) {
    var token = document.querySelector('meta[name="csrf-token"]');
    return fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": token ? token.getAttribute("content") : "",
      },
      body: JSON.stringify(payload || {}),
    });
  };

  // Show/hide the custom security question field.
  document.addEventListener("change", function (event) {
    if (event.target.id !== "security_question") return;
    var wrapper = document.getElementById("custom-question-wrapper");
    if (wrapper) wrapper.hidden = event.target.value !== "__custom__";
  });
})();
```

- [ ] **Step 6: Replace `app/templates/base.html`**

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="csrf-token" content="{{ csrf_token() }}">
  <title>{% block title %}Test Management System{% endblock %}</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='css/bootstrap.min.css') }}">
  <link rel="stylesheet" href="{{ url_for('static', filename='icons/font/bootstrap-icons.min.css') }}">
  <link rel="stylesheet" href="{{ url_for('static', filename='css/app.css') }}">
</head>
<body class="bg-body-tertiary">
{% from "partials/_avatar.html" import avatar %}
<nav class="navbar navbar-expand-lg bg-body border-bottom sticky-top">
  <div class="container-fluid px-3">
    <a class="navbar-brand fw-semibold"
       href="{{ home_url(current_user) if current_user.is_authenticated else url_for('auth.login') }}">TMS</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav"
            aria-controls="mainNav" aria-expanded="false" aria-label="Toggle navigation">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="mainNav">
      <ul class="navbar-nav me-auto mb-2 mb-lg-0">
        {% for item in nav_items(current_user) %}
          <li class="nav-item">
            <a class="nav-link{% if item.active %} active{% endif %}" href="{{ item.url }}"
               {% if item.active %}aria-current="page"{% endif %}>{{ item.label }}</a>
          </li>
        {% endfor %}
      </ul>
      {% if current_user.is_authenticated %}
        <div class="dropdown">
          <button class="btn btn-link dropdown-toggle text-decoration-none d-flex align-items-center gap-2 p-1"
                  type="button" data-bs-toggle="dropdown" aria-expanded="false">
            {{ avatar(current_user, 32) }}
            <span class="text-body-emphasis">Welcome, {{ current_user.name_en }}</span>
          </button>
          <ul class="dropdown-menu dropdown-menu-end shadow-sm">
            <li><span class="dropdown-item-text small text-secondary">{{ current_user.employee_id }} · {{ current_user.display_role }}</span></li>
            <li><hr class="dropdown-divider"></li>
            <li><a class="dropdown-item" href="{{ url_for('profile.index') }}">Profile</a></li>
            <li><a class="dropdown-item" href="{{ url_for('profile.index') }}#password">Change Password</a></li>
            <li><hr class="dropdown-divider"></li>
            <li>
              <form method="post" action="{{ url_for('auth.logout') }}" class="px-3 py-1">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit" class="btn btn-sm btn-outline-secondary w-100">Logout</button>
              </form>
            </li>
          </ul>
        </div>
      {% endif %}
    </div>
  </div>
</nav>

<main class="container-fluid px-3 px-lg-4 py-4">
  {% include "partials/_flash.html" %}
  {% block content %}{% endblock %}
</main>

<footer class="container-fluid px-3 pb-4">
  <small class="text-secondary">Test Management System · internal use only</small>
</footer>

<script src="{{ url_for('static', filename='js/bootstrap.bundle.min.js') }}"></script>
<script src="{{ url_for('static', filename='js/app.js') }}"></script>
{% block scripts %}{% endblock %}
</body>
</html>
```

- [ ] **Step 7: Write the four partials**

`app/templates/partials/_flash.html`:

```html
{% with messages = get_flashed_messages(with_categories=true) %}
  {% if messages %}
    <div class="mb-3">
      {% for category, message in messages %}
        <div class="alert alert-{{ category if category in ['success','danger','warning','info'] else 'secondary' }} alert-dismissible fade show" role="alert">
          {{ message }}
          <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>
      {% endfor %}
    </div>
  {% endif %}
{% endwith %}
```

`app/templates/partials/_avatar.html`:

```html
{% macro avatar(user, size=32, css="") %}
{%- if user and user.avatar_path -%}
  <img src="{{ url_for('profile.avatar_file', filename=user.avatar_path) }}"
       class="app-avatar rounded-circle {{ css }}" width="{{ size }}" height="{{ size }}"
       alt="{{ user.name_en }} avatar">
{%- elif user -%}
  <span class="avatar-initials rounded-circle d-inline-flex align-items-center justify-content-center {{ css }}"
        style="width:{{ size }}px;height:{{ size }}px;font-size:{{ (size * 0.4) | round(0, 'floor') | int }}px"
        aria-hidden="true">{{ user.initials }}</span>
{%- endif -%}
{% endmacro %}
```

`app/templates/partials/_pagination.html`:

```html
{% macro pagination(page, pages, endpoint, args={}) %}
{%- if pages and pages > 1 -%}
<nav aria-label="Pagination">
  <ul class="pagination pagination-sm mb-0">
    <li class="page-item{% if not page or page <= 1 %} disabled{% endif %}">
      <a class="page-link" href="{{ url_for(endpoint, **dict(args, page=page - 1)) }}">Previous</a>
    </li>
    {%- for number in range(1, pages + 1) -%}
      <li class="page-item{% if number == page %} active{% endif %}">
        <a class="page-link" href="{{ url_for(endpoint, **dict(args, page=number)) }}">{{ number }}</a>
      </li>
    {%- endfor -%}
    <li class="page-item{% if page >= pages %} disabled{% endif %}">
      <a class="page-link" href="{{ url_for(endpoint, **dict(args, page=page + 1)) }}">Next</a>
    </li>
  </ul>
</nav>
{%- endif -%}
{% endmacro %}
```

`app/templates/partials/_empty.html`:

```html
{% macro empty_state(title, hint="", icon="inbox") %}
<div class="empty-state">
  <i class="bi bi-{{ icon }} fs-1 d-block mb-2" aria-hidden="true"></i>
  <p class="fw-semibold mb-1">{{ title }}</p>
  {% if hint %}<p class="small mb-0">{{ hint }}</p>{% endif %}
</div>
{% endmacro %}
```

- [ ] **Step 8: Write the profile skeleton (`app/blueprints/profile/__init__.py`, `routes.py`, `app/templates/profile/index.html`)**

`app/blueprints/profile/__init__.py`:

```python
"""Profile blueprint: personal details, avatar, password and security question."""

from flask import Blueprint

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

from . import routes  # noqa: E402,F401
```

`app/blueprints/profile/routes.py` (Task 7 skeleton; Task 8 adds the POST routes and `avatar_file`):

```python
"""Personal information (spec §M3)."""

from flask import render_template
from flask_login import current_user, login_required

from app.blueprints.profile import profile_bp
from app.utils.labels import ROLE_LABELS
from app.utils.timeutil import fmt_dt


@profile_bp.get("", strict_slashes=False)
@login_required
def index():
    user = current_user._get_current_object()  # never store the LocalProxy
    dri = None
    if current_user.group and current_user.group.dri_id and current_user.group.dri_id != current_user.id:
        dri = current_user.group.dri
    return render_template(
        "profile/index.html",
        user=current_user,
        dri=dri,
        role_label=ROLE_LABELS.get(current_user.role, current_user.role),
        created_at=fmt_dt(current_user.created_at),
        last_login=fmt_dt(current_user.last_login_at),
    )
```

`app/templates/profile/index.html` (skeleton; Task 8 replaces the body with forms):

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% block title %}Profile{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-8">
    <div class="card shadow-sm">
      <div class="card-body p-4">
        <div class="d-flex align-items-center gap-3 mb-4">
          {{ avatar(user, 96, "avatar-lg") }}
          <div>
            <h1 class="h4 mb-0">{{ user.name_en }}</h1>
            <p class="text-secondary mb-0">{{ user.employee_id }} · {{ role_label }}</p>
          </div>
        </div>
        <dl class="row mb-0">
          <dt class="col-sm-3">Employee ID</dt><dd class="col-sm-9">{{ user.employee_id }}</dd>
          <dt class="col-sm-3">English Name</dt><dd class="col-sm-9">{{ user.name_en }}</dd>
          <dt class="col-sm-3">Role</dt><dd class="col-sm-9">{{ role_label }}</dd>
          <dt class="col-sm-3">Group</dt><dd class="col-sm-9">{{ user.group.name if user.group else "—" }}</dd>
          {% if dri %}<dt class="col-sm-3">Your DRI</dt><dd class="col-sm-9">{{ dri.name_en }}</dd>{% endif %}
          <dt class="col-sm-3">Member since</dt><dd class="col-sm-9">{{ created_at or "—" }}</dd>
          <dt class="col-sm-3">Last login</dt><dd class="col-sm-9">{{ last_login or "—" }}</dd>
        </dl>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 9: Write the member blank home and the DRI placeholder home**

`app/templates/member/home.html` (spec §M5: v1 leaves this page blank):

```html
{% extends "base.html" %}
{% block title %}Home{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-8">
    <div class="card shadow-sm">
      <div class="card-body p-4 d-flex align-items-center gap-3">
        {% from "partials/_avatar.html" import avatar %}
        {{ avatar(current_user, 40, "avatar-md") }}
        <div>
          <h1 class="h5 mb-1">Welcome, {{ current_user.name_en }}</h1>
          <p class="text-secondary mb-0">Your test tasks are under &ldquo;My Tasks&rdquo;.</p>
        </div>
      </div>
    </div>
    <div class="card shadow-sm mt-3 border-0">
      <div class="card-body">
        {% from "partials/_empty.html" import empty_state %}
        {{ empty_state("Coming soon", "This area is intentionally blank in v1 and will be upgraded later.", "stars") }}
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

`app/templates/dri/home.html` (placeholder until Phase 2):

```html
{% extends "base.html" %}
{% block title %}Home{% endblock %}
{% block content %}
<h1 class="h4 mb-3">Home</h1>
<div class="card shadow-sm">
  <div class="card-body">
    {% from "partials/_empty.html" import empty_state %}
    {{ empty_state("No in-progress tasks yet", "Task creation and import arrive in Phase 2.", "clipboard2-check") }}
  </div>
</div>
{% endblock %}
```

- [ ] **Step 10: Register the profile blueprint and template helpers in `app/__init__.py`**

```python
def _register_template_helpers(app: Flask) -> None:
    from app.utils.labels import CASE_RESULT_LABELS, CASE_STATUS_LABELS, ROLE_LABELS, TASK_STATUS_LABELS
    from app.utils.timeutil import fmt_date, fmt_dt
    from app.utils.web import home_url, nav_items

    app.jinja_env.globals.update(home_url=home_url, nav_items=nav_items, fmt_dt=fmt_dt, fmt_date=fmt_date)
    app.jinja_env.filters.update(
        result_label=lambda value: CASE_RESULT_LABELS.get(value, value or ""),
        case_status_label=lambda value: CASE_STATUS_LABELS.get(value, value or ""),
        task_status_label=lambda value: TASK_STATUS_LABELS.get(value, value or ""),
        role_label=lambda value: ROLE_LABELS.get(value, value or ""),
    )
```

In `_register_blueprints`, add:

```python
    from .blueprints.profile import profile_bp

    app.register_blueprint(profile_bp)
```

and call `_register_template_helpers(app)` from `create_app` before `_register_blueprints(app)`.

- [ ] **Step 11: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 12: Commit**

```bash
git add app static tests
git commit -m "feat: add Bootstrap shell, role-aware navbar, partials and role home pages"
```

---

> **Password policy ownership (found while executing Task 8).** Do not put a `Length(min=6, max=128)` validator on any `new_password` field. WTForms runs first and flashes a generic "Field must be between 6 and 128 characters long.", which hides the specific rules in `services.security.password_problems` (not `0000`, not your employee ID, not your English name). Forms validate only `DataRequired()`; `password_problems` owns the whole policy including the 128-character maximum. `tests/test_profile.py::test_change_password_rejects_default_value` fails if the rule is duplicated in the form.

## Task 8: Avatar service and the profile module

**Files:**
- Create: `app/services/avatars.py`, `app/forms/profile.py`
- Modify: `app/blueprints/profile/routes.py` (add POST routes + `avatar_file`), `app/templates/profile/index.html` (add the forms)
- Test: `tests/test_avatars_service.py`, `tests/test_profile.py`

**Interfaces:**
- Consumes: `User.set_password/set_security/bump_token_version`, `password_problems`, `SECURITY_QUESTIONS`, `CUSTOM_QUESTION_SENTINEL`, `record()`, `app.config["AVATAR_DIR"|"AVATAR_MAX_BYTES"|"AVATAR_SIZE"|"AVATAR_ALLOWED_EXTENSIONS"]`
- Produces:
  - `AvatarError(ValueError)` with an English, user-facing message
  - `save_avatar(upload: FileStorage, *, user_id: int, upload_dir: Path, max_bytes: int, size: int, allowed_extensions: Iterable[str]) -> str` (returns the stored filename, e.g. `u7_1766563200.webp`)
  - `remove_avatar(filename: str | None, upload_dir: Path) -> None`
  - `ProfileForm(name_en)`, `AvatarForm(avatar)`, `PasswordChangeForm(current_password, new_password, confirm_password)`, `SecurityQuestionForm(current_password, security_question, custom_question, security_answer)`
  - Routes `profile.index` (`GET /profile`), `profile.update_details` (`POST /profile/details`), `profile.upload_avatar` (`POST /profile/avatar`), `profile.remove_avatar` (`POST /profile/avatar/remove`), `profile.change_password` (`POST /profile/password`), `profile.update_security` (`POST /profile/security`), `profile.avatar_file` (`GET /profile/avatar/<filename>`)
  - Audit actions: `user.profile_updated`, `user.avatar_updated`, `user.avatar_removed`, `password.self_changed`, `security.updated`

- [ ] **Step 1: Write the failing tests `tests/test_avatars_service.py`**

```python
import io
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from app.services.avatars import AvatarError, remove_avatar, save_avatar

ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}


def _file_storage(data: bytes, filename: str) -> FileStorage:
    return FileStorage(stream=io.BytesIO(data), filename=filename)


def _png(width=400, height=200, color=(200, 30, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, "PNG")
    return buffer.getvalue()


def test_save_avatar_crops_and_resizes_to_webp(tmp_path):
    name = save_avatar(
        _file_storage(_png(), "photo.png"),
        user_id=7,
        upload_dir=tmp_path,
        max_bytes=2 * 1024 * 1024,
        size=256,
        allowed_extensions=ALLOWED,
    )
    path = tmp_path / name
    assert path.exists()
    assert name.startswith("u7_") and name.endswith(".webp")
    with Image.open(path) as image:
        assert image.format == "WEBP"
        assert image.size == (256, 256)


def test_save_avatar_rejects_bad_extension(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(b"GIF89a....", "anim.gif"),
            user_id=1,
            upload_dir=tmp_path,
            max_bytes=2 * 1024 * 1024,
            size=256,
            allowed_extensions=ALLOWED,
        )
    assert "Unsupported file type" in str(excinfo.value)


def test_save_avatar_rejects_oversized_file(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(_png(1200, 1200), "big.png"),
            user_id=1,
            upload_dir=tmp_path,
            max_bytes=1024,
            size=256,
            allowed_extensions=ALLOWED,
        )
    assert "2 MB" in str(excinfo.value) or "smaller" in str(excinfo.value)


def test_save_avatar_rejects_corrupt_image(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(b"not an image at all", "fake.png"),
            user_id=1,
            upload_dir=tmp_path,
            max_bytes=2 * 1024 * 1024,
            size=256,
            allowed_extensions=ALLOWED,
        )
    assert "Could not read" in str(excinfo.value)


def test_save_avatar_rejects_missing_file(tmp_path):
    with pytest.raises(AvatarError):
        save_avatar(
            FileStorage(stream=io.BytesIO(b""), filename=""),
            user_id=1,
            upload_dir=tmp_path,
            max_bytes=2 * 1024 * 1024,
            size=256,
            allowed_extensions=ALLOWED,
        )


def test_remove_avatar_deletes_file_and_is_idempotent(tmp_path):
    name = save_avatar(
        _file_storage(_png(), "p.png"),
        user_id=2,
        upload_dir=tmp_path,
        max_bytes=2 * 1024 * 1024,
        size=256,
        allowed_extensions=ALLOWED,
    )
    assert (tmp_path / name).exists()
    remove_avatar(name, tmp_path)
    assert not (tmp_path / name).exists()
    remove_avatar(name, tmp_path)  # no exception
    remove_avatar(None, tmp_path)  # no exception


def test_remove_avatar_cannot_escape_upload_dir(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    remove_avatar("../outside.txt", tmp_path)
    assert outside.exists()
    outside.unlink()
```

`tests/test_profile.py`:

```python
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
    resp = client.post(
        "/profile/avatar",
        data={"avatar": (_png_bytes(), "me.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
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
    resp = client.post(
        "/profile/avatar",
        data={"avatar": (io.BytesIO(b"GIF89a\x00\x00"), "anim.gif")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Unsupported file type" in resp.data or b"allowed" in resp.data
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_avatars_service.py tests/test_profile.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.avatars'`.

- [ ] **Step 3: Write `app/services/avatars.py`**

```python
"""Avatar validation and processing (spec §M3)."""

from __future__ import annotations

import io
from collections.abc import Iterable
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

from app.utils.timeutil import now


class AvatarError(ValueError):
    """Message is shown to the user verbatim, so keep it English and friendly."""


def _center_crop_square(image: Image.Image) -> Image.Image:
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def save_avatar(
    upload: FileStorage | None,
    *,
    user_id: int,
    upload_dir: Path,
    max_bytes: int,
    size: int,
    allowed_extensions: Iterable[str],
) -> str:
    if upload is None or not upload.filename:
        raise AvatarError("Choose an image file to upload.")

    suffix = Path(upload.filename).suffix.lower()
    if suffix not in set(allowed_extensions):
        raise AvatarError(f"Unsupported file type {suffix or '(none)'}. Use JPG, PNG or WEBP.")

    data = upload.read()
    if not data:
        raise AvatarError("The selected file is empty.")
    if len(data) > max_bytes:
        raise AvatarError("Image must be 2 MB or smaller.")

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise AvatarError("Could not read that image. Please choose a valid JPG, PNG or WEBP file.") from exc

    has_alpha = image.mode in {"RGBA", "LA", "PA"} or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
    image = _center_crop_square(image).resize((size, size), Image.LANCZOS)

    filename = f"u{int(user_id)}_{int(now().timestamp())}.webp"
    upload_dir.mkdir(parents=True, exist_ok=True)
    image.save(upload_dir / filename, "WEBP", quality=88, method=4)
    return filename


def remove_avatar(filename: str | None, upload_dir: Path) -> None:
    """Delete a stored avatar. Never follows paths outside upload_dir."""
    if not filename:
        return
    root = Path(upload_dir).resolve()
    target = (root / Path(filename).name).resolve()
    if not target.is_relative_to(root):
        return
    target.unlink(missing_ok=True)
```

- [ ] **Step 4: Write `app/forms/profile.py`**

```python
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional

from app.forms.auth import security_question_choices
from app.utils.labels import ANSWER_MIN_LENGTH


class ProfileForm(FlaskForm):
    name_en = StringField(
        "English Name",
        validators=[DataRequired(message="English name is required."), Length(min=1, max=64)],
        render_kw={"class": "form-control"},
    )
    submit = SubmitField("Save changes", render_kw={"class": "btn btn-primary"})


class AvatarForm(FlaskForm):
    avatar = FileField(
        "Avatar",
        validators=[
            FileRequired(message="Choose an image file to upload."),
            FileAllowed(["jpg", "jpeg", "png", "webp"], message="Unsupported file type. Use JPG, PNG or WEBP."),
        ],
        render_kw={"class": "form-control", "accept": "image/png,image/jpeg,image/webp"},
    )
    submit = SubmitField("Upload avatar", render_kw={"class": "btn btn-outline-primary"})


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField(
        "Current Password", validators=[DataRequired()], render_kw={"class": "form-control", "autocomplete": "current-password"}
    )
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems. A Length()
        # validator here would pre-empt it with a generic WTForms message and hide
        # the specific rules ("must not be the default password 0000", ...).
        validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    submit = SubmitField("Change password", render_kw={"class": "btn btn-primary"})


class SecurityQuestionForm(FlaskForm):
    current_password = PasswordField(
        "Current Password", validators=[DataRequired()], render_kw={"class": "form-control", "autocomplete": "current-password"}
    )
    security_question = SelectField(
        "Security Question", choices=security_question_choices(), validators=[DataRequired()], render_kw={"class": "form-select"}
    )
    custom_question = StringField(
        "Custom Question", validators=[Optional(), Length(max=255)], render_kw={"class": "form-control"}
    )
    security_answer = StringField(
        "Security Answer",
        validators=[DataRequired(message="Answer is required."), Length(min=ANSWER_MIN_LENGTH, max=255)],
        render_kw={"class": "form-control"},
    )
    submit = SubmitField("Save security question", render_kw={"class": "btn btn-primary"})
```

- [ ] **Step 5: Replace `app/blueprints/profile/routes.py`**

```python
"""Personal information: details, avatar, password, security question (spec §M3)."""

from __future__ import annotations

from pathlib import Path

from flask import current_app, flash, redirect, render_template, request, send_from_directory, session, url_for
from flask_login import current_user, login_required, logout_user

from app.blueprints.profile import profile_bp
from app.extensions import db
from app.forms.profile import AvatarForm, PasswordChangeForm, ProfileForm, SecurityQuestionForm
from app.services.audit import record
from app.services.avatars import AvatarError, remove_avatar, save_avatar
from app.services.security import password_problems
from app.utils.labels import CUSTOM_QUESTION_SENTINEL, ROLE_LABELS
from app.utils.timeutil import fmt_dt
from app.utils.web import flash_errors, request_ip


def _redirect_back() -> redirect:
    return redirect(url_for("profile.index"))


@profile_bp.get("")
@login_required
def index():
    user = current_user
    dri = None
    if user.group and user.group.dri_id and user.group.dri_id != user.id:
        dri = user.group.dri
    profile_form = ProfileForm(obj=user)
    security_form = SecurityQuestionForm()
    presets = [value for value, _label in security_form.security_question.choices]
    if user.security_question in presets:
        security_form.security_question.data = user.security_question
    elif user.security_question:
        # A custom question is not in the preset list: preselect the sentinel and show its text.
        security_form.security_question.data = CUSTOM_QUESTION_SENTINEL
        security_form.custom_question.data = user.security_question
    else:
        security_form.security_question.data = presets[0]
    return render_template(
        "profile/index.html",
        user=user,
        dri=dri,
        role_label=ROLE_LABELS.get(user.role, user.role),
        created_at=fmt_dt(user.created_at),
        last_login=fmt_dt(user.last_login_at),
        profile_form=profile_form,
        avatar_form=AvatarForm(),
        password_form=PasswordChangeForm(),
        security_form=security_form,
    )


@profile_bp.post("/details")
@login_required
def update_details():
    form = ProfileForm()
    if form.validate_on_submit():
        new_name = form.name_en.data.strip()
        if new_name and new_name != current_user.name_en:
            old_name = current_user.name_en
            current_user.name_en = new_name
            record("user.profile_updated", entity_type="user", entity_id=current_user.id,
                   detail={"name_en": {"old": old_name, "new": new_name}},
                   actor=current_user, ip=request_ip())
            db.session.commit()
            flash("Profile updated.", "success")
        elif not new_name:
            form.name_en.errors.append("English name is required.")
            flash_errors(form)
        else:
            flash("Nothing to update.", "info")
    else:
        flash_errors(form)
    return _redirect_back()


@profile_bp.post("/avatar")
@login_required
def upload_avatar():
    form = AvatarForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    try:
        filename = save_avatar(
            form.avatar.data,
            user_id=current_user.id,
            upload_dir=Path(current_app.config["AVATAR_DIR"]),
            max_bytes=current_app.config["AVATAR_MAX_BYTES"],
            size=current_app.config["AVATAR_SIZE"],
            allowed_extensions=current_app.config["AVATAR_ALLOWED_EXTENSIONS"],
        )
    except AvatarError as exc:
        flash(str(exc), "danger")
        return _redirect_back()

    previous = current_user.avatar_path
    current_user.avatar_path = filename
    record("user.avatar_updated", entity_type="user", entity_id=current_user.id,
           detail={"file": filename}, actor=current_user, ip=request_ip())
    db.session.commit()
    remove_avatar(previous, Path(current_app.config["AVATAR_DIR"]))
    flash("Avatar updated.", "success")
    return _redirect_back()


@profile_bp.post("/avatar/remove")
@login_required
def remove_avatar_route():
    previous = current_user.avatar_path
    current_user.avatar_path = None
    record("user.avatar_removed", entity_type="user", entity_id=current_user.id,
           actor=current_user, ip=request_ip())
    db.session.commit()
    remove_avatar(previous, Path(current_app.config["AVATAR_DIR"]))
    flash("Avatar removed.", "info")
    return _redirect_back()


@profile_bp.post("/password")
@login_required
def change_password():
    form = PasswordChangeForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    if not current_user.check_password(form.current_password.data):
        flash("Current password is incorrect.", "danger")
        return _redirect_back()

    problems = password_problems(form.new_password.data, employee_id=current_user.employee_id,
                                 name_en=current_user.name_en)
    if problems:
        for problem in problems:
            flash(problem, "danger")
        return _redirect_back()

    current_user.set_password(form.new_password.data)
    current_user.must_change_password = False
    current_user.bump_token_version()
    record("password.self_changed", entity_type="user", entity_id=current_user.id,
           actor=current_user, ip=request_ip())
    db.session.commit()
    logout_user()
    session.clear()
    flash("Password changed. Please log in again.", "success")
    return redirect(url_for("auth.login"))


@profile_bp.post("/security")
@login_required
def update_security():
    form = SecurityQuestionForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    if not current_user.check_password(form.current_password.data):
        flash("Current password is incorrect.", "danger")
        return _redirect_back()

    if form.security_question.data == CUSTOM_QUESTION_SENTINEL:
        question = (form.custom_question.data or "").strip()
        if not question:
            flash("Enter your custom question.", "danger")
            return _redirect_back()
    else:
        question = form.security_question.data

    current_user.set_security(question[:255], form.security_answer.data)
    record("security.updated", entity_type="user", entity_id=current_user.id,
           detail={"question": question}, actor=current_user, ip=request_ip())
    db.session.commit()
    flash("Security question updated.", "success")
    return _redirect_back()


@profile_bp.get("/avatar/<path:filename>")
@login_required
def avatar_file(filename: str):
    directory = Path(current_app.config["AVATAR_DIR"])
    return send_from_directory(directory, Path(filename).name, max_age=3600)
```

- [ ] **Step 6: Replace `app/templates/profile/index.html` with the full version**

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% block title %}Profile{% endblock %}
{% block content %}
<div class="row g-3 justify-content-center">
  <div class="col-lg-5">
    <div class="card shadow-sm h-100">
      <div class="card-body p-4 text-center">
        {{ avatar(user, 96, "avatar-lg") }}
        <h1 class="h4 mt-3 mb-0">{{ user.name_en }}</h1>
        <p class="text-secondary mb-3">{{ user.employee_id }} · {{ role_label }}</p>
        <dl class="row text-start mb-0 small">
          <dt class="col-5">Employee ID</dt><dd class="col-7">{{ user.employee_id }}</dd>
          <dt class="col-5">English Name</dt><dd class="col-7">{{ user.name_en }}</dd>
          <dt class="col-5">Role</dt><dd class="col-7">{{ role_label }}</dd>
          <dt class="col-5">Group</dt><dd class="col-7">{{ user.group.name if user.group else "—" }}</dd>
          {% if dri %}<dt class="col-5">Your DRI</dt><dd class="col-7">{{ dri.name_en }}</dd>{% endif %}
          <dt class="col-5">Member since</dt><dd class="col-7">{{ created_at or "—" }}</dd>
          <dt class="col-5">Last login</dt><dd class="col-7">{{ last_login or "—" }}</dd>
        </dl>
      </div>
    </div>
  </div>

  <div class="col-lg-7">
    <div class="card shadow-sm mb-3">
      <div class="card-header bg-body">Basic information</div>
      <div class="card-body">
        <form method="post" action="{{ url_for('profile.update_details') }}" novalidate>
          {{ profile_form.hidden_tag() }}
          <div class="row g-2 align-items-end">
            <div class="col-sm-8">
              {{ profile_form.name_en.label(class="form-label") }}
              {{ profile_form.name_en(class="form-control") }}
              <div class="form-text">Employee ID and role can only be changed by an administrator.</div>
            </div>
            <div class="col-sm-4">{{ profile_form.submit() }}</div>
          </div>
        </form>
      </div>
    </div>

    <div class="card shadow-sm mb-3">
      <div class="card-header bg-body">Avatar</div>
      <div class="card-body">
        <form method="post" action="{{ url_for('profile.upload_avatar') }}" enctype="multipart/form-data" novalidate>
          {{ avatar_form.hidden_tag() }}
          <div class="row g-2 align-items-end">
            <div class="col-sm-8">
              {{ avatar_form.avatar.label(class="form-label") }}
              {{ avatar_form.avatar(class="form-control") }}
              <div class="form-text">JPG, PNG or WEBP up to 2 MB. The image is centre-cropped to a square.</div>
              {% for error in avatar_form.avatar.errors %}<div class="text-danger small mt-1">{{ error }}</div>{% endfor %}
            </div>
            <div class="col-sm-4">{{ avatar_form.submit() }}</div>
          </div>
        </form>
        {% if user.avatar_path %}
        <form method="post" action="{{ url_for('profile.remove_avatar_route') }}" class="mt-2"
              data-confirm="Remove your avatar?">
          <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
          <button type="submit" class="btn btn-sm btn-outline-secondary">Remove avatar</button>
        </form>
        {% endif %}
      </div>
    </div>

    <div class="card shadow-sm mb-3" id="password">
      <div class="card-header bg-body">Change password</div>
      <div class="card-body">
        <form method="post" action="{{ url_for('profile.change_password') }}" novalidate>
          {{ password_form.hidden_tag() }}
          <div class="mb-3">{{ password_form.current_password.label(class="form-label") }}{{ password_form.current_password(class="form-control") }}</div>
          <div class="row g-2">
            <div class="col-sm-6">{{ password_form.new_password.label(class="form-label") }}{{ password_form.new_password(class="form-control") }}</div>
            <div class="col-sm-6">{{ password_form.confirm_password.label(class="form-label") }}{{ password_form.confirm_password(class="form-control") }}</div>
          </div>
          <div class="mt-3">{{ password_form.submit() }}</div>
        </form>
      </div>
    </div>

    <div class="card shadow-sm">
      <div class="card-header bg-body">Security question</div>
      <div class="card-body">
        <p class="text-secondary small">Used to reset your password if you forget it. Answers are case-insensitive.</p>
        {% if user.security_question %}
          <p class="mb-3 small"><strong>Current question:</strong> {{ user.security_question }}</p>
        {% endif %}
        <form method="post" action="{{ url_for('profile.update_security') }}" novalidate>
          {{ security_form.hidden_tag() }}
          <div class="mb-3">{{ security_form.current_password.label(class="form-label") }}{{ security_form.current_password(class="form-control") }}</div>
          <div class="mb-3">{{ security_form.security_question.label(class="form-label") }}{{ security_form.security_question(class="form-select") }}</div>
          <div class="mb-3" id="custom-question-wrapper" {% if security_form.security_question.data != "__custom__" %}hidden{% endif %}>
            {{ security_form.custom_question.label(class="form-label") }}{{ security_form.custom_question(class="form-control") }}
          </div>
          <div class="mb-3">{{ security_form.security_answer.label(class="form-label") }}{{ security_form.security_answer(class="form-control") }}</div>
          {{ security_form.submit() }}
        </form>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 8: Commit**

```bash
git add app static tests
git commit -m "feat: add avatar processing and the profile module"
```

---

## Task 9: Admin blueprint restructure and test group management

**Files:**
- Create: `app/blueprints/admin/__init__.py`, `app/blueprints/admin/system.py`, `app/blueprints/admin/groups.py`, `app/blueprints/dri/__init__.py`, `app/blueprints/member/__init__.py`, `app/services/groups.py`, `app/forms/admin.py`, `app/templates/admin/groups.html`, `app/templates/admin/group_form.html`, `app/templates/admin/group_dri.html`
- Delete: `app/blueprints/roles.py`
- Modify: `app/__init__.py` (blueprint imports)
- Test: `tests/test_groups_service.py`, `tests/test_admin_groups.py`

**Interfaces:**
- Consumes: `Group`, `User`, `Task`, `Role`, `record()`, `roles_required`, `db.paginate`
- Produces:
  - `admin_bp` with endpoints `admin.home`, `admin.groups`, `admin.group_new`, `admin.group_edit(int:group_id)`, `admin.group_delete(int:group_id)`, `admin.group_dri(int:group_id)`
  - `dri_bp` (`dri.home`), `member_bp` (`member.home`) — same endpoint names as Task 4
  - `GroupError(Exception)`
  - `app.services.groups`: `list_groups(*, search=None, page=1, per_page=20) -> Pagination`, `member_count(group) -> int`, `task_count(group) -> int`, `create_group(*, name, description=None, actor) -> Group`, `update_group(group, *, name, description=None, actor) -> Group`, `deletion_blockers(group) -> list[str]`, `delete_group(group, *, actor) -> None`, `dri_candidates(group) -> list[User]`, `assign_dri(group, *, user, actor) -> dict`
  - `GroupForm(name, description, submit)`, `AssignDriForm(dri_id, submit)`
  - Audit actions: `group.created`, `group.updated`, `group.deleted`, `group.dri_assigned`, `group.dri_cleared`, `user.role_promoted`, `user.role_demoted`

- [ ] **Step 1: Write the failing tests `tests/test_groups_service.py`**

```python
import pytest

from app.extensions import db
from app.models import Group, Task
from app.services.groups import (
    GroupError,
    assign_dri,
    create_group,
    delete_group,
    deletion_blockers,
    dri_candidates,
    list_groups,
    member_count,
    task_count,
    update_group,
)
from app.utils.labels import Role


@pytest.fixture()
def admin(make_user, db_session):
    user = make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN, must_change_password=False)
    db_session.commit()
    return user


def test_create_and_list_groups(admin, db_session):
    create_group(name="Docking", description="Docks and hubs", actor=admin)
    create_group(name="Card Reader", actor=admin)
    db_session.commit()
    page = list_groups(page=1, per_page=20)
    assert [g.name for g in page.items] == ["Card Reader", "Docking"]
    assert page.total == 2


def test_search_filters_by_name(admin, db_session):
    create_group(name="Docking", actor=admin)
    create_group(name="Card Reader", actor=admin)
    db_session.commit()
    assert [g.name for g in list_groups(search="dock").items] == ["Docking"]


def test_duplicate_name_is_rejected(admin, db_session):
    create_group(name="Docking", actor=admin)
    db_session.commit()
    with pytest.raises(GroupError) as excinfo:
        create_group(name="docking ", actor=admin)
    assert "already exists" in str(excinfo.value)


def test_update_group_renames(admin, db_session):
    group = create_group(name="Docking", actor=admin)
    db_session.commit()
    update_group(group, name="Thunderbolt", description="TB5", actor=admin)
    db_session.commit()
    assert db_session.get(Group, group.id).name == "Thunderbolt"
    assert db_session.query(Group).filter_by(name="Thunderbolt").count() == 1


def test_update_group_rejects_name_of_another_group(admin, db_session):
    create_group(name="Docking", actor=admin)
    other = create_group(name="Card Reader", actor=admin)
    db_session.commit()
    with pytest.raises(GroupError):
        update_group(other, name="Docking", actor=admin)


def test_counts(admin, make_user, make_task, db_session):
    group = create_group(name="Docking", actor=admin)
    db_session.commit()
    member = make_user(employee_id="m1", group=group)
    make_task(group=group, creator=admin)
    make_task(group=group, creator=admin, title="Round 2")
    db_session.commit()
    assert member_count(group) == 1
    assert task_count(group) == 2


def test_delete_empty_group(admin, db_session):
    group = create_group(name="Docking", actor=admin)
    db_session.commit()
    group_id = group.id
    assert deletion_blockers(group) == []
    delete_group(group, actor=admin)
    db_session.commit()
    assert db_session.get(Group, group_id) is None


def test_delete_is_blocked_with_members(admin, make_user, db_session):
    group = create_group(name="Docking", actor=admin)
    db_session.commit()
    make_user(employee_id="m1", group=group)
    db_session.commit()
    blockers = deletion_blockers(group)
    assert any("member" in b.lower() for b in blockers)
    with pytest.raises(GroupError):
        delete_group(group, actor=admin)
    db_session.rollback()
    assert db_session.get(Group, group.id) is not None


def test_delete_is_blocked_with_tasks(admin, make_task, db_session):
    group = create_group(name="Docking", actor=admin)
    db_session.commit()
    make_task(group=group, creator=admin)
    db_session.commit()
    assert any("task" in b.lower() for b in deletion_blockers(group))


def test_dri_candidates_exclude_admins_and_serving_dris(admin, make_user, make_group, db_session):
    group_a = make_group(name="A")
    group_b = make_group(name="B")
    serving = make_user(employee_id="d1", role=Role.DRI, group=group_b)
    group_b.dri_id = serving.id
    free_dri = make_user(employee_id="d2", role=Role.DRI)
    member = make_user(employee_id="m1", group=group_a)
    other_member = make_user(employee_id="m2", group=group_b)
    db_session.commit()

    candidates = {u.employee_id for u in dri_candidates(group_a)}
    assert candidates == {"d2", "m1"}
    assert admin.employee_id not in candidates
    assert "d1" not in candidates and "m2" not in candidates


def test_assign_dri_promotes_member_and_demotes_previous(admin, make_user, make_group, db_session):
    group = make_group(name="A")
    old_dri = make_user(employee_id="d1", role=Role.DRI, group=group)
    group.dri_id = old_dri.id
    member = make_user(employee_id="m1", role=Role.MEMBER, group=group)
    db_session.commit()

    result = assign_dri(group, user=member, actor=admin)
    db_session.commit()

    assert group.dri_id == member.id
    assert member.role == Role.DRI
    assert member.group_id == group.id
    assert old_dri.role == Role.MEMBER
    assert result["promoted"] is member
    assert result["demoted"] == [old_dri]


def test_assign_dri_moves_free_dri_into_group(admin, make_user, make_group, db_session):
    group = make_group(name="A")
    free_dri = make_user(employee_id="d2", role=Role.DRI)
    db_session.commit()
    assign_dri(group, user=free_dri, actor=admin)
    db_session.commit()
    assert group.dri_id == free_dri.id
    assert free_dri.group_id == group.id


def test_assign_dri_rejects_admin_and_serving_dri(admin, make_user, make_group, db_session):
    group = make_group(name="A")
    other = make_group(name="B")
    serving = make_user(employee_id="d1", role=Role.DRI, group=other)
    other.dri_id = serving.id
    db_session.commit()

    with pytest.raises(GroupError):
        assign_dri(group, user=admin, actor=admin)
    with pytest.raises(GroupError) as excinfo:
        assign_dri(group, user=serving, actor=admin)
    assert "still the DRI" in str(excinfo.value)
    db_session.rollback()
```

`tests/test_admin_groups.py`:

```python
import pytest

from app.models import Group
from app.utils.labels import Role


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_group_routes_require_admin(client, make_user, db_session):
    """One shared test client cannot hold two identities at once.

    login() redirects an already-authenticated session straight home without
    checking credentials (see test_authenticated_user_is_redirected_away_from_login),
    so switch identities explicitly: log in, assert, log out, log in as the other role.
    """
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    make_user(employee_id="m1", name_en="Amy", role=Role.MEMBER,
              password="secret123", must_change_password=False)
    db_session.commit()

    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    for url in ("/admin/groups", "/admin/groups/new"):
        assert client.get(url).status_code == 200, url

    client.post("/auth/logout")
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    for url in ("/admin/groups", "/admin/groups/new"):
        assert client.get(url).status_code == 403, url


def test_navbar_shows_groups_link_once_registered(admin_client):
    html = admin_client.get("/admin/").get_data(as_text=True)
    assert ">Groups<" in html
    assert "/admin/groups" in html


def test_create_group_through_ui(admin_client, db_session):
    resp = admin_client.post("/admin/groups/new", data={"name": "Docking", "description": "Docks"},
                             follow_redirects=True)
    assert resp.status_code == 200
    assert db_session.query(Group).filter_by(name="Docking").count() == 1
    assert b"Docking" in resp.data


def test_create_group_duplicate_shows_error(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    resp = admin_client.post("/admin/groups/new", data={"name": "Docking"}, follow_redirects=True)
    assert b"already exists" in resp.data
    assert db_session.query(Group).filter_by(name="Docking").count() == 1


def test_create_group_requires_name(admin_client, db_session):
    resp = admin_client.post("/admin/groups/new", data={"name": "   "}, follow_redirects=True)
    assert db_session.query(Group).count() == 0
    assert resp.status_code == 200


def test_edit_group(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    admin_client.post(f"/admin/groups/{group.id}/edit", data={"name": "Thunderbolt", "description": "TB5"})
    db_session.expire_all()
    assert db_session.get(Group, group.id).name == "Thunderbolt"


def test_delete_empty_group(admin_client, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    resp = admin_client.post(f"/admin/groups/{group.id}/delete", data={}, follow_redirects=True)
    assert resp.status_code == 200
    assert db_session.get(Group, group.id) is None


def test_delete_group_with_member_is_blocked(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    make_user(employee_id="m9", group=group)
    db_session.commit()
    resp = admin_client.post(f"/admin/groups/{group.id}/delete", data={}, follow_redirects=True)
    assert b"cannot be deleted" in resp.data or b"Move all members" in resp.data
    assert db_session.get(Group, group.id) is not None


def test_assign_dri_page_and_submit(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    member = make_user(employee_id="m9", name_en="Tom", group=group, must_change_password=False)
    db_session.commit()

    page = admin_client.get(f"/admin/groups/{group.id}/dri")
    assert page.status_code == 200
    assert b"Tom" in page.data

    resp = admin_client.post(f"/admin/groups/{group.id}/dri", data={"dri_id": str(member.id)},
                             follow_redirects=True)
    assert resp.status_code == 200
    db_session.expire_all()
    assert group.dri_id == member.id
    assert member.role == Role.DRI


def test_group_list_shows_counts_and_unassigned_dri(admin_client, make_user, db_session):
    admin_client.post("/admin/groups/new", data={"name": "Docking"})
    group = db_session.query(Group).filter_by(name="Docking").one()
    make_user(employee_id="m9", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/groups").get_data(as_text=True)
    assert "Docking" in html
    assert "Unassigned" in html   # no DRI assigned yet
    assert ">1<" in html          # the member count column
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_groups_service.py tests/test_admin_groups.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.groups'`.

- [ ] **Step 3: Write `app/services/groups.py`**

```python
"""Test group administration (spec §M1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.extensions import db
from app.models import Group, Task, User
from app.services.audit import record
from app.utils.labels import Role

if TYPE_CHECKING:  # pragma: no cover
    from flask_sqlalchemy.pagination import Pagination


class GroupError(Exception):
    """Message is shown to the user verbatim (English)."""


def list_groups(*, search: str | None = None, page: int = 1, per_page: int = 20) -> "Pagination":
    stmt = db.select(Group).order_by(Group.name)
    if search and search.strip():
        stmt = stmt.where(Group.name.ilike(f"%{search.strip()}%"))
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def member_count(group: Group) -> int:
    stmt = db.select(db.func.count(User.id)).where(User.group_id == group.id, User.deleted_at.is_(None))
    return int(db.session.execute(stmt).scalar_one())


def task_count(group: Group) -> int:
    stmt = db.select(db.func.count(Task.id)).where(Task.group_id == group.id)
    return int(db.session.execute(stmt).scalar_one())


def _name_taken(name: str, exclude_id: int | None = None) -> bool:
    query = db.select(Group).where(db.func.lower(Group.name) == name.strip().lower())
    if exclude_id is not None:
        query = query.where(Group.id != exclude_id)
    return db.session.execute(query).scalars().first() is not None


def create_group(*, name: str, description: str | None = None, actor: User) -> Group:
    clean = (name or "").strip()
    if not clean:
        raise GroupError("Group name is required.")
    if len(clean) > 64:
        raise GroupError("Group name must be 64 characters or fewer.")
    if _name_taken(clean):
        raise GroupError(f"A group named {clean} already exists.")
    group = Group(name=clean, description=(description or "").strip() or None)
    db.session.add(group)
    db.session.flush()
    record("group.created", entity_type="group", entity_id=group.id, detail={"name": clean}, actor=actor)
    return group


def update_group(group: Group, *, name: str, description: str | None = None, actor: User) -> Group:
    clean = (name or "").strip()
    if not clean:
        raise GroupError("Group name is required.")
    if _name_taken(clean, exclude_id=group.id):
        raise GroupError(f"A group named {clean} already exists.")
    old_name = group.name
    group.name = clean
    group.description = (description or "").strip() or None
    record("group.updated", entity_type="group", entity_id=group.id,
           detail={"name": {"old": old_name, "new": clean}}, actor=actor)
    return group


def deletion_blockers(group: Group) -> list[str]:
    blockers: list[str] = []
    members = member_count(group)
    tasks = task_count(group)
    if members:
        blockers.append(f"Move all members to another group first ({members} member(s)).")
    if tasks:
        blockers.append(f"Transfer or delete all tasks first ({tasks} task(s)).")
    return blockers


def delete_group(group: Group, *, actor: User) -> None:
    blockers = deletion_blockers(group)
    if blockers:
        raise GroupError(" ".join(blockers))
    name = group.name
    db.session.delete(group)
    record("group.deleted", entity_type="group", entity_id=group.id, detail={"name": name}, actor=actor)


def dri_candidates(group: Group) -> list[User]:
    """Members of this group plus DRIs that are not serving another group."""
    serving = db.select(Group.dri_id).where(Group.dri_id.is_not(None), Group.id != group.id)
    stmt = (
        db.select(User)
        .where(
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            User.role.in_([Role.DRI, Role.MEMBER]),
            db.or_(
                User.group_id == group.id,
                db.and_(User.role == Role.DRI, User.id.not_in(serving)),
            ),
        )
        .order_by(User.employee_id)
    )
    return list(db.session.execute(stmt).scalars())


def assign_dri(group: Group, *, user: User, actor: User) -> dict:
    """Make `user` the DRI of `group`, promoting or demoting as needed (spec §M1)."""
    if user.role == Role.ADMIN:
        raise GroupError("An administrator cannot be a DRI.")
    if user.is_deleted or not user.is_active:
        raise GroupError("That user is not active.")

    promoted = None
    if user.role == Role.MEMBER:
        user.role = Role.DRI
        promoted = user
        record("user.role_promoted", entity_type="user", entity_id=user.id,
               detail={"group_id": group.id}, actor=actor)
    else:
        serving = db.session.execute(
            db.select(Group).where(Group.dri_id == user.id, Group.id != group.id)
        ).scalars().first()
        if serving is not None:
            raise GroupError(f"{user.name_en} is still the DRI of {serving.name}. Reassign that group first.")

    previous_group_id = user.group_id
    user.group_id = group.id

    demoted: list[User] = []
    if group.dri_id and group.dri_id != user.id:
        old = db.session.get(User, group.dri_id)
        if old is not None:
            old.role = Role.MEMBER
            demoted.append(old)
            record("user.role_demoted", entity_type="user", entity_id=old.id,
                   detail={"group_id": group.id}, actor=actor)

    group.dri_id = user.id
    record("group.dri_assigned", entity_type="group", entity_id=group.id,
           detail={"dri_id": user.id, "previous_group_id": previous_group_id,
                   "promoted": bool(promoted), "demoted": [u.id for u in demoted]}, actor=actor)
    return {"promoted": promoted, "demoted": demoted}
```

- [ ] **Step 4: Add the group forms to `app/forms/admin.py`**

```python
"""Admin forms: groups (Task 9) and users (Task 10)."""

from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class GroupForm(FlaskForm):
    name = StringField(
        "Group name",
        validators=[DataRequired(message="Group name is required."), Length(max=64)],
        render_kw={"class": "form-control", "autofocus": True},
    )
    description = TextAreaField(
        "Description", validators=[Optional(), Length(max=500)], render_kw={"class": "form-control", "rows": 3}
    )
    submit = SubmitField("Save group", render_kw={"class": "btn btn-primary"})


class AssignDriForm(FlaskForm):
    dri_id = SelectField("DRI", coerce=int, validators=[DataRequired()], render_kw={"class": "form-select"})
    submit = SubmitField("Assign DRI", render_kw={"class": "btn btn-primary"})
```

- [ ] **Step 5: Split the blueprints**

Delete `app/blueprints/roles.py`, then create:

`app/blueprints/admin/__init__.py`:

```python
"""Admin blueprint: groups, users, audit and the admin home."""

from flask import Blueprint

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import groups, system  # noqa: E402,F401
```

`app/blueprints/admin/system.py`:

```python
"""Admin home and audit views. The audit list is added in Task 11."""

from flask import render_template

from app.blueprints.admin import admin_bp
from app.utils.decorators import roles_required
from app.utils.labels import Role


@admin_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN)
def home():
    return render_template("admin/home.html")
```

`app/blueprints/dri/__init__.py`:

```python
"""DRI blueprint. Phase 1 renders a placeholder home; Phase 2 adds tasks and dashboard."""

from flask import Blueprint, render_template

from app.utils.decorators import dri_or_admin

dri_bp = Blueprint("dri", __name__, url_prefix="/dri")


@dri_bp.get("", strict_slashes=False)
@dri_or_admin
def home():
    return render_template("dri/home.html")
```

`app/blueprints/member/__init__.py`:

```python
"""Member blueprint. The home page stays blank in v1 (spec §M5)."""

from flask import Blueprint, render_template
from flask_login import login_required

from app.utils.decorators import roles_required
from app.utils.labels import Role

member_bp = Blueprint("member", __name__, url_prefix="/member")


@member_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN, Role.DRI, Role.MEMBER)
def home():
    return render_template("member/home.html")
```

Update `_register_blueprints` in `app/__init__.py`:

```python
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
```

> Keep `strict_slashes=False` on every `@bp.get("")` rule. It is **not** a `Blueprint()` keyword argument — Flask 3.1.3 raises `TypeError: Blueprint.__init__() got an unexpected keyword argument 'strict_slashes'`. With it on the rule, both `/admin` and `/admin/` return 200 and `url_for("admin.home")` stays `/admin`.

- [ ] **Step 6: Write `app/blueprints/admin/groups.py`**

```python
"""Admin test group management (spec §M1)."""

from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for

from app.blueprints.admin import admin_bp
from app.extensions import db
from app.forms.admin import AssignDriForm, GroupForm
from app.models import Group, User
from app.services.groups import (
    GroupError,
    assign_dri,
    create_group,
    delete_group,
    deletion_blockers,
    dri_candidates,
    list_groups,
    member_count,
    task_count,
    update_group,
)
from app.utils.decorators import roles_required
from app.utils.labels import Role


def _get_group(group_id: int) -> Group:
    group = db.session.get(Group, group_id)
    if group is None:
        abort(404)
    return group


@admin_bp.get("/groups")
@roles_required(Role.ADMIN)
def groups():
    search = (request.args.get("search") or "").strip()
    page = list_groups(search=search, page=request.args.get("page", 1, type=int),
                       per_page=20)
    rows = [
        {
            "group": group,
            "members": member_count(group),
            "tasks": task_count(group),
            "blockers": deletion_blockers(group),
        }
        for group in page.items
    ]
    return render_template("admin/groups.html", page=page, rows=rows, search=search)


@admin_bp.route("/groups/new", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_new():
    form = GroupForm()
    if form.validate_on_submit():
        try:
            group = create_group(name=form.name.data, description=form.description.data, actor=current_user)
            db.session.commit()
        except GroupError as exc:
            flash(str(exc), "danger")
            return render_template("admin/group_form.html", form=form, group=None)
        flash(f"Group {group.name} created.", "success")
        return redirect(url_for("admin.groups"))
    return render_template("admin/group_form.html", form=form, group=None)


@admin_bp.route("/groups/<int:group_id>/edit", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_edit(group_id: int):
    group = _get_group(group_id)
    form = GroupForm(obj=group)
    if form.validate_on_submit():
        try:
            update_group(group, name=form.name.data, description=form.description.data, actor=current_user)
            db.session.commit()
        except GroupError as exc:
            flash(str(exc), "danger")
            return render_template("admin/group_form.html", form=form, group=group)
        flash("Group updated.", "success")
        return redirect(url_for("admin.groups"))
    return render_template("admin/group_form.html", form=form, group=group)


@admin_bp.post("/groups/<int:group_id>/delete")
@roles_required(Role.ADMIN)
def group_delete(group_id: int):
    group = _get_group(group_id)
    try:
        delete_group(group, actor=current_user)
        db.session.commit()
    except GroupError as exc:
        db.session.rollback()
        flash(f"This group cannot be deleted. {exc}", "danger")
        return redirect(url_for("admin.groups"))
    flash("Group deleted.", "success")
    return redirect(url_for("admin.groups"))


@admin_bp.route("/groups/<int:group_id>/dri", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_dri(group_id: int):
    group = _get_group(group_id)
    candidates = dri_candidates(group)
    form = AssignDriForm()
    form.dri_id.choices = [(u.id, f"{u.name_en} ({u.employee_id}) — {u.display_role}") for u in candidates]

    if form.validate_on_submit():
        user = db.session.get(User, form.dri_id.data)
        if user is None or user not in candidates:
            flash("That user is not eligible to be a DRI of this group.", "danger")
            return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
        try:
            result = assign_dri(group, user=user, actor=current_user)
            db.session.commit()
        except GroupError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
        if result["promoted"]:
            flash(f"{user.name_en} was promoted to DRI of {group.name}.", "success")
        else:
            flash(f"{user.name_en} is now the DRI of {group.name}.", "success")
        for demoted in result["demoted"]:
            flash(f"{demoted.name_en} is no longer a DRI and became a member.", "info")
        return redirect(url_for("admin.groups"))

    if group.dri_id:
        form.dri_id.data = group.dri_id
    return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
```

`current_user` comes from `flask_login` — add it to the import block at the top of the module. The service layer writes every audit row, so this view needs neither `record` nor `request_ip`.

- [ ] **Step 7: Write the three group templates**

`app/templates/admin/groups.html`:

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% from "partials/_pagination.html" import pagination %}
{% from "partials/_empty.html" import empty_state %}
{% block title %}Groups{% endblock %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-3">
  <h1 class="h4 mb-0">Test groups</h1>
  <a class="btn btn-primary btn-sm" href="{{ url_for('admin.group_new') }}"><i class="bi bi-plus-lg"></i> New group</a>
</div>
<form method="get" class="row g-2 mb-3">
  <div class="col-sm-4">
    <input type="search" name="search" class="form-control form-control-sm" placeholder="Search by name"
           value="{{ search }}" aria-label="Search groups">
  </div>
  <div class="col-auto"><button class="btn btn-outline-secondary btn-sm" type="submit">Search</button></div>
</form>

<div class="card shadow-sm">
  <div class="table-responsive">
    <table class="table table-hover align-middle mb-0">
      <thead class="table-light">
        <tr><th>Name</th><th>DRI</th><th class="text-end">Members</th><th class="text-end">Tasks</th><th class="text-end">Actions</th></tr>
      </thead>
      <tbody>
      {% for row in rows %}
        <tr>
          <td>
            <div class="fw-semibold">{{ row.group.name }}</div>
            {% if row.group.description %}<div class="small text-secondary">{{ row.group.description }}</div>{% endif %}
          </td>
          <td>
            {% if row.group.dri %}
              <span class="d-inline-flex align-items-center gap-2">{{ avatar(row.group.dri, 24) }} {{ row.group.dri.name_en }}</span>
            {% else %}<span class="badge text-bg-secondary">Unassigned</span>{% endif %}
          </td>
          <td class="text-end">{{ row.members }}</td>
          <td class="text-end">{{ row.tasks }}</td>
          <td class="text-end text-nowrap">
            <a class="btn btn-sm btn-outline-secondary" href="{{ url_for('admin.group_dri', group_id=row.group.id) }}">Assign DRI</a>
            <a class="btn btn-sm btn-outline-secondary" href="{{ url_for('admin.group_edit', group_id=row.group.id) }}">Edit</a>
            {% if row.blockers %}
              <button class="btn btn-sm btn-outline-secondary" disabled
                      title="{{ row.blockers | join(' ') }}">Delete</button>
            {% else %}
              <form method="post" class="d-inline" action="{{ url_for('admin.group_delete', group_id=row.group.id) }}"
                    data-confirm="Delete group {{ row.group.name }}?">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button class="btn btn-sm btn-outline-danger" type="submit">Delete</button>
              </form>
            {% endif %}
          </td>
        </tr>
      {% else %}
        <tr><td colspan="5">{{ empty_state("No groups yet", "Create a test group to get started.", "people") }}</td></tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
  <div class="card-footer bg-body d-flex justify-content-between align-items-center">
    <small class="text-secondary">{{ page.total }} group(s)</small>
    {{ pagination(page.page, page.pages, "admin.groups", {"search": search}) }}
  </div>
</div>
{% endblock %}
```

`app/templates/admin/group_form.html`:

```html
{% extends "base.html" %}
{% block title %}{{ "Edit group" if group else "New group" }}{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-6">
    <div class="card shadow-sm">
      <div class="card-header bg-body">{{ "Edit group" if group else "New group" }}</div>
      <div class="card-body">
        <form method="post" novalidate>
          {{ form.hidden_tag() }}
          <div class="mb-3">
            {{ form.name.label(class="form-label") }}
            {{ form.name(class="form-control" + (" is-invalid" if form.name.errors else "")) }}
            {% for error in form.name.errors %}<div class="invalid-feedback">{{ error }}</div>{% endfor %}
          </div>
          <div class="mb-3">
            {{ form.description.label(class="form-label") }}
            {{ form.description(class="form-control") }}
          </div>
          <div class="d-flex gap-2">
            {{ form.submit() }}
            <a class="btn btn-outline-secondary" href="{{ url_for('admin.groups') }}">Cancel</a>
          </div>
        </form>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

`app/templates/admin/group_dri.html`:

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% block title %}Assign DRI{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-7">
    <div class="card shadow-sm">
      <div class="card-header bg-body">Assign DRI — {{ group.name }}</div>
      <div class="card-body">
        <p class="text-secondary small mb-3">
          Current DRI:
          {% if group.dri %}<strong>{{ group.dri.name_en }}</strong>{% else %}<span class="badge text-bg-secondary">Unassigned</span>{% endif %}
          Assigning a member promotes them to DRI; the previous DRI becomes a member.
        </p>
        {% if not candidates %}
          <div class="alert alert-warning mb-0">No eligible users. Create a member for this group first.</div>
        {% else %}
        <form method="post" novalidate>
          {{ form.hidden_tag() }}
          <div class="mb-3">
            {{ form.dri_id.label(class="form-label") }}
            {{ form.dri_id(class="form-select") }}
          </div>
          <div class="d-flex gap-2">
            {{ form.submit() }}
            <a class="btn btn-outline-secondary" href="{{ url_for('admin.groups') }}">Cancel</a>
          </div>
        </form>
        {% endif %}
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 8: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 9: Commit**

```bash
git add -A app tests
git commit -m "feat: add admin test group management with DRI assignment"
```

---

## Task 10: Admin user account management (soft delete + restore)

**Files:**
- Create: `app/services/users.py`, `app/templates/admin/users.html`, `app/templates/admin/user_form.html`, `app/templates/admin/user_delete.html`, `app/blueprints/admin/users.py`
- Modify: `app/forms/admin.py` (add user forms), `app/blueprints/admin/__init__.py` (import `users`)
- Test: `tests/test_users_service.py`, `tests/test_admin_users.py`

**Interfaces:**
- Consumes: `User`, `Group`, `Assignment`, `CaseStatus`, `AssignedMode`, `record()`, `roles_required`, `db.paginate`, `DEFAULT_PASSWORD`
- Produces:
  - `UserError(Exception)`
  - `UNFINISHED_UNASSIGN = "unassign"`, `UNFINISHED_REASSIGN = "reassign"`
  - `app.services.users`: `list_users(*, search=None, role=None, group_id=None, status="active", page=1, per_page=20) -> Pagination`, `create_user(*, employee_id, name_en, role, group_id=None, actor=None) -> User`, `update_user(user, *, name_en=None, role=None, group_id="__unset__", is_active=None, actor=None) -> User`, `reset_password(user, *, actor=None) -> str`, `delete_blockers(actor: User, target: User) -> list[str]`, `soft_delete_user(user, *, unfinished=UNFINISHED_UNASSIGN, reassign_to=None, actor=None) -> dict`, `restore_user(user, *, actor=None) -> None`, `history_counts(user) -> dict`, `reassign_candidates(user) -> list[User]`, `active_admin_count() -> int`
  - Endpoints: `admin.users`, `admin.user_new`, `admin.user_edit(int:user_id)`, `admin.user_reset_password(int:user_id)`, `admin.user_delete(int:user_id)` (GET confirm page + POST), `admin.user_restore(int:user_id)`
  - Forms: `UserCreateForm`, `UserEditForm`, `UserFilterForm`, `DeleteUserForm`
  - Audit actions: `user.created`, `user.updated`, `user.role_changed`, `user.group_changed`, `user.password_reset`, `user.soft_deleted`, `user.restored`, `assignment.reassigned_bulk`, `assignment.unassigned_bulk`

- [ ] **Step 1: Write the failing tests `tests/test_users_service.py`**

```python
import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Assignment, User
from app.services.users import (
    UNFINISHED_REASSIGN,
    UNFINISHED_UNASSIGN,
    UserError,
    active_admin_count,
    create_user,
    delete_blockers,
    history_counts,
    list_users,
    reassign_candidates,
    reset_password,
    restore_user,
    soft_delete_user,
    update_user,
)
from app.utils.labels import SECURITY_QUESTIONS, CaseStatus, Role, TaskStatus


@pytest.fixture()
def admin(make_user, db_session):
    user = make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN, must_change_password=False)
    db_session.commit()
    return user


def test_create_user_uses_default_password(admin, db_session):
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, actor=admin)
    db_session.commit()
    assert user.check_password("0000")
    assert user.must_change_password is True
    assert user.token_version == 0
    assert user.is_active is True


def test_create_user_rejects_duplicate_employee_id(admin, db_session):
    create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, actor=admin)
    db_session.commit()
    with pytest.raises(UserError) as excinfo:
        create_user(employee_id="1001", name_en="Other", role=Role.MEMBER, actor=admin)
    assert "already exists" in str(excinfo.value)


def test_create_user_validates_fields(admin, db_session):
    with pytest.raises(UserError):
        create_user(employee_id="  ", name_en="Loren", role=Role.MEMBER, actor=admin)
    with pytest.raises(UserError):
        create_user(employee_id="1002", name_en="", role=Role.MEMBER, actor=admin)
    with pytest.raises(UserError):
        create_user(employee_id="1003", name_en="Loren", role="manager", actor=admin)


def test_create_user_requires_group_for_member_and_dri(admin, db_session):
    with pytest.raises(UserError) as excinfo:
        create_user(employee_id="1004", name_en="Loren", role=Role.MEMBER, group_id=None, actor=admin)
    assert "group" in str(excinfo.value).lower()
    user = create_user(employee_id="1005", name_en="Root", role=Role.ADMIN, group_id=None, actor=admin)
    assert user.group_id is None


def test_list_users_filters(admin, make_user, make_group, db_session):
    group = make_group(name="A")
    create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, group_id=group.id, actor=admin)
    create_user(employee_id="1002", name_en="Tom", role=Role.DRI, group_id=group.id, actor=admin)
    other = make_group(name="B")
    create_user(employee_id="2001", name_en="Amy", role=Role.MEMBER, group_id=other.id, actor=admin)
    db_session.commit()

    assert list_users().total == 4  # 3 created + admin
    assert [u.employee_id for u in list_users(search="100").items] == ["1001", "1002"]
    assert [u.employee_id for u in list_users(role=Role.DRI).items] == ["1002"]
    assert [u.employee_id for u in list_users(group_id=other.id).items] == ["2001"]
    assert list_users(status="deleted").total == 0


def test_update_user_changes_name_role_and_group(admin, make_group, db_session):
    group_a = make_group(name="A")
    group_b = make_group(name="B")
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, group_id=group_a.id, actor=admin)
    db_session.commit()

    update_user(user, name_en="Loren Zhang", role=Role.DRI, group_id=group_b.id, actor=admin)
    db_session.commit()
    assert user.name_en == "Loren Zhang"
    assert user.role == Role.DRI
    assert user.group_id == group_b.id
    assert user.token_version == 1  # role change invalidates sessions


def test_update_user_can_clear_group(admin, make_group, db_session):
    group = make_group(name="A")
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, group_id=group.id, actor=admin)
    db_session.commit()
    update_user(user, group_id=None, actor=admin)
    db_session.commit()
    assert user.group_id is None


def test_reset_password_returns_default_and_forces_change(admin, make_group, db_session):
    group = make_group(name="A")
    db_session.commit()
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER,
                       group_id=group.id, actor=admin)
    db_session.commit()
    user.set_password("Str0ng-pass")
    user.must_change_password = False
    user.set_security(SECURITY_QUESTIONS[0], "Northdale")
    db_session.commit()

    returned = reset_password(user, actor=admin)
    db_session.commit()
    assert returned == "0000"
    assert user.check_password("0000")
    assert user.must_change_password is True
    assert user.token_version >= 1
    assert user.security_question == SECURITY_QUESTIONS[0]  # the question survives a reset


def test_delete_blockers_protect_self_and_last_admin(admin, make_user, db_session):
    assert any("own account" in b for b in delete_blockers(admin, admin))

    second_admin = make_user(employee_id="a2", role=Role.ADMIN, must_change_password=False)
    db_session.commit()
    assert delete_blockers(admin, second_admin) == []
    soft_delete_user(second_admin, actor=admin)
    db_session.commit()
    assert active_admin_count() == 1
    assert any("administrator" in b.lower() for b in delete_blockers(admin, admin))


def _task_with_assignments(make_group, make_user, make_task, make_case, make_assignment, db_session, admin):
    group = make_group(name="A")
    member = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    peer = make_user(employee_id="1002", name_en="Tom", group=group, must_change_password=False)
    task = make_task(group=group, creator=admin, status=TaskStatus.IN_PROGRESS)
    done = make_case(task=task, row_no=1, unit="X1")
    doing = make_case(task=task, row_no=2, unit="X2")
    todo = make_case(task=task, row_no=3, unit="X3")
    make_assignment(task, done, assignee=member, status=CaseStatus.COMPLETED, result="pass")
    make_assignment(task, doing, assignee=member, status=CaseStatus.IN_PROGRESS, result="fail")
    make_assignment(task, todo, assignee=member, status=CaseStatus.PENDING)
    db_session.commit()
    return group, member, peer, task


def test_soft_delete_keeps_completed_history(make_group, make_user, make_task, make_case,
                                             make_assignment, db_session, admin):
    _, member, _, task = _task_with_assignments(make_group, make_user, make_task, make_case,
                                                make_assignment, db_session, admin)
    counts = history_counts(member)
    assert counts["assignments"] == 3 and counts["tasks"] == 1

    result = soft_delete_user(member, unfinished=UNFINISHED_UNASSIGN, actor=admin)
    db_session.commit()

    assert member.is_deleted is True and member.is_active is False
    assert result["affected"] == 2  # in_progress + pending removed
    remaining = db.session.execute(
        db.select(Assignment).where(Assignment.task_id == task.id)
    ).scalars().all()
    assert len(remaining) == 1
    assert remaining[0].status == CaseStatus.COMPLETED
    assert history_counts(member)["assignments"] == 1


def test_soft_delete_can_reassign_unfinished(make_group, make_user, make_task, make_case,
                                             make_assignment, db_session, admin):
    _, member, peer, task = _task_with_assignments(make_group, make_user, make_task, make_case,
                                                   make_assignment, db_session, admin)
    result = soft_delete_user(member, unfinished=UNFINISHED_REASSIGN, reassign_to=peer, actor=admin)
    db_session.commit()
    assert result["affected"] == 2
    assert db.session.execute(
        db.select(Assignment).where(Assignment.task_id == task.id, Assignment.assignee_id == peer.id)
    ).scalars().all().__len__() == 2
    assert reassign_candidates(member)  # peers exist


def test_soft_delete_rejects_self_and_bad_target(make_group, make_user, make_task, make_case,
                                                 make_assignment, db_session, admin):
    _, member, _, _ = _task_with_assignments(make_group, make_user, make_task, make_case,
                                             make_assignment, db_session, admin)
    with pytest.raises(UserError):
        soft_delete_user(admin, actor=admin)
    with pytest.raises(UserError):
        soft_delete_user(member, unfinished=UNFINISHED_REASSIGN, reassign_to=None, actor=admin)
    with pytest.raises(UserError):
        soft_delete_user(member, unfinished=UNFINISHED_REASSIGN, reassign_to=member, actor=admin)
    db_session.rollback()


def test_soft_delete_clears_dri_link(make_group, make_user, db_session, admin):
    from app.models import Group

    group = make_group(name="A")
    dri = make_user(employee_id="d1", role=Role.DRI, group=group, must_change_password=False)
    group.dri_id = dri.id
    db_session.commit()
    soft_delete_user(dri, actor=admin)
    db_session.commit()
    assert db.session.get(Group, group.id).dri_id is None


def test_restore_user_reactivates(make_group, make_user, db_session, admin):
    group = make_group(name="A")
    user = make_user(employee_id="1001", group=group, must_change_password=False)
    db_session.commit()
    soft_delete_user(user, actor=admin)
    db_session.commit()
    restore_user(user, actor=admin)
    db_session.commit()
    assert user.is_deleted is False and user.is_active is True and user.must_change_password is True
    assert list_users(status="deleted").total == 0


def test_deleted_users_are_excluded_from_active_list(admin, make_user, make_group, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", group=group, must_change_password=False)
    db_session.commit()
    assert list_users().total == 2
    soft_delete_user(user, actor=admin)
    db_session.commit()
    assert list_users().total == 1
    assert list_users(status="deleted").total == 1
```

`tests/test_admin_users.py`:

```python
import pytest

from app.models import User
from app.utils.labels import Role


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_users_page_lists_people(admin_client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/users").get_data(as_text=True)
    assert "Loren" in html and "1001" in html and "Docking" in html


def test_users_page_requires_admin(client, make_user, db_session):
    make_user(employee_id="m1", password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    assert client.get("/admin/users").status_code == 403


def test_create_user_shows_default_password_hint(admin_client, make_group, db_session):
    group = make_group(name="Docking")
    db_session.commit()
    resp = admin_client.post("/admin/users/new", data={"employee_id": "1001", "name_en": "Loren",
                                                       "role": Role.MEMBER, "group_id": str(group.id)},
                             follow_redirects=True)
    assert resp.status_code == 200
    user = db_session.query(User).filter_by(employee_id="1001").one()
    assert user.check_password("0000")
    assert user.must_change_password is True
    assert b"Initial password is 0000" in resp.data


def test_create_user_validation_errors(admin_client, db_session):
    resp = admin_client.post("/admin/users/new", data={"employee_id": "", "name_en": "",
                                                       "role": Role.MEMBER, "group_id": "0"},
                             follow_redirects=True)
    assert db_session.query(User).filter_by(employee_id="").count() == 0
    assert resp.status_code == 200


def test_edit_user_changes_role_and_group(admin_client, make_user, make_group, db_session):
    group_a = make_group(name="A")
    group_b = make_group(name="B")
    user = make_user(employee_id="1001", name_en="Loren", group=group_a, must_change_password=False)
    db_session.commit()
    admin_client.post(f"/admin/users/{user.id}/edit",
                      data={"name_en": "Loren Zhang", "role": Role.DRI, "group_id": str(group_b.id),
                            "is_active": "y"})
    db_session.expire_all()
    assert user.name_en == "Loren Zhang" and user.role == Role.DRI and user.group_id == group_b.id


def test_reset_password_route(admin_client, make_user, db_session):
    user = make_user(employee_id="1001", name_en="Loren", password="secret123", must_change_password=False)
    db_session.commit()
    resp = admin_client.post(f"/admin/users/{user.id}/reset-password", data={}, follow_redirects=True)
    assert b"0000" in resp.data
    db_session.expire_all()
    assert user.check_password("0000") and user.must_change_password is True


def test_delete_page_shows_history_counts(admin_client, make_user, make_group, make_task,
                                          make_case, make_assignment, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    task = make_task(group=group, creator=user)
    case = make_case(task=task)
    make_assignment(task, case, assignee=user)
    db_session.commit()
    html = admin_client.get(f"/admin/users/{user.id}/delete").get_data(as_text=True)
    assert "Loren" in html
    assert "Historical test records are kept" in html


def test_delete_requires_typed_confirmation(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    resp = admin_client.post(f"/admin/users/{user.id}/delete",
                             data={"confirm_employee_id": "wrong", "unfinished": "unassign"},
                             follow_redirects=True)
    assert b"does not match" in resp.data
    db_session.expire_all()
    assert user.is_deleted is False

    resp = admin_client.post(f"/admin/users/{user.id}/delete",
                             data={"confirm_employee_id": "1001", "unfinished": "unassign"},
                             follow_redirects=True)
    db_session.expire_all()
    assert user.is_deleted is True
    assert b"deactivated" in resp.data


def test_deleted_users_hidden_by_default_and_restorable(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    user = make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    # follow_redirects=True so the "Loren was deactivated" flash is consumed by
    # this response; otherwise the next GET renders it and the name assertion
    # below would match the flash instead of the (correctly hidden) table row.
    admin_client.post(f"/admin/users/{user.id}/delete",
                      data={"confirm_employee_id": "1001", "unfinished": "unassign"},
                      follow_redirects=True)

    assert "Loren" not in admin_client.get("/admin/users").get_data(as_text=True)
    deleted_html = admin_client.get("/admin/users?status=deleted").get_data(as_text=True)
    assert "Loren" in deleted_html and "Restore" in deleted_html

    admin_client.post(f"/admin/users/{user.id}/restore", data={})
    db_session.expire_all()
    assert user.is_deleted is False


def test_admin_cannot_delete_self(admin_client, db_session):
    admin = db_session.query(User).filter_by(employee_id="a1").one()
    resp = admin_client.post(f"/admin/users/{admin.id}/delete",
                             data={"confirm_employee_id": "a1", "unfinished": "unassign"},
                             follow_redirects=True)
    assert b"own account" in resp.data
    db_session.expire_all()
    assert admin.is_deleted is False


def test_search_and_pagination(admin_client, make_user, make_group, db_session):
    group = make_group(name="A")
    for index in range(25):
        make_user(employee_id=f"10{index:02d}", name_en=f"Person{index}", group=group,
                  must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/users").get_data(as_text=True)
    assert "Person0" in html
    assert "Next" in html
    page2 = admin_client.get("/admin/users?page=2").get_data(as_text=True)
    assert "Person20" in page2 or "Person21" in page2
    found = admin_client.get("/admin/users?search=1003").get_data(as_text=True)
    assert "Person3" in found
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_users_service.py tests/test_admin_users.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.users'`.

- [ ] **Step 3: Write `app/services/users.py`**

```python
"""User account administration (spec §M2). Soft delete only."""

from __future__ import annotations

from typing import Any

from app.extensions import db
from app.models import Assignment, Group, User
from app.services.audit import record
from app.utils.labels import (
    DEFAULT_PASSWORD,
    ROLE_LABELS,
    AssignedMode,
    CaseStatus,
    Role,
)

UNSET: Any = object()
UNFINISHED_UNASSIGN = "unassign"
UNFINISHED_REASSIGN = "reassign"
STATUS_CHOICES = ("active", "inactive", "deleted", "all")


class UserError(Exception):
    """Message is shown to the user verbatim (English)."""


def active_admin_count() -> int:
    stmt = db.select(db.func.count(User.id)).where(
        User.role == Role.ADMIN, User.deleted_at.is_(None), User.is_active.is_(True)
    )
    return int(db.session.execute(stmt).scalar_one())


def list_users(
    *,
    search: str | None = None,
    role: str | None = None,
    group_id: int | None = None,
    status: str = "active",
    page: int = 1,
    per_page: int = 20,
):
    stmt = db.select(User)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        stmt = stmt.where(db.or_(User.employee_id.ilike(needle), User.name_en.ilike(needle)))
    if role in Role.ALL:
        stmt = stmt.where(User.role == role)
    if group_id:
        stmt = stmt.where(User.group_id == group_id)
    if status == "active":
        stmt = stmt.where(User.deleted_at.is_(None), User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.deleted_at.is_(None), User.is_active.is_(False))
    elif status == "deleted":
        stmt = stmt.where(User.deleted_at.is_not(None))
    stmt = stmt.order_by(User.employee_id)
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def group_choices(*, include_blank: bool = True) -> list[tuple[int, str]]:
    groups = db.session.execute(db.select(Group).order_by(Group.name)).scalars().all()
    choices = [(0, "— No group —")] if include_blank else []
    return choices + [(g.id, g.name) for g in groups]


def role_choices() -> list[tuple[str, str]]:
    return [(role, ROLE_LABELS[role]) for role in Role.ALL]


def create_user(
    *,
    employee_id: str,
    name_en: str,
    role: str,
    group_id: int | None = None,
    actor: User | None = None,
) -> User:
    employee = (employee_id or "").strip()
    name = (name_en or "").strip()
    if not employee:
        raise UserError("Employee ID is required.")
    if len(employee) > 32:
        raise UserError("Employee ID must be 32 characters or fewer.")
    if not name:
        raise UserError("English name is required.")
    if len(name) > 64:
        raise UserError("English name must be 64 characters or fewer.")
    if role not in Role.ALL:
        raise UserError("Unknown role.")
    if role in (Role.MEMBER, Role.DRI) and not group_id:
        raise UserError("A group is required for members and DRIs.")

    existing = db.session.execute(
        db.select(User).where(User.employee_id == employee, User.deleted_at.is_(None))
    ).scalars().first()
    if existing is not None:
        raise UserError(f"Employee ID {employee} already exists.")

    user = User(employee_id=employee, name_en=name, role=role, group_id=group_id or None)
    user.set_password(DEFAULT_PASSWORD)
    user.must_change_password = True
    db.session.add(user)
    db.session.flush()
    record("user.created", entity_type="user", entity_id=user.id,
           detail={"employee_id": employee, "role": role, "group_id": group_id}, actor=actor)
    return user


def update_user(
    user: User,
    *,
    name_en: str | None = None,
    role: str | None = None,
    group_id: Any = UNSET,
    is_active: bool | None = None,
    actor: User | None = None,
) -> User:
    changes: dict[str, Any] = {}
    if name_en is not None:
        clean = name_en.strip()
        if not clean:
            raise UserError("English name is required.")
        if clean != user.name_en:
            changes["name_en"] = {"old": user.name_en, "new": clean}
            user.name_en = clean
    if role is not None and role in Role.ALL and role != user.role:
        if role == Role.ADMIN and user.group_id:
            user.group_id = None
        changes["role"] = {"old": user.role, "new": role}
        user.role = role
        user.bump_token_version()
        record("user.role_changed", entity_type="user", entity_id=user.id,
               detail=changes["role"], actor=actor)
    if group_id is not UNSET and group_id != user.group_id:
        changes["group_id"] = {"old": user.group_id, "new": group_id}
        user.group_id = group_id
        record("user.group_changed", entity_type="user", entity_id=user.id,
               detail=changes["group_id"], actor=actor)
    if is_active is not None and bool(is_active) != user.is_active:
        changes["is_active"] = {"old": user.is_active, "new": bool(is_active)}
        user.is_active = bool(is_active)
        user.bump_token_version()
    if changes:
        record("user.updated", entity_type="user", entity_id=user.id, detail=changes, actor=actor)
    return user


def reset_password(user: User, *, actor: User | None = None) -> str:
    user.set_password(DEFAULT_PASSWORD)
    user.must_change_password = True
    user.bump_token_version()
    record("user.password_reset", entity_type="user", entity_id=user.id, actor=actor)
    return DEFAULT_PASSWORD


def history_counts(user: User) -> dict[str, int]:
    assignments = int(db.session.execute(
        db.select(db.func.count(Assignment.id)).where(Assignment.assignee_id == user.id)
    ).scalar_one())
    tasks = int(db.session.execute(
        db.select(db.func.count(db.distinct(Assignment.task_id))).where(Assignment.assignee_id == user.id)
    ).scalar_one())
    return {"assignments": assignments, "tasks": tasks}


def delete_blockers(actor: User | None, target: User) -> list[str]:
    blockers: list[str] = []
    if actor is not None and actor.id == target.id:
        blockers.append("You cannot delete your own account.")
    if target.role == Role.ADMIN and not target.is_deleted and active_admin_count() <= 1:
        blockers.append("At least one administrator must remain.")
    return blockers


def reassign_candidates(user: User) -> list[User]:
    """Active, non-deleted members of the same group (excluding the user)."""
    stmt = (
        db.select(User)
        .where(
            User.id != user.id,
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            User.group_id == user.group_id if user.group_id else User.id == -1,
        )
        .order_by(User.name_en)
    )
    return list(db.session.execute(stmt).scalars())


def _unfinished_assignments(user: User) -> list[Assignment]:
    stmt = db.select(Assignment).where(
        Assignment.assignee_id == user.id, Assignment.status != CaseStatus.COMPLETED
    )
    return list(db.session.execute(stmt).scalars())


def soft_delete_user(
    user: User,
    *,
    unfinished: str = UNFINISHED_UNASSIGN,
    reassign_to: User | None = None,
    actor: User | None = None,
) -> dict[str, int]:
    blockers = delete_blockers(actor, user)
    if blockers:
        raise UserError(" ".join(blockers))
    if user.is_deleted:
        raise UserError("That user is already deleted.")

    unfinished_rows = _unfinished_assignments(user)
    if unfinished == UNFINISHED_REASSIGN:
        if reassign_to is None:
            raise UserError("Choose a user to receive the unfinished cases.")
        if reassign_to.id == user.id:
            raise UserError("Unfinished cases cannot be reassigned to the same user.")
        for assignment in unfinished_rows:
            assignment.assignee_id = reassign_to.id
            assignment.assigned_mode = AssignedMode.MANUAL
        record("assignment.reassigned_bulk", entity_type="user", entity_id=user.id,
               detail={"to": reassign_to.id, "count": len(unfinished_rows)}, actor=actor)
    else:
        for assignment in unfinished_rows:
            db.session.delete(assignment)
        record("assignment.unassigned_bulk", entity_type="user", entity_id=user.id,
               detail={"count": len(unfinished_rows)}, actor=actor)

    for group in db.session.execute(db.select(Group).where(Group.dri_id == user.id)).scalars():
        group.dri_id = None
        record("group.dri_cleared", entity_type="group", entity_id=group.id,
               detail={"previous_dri_id": user.id}, actor=actor)

    user.soft_delete()
    record("user.soft_deleted", entity_type="user", entity_id=user.id,
           detail={"unfinished_policy": unfinished, "affected": len(unfinished_rows)}, actor=actor)
    return {"affected": len(unfinished_rows)}


def restore_user(user: User, *, actor: User | None = None) -> None:
    if not user.is_deleted:
        raise UserError("That user is not deleted.")
    user.restore()
    record("user.restored", entity_type="user", entity_id=user.id, actor=actor)
```

> `reassign_candidates` uses a conditional expression inside `where(...)`; write it explicitly instead to avoid operator-precedence surprises:

```python
    conditions = [User.id != user.id, User.deleted_at.is_(None), User.is_active.is_(True)]
    conditions.append(User.group_id == user.group_id if user.group_id else db.false())
    stmt = db.select(User).where(*conditions).order_by(User.name_en)
```

- [ ] **Step 4: Add the user forms to `app/forms/admin.py`**

```python
from wtforms import BooleanField, HiddenField, RadioField, StringField
from wtforms.validators import Length, Optional


class UserFilterForm(FlaskForm):
    class Meta:
        csrf = False  # GET-only filter form

    search = StringField("Search", validators=[Optional(), Length(max=32)],
                         render_kw={"class": "form-control form-control-sm", "placeholder": "Employee ID or name"})
    role = SelectField("Role", validators=[Optional()], choices=[("", "All roles")],
                       render_kw={"class": "form-select form-select-sm"})
    group_id = SelectField("Group", validators=[Optional()], choices=[("", "All groups")], coerce=str,
                           render_kw={"class": "form-select form-select-sm"})
    status = SelectField("Status", validators=[Optional()],
                         choices=[("active", "Active"), ("inactive", "Inactive"), ("deleted", "Deleted"),
                                  ("all", "All")],
                         render_kw={"class": "form-select form-select-sm"})


class UserCreateForm(FlaskForm):
    employee_id = StringField("Employee ID", validators=[DataRequired(), Length(max=32)],
                              render_kw={"class": "form-control", "autofocus": True})
    name_en = StringField("English Name", validators=[DataRequired(), Length(max=64)],
                          render_kw={"class": "form-control"})
    role = SelectField("Role", validators=[DataRequired()], coerce=str, render_kw={"class": "form-select"})
    group_id = SelectField("Group", validators=[Optional()], coerce=int, render_kw={"class": "form-select"})
    submit = SubmitField("Create user", render_kw={"class": "btn btn-primary"})


class UserEditForm(FlaskForm):
    name_en = StringField("English Name", validators=[DataRequired(), Length(max=64)],
                          render_kw={"class": "form-control"})
    role = SelectField("Role", validators=[DataRequired()], coerce=str, render_kw={"class": "form-select"})
    group_id = SelectField("Group", validators=[Optional()], coerce=int, render_kw={"class": "form-select"})
    is_active = BooleanField("Active", default=True, render_kw={"class": "form-check-input"})
    submit = SubmitField("Save changes", render_kw={"class": "btn btn-primary"})


class DeleteUserForm(FlaskForm):
    confirm_employee_id = StringField(
        "Type the employee ID to confirm", validators=[DataRequired()], render_kw={"class": "form-control"}
    )
    unfinished = RadioField(
        "Unfinished cases",
        choices=[("unassign", "Set unfinished cases to unassigned"),
                 ("reassign", "Reassign unfinished cases to another member")],
        default="unassign",
        coerce=str,
        render_kw={"class": "form-check-input"},
    )
    reassign_to = SelectField("Reassign to", validators=[Optional()], coerce=int,
                              render_kw={"class": "form-select"})
    submit = SubmitField("Deactivate user", render_kw={"class": "btn btn-danger"})
```

Merge these imports with the existing ones at the top of `app/forms/admin.py` (`DataRequired`, `Length`, `Optional`, `SelectField`, `StringField`, `SubmitField` from `wtforms` / `wtforms.validators`).

- [ ] **Step 5: Write `app/blueprints/admin/users.py`**

```python
"""Admin user account management (spec §M2)."""

from __future__ import annotations

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.admin import admin_bp
from app.extensions import db
from app.forms.admin import DeleteUserForm, UserCreateForm, UserEditForm, UserFilterForm
from app.models import User
from app.services.users import (
    UNFINISHED_REASSIGN,
    UserError,
    create_user,
    delete_blockers,
    group_choices,
    history_counts,
    list_users,
    reassign_candidates,
    reset_password,
    restore_user,
    role_choices,
    soft_delete_user,
    update_user,
)
from app.utils.decorators import roles_required
from app.utils.labels import Role
from app.utils.timeutil import fmt_dt


def _get_user(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


def _filter_form() -> UserFilterForm:
    form = UserFilterForm(request.args)
    form.role.choices = [("", "All roles")] + role_choices()
    form.group_id.choices = [("", "All groups")] + [(str(gid), name) for gid, name in group_choices(include_blank=False)]
    return form


@admin_bp.get("/users")
@roles_required(Role.ADMIN)
def users():
    form = _filter_form()
    page = list_users(
        search=form.search.data,
        role=form.role.data or None,
        group_id=int(form.group_id.data) if form.group_id.data else None,
        status=form.status.data or "active",
        page=request.args.get("page", 1, type=int),
        per_page=current_app.config["PER_PAGE_USERS"],
    )
    return render_template("admin/users.html", page=page, form=form)


@admin_bp.route("/users/new", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_new():
    form = UserCreateForm()
    form.role.choices = role_choices()
    form.group_id.choices = group_choices()
    if form.validate_on_submit():
        try:
            user = create_user(
                employee_id=form.employee_id.data,
                name_en=form.name_en.data,
                role=form.role.data,
                group_id=form.group_id.data or None,
                actor=current_user,
            )
            db.session.commit()
        except UserError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/user_form.html", form=form, user=None)
        flash(f"User {user.name_en} created. Initial password is 0000. The user must change it at first login.",
              "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=None)


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_edit(user_id: int):
    user = _get_user(user_id)
    form = UserEditForm(obj=user)
    form.role.choices = role_choices()
    form.group_id.choices = group_choices()
    if request.method == "GET":
        form.group_id.data = user.group_id or 0
    if form.validate_on_submit():
        try:
            update_user(user, name_en=form.name_en.data, role=form.role.data,
                        group_id=form.group_id.data or None, is_active=form.is_active.data,
                        actor=current_user)
            db.session.commit()
        except UserError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/user_form.html", form=form, user=user)
        flash("User updated.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=user)


@admin_bp.post("/users/<int:user_id>/reset-password")
@roles_required(Role.ADMIN)
def user_reset_password(user_id: int):
    user = _get_user(user_id)
    password = reset_password(user, actor=current_user)
    db.session.commit()
    flash(f"Password for {user.name_en} was reset to {password}.", "warning")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/delete", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_delete(user_id: int):
    user = _get_user(user_id)
    form = DeleteUserForm()
    form.reassign_to.choices = [(0, "— Choose —")] + [
        (candidate.id, f"{candidate.name_en} ({candidate.employee_id})") for candidate in reassign_candidates(user)
    ]
    blockers = delete_blockers(current_user, user)

    if request.method == "POST":
        if not form.validate_on_submit():
            flash("Please complete the confirmation form.", "danger")
        elif form.confirm_employee_id.data.strip() != user.employee_id:
            flash("The employee ID you typed does not match.", "danger")
        elif blockers:
            flash(" ".join(blockers), "danger")
        else:
            target = db.session.get(User, form.reassign_to.data) if form.reassign_to.data else None
            try:
                result = soft_delete_user(
                    user,
                    unfinished=form.unfinished.data,
                    reassign_to=target if form.unfinished.data == UNFINISHED_REASSIGN else None,
                    actor=current_user,
                )
                db.session.commit()
            except UserError as exc:
                db.session.rollback()
                flash(str(exc), "danger")
                return render_template("admin/user_delete.html", form=form, user=user,
                                       counts=history_counts(user), blockers=blockers)
            flash(f"{user.name_en} was deactivated. {result['affected']} unfinished case(s) updated. "
                  "Historical test records are kept.", "success")
            return redirect(url_for("admin.users"))
        return render_template("admin/user_delete.html", form=form, user=user,
                               counts=history_counts(user), blockers=blockers)

    return render_template("admin/user_delete.html", form=form, user=user,
                           counts=history_counts(user), blockers=blockers)


@admin_bp.post("/users/<int:user_id>/restore")
@roles_required(Role.ADMIN)
def user_restore(user_id: int):
    user = _get_user(user_id)
    try:
        restore_user(user, actor=current_user)
        db.session.commit()
    except UserError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("admin.users"))
    flash(f"{user.name_en} was restored and must set a new password at next login.", "success")
    return redirect(url_for("admin.users", status="deleted"))
```

Add `from . import groups, system, users  # noqa: E402,F401` in `app/blueprints/admin/__init__.py`.

- [ ] **Step 6: Write the three user templates**

`app/templates/admin/users.html`:

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% from "partials/_pagination.html" import pagination %}
{% from "partials/_empty.html" import empty_state %}
{% block title %}Users{% endblock %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-3">
  <h1 class="h4 mb-0">Users</h1>
  <a class="btn btn-primary btn-sm" href="{{ url_for('admin.user_new') }}"><i class="bi bi-person-plus"></i> New user</a>
</div>

<form method="get" class="row g-2 align-items-end mb-3">
  <div class="col-sm-3">{{ form.search.label(class="form-label small") }}{{ form.search() }}</div>
  <div class="col-sm-2">{{ form.role.label(class="form-label small") }}{{ form.role() }}</div>
  <div class="col-sm-2">{{ form.group_id.label(class="form-label small") }}{{ form.group_id() }}</div>
  <div class="col-sm-2">{{ form.status.label(class="form-label small") }}{{ form.status() }}</div>
  <div class="col-sm-3 d-flex gap-2">
    <button class="btn btn-outline-secondary btn-sm" type="submit">Filter</button>
    <a class="btn btn-link btn-sm" href="{{ url_for('admin.users') }}">Reset</a>
  </div>
</form>

<div class="card shadow-sm">
  <div class="table-responsive">
    <table class="table table-hover align-middle mb-0">
      <thead class="table-light">
        <tr><th>User</th><th>Employee ID</th><th>Role</th><th>Group</th><th>Status</th>
            <th>Last login</th><th class="text-end">Actions</th></tr>
      </thead>
      <tbody>
      {% for user in page.items %}
        <tr{% if user.is_deleted %} class="table-secondary"{% endif %}>
          <td><span class="d-inline-flex align-items-center gap-2">{{ avatar(user, 32) }} {{ user.name_en }}</span></td>
          <td class="font-monospace small">{{ user.employee_id }}</td>
          <td><span class="badge text-bg-light border">{{ user.display_role }}</span></td>
          <td>{{ user.group.name if user.group else "—" }}</td>
          <td>
            {% if user.is_deleted %}<span class="badge text-bg-dark">Deleted</span>
            {% elif user.is_active %}<span class="badge text-bg-success">Active</span>
            {% else %}<span class="badge text-bg-secondary">Inactive</span>{% endif %}
            {% if user.must_change_password and not user.is_deleted %}<span class="badge text-bg-warning">Must change password</span>{% endif %}
          </td>
          <td class="small text-secondary">{{ fmt_dt(user.last_login_at) or "—" }}</td>
          <td class="text-end text-nowrap">
            {% if user.is_deleted %}
              <form method="post" class="d-inline" action="{{ url_for('admin.user_restore', user_id=user.id) }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button class="btn btn-sm btn-outline-success" type="submit">Restore</button>
              </form>
            {% else %}
              <a class="btn btn-sm btn-outline-secondary" href="{{ url_for('admin.user_edit', user_id=user.id) }}">Edit</a>
              <form method="post" class="d-inline" action="{{ url_for('admin.user_reset_password', user_id=user.id) }}"
                    data-confirm="Reset the password of {{ user.name_en }} to 0000?">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button class="btn btn-sm btn-outline-warning" type="submit">Reset password</button>
              </form>
              <a class="btn btn-sm btn-outline-danger" href="{{ url_for('admin.user_delete', user_id=user.id) }}">Delete</a>
            {% endif %}
          </td>
        </tr>
      {% else %}
        <tr><td colspan="7">{{ empty_state("No users found", "Adjust the filters or create a user.", "people") }}</td></tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
  <div class="card-footer bg-body d-flex justify-content-between align-items-center">
    <small class="text-secondary">{{ page.total }} user(s)</small>
    {{ pagination(page.page, page.pages, "admin.users",
                  {"search": form.search.data, "role": form.role.data,
                   "group_id": form.group_id.data, "status": form.status.data}) }}
  </div>
</div>
{% endblock %}
```

`app/templates/admin/user_form.html`:

```html
{% extends "base.html" %}
{% block title %}{{ "Edit user" if user else "New user" }}{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-6">
    <div class="card shadow-sm">
      <div class="card-header bg-body">{{ "Edit user" if user else "New user" }}</div>
      <div class="card-body">
        {% if user %}
          <p class="text-secondary small mb-3">
            Employee ID <span class="font-monospace">{{ user.employee_id }}</span> cannot be changed.
          </p>
        {% else %}
          <div class="alert alert-info py-2">The initial password is <strong>0000</strong>. The user must change it at first login.</div>
        {% endif %}
        <form method="post" novalidate>
          {{ form.hidden_tag() }}
          {% if not user %}
          <div class="mb-3">
            {{ form.employee_id.label(class="form-label") }}
            {{ form.employee_id(class="form-control" + (" is-invalid" if form.employee_id.errors else "")) }}
            {% for error in form.employee_id.errors %}<div class="invalid-feedback">{{ error }}</div>{% endfor %}
          </div>
          {% endif %}
          <div class="mb-3">
            {{ form.name_en.label(class="form-label") }}
            {{ form.name_en(class="form-control" + (" is-invalid" if form.name_en.errors else "")) }}
            {% for error in form.name_en.errors %}<div class="invalid-feedback">{{ error }}</div>{% endfor %}
          </div>
          <div class="row g-2">
            <div class="col-sm-6 mb-3">{{ form.role.label(class="form-label") }}{{ form.role(class="form-select") }}</div>
            <div class="col-sm-6 mb-3">{{ form.group_id.label(class="form-label") }}{{ form.group_id(class="form-select") }}</div>
          </div>
          {% if user and form.is_active is defined %}
          <div class="form-check form-switch mb-3">
            {{ form.is_active(class="form-check-input", id="is_active") }}
            <label class="form-check-label" for="is_active">Active (can log in)</label>
          </div>
          {% endif %}
          <div class="d-flex gap-2">
            {{ form.submit() }}
            <a class="btn btn-outline-secondary" href="{{ url_for('admin.users') }}">Cancel</a>
          </div>
        </form>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

`app/templates/admin/user_delete.html`:

```html
{% extends "base.html" %}
{% from "partials/_avatar.html" import avatar %}
{% block title %}Delete user{% endblock %}
{% block content %}
<div class="row justify-content-center">
  <div class="col-lg-7">
    <div class="card shadow-sm border-danger-subtle">
      <div class="card-header bg-body d-flex align-items-center gap-2">
        {{ avatar(user, 32) }}<span class="fw-semibold">Deactivate {{ user.name_en }}</span>
      </div>
      <div class="card-body">
        {% if blockers %}
          <div class="alert alert-danger">{{ blockers | join(' ') }}</div>
          <a class="btn btn-outline-secondary" href="{{ url_for('admin.users') }}">Back to users</a>
        {% else %}
          <p class="text-secondary">
            This user will be deactivated. Historical test records are kept.
          </p>
          <ul class="small text-secondary mb-3">
            <li>Executed cases on record: <strong>{{ counts.assignments }}</strong></li>
            <li>Tasks involved: <strong>{{ counts.tasks }}</strong></li>
          </ul>
          <form method="post" novalidate>
            {{ form.hidden_tag() }}
            <fieldset class="mb-3">
              <legend class="form-label h6">{{ form.unfinished.label }}</legend>
              {% for subfield in form.unfinished %}
                <div class="form-check">
                  {{ subfield(class="form-check-input") }}
                  <label class="form-check-label" for="{{ subfield.id }}">{{ subfield.label.text }}</label>
                </div>
              {% endfor %}
            </fieldset>
            <div class="mb-3" id="reassign-wrapper">
              {{ form.reassign_to.label(class="form-label") }}
              {{ form.reassign_to(class="form-select") }}
            </div>
            <div class="mb-3">
              {{ form.confirm_employee_id.label(class="form-label") }}
              {{ form.confirm_employee_id(class="form-control", placeholder=user.employee_id) }}
            </div>
            <div class="d-flex gap-2">
              {{ form.submit() }}
              <a class="btn btn-outline-secondary" href="{{ url_for('admin.users') }}">Cancel</a>
            </div>
          </form>
        {% endif %}
      </div>
    </div>
  </div>
</div>
{% block scripts %}
<script>
  (function () {
    var wrapper = document.getElementById("reassign-wrapper");
    if (!wrapper) return;
    document.querySelectorAll('input[name="unfinished"]').forEach(function (radio) {
      radio.addEventListener("change", function () {
        wrapper.hidden = document.querySelector('input[name="unfinished"]:checked').value !== "reassign";
      });
    });
    wrapper.hidden = (document.querySelector('input[name="unfinished"]:checked') || {}).value !== "reassign";
  })();
</script>
{% endblock %}
{% endblock %}
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 8: Commit**

```bash
git add app tests
git commit -m "feat: add admin user management with soft delete and restore"
```

---

## Task 11: Admin home overview and the audit log page

**Files:**
- Create: `app/services/system_stats.py`, `app/templates/admin/audit.html`
- Modify: `app/services/audit.py` (add `list_logs`), `app/blueprints/admin/system.py` (add overview context + `admin.audit`), `app/templates/admin/home.html`
- Test: `tests/test_admin_system.py`

**Interfaces:**
- Consumes: `User`, `Group`, `Task`, `AuditLog`, `record()`
- Produces:
  - `app.services.system_stats.overview() -> dict` with keys `users`, `active_users`, `deleted_users`, `groups`, `tasks`, `open_tasks`, `groups_without_dri`, `audit_entries`
  - `app.services.audit.list_logs(*, action=None, actor_id=None, page=1, per_page=30) -> Pagination` (newest first)
  - `app.services.audit.distinct_actions() -> list[str]`
  - Endpoint `admin.audit` (`GET /admin/audit`)
  - Audit action `audit.viewed` is **not** recorded (avoid log spam)

- [ ] **Step 1: Write the failing tests `tests/test_admin_system.py`**

```python
import pytest

from app.models import AuditLog
from app.services.audit import distinct_actions, list_logs, record
from app.services.system_stats import overview
from app.utils.labels import Role, TaskStatus


@pytest.fixture()
def admin_client(client, make_user, db_session):
    make_user(employee_id="a1", name_en="Admin", role=Role.ADMIN,
              password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "a1", "password": "secret123"})
    return client


def test_overview_counts(admin_client, make_user, make_group, make_task, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    gone = make_user(employee_id="1002", name_en="Tom", group=group, must_change_password=False)
    gone.soft_delete()
    db_session.commit()

    data = overview()
    assert data["users"] == 3            # admin + Loren + Tom
    assert data["active_users"] == 2
    assert data["deleted_users"] == 1
    assert data["groups"] == 1
    assert data["groups_without_dri"] == 1
    assert data["tasks"] == 0
    assert data["open_tasks"] == 0


def test_overview_counts_open_tasks(admin_client, make_user, make_group, make_task, db_session):
    group = make_group(name="Docking")
    dri = make_user(employee_id="d1", role=Role.DRI, group=group, must_change_password=False)
    group.dri_id = dri.id
    make_task(group=group, creator=dri, status=TaskStatus.IN_PROGRESS)
    make_task(group=group, creator=dri, status=TaskStatus.ARCHIVED, title="Old round")
    db_session.commit()
    data = overview()
    assert data["tasks"] == 2 and data["open_tasks"] == 1 and data["groups_without_dri"] == 0


def test_admin_home_renders_overview(admin_client, make_user, make_group, db_session):
    group = make_group(name="Docking")
    make_user(employee_id="1001", name_en="Loren", group=group, must_change_password=False)
    db_session.commit()
    html = admin_client.get("/admin/").get_data(as_text=True)
    assert "System overview" in html
    assert "Docking" in html or "Groups" in html
    assert ">Audit<" in html


def test_admin_home_requires_admin(client, make_user, db_session):
    make_user(employee_id="m1", password="secret123", must_change_password=False)
    db_session.commit()
    client.post("/auth/login", data={"employee_id": "m1", "password": "secret123"})
    assert client.get("/admin/").status_code == 403


def test_list_logs_orders_newest_first_and_filters(db_session, make_user):
    actor = make_user(employee_id="a1", must_change_password=False)
    for index in range(5):
        record(f"test.action{index}", entity_type="user", entity_id=index, actor=actor)
    record("other.action", entity_type="group", entity_id=9, actor=actor)
    db_session.commit()

    page = list_logs(page=1, per_page=3)
    assert page.total == 6
    assert page.items[0].action == "other.action"
    assert len(page.items) == 3

    filtered = list_logs(action="test.action1")
    assert filtered.total == 1
    assert filtered.items[0].entity_id == "1"

    by_actor = list_logs(actor_id=actor.id)
    assert by_actor.total == 6
    assert distinct_actions() == sorted({"other.action", *(f"test.action{i}" for i in range(5))})


def test_audit_page_lists_entries(admin_client, db_session):
    from app.models import User
    from app.services.groups import create_group

    admin = db_session.query(User).filter_by(employee_id="a1").one()
    create_group(name="Docking", actor=admin)
    db_session.commit()

    html = admin_client.get("/admin/audit").get_data(as_text=True)
    assert "group.created" in html
    assert "Docking" in html


def test_audit_page_filters_by_action(admin_client, db_session):
    record("user.created", entity_type="user", entity_id=1)
    record("group.deleted", entity_type="group", entity_id=2)
    db_session.commit()
    html = admin_client.get("/admin/audit?action=group.deleted").get_data(as_text=True)
    # The filter <select> lists every action, so assert on the rendered table rows
    # (wrapped in <code>) rather than on bare substrings.
    assert "<code>group.deleted</code>" in html
    assert "<code>user.created</code>" not in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_admin_system.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.system_stats'`.

- [ ] **Step 3: Write `app/services/system_stats.py`**

```python
"""Aggregate counters for the admin overview (spec §M5 admin home)."""

from __future__ import annotations

from app.extensions import db
from app.models import AuditLog, Group, Task, User
from app.utils.labels import TaskStatus


def overview() -> dict[str, int]:
    def count(stmt) -> int:
        return int(db.session.execute(stmt).scalar_one())

    users = count(db.select(db.func.count(User.id)))
    deleted_users = count(db.select(db.func.count(User.id)).where(User.deleted_at.is_not(None)))
    active_users = count(
        db.select(db.func.count(User.id)).where(User.deleted_at.is_(None), User.is_active.is_(True))
    )
    groups = count(db.select(db.func.count(Group.id)))
    groups_without_dri = count(db.select(db.func.count(Group.id)).where(Group.dri_id.is_(None)))
    tasks = count(db.select(db.func.count(Task.id)))
    open_tasks = count(db.select(db.func.count(Task.id)).where(Task.status.in_(TaskStatus.OPEN)))
    audit_entries = count(db.select(db.func.count(AuditLog.id)))
    return {
        "users": users,
        "active_users": active_users,
        "deleted_users": deleted_users,
        "groups": groups,
        "groups_without_dri": groups_without_dri,
        "tasks": tasks,
        "open_tasks": open_tasks,
        "audit_entries": audit_entries,
    }
```

- [ ] **Step 4: Extend `app/services/audit.py` with the query helpers**

```python
def list_logs(*, action: str | None = None, actor_id: int | None = None, page: int = 1, per_page: int = 30):
    stmt = db.select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return db.paginate(stmt, page=page, per_page=per_page, error_out=False)


def distinct_actions() -> list[str]:
    stmt = db.select(AuditLog.action).distinct().order_by(AuditLog.action)
    return [row[0] for row in db.session.execute(stmt).all()]
```

- [ ] **Step 5: Replace `app/blueprints/admin/system.py`**

```python
"""Admin home overview and the audit log browser."""

from __future__ import annotations

from flask import render_template, request

from app.blueprints.admin import admin_bp
from app.services.audit import distinct_actions, list_logs
from app.services.system_stats import overview
from app.utils.decorators import roles_required
from app.utils.labels import Role


@admin_bp.get("")
@roles_required(Role.ADMIN)
def home():
    recent = list_logs(per_page=20).items
    return render_template("admin/home.html", stats=overview(), recent=recent)


@admin_bp.get("/audit")
@roles_required(Role.ADMIN)
def audit():
    action = request.args.get("action") or None
    page = list_logs(action=action, page=request.args.get("page", 1, type=int), per_page=30)
    return render_template("admin/audit.html", page=page, actions=distinct_actions(), action=action)
```

- [ ] **Step 6: Write `app/templates/admin/home.html` and `app/templates/admin/audit.html`**

```html
{% extends "base.html" %}
{% block title %}Admin Home{% endblock %}
{% block content %}
<h1 class="h4 mb-3">System overview</h1>
<div class="row g-3">
  {% for card in [
      ("Users", stats.active_users, "people", url_for('admin.users')),
      ("Deleted users", stats.deleted_users, "person-dash", url_for('admin.users', status='deleted')),
      ("Groups", stats.groups, "diagram-3", url_for('admin.groups')),
      ("Groups without DRI", stats.groups_without_dri, "exclamation-triangle", url_for('admin.groups')),
      ("Tasks", stats.tasks, "list-check", url_for('admin.home')),
      ("Open tasks", stats.open_tasks, "play-circle", url_for('admin.home'))] %}
    <div class="col-6 col-md-4 col-xl-2">
      <a class="text-decoration-none" href="{{ card[3] }}">
        <div class="card shadow-sm h-100"><div class="card-body">
          <div class="d-flex align-items-center gap-2 text-secondary small">
            <i class="bi bi-{{ card[2] }}" aria-hidden="true"></i>{{ card[0] }}
          </div>
          <div class="fs-3 fw-semibold text-body">{{ card[1] }}</div>
        </div></div>
      </a>
    </div>
  {% endfor %}
</div>

<div class="card shadow-sm mt-4">
  <div class="card-header bg-body d-flex justify-content-between align-items-center">
    <span>Recent activity</span>
    <a class="btn btn-sm btn-outline-secondary" href="{{ url_for('admin.audit') }}">View audit log</a>
  </div>
  <ul class="list-group list-group-flush">
    {% for entry in recent %}
      <li class="list-group-item d-flex justify-content-between gap-3">
        <span><code>{{ entry.action }}</code>
          {% if entry.entity_type %}<span class="text-secondary">· {{ entry.entity_type }} {{ entry.entity_id }}</span>{% endif %}
        </span>
        <span class="text-secondary small text-nowrap">{{ fmt_dt(entry.created_at) }}</span>
      </li>
    {% else %}
      <li class="list-group-item text-secondary">No activity yet.</li>
    {% endfor %}
  </ul>
</div>
{% endblock %}
```

```html
{% extends "base.html" %}
{% from "partials/_pagination.html" import pagination %}
{% from "partials/_empty.html" import empty_state %}
{% block title %}Audit log{% endblock %}
{% block content %}
<h1 class="h4 mb-3">Audit log</h1>
<form method="get" class="row g-2 align-items-end mb-3">
  <div class="col-sm-4">
    <label class="form-label small" for="action">Action</label>
    <select class="form-select form-select-sm" name="action" id="action">
      <option value="">All actions</option>
      {% for name in actions %}<option value="{{ name }}" {% if name == action %}selected{% endif %}>{{ name }}</option>{% endfor %}
    </select>
  </div>
  <div class="col-auto"><button class="btn btn-outline-secondary btn-sm" type="submit">Filter</button></div>
  <div class="col-auto"><a class="btn btn-link btn-sm" href="{{ url_for('admin.audit') }}">Reset</a></div>
</form>

<div class="card shadow-sm">
  <div class="table-responsive">
    <table class="table table-sm table-hover align-middle mb-0">
      <thead class="table-light"><tr><th>When</th><th>Actor</th><th>Action</th><th>Entity</th><th>Detail</th><th>IP</th></tr></thead>
      <tbody>
      {% for entry in page.items %}
        <tr>
          <td class="text-nowrap small">{{ fmt_dt(entry.created_at, "%Y-%m-%d %H:%M:%S") }}</td>
          <td class="small">{{ entry.actor.name_en if entry.actor else "system" }}</td>
          <td><code>{{ entry.action }}</code></td>
          <td class="small">{{ entry.entity_type or "—" }} {{ entry.entity_id or "" }}</td>
          <td class="small text-secondary text-truncate" style="max-width:320px"
              title="{{ entry.detail or '' }}">{{ entry.detail or "—" }}</td>
          <td class="small text-secondary">{{ entry.ip or "—" }}</td>
        </tr>
      {% else %}
        <tr><td colspan="6">{{ empty_state("No audit entries", "Actions will appear here.", "journal-text") }}</td></tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
  <div class="card-footer bg-body d-flex justify-content-between align-items-center">
    <small class="text-secondary">{{ page.total }} entr(ies)</small>
    {{ pagination(page.page, page.pages, "admin.audit", {"action": action or ""}) }}
  </div>
</div>
{% endblock %}
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 8: Commit**

```bash
git add app tests
git commit -m "feat: add admin overview and audit log browser"
```

---

## Task 12: CLI commands, report template generation, README and the Phase 1 end-to-end test

**Files:**
- Create: `app/cli.py`, `README.md`, `tests/test_cli.py`, `tests/test_phase1_flow.py`
- Modify: `app/config.py` (add `REPORT_TEMPLATE_SOURCE`), `app/__init__.py` (register CLI)
- Test: as created above

**Interfaces:**
- Consumes: `create_group`, `create_user`, `User`, `Group`, `record()`, `DEFAULT_PASSWORD`, numbers-parser `Document`
- Produces:
  - `register_cli(app: Flask) -> None` adding commands `init-db`, `create-user`, `make-report-template`
  - `flask init-db [--admin-id 0000] [--admin-name Admin] [--password 0000]` → idempotent bootstrap
  - `flask create-user --employee-id --name --role [--group NAME] [--password 0000]`
  - `flask make-report-template [--source PATH] [--dest PATH]` → writes a header-only `.numbers` template
  - Config key `REPORT_TEMPLATE_SOURCE: Path` (default `<repo>/testreport.numbers`)

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:

```python
import pytest

from app.models import Group, User
from app.utils.labels import Role


def test_init_db_creates_admin(app, db_session):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["init-db", "--admin-id", "0000", "--admin-name", "Admin"])
    assert result.exit_code == 0, result.output
    admin = db_session.query(User).filter_by(employee_id="0000").one()
    assert admin.role == Role.ADMIN
    assert admin.check_password("0000")
    assert admin.must_change_password is True
    assert "created" in result.output.lower()


def test_init_db_is_idempotent(app, db_session):
    runner = app.test_cli_runner()
    runner.invoke(args=["init-db"])
    second = runner.invoke(args=["init-db"])
    assert second.exit_code == 0
    assert "already exists" in second.output.lower()
    assert db_session.query(User).filter_by(employee_id="0000").count() == 1


def test_init_db_generates_report_template(app, db_session):
    from numbers_parser import Document

    runner = app.test_cli_runner()
    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    template = app.config["REPORT_TEMPLATE_PATH"]
    assert template.exists()
    table = Document(str(template)).sheets[0].tables[0]
    assert table.num_rows == 1
    header = table.rows(values_only=True)[0]
    assert header[1] == "Unit" and header[6] == "Test Result" and header[9] == "Associated Radars/Notes"


def test_create_user_command(app, db_session):
    group = Group(name="Docking")
    db_session.add(group)
    db_session.commit()
    runner = app.test_cli_runner()
    result = runner.invoke(args=[
        "create-user", "--employee-id", "1001", "--name", "Loren", "--role", "member", "--group", "Docking",
    ])
    assert result.exit_code == 0, result.output
    user = db_session.query(User).filter_by(employee_id="1001").one()
    assert user.role == Role.MEMBER and user.group_id == group.id
    assert user.check_password("0000") and user.must_change_password is True


def test_create_user_command_reports_errors(app, db_session):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["create-user", "--employee-id", "1001", "--name", "Loren", "--role", "member"])
    assert result.exit_code != 0
    assert "group" in result.output.lower()


def test_make_report_template_command(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["make-report-template"])
    assert result.exit_code == 0, result.output
    assert app.config["REPORT_TEMPLATE_PATH"].exists()
```

> `make-report-template` needs a real source file. Point `REPORT_TEMPLATE_SOURCE` at the repo's `testreport.numbers` in `TestConfig` (it exists in the repository) and let `REPORT_TEMPLATE_PATH` be the tmp path from `conftest.py`. If the source file is missing, the command must exit non-zero with `Report template source not found: <path>` — add a test for that by overriding `REPORT_TEMPLATE_SOURCE` to a nonexistent path.

`tests/test_phase1_flow.py`:

```python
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

    # 2. admin creates a group, a DRI and a member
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
    assert b"In-progress tasks" in client.get("/dri/").data or b"No in-progress tasks" in client.get("/dri/").data

    client.post("/auth/logout")
    _login(client, "1002", "0000")
    client.post("/auth/change-required", data={
        "new_password": "T0m-pass", "confirm_password": "T0m-pass",
        "security_question": SECURITY_QUESTIONS[3], "custom_question": "", "security_answer": "Rex",
    })
    html = client.get("/member/").get_data(as_text=True)
    assert "Coming soon" in html and "Welcome, Tom" in html

    # 5. the member updates their profile and uploads an avatar
    client.post("/profile/details", data={"name_en": "Tom Lee"})
    assert client.get("/admin/").status_code == 403  # member cannot reach admin pages

    # 6. the member forgets their password and recovers with the security answer
    client.post("/auth/logout")
    resp = client.post("/auth/forgot-password", data={"employee_id": "1002"})
    assert resp.headers["Location"].endswith("/auth/reset-password")
    resp = client.post("/auth/reset-password", data={"security_answer": "rex", "new_password": "R3set-pass",
                                                     "confirm_password": "R3set-pass"})
    assert resp.headers["Location"].endswith("/auth/login")
    assert _login(client, "1002", "R3set-pass").status_code == 302

    # 7. admin soft-deletes and then restores the member
    client.post("/auth/logout")
    _login(client, "0000", "Adm1n-pass")
    tom = db_session.query(User).filter_by(employee_id="1002").one()
    client.post(f"/admin/users/{tom.id}/delete", data={"confirm_employee_id": "1002", "unfinished": "unassign"})
    db_session.expire_all()
    assert tom.is_deleted is True
    client.post("/auth/logout")
    assert b"Invalid employee ID or password" in _login(client, "1002", "R3set-pass").data

    _login(client, "0000", "Adm1n-pass")
    client.post(f"/admin/users/{tom.id}/restore", data={})
    db_session.expire_all()
    assert tom.is_deleted is False and tom.must_change_password is True

    # 8. audit trail recorded the whole journey
    audit_html = client.get("/admin/audit").get_data(as_text=True)
    for action in ("user.created", "group.created", "group.dri_assigned", "user.soft_deleted", "user.restored"):
        assert action in audit_html
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_cli.py tests/test_phase1_flow.py -q`
Expected: FAIL — `No such command 'init-db'`.

- [ ] **Step 3: Add the config key**

In `app/config.py` `Config` class, after `REPORT_TEMPLATE_PATH`:

```python
    REPORT_TEMPLATE_SOURCE: Path = BASE_DIR / "testreport.numbers"
```

- [ ] **Step 4: Write `app/cli.py`**

```python
"""Operational commands: flask init-db / create-user / make-report-template."""

from __future__ import annotations

import shutil
from pathlib import Path

import click
from flask import Flask, current_app

from app.extensions import db
from app.models import Group, User
from app.services.audit import record
from app.services.groups import GroupError, create_group
from app.services.users import UserError, create_user
from app.utils.labels import DEFAULT_PASSWORD, ROLE_LABELS, Role


def _report_template(source: Path, dest: Path) -> None:
    """Copy the report template and strip every data row, keeping the header."""
    from numbers_parser import Document  # imported lazily: heavy dependency

    if not source.exists():
        raise click.ClickException(f"Report template source not found: {source}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    document = Document(str(dest))
    table = document.sheets[0].tables[0]
    data_rows = table.num_rows - table.num_header_rows
    if data_rows > 0:
        table.delete_row(num_rows=data_rows, start_row=table.num_header_rows)
    document.save(str(dest))


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    @click.option("--admin-id", default="0000", show_default=True)
    @click.option("--admin-name", default="Admin", show_default=True)
    @click.option("--password", default=DEFAULT_PASSWORD, show_default=True, help="Initial admin password.")
    @click.option("--skip-report-template", is_flag=True, help="Do not generate the report template.")
    def init_db(admin_id: str, admin_name: str, password: str, skip_report_template: bool) -> None:
        """Bootstrap the database: create the first admin and the report template."""
        try:
            db.session.execute(db.select(User).limit(1))
        except Exception as exc:  # noqa: BLE001 - any driver error means "not migrated"
            raise click.ClickException(
                "Database tables are missing. Run `flask --app run.py db upgrade` first."
            ) from exc

        existing = db.session.execute(
            db.select(User).where(User.employee_id == admin_id, User.deleted_at.is_(None))
        ).scalars().first()
        if existing is not None:
            click.echo(f"Admin {admin_id} already exists — nothing to do.")
        else:
            admin = User(employee_id=admin_id, name_en=admin_name, role=Role.ADMIN)
            admin.set_password(password)
            admin.must_change_password = True
            db.session.add(admin)
            db.session.flush()
            record("user.created", entity_type="user", entity_id=admin.id,
                   detail={"employee_id": admin_id, "role": Role.ADMIN, "via": "init-db"})
            db.session.commit()
            click.echo(f"Admin account created: {admin_id} / {password} (must change at first login).")

        if not skip_report_template:
            dest = Path(current_app.config["REPORT_TEMPLATE_PATH"])
            source = Path(current_app.config["REPORT_TEMPLATE_SOURCE"])
            if dest.exists():
                click.echo(f"Report template already exists: {dest}")
            else:
                _report_template(source, dest)
                click.echo(f"Report template written: {dest}")

    @app.cli.command("create-user")
    @click.option("--employee-id", required=True)
    @click.option("--name", required=True, help="English name.")
    @click.option("--role", required=True, type=click.Choice(Role.ALL))
    @click.option("--group", "group_name", default=None, help="Group name (required for member/dri).")
    @click.option("--password", default=DEFAULT_PASSWORD, show_default=True)
    def create_user_command(employee_id: str, name: str, role: str, group_name: str | None, password: str) -> None:
        """Create a user account from the command line."""
        group_id = None
        if group_name:
            group = db.session.execute(db.select(Group).where(Group.name == group_name)).scalars().first()
            if group is None:
                raise click.ClickException(f"Group not found: {group_name}")
            group_id = group.id
        try:
            user = create_user(employee_id=employee_id, name_en=name, role=role, group_id=group_id)
        except UserError as exc:
            raise click.ClickException(str(exc)) from exc
        if password != DEFAULT_PASSWORD:
            user.set_password(password)
        db.session.commit()
        click.echo(f"Created {user.name_en} ({user.employee_id}) as {ROLE_LABELS[user.role]} "
                   f"with password {password}.")

    @app.cli.command("make-report-template")
    @click.option("--source", "source_path", default=None, type=click.Path(path_type=Path))
    @click.option("--dest", "dest_path", default=None, type=click.Path(path_type=Path))
    @click.option("--force", is_flag=True, help="Overwrite an existing template.")
    def make_report_template(source_path: Path | None, dest_path: Path | None, force: bool) -> None:
        """Generate the header-only .numbers template used by the report exporter."""
        source = Path(source_path or current_app.config["REPORT_TEMPLATE_SOURCE"])
        dest = Path(dest_path or current_app.config["REPORT_TEMPLATE_PATH"])
        if dest.exists() and not force:
            click.echo(f"Template already exists: {dest} (use --force to overwrite)")
            return
        _report_template(source, dest)
        click.echo(f"Wrote header-only report template: {dest}")
```

- [ ] **Step 5: Register the CLI in `app/__init__.py`**

Add inside `create_app`, after `register_auth_hooks(app)`:

```python
    from .cli import register_cli

    register_cli(app)
```

- [ ] **Step 6: Write `README.md`**

````markdown
# Test Management System (TMS)

Internal test-task management for macOS. Flask 3 + Bootstrap 5 + SQLite.

## Requirements

- Python 3.13 (a local virtualenv is expected at `.venv`)
- No internet access needed at runtime: Bootstrap CSS/JS and the icon font are vendored in `static/`

## Setup

```bash
cd /Users/taylor/Desktop/study_demo
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app run.py db upgrade     # create/upgrade the schema
.venv/bin/flask --app run.py init-db        # create admin 0000/0000 + assets/report_template.numbers
.venv/bin/flask --app run.py run --port 5001
```

Open http://127.0.0.1:5001 and log in with employee ID `0000` and password `0000`.
You will be asked to set a new password and a security question on first login.

For LAN access use `--host 0.0.0.0` and allow the port in macOS System Settings → Network → Firewall.

## Roles

| Role | Can do |
|---|---|
| Admin | Manage test groups, assign DRIs, create/edit/deactivate users, read the audit log |
| DRI | Manage group members, create tasks, import cases, assign work, dashboard, export reports (Phases 2–4) |
| Member | View and execute their own test cases (Phases 2–3) |

## Tests

```bash
.venv/bin/pytest -q
```

## Operations

```bash
.venv/bin/flask --app run.py create-user --employee-id 1001 --name Loren --role member --group Docking
.venv/bin/flask --app run.py make-report-template --force
```

Data lives in `instance/app.db`; avatars in `uploads/avatars/`. Back up both (a snapshot script arrives in Phase 4).

## Phase status

- **Phase 1 (this repository state)**: authentication, profile, admin group/user management, audit log
- Phase 2: Excel/CSV import, tasks, tags, assignment
- Phase 3: case execution, DRI dashboard, history
- Phase 4: report export (.numbers/.xlsx/.csv), backups, polish
````

- [ ] **Step 7: Run the full suite**

Run: `.venv/bin/pytest -q`
Expected: PASS — the whole suite is green (no failures, no errors). Record the final count in the task log.

- [ ] **Step 8: Manual smoke check (no browser automation available)**

```bash
.venv/bin/flask --app run.py db upgrade
.venv/bin/flask --app run.py init-db
.venv/bin/flask --app run.py run --port 5001
```

Then in a browser: log in as `0000`/`0000` → complete the forced change → create a group → create a member → assign the member as DRI → log out → log in as the new DRI → verify the navbar shows `Welcome, <name>` with a circular avatar placeholder, the member home is blank, and `/profile` allows an avatar upload. Stop the server with Ctrl-C.

- [ ] **Step 9: Commit**

```bash
git add app README.md tests
git commit -m "feat: add bootstrap CLI, report template generation and Phase 1 end-to-end test"
```

---

## Definition of Done — Phase 1

All of the following must be true before Phase 2 starts:

1. `.venv/bin/pytest -q` is green with no skips and no `xfail`.
2. `.venv/bin/flask --app run.py db upgrade` succeeds on a fresh clone (delete `instance/app.db` first) and `.venv/bin/flask --app run.py init-db` is idempotent.
3. `assets/report_template.numbers` exists, opens in Numbers, and contains **exactly one header row** with the 10 template column names.
4. Every route in `NAV_BY_ROLE` that is registered returns a non-404 response for its intended role and 403 for the others (covered by `tests/test_shell.py` and `tests/test_rbac.py`).
5. No template contains an absolute `http://` or `https://` asset reference.
6. No user-visible string is in Chinese (grep `app/templates` and `app/forms` for CJK characters — only code comments may be Chinese).
7. `git log --oneline` shows one commit per task, each with a Conventional Commit subject.

## Deferred to later plans (do not implement here)

| Item | Spec section | Plan |
|---|---|---|
| Excel/CSV import, preview, column mapping | §M4 | Phase 2 |
| Task CRUD, tags, due dates, DRI home grouped by tag | §M5 | Phase 2 |
| Auto/manual assignment (LPT) and the assign page | §M6 | Phase 2 |
| DRI member management (`/dri/members`, unassigned pool UI) | §M11 | Phase 2 (needs member workload columns) |
| Case execution, autosave, progress | §M7 | Phase 3 |
| Dashboard, member drill-down, history | §M8 | Phase 3 |
| Report export (.numbers/.xlsx/.csv) and `/dri/reports` | §M9 | Phase 4 |
| Bulk CSV user import (optional extra in §M2) | §M2 | Phase 2 (only if needed) |
| Backup script, waitress + launchd, AI assignment, attachments | §7, §9 | Phase 4/5 |
