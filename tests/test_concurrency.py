"""SQLite under concurrent writers.

These tests are the automated guard for the "200 people submitting at once"
question. They run against a *file-backed* SQLite DB in WAL mode and drive the
real write path (`tsm.views.execute._submit`) from many threads at once.

Scale them up with:
    TSM_TEST_CONCURRENCY=200 .venv/bin/python -m pytest tests/test_concurrency.py -q -s
"""

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from tsm.db import db, sqlite_status
from tsm.models import PlanItem, TestCase, User
from tsm.security import hash_password
from tsm.services import plans as plan_service
from tsm.views.execute import Conflict_, _submit

USERS = int(os.environ.get("TSM_TEST_CONCURRENCY", "40"))
WRITES_PER_USER = int(os.environ.get("TSM_TEST_WRITES", "25"))


@pytest.fixture()
def crowd(app, seeded):
    """`USERS` engineers, each owning `WRITES_PER_USER` plan items."""
    group = seeded["group"]
    shared_hash = hash_password("tsm12345")
    people: list[int] = []
    for i in range(USERS):
        user = User(employee_id=f"C{i:04d}", name=f"Concurrent {i}", role="member", group_id=group.id)
        user.password_hash = shared_hash
        db.session.add(user)
        db.session.flush()
        people.append(user.id)

    cases = [
        TestCase(
            code=f"TC-C{n:06d}",
            unit="X123a:BIO",
            category="Hub",
            usb_port="USB-C #1",
            cable_dongle="/",
            steps=f"concurrency fixture case {n}",
            estimate_minutes=30.0,
            fingerprint=f"concurrency-{n}",
            source_file="fixture",
            created_by=None,
        )
        for n in range(USERS * WRITES_PER_USER)
    ]
    db.session.add_all(cases)
    db.session.flush()

    # Leads may record a result on any case of their own group, which is what the
    # row-contention tests need (a row has exactly one assignee).
    leads: list[int] = []
    for i in range(20):
        lead = User(employee_id=f"CL{i:03d}", name=f"Concurrent Lead {i}", role="lead", group_id=group.id)
        lead.password_hash = shared_hash
        db.session.add(lead)
        db.session.flush()
        leads.append(lead.id)

    plan = plan_service.create_plan(title="Concurrency round", group_id=group.id, created_by=None)
    plan_service.add_cases_to_plan(plan.id, [c.id for c in cases])
    items = db.session.query(PlanItem).filter(PlanItem.plan_id == plan.id).order_by(PlanItem.id).all()
    ownership: dict[int, list[int]] = {}
    for idx, item in enumerate(items):
        owner = people[idx % len(people)]
        item.assignee_id = owner
        ownership.setdefault(owner, []).append(item.id)
    db.session.commit()
    return {
        "plan_id": plan.id,
        "people": people,
        "leads": leads,
        "ownership": ownership,
        "item_ids": [i.id for i in items],
    }


def test_wal_is_active(app, crowd):
    assert sqlite_status()["journal_mode"] == "wal"


def test_many_concurrent_writers_never_hit_database_locked(app, crowd, capsys):
    """`USERS` threads x `WRITES_PER_USER` writes, each on its own rows."""
    errors: list[str] = []
    writes_done: list[int] = []
    lock = threading.Lock()
    barrier = threading.Barrier(USERS)

    def worker(user_id: int, item_ids: list[int]) -> None:
        try:
            with app.app_context():
                actor = db.session.get(User, user_id)
                barrier.wait(timeout=30)  # release everybody at the same instant
                for n, item_id in enumerate(item_ids):
                    result = "pass" if n % 4 else "fail"
                    notes = None if result == "pass" else f"failure {n}"
                    _submit(actor, item_id, result, notes, None, "127.0.0.1")
                with lock:
                    writes_done.append(len(item_ids))
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"{type(exc).__name__}: {exc}")

    started = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(uid, ids)) for uid, ids in crowd["ownership"].items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=180)
    elapsed = time.perf_counter() - started

    assert not errors, errors[:5]
    total_writes = sum(writes_done)
    assert total_writes == USERS * WRITES_PER_USER

    with app.app_context():
        executed = db.session.execute(
            select(func.count(PlanItem.id)).where(
                PlanItem.plan_id == crowd["plan_id"], PlanItem.result.isnot(None)
            )
        ).scalar_one()
        max_version = db.session.execute(
            select(func.max(PlanItem.version)).where(PlanItem.plan_id == crowd["plan_id"])
        ).scalar_one()

    assert executed == total_writes
    assert max_version == 1  # exactly one write per row, no lost updates

    with capsys.disabled():
        print(
            f"\n  {USERS} concurrent writers x {WRITES_PER_USER} writes = {total_writes} writes "
            f"in {elapsed:.2f}s -> {total_writes / elapsed:.0f} writes/s, 0 lock errors"
        )


