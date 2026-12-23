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
