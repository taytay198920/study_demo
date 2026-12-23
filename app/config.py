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
    REPORT_TEMPLATE_SOURCE: Path = BASE_DIR / "testreport.numbers"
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
