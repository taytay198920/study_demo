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
