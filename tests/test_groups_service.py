import pytest

from app.extensions import db
from app.models import Group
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
    assert other_member.employee_id == "m2"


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
