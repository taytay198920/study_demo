import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Assignment, Tag, User
from app.utils.labels import CaseStatus, Role, TaskStatus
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
    assert assignment.result is None
    assert task.created_at <= now()


def test_user_display_helpers(make_user, make_group, db_session):
    group = make_group(name="Docking")
    user = make_user(employee_id="1001", name_en="Loren Zhang", group=group)
    db_session.commit()
    assert user.initials == "LZ"
    assert user.display_role == "Member"
    assert make_user(employee_id="solo", name_en="Cher").initials == "C"
    assert isinstance(user, User)
