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


@pytest.fixture()
def db_session(app):
    from app.extensions import db

    yield db.session


@pytest.fixture()
def client(app):
    return app.test_client()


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
    """Task.created_by is NOT NULL, so every call must pass creator=."""
    from app.models import Task
    from app.utils.labels import TaskStatus

    def _make(group, creator, title="Round 1", status=TaskStatus.DRAFT, tags=None, due_date=None):
        task = Task(
            title=title,
            group_id=group.id,
            created_by=creator.id,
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
