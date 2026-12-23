import pytest

from app.extensions import db
from app.models import Assignment, Group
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


def test_create_user_uses_default_password(admin, make_group, db_session):
    group = make_group(name="A")
    db_session.commit()
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER,
                       group_id=group.id, actor=admin)
    db_session.commit()
    assert user.check_password("0000")
    assert user.must_change_password is True
    assert user.token_version == 0
    assert user.is_active is True


def test_create_user_rejects_duplicate_employee_id(admin, make_group, db_session):
    group = make_group(name="A")
    db_session.commit()
    create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER, group_id=group.id, actor=admin)
    db_session.commit()
    with pytest.raises(UserError) as excinfo:
        create_user(employee_id="1001", name_en="Other", role=Role.MEMBER, group_id=group.id, actor=admin)
    assert "already exists" in str(excinfo.value)


def test_create_user_validates_fields(admin, make_group, db_session):
    group = make_group(name="A")
    db_session.commit()
    with pytest.raises(UserError):
        create_user(employee_id="  ", name_en="Loren", role=Role.MEMBER, group_id=group.id, actor=admin)
    with pytest.raises(UserError):
        create_user(employee_id="1002", name_en="", role=Role.MEMBER, group_id=group.id, actor=admin)
    with pytest.raises(UserError):
        create_user(employee_id="1003", name_en="Loren", role="manager", group_id=group.id, actor=admin)


def test_create_user_requires_group_for_member_and_dri(admin, db_session):
    with pytest.raises(UserError) as excinfo:
        create_user(employee_id="1004", name_en="Loren", role=Role.MEMBER, group_id=None, actor=admin)
    assert "group" in str(excinfo.value).lower()
    user = create_user(employee_id="1005", name_en="Root", role=Role.ADMIN, group_id=None, actor=admin)
    db_session.commit()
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
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER,
                       group_id=group_a.id, actor=admin)
    db_session.commit()

    update_user(user, name_en="Loren Zhang", role=Role.DRI, group_id=group_b.id, actor=admin)
    db_session.commit()
    assert user.name_en == "Loren Zhang"
    assert user.role == Role.DRI
    assert user.group_id == group_b.id
    assert user.token_version == 1  # role change invalidates sessions


def test_update_user_can_clear_group(admin, make_group, db_session):
    group = make_group(name="A")
    user = create_user(employee_id="1001", name_en="Loren", role=Role.MEMBER,
                       group_id=group.id, actor=admin)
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
    moved = db.session.execute(
        db.select(Assignment).where(Assignment.task_id == task.id, Assignment.assignee_id == peer.id)
    ).scalars().all()
    assert len(moved) == 2
    # The soft-deleted member keeps its group link, so the surviving peer is still
    # offered as a reassignment target for any future cleanup.
    assert [u.id for u in reassign_candidates(member)] == [peer.id]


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
