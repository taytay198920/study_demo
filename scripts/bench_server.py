#!/usr/bin/env python3
"""Serve an existing benchmark database in a *separate process*.

Running the load generator and the WSGI server in one Python process means 400+
threads fighting over a single GIL, which measures the benchmark harness rather
than the application. `bench_concurrency.py --mode http` starts this script as a
subprocess and only generates load in the parent.

    .venv/bin/python scripts/bench_server.py --db /tmp/x.db --port 5099
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TSM_PBKDF2_ITERATIONS", "1000")


import json
import threading
import time

_STATS_LOCK = threading.Lock()
_HANDLER_MS: list[float] = []
_PROBES: dict[str, list[float]] = {
    "dbread": [], "dbwrite": [], "submit": [],
    "user": [], "sel": [], "sum": [], "w": [], "selw": [],
    "s1_user": [], "s2_pick": [], "s3_submit": [], "s4_summary": [],
}


def _record_probe(name: str, started: float) -> None:
    elapsed = (time.perf_counter() - started) * 1000
    with _STATS_LOCK:
        _PROBES[name].append(elapsed)


def _plain(start_response, body: bytes):
    start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", str(len(body)))])
    return [body]


def _instrument(app):
    """WSGI middleware: time the application handler for every request.

    Client-side latency includes queueing, socket wake-ups and the load
    generator's own GIL. This separates "the app was slow" from "the harness
    was slow". Exposed at GET /__bench_stats.
    """

    def wrapped(environ, start_response):
        path = environ.get("PATH_INFO", "")

        # --- layered probes: isolate WSGI / connection / read / write costs ---
        if path == "/__noop":
            return _plain(start_response, b"ok")
        if path == "/__dbread":
            from sqlalchemy import text

            from tsm.db import db

            started = time.perf_counter()
            with app.app_context():
                db.session.execute(text("SELECT 1")).scalar_one()
            _record_probe("dbread", started)
            return _plain(start_response, b"1")
        if path == "/__dbwrite":
            from sqlalchemy import text

            from tsm.db import db, write_section

            started = time.perf_counter()
            with app.app_context():
                with write_section():
                    db.session.execute(text("UPDATE plan_items SET updated_at=updated_at WHERE id=1"))
                    db.session.commit()
            _record_probe("dbwrite", started)
            return _plain(start_response, b"1")
        if path == "/__submit":
            # The exact DB work of POST /api/items/<id>/result (auth read,
            # version read, single-row update, commit, summary aggregate) but
            # without Flask-Login / CSRF / JSON, to tell the two apart.
            from sqlalchemy import select

            from tsm.db import db
            from tsm.models import PlanItem, User
            from tsm.services import stats
            from tsm.views.execute import _submit

            started = time.perf_counter()
            marks = {}
            with app.app_context():
                t = time.perf_counter()
                actor = db.session.get(User, 2)
                marks["s1_user"] = t
                t = time.perf_counter()
                item_id = db.session.execute(
                    select(PlanItem.id).where(PlanItem.assignee_id == actor.id).limit(1)
                ).scalar_one()
                marks["s2_pick"] = t
                t = time.perf_counter()
                _submit(actor, item_id, "pass", None, None, "127.0.0.1")
                marks["s3_submit"] = t
                t = time.perf_counter()
                stats.my_summary(actor.id)
                marks["s4_summary"] = t
            _record_probe("submit", started)
            prev = started
            for name in ("s1_user", "s2_pick", "s3_submit", "s4_summary"):
                _record_probe(name, marks[name])
            return _plain(start_response, b"ok")
        if path.startswith("/__p_"):
            # per-operation probes: which statement actually collapses?
            from sqlalchemy import select, text

            from tsm.db import db, write_section
            from tsm.models import PlanItem, TestPlan, User
            from tsm.services import stats

            which = path.rsplit("_", 1)[-1]
            started = time.perf_counter()
            with app.app_context():
                if which == "user":
                    db.session.get(User, 2)
                elif which == "sel":
                    db.session.execute(
                        select(
                            PlanItem.id, PlanItem.assignee_id, PlanItem.version,
                            PlanItem.plan_id, TestPlan.group_id, TestPlan.status,
                        )
                        .join(TestPlan, TestPlan.id == PlanItem.plan_id)
                        .where(PlanItem.id == 3)
                    ).first()
                elif which == "sum":
                    stats.my_summary(2)
                elif which == "w":
                    with write_section():
                        db.session.execute(
                            text("UPDATE plan_items SET version=version+1 WHERE id=3")
                        )
                        db.session.commit()
                elif which == "selw":
                    db.session.execute(select(PlanItem.id).where(PlanItem.id == 3)).first()
                    with write_section():
                        db.session.execute(text("UPDATE plan_items SET version=version+1 WHERE id=3"))
                        db.session.commit()
            _record_probe(which, started)
            return _plain(start_response, b"ok")
        if path == "/__probe_stats":
            from tsm.db import retry_stats, sqlite_status

            with _STATS_LOCK:
                snapshot = {k: sorted(v) for k, v in _PROBES.items()}
            probes = {
                name: {
                    "count": len(vals),
                    "p50_ms": round(vals[len(vals) // 2], 2) if vals else 0,
                    "p99_ms": round(vals[int(len(vals) * 0.99)], 2) if vals else 0,
                    "max_ms": round(vals[-1], 2) if vals else 0,
                }
                for name, vals in snapshot.items()
                if vals
            }
            with app.app_context():
                extra = {"write_retries": retry_stats(), "sqlite": sqlite_status()}
            body = json.dumps({"probes": probes, **extra}, indent=1).encode()
            start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
            return [body]

        if path == "/__bench_stats":
            with _STATS_LOCK:
                samples = sorted(_HANDLER_MS)
            payload = json.dumps(
                {
                    "count": len(samples),
                    "p50_ms": samples[len(samples) // 2] if samples else 0,
                    "p90_ms": samples[int(len(samples) * 0.90)] if samples else 0,
                    "p99_ms": samples[int(len(samples) * 0.99)] if samples else 0,
                    "max_ms": samples[-1] if samples else 0,
                    "sum_ms": sum(samples),
                }
            ).encode()
            start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(payload)))])
            return [payload]

        started = time.perf_counter()
        try:
            return app(environ, start_response)
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            with _STATS_LOCK:
                _HANDLER_MS.append(elapsed)

    return wrapped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--journal", default="WAL")
    parser.add_argument("--busy-timeout", type=int, default=10_000)
    parser.add_argument("--synchronous", default="NORMAL")
    parser.add_argument("--pool-size", type=int, default=10)
    parser.add_argument("--pool-overflow", type=int, default=220)
    parser.add_argument("--threads-hint", type=int, default=0, help="informational only")
    args = parser.parse_args()

    from werkzeug.serving import make_server

    from tsm import create_app

    app = create_app(
        "dev",
        overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{args.db}",
            "SQLITE_JOURNAL_MODE": args.journal,
            "SQLITE_BUSY_TIMEOUT_MS": args.busy_timeout,
            "SQLITE_SYNCHRONOUS": args.synchronous,
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "pool_size": args.pool_size,
                "max_overflow": args.pool_overflow,
                "pool_timeout": 30,
                "connect_args": {"timeout": max(args.busy_timeout / 1000, 1), "check_same_thread": False},
            },
            "DEBUG": False,
            "TESTING": False,
        },
    )
    logging.getLogger("werkzeug").setLevel(logging.CRITICAL)
    app.logger.setLevel(logging.CRITICAL)

    server = make_server(args.host, args.port, _instrument(app), threaded=True)
    server.request_queue_size = 4096
    server.socket.listen(4096)
    print(f"READY {server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        pass
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