def test_concurrent_writes_to_one_row_are_serialised(app, crowd):
    """20 threads, one row, no version check: every write lands, versions add up."""
    from tsm.models import User as _U

    item_id = crowd["item_ids"][0]
    contenders = crowd["leads"]
    errors: list[str] = []
    ok: list[int] = []
    lock = threading.Lock()

    def worker(user_id: int) -> None:
        try:
            with app.app_context():
                actor = db.session.get(_U, user_id)
                _submit(actor, item_id, "pass", None, None, "127.0.0.1")
                with lock:
                    ok.append(user_id)
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in contenders]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    assert not errors, errors[:5]
    assert len(ok) == len(contenders)
    with app.app_context():
        item = db.session.get(PlanItem, item_id)
        assert item.result == "pass"
        assert item.version == len(contenders)


def test_optimistic_lock_rejects_the_losers(app, crowd):
    """Same row, same expected version, 12 threads: exactly one wins."""
    item_id = crowd["item_ids"][1]
    contenders = crowd["leads"][:12]
    with app.app_context():
        starting_version = db.session.get(PlanItem, item_id).version

    wins: list[int] = []
    conflicts: list[int] = []
    other: list[str] = []
    lock = threading.Lock()

    def worker(user_id: int) -> None:
        from tsm.models import User as _U

        try:
            with app.app_context():
                actor = db.session.get(_U, user_id)
                _submit(actor, item_id, "pass", None, starting_version, "127.0.0.1")
                with lock:
                    wins.append(user_id)
        except Conflict_:
            with lock:
                conflicts.append(user_id)
        except Exception as exc:  # noqa: BLE001
            with lock:
                other.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in contenders]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)

    assert not other, other[:5]
    assert len(wins) == 1
    assert len(conflicts) == len(contenders) - 1
    with app.app_context():
        assert db.session.get(PlanItem, item_id).version == starting_version + 1


def test_readers_are_not_blocked_by_writers(app, crowd, capsys):
    """WAL: dashboards keep answering while 40 engineers write."""
    from tsm.services import stats

    errors: list[str] = []
    reads: list[float] = []
    lock = threading.Lock()
    stop = threading.Event()

    def reader() -> None:
        try:
            with app.app_context():
                while not stop.is_set():
                    started = time.perf_counter()
                    stats.plan_summary(crowd["plan_id"])
                    stats.member_rows(crowd["plan_id"])
                    with lock:
                        reads.append((time.perf_counter() - started) * 1000)
                    time.sleep(0.002)
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"reader {type(exc).__name__}: {exc}")

    def writer(user_id: int, item_ids: list[int]) -> None:
        try:
            with app.app_context():
                actor = db.session.get(User, user_id)
                for n, item_id in enumerate(item_ids):
                    _submit(actor, item_id, "pass", None, None, "127.0.0.1")
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(f"writer {type(exc).__name__}: {exc}")

    readers = [threading.Thread(target=reader, daemon=True) for _ in range(4)]
    for t in readers:
        t.start()
    writers = [
        threading.Thread(target=writer, args=(uid, ids)) for uid, ids in list(crowd["ownership"].items())
    ]
    started = time.perf_counter()
    for t in writers:
        t.start()
    for t in writers:
        t.join(timeout=180)
    elapsed = time.perf_counter() - started
    stop.set()
    for t in readers:
        t.join(timeout=10)

    assert not errors, errors[:5]
    assert len(reads) > 50
    reads.sort()
    with capsys.disabled():
        print(
            f"\n  {len(reads)} dashboard reads during {elapsed:.2f}s of writes; "
            f"read p99 = {reads[int(len(reads) * 0.99)]:.1f} ms"
        )
