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
    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def db_session(app):
    from app.extensions import db

    yield db.session


@pytest.fixture()
def client(app):
    return app.test_client()
