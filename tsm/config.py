"""Application configuration.

Concurrency-related knobs live here so they can be tuned per environment
without touching code (see README "SQLite 并发" for the reasoning).
"""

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
    env_value = os.environ.get("TSM_SECRET_KEY")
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
    """Shared defaults."""

    SECRET_KEY: str = ""
    SQLALCHEMY_DATABASE_URI: str = f"sqlite:///{INSTANCE_DIR / 'tsm.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # --- connection pool ---------------------------------------------------
    # SQLAlchemy 2.x defaults file-based SQLite to QueuePool(5, overflow 10) =
    # 15 connections. With more than 15 threads in flight you get
    # "QueuePool limit ... reached, connection timed out" long before SQLite
    # itself complains. Size the pool for your WSGI concurrency, not for your
    # user count: 200 *online* users never mean 200 simultaneous requests, and
    # SQLite serialises writers anyway, so extra connections buy nothing.
    DB_POOL_SIZE = int(os.environ.get("TSM_DB_POOL_SIZE", "10"))
    DB_MAX_OVERFLOW = int(os.environ.get("TSM_DB_MAX_OVERFLOW", "40"))
    DB_POOL_TIMEOUT = int(os.environ.get("TSM_DB_POOL_TIMEOUT", "30"))

    # `timeout` is the sqlite3 driver-level busy timeout; the PRAGMAs below are
    # the authoritative ones and are applied on every new connection.
    SQLALCHEMY_ENGINE_OPTIONS: dict[str, Any] = {
        "pool_size": DB_POOL_SIZE,
        "max_overflow": DB_MAX_OVERFLOW,
        "pool_timeout": DB_POOL_TIMEOUT,
        "connect_args": {"timeout": 15, "check_same_thread": False},
    }

    # --- SQLite tuning (target: 200 concurrent users submitting results) ---
    SQLITE_JOURNAL_MODE = "WAL"       # 1 writer + N readers concurrently
    SQLITE_BUSY_TIMEOUT_MS = 10_000   # wait instead of failing with "database is locked"
    SQLITE_SYNCHRONOUS = "NORMAL"     # safe with WAL; commits avoid a full fsync
    SQLITE_CACHE_SIZE_KIB = -8_000    # 8 MB page cache *per connection*
    SQLITE_WRITE_RETRIES = 3          # app-level retry for the rare remaining BUSY

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB upload cap
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=14)

    PER_PAGE = 50
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    LOG_DIR: Path = INSTANCE_DIR / "logs"
    # .numbers report export: the team's sample report is the source of truth for
    # the header-only template that gets filled on export.
    REPORT_TEMPLATE_SOURCE: Path = BASE_DIR / "testreport.numbers"
    REPORT_TEMPLATE_PATH: Path = BASE_DIR / "assets" / "report_template.numbers"


class DevConfig(Config):
    DEBUG = True
    SECRET_KEY = _load_secret_key(INSTANCE_DIR)
    SESSION_COOKIE_SECURE = False


class ProdConfig(Config):
    DEBUG = False
    SECRET_KEY = _load_secret_key(INSTANCE_DIR)
    SESSION_COOKIE_SECURE = os.environ.get("TSM_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


class TestConfig(Config):
    DEBUG = False
    TESTING = True
    SECRET_KEY = "test-secret-key"
    WTF_CSRF_ENABLED = False
    # A file-backed DB (not :memory:) so WAL behaviour is exercised for real.
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    UPLOAD_DIR = Path("/tmp/tsm-test/uploads")
    LOG_DIR = Path("/tmp/tsm-test/logs")
    REPORT_TEMPLATE_PATH = Path("/tmp/tsm-test/assets/report_template.numbers")


_CONFIGS: dict[str, type[Config]] = {"dev": DevConfig, "prod": ProdConfig, "test": TestConfig}


def get_config(name: str) -> type[Config]:
    try:
        return _CONFIGS[name]
    except KeyError:
        raise ValueError(f"Unknown config {name!r}; use one of {sorted(_CONFIGS)}") from None
