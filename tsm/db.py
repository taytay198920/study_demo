"""Database layer: SQLAlchemy instance, SQLite PRAGMA wiring, write-retry helper.

Why this file exists
--------------------
SQLite allows exactly **one writer at a time**. With 200 users online that is
still fine, provided:

1. ``journal_mode=WAL``   -> readers never block the writer and vice versa.
2. ``busy_timeout``       -> a writer that loses the race *waits* (up to N ms)
                             instead of raising ``database is locked``.
3. ``synchronous=NORMAL`` -> WAL commits are cheap (no fsync per transaction),
                             which is what actually buys write throughput.
4. short transactions     -> hold the write lock for microseconds, not seconds.

All four are configured here / in config.py.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

from flask import Flask, current_app
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

db = SQLAlchemy()

T = TypeVar("T")

_PRAGMA_LISTENER_INSTALLED = False
BUSY_MESSAGES = ("database is locked", "database table is locked", "SQLITE_BUSY")


def _apply_pragmas(app: Flask, dbapi_connection: sqlite3.Connection) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA journal_mode={app.config['SQLITE_JOURNAL_MODE']}")
        cursor.execute(f"PRAGMA busy_timeout={int(app.config['SQLITE_BUSY_TIMEOUT_MS'])}")
        cursor.execute(f"PRAGMA synchronous={app.config['SQLITE_SYNCHRONOUS']}")
        cursor.execute(f"PRAGMA cache_size={int(app.config['SQLITE_CACHE_SIZE_KIB'])}")
        cursor.execute("PRAGMA temp_store=MEMORY")
    finally:
        cursor.close()


def init_db(app: Flask) -> None:
    """Attach SQLAlchemy and install the per-connection PRAGMA listener."""
    global _PRAGMA_LISTENER_INSTALLED
    db.init_app(app)

    if not _PRAGMA_LISTENER_INSTALLED:

        @event.listens_for(Engine, "connect")
        def _on_connect(dbapi_connection, _connection_record):  # noqa: ANN001
            if not isinstance(dbapi_connection, sqlite3.Connection):
                return
            # Connections opened outside a request/CLI context (e.g. a benchmark
            # worker thread) have no current_app; fall back to the factory app.
            try:
                target_app = current_app._get_current_object()  # type: ignore[attr-defined]
            except RuntimeError:
                target_app = app
            _apply_pragmas(target_app, dbapi_connection)

        _PRAGMA_LISTENER_INSTALLED = True


# --- in-process write serialisation ---------------------------------------
#
# SQLite has exactly one write lock, and its built-in busy handler backs off in
# coarse steps (1, 2, 5, 10, 15, 20, 25, 25, 25, 50, 50, 100 ms ...). When 200
# threads in one process all try to write at once, the lock is *released* while
# every waiter is asleep, so it sits idle and throughput collapses: measured
# 42 writes/s with a 4.7 s p50 at 200 concurrent submitters, versus 387 writes/s
# and 2 ms for a single submitter.
#
# Handing the write lock over through a Python mutex instead is immediate (no
# sleep granularity), so writers queue efficiently. `busy_timeout` stays as the
# safety net for *cross-process* contention (several gunicorn/waitress workers).
WRITE_LOCK = threading.Lock()
WRITE_LOCK_TIMEOUT_S = 30.0


class WriteLockTimeout(RuntimeError):
    """Could not enter the write section; the process is saturated."""


@contextmanager
def write_section() -> Iterator[None]:
    """Serialise short write transactions inside this process.

    Use for the hot path (single-row updates). Do NOT wrap long-running bulk
    work such as a 5000-row import: that would queue every other writer behind
    it. Bulk work relies on busy_timeout + `with_write_retry` instead.
    """
    if not WRITE_LOCK.acquire(timeout=WRITE_LOCK_TIMEOUT_S):
        raise WriteLockTimeout("write queue is saturated; retry shortly")
    try:
        yield
    finally:
        WRITE_LOCK.release()


def is_busy_error(exc: Exception) -> bool:
    return isinstance(exc, OperationalError) and any(m in str(exc) for m in BUSY_MESSAGES)


# Telemetry: how often the busy-retry path actually fires. Exposed on /healthz
# and in the benchmark report - a rising counter means write contention is being
# absorbed rather than eliminated.
RETRY_STATS = {"attempts": 0, "busy_retries": 0, "busy_failures": 0}
_RETRY_LOCK = threading.Lock()


def retry_stats() -> dict[str, int]:
    with _RETRY_LOCK:
        return dict(RETRY_STATS)


def _bump(key: str, amount: int = 1) -> None:
    with _RETRY_LOCK:
        RETRY_STATS[key] += amount


def with_write_retry(fn: Callable[..., T]) -> Callable[..., T]:
    """Retry a short write transaction when SQLite still reports BUSY.

    ``busy_timeout`` already absorbs almost every conflict; this is the belt and
    braces layer for the rare case where a long transaction (e.g. a bulk import)
    holds the write lock longer than the timeout.
    """

    def wrapper(*args, **kwargs) -> T:
        attempts = int(current_app.config.get("SQLITE_WRITE_RETRIES", 3))
        delay = 0.05
        for attempt in range(1, attempts + 1):
            _bump("attempts")
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                db.session.rollback()
                if not is_busy_error(exc):
                    raise
                if attempt == attempts:
                    _bump("busy_failures")
                    raise
                _bump("busy_retries")
                time.sleep(delay)
                delay *= 2
        raise AssertionError("unreachable")  # pragma: no cover

    return wrapper


def sqlite_status() -> dict[str, object]:
    """Live PRAGMA snapshot, used by /healthz and the concurrency tests."""
    def scalar(sql: str):
        return db.session.execute(text(sql)).scalar()

    return {
        "journal_mode": scalar("PRAGMA journal_mode"),
        "busy_timeout": scalar("PRAGMA busy_timeout"),
        "synchronous": scalar("PRAGMA synchronous"),
        "foreign_keys": scalar("PRAGMA foreign_keys"),
        "sqlite_version": sqlite3.sqlite_version,
    }
