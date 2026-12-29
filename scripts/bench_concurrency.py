#!/usr/bin/env python3
"""Concurrency benchmark: can SQLite take 200 users submitting results at once?

Two modes
---------
* ``--mode http``  end-to-end through the real Flask app (login -> JSON result
  submit), served by a threaded werkzeug server. This is the honest number.
* ``--mode db``    raw sqlite3 writers against the same schema, isolating the
  database from the web layer.

Scenarios
---------
``--compare`` runs the naive configuration (rollback journal, no busy timeout,
synchronous=FULL) next to the configured one (WAL, busy_timeout, NORMAL) with an
identical workload so the difference is measurable, not theoretical.

    .venv/bin/python scripts/bench_concurrency.py --mode http --users 200 --writes 20
    .venv/bin/python scripts/bench_concurrency.py --mode db --users 200 --writes 50 --compare
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import re
import statistics
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

def raise_fd_limit(target: int = 8192) -> int:
    """macOS defaults to 256 open files per process.

    200 client sockets + 200 accepted server sockets + one SQLite connection per
    in-flight request (WAL uses ~3 fds each) blows straight through that, and the
    symptom is `ConnectionResetError(54)` - which looks like a database problem
    but is not. Raise it before benchmarking.
    """
    import resource

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    wanted = min(target, hard) if hard != resource.RLIM_INFINITY else target
    if wanted > soft:
        resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard))
    return resource.getrlimit(resource.RLIMIT_NOFILE)[0]


# Seeded bench accounts use 1000 pbkdf2 iterations instead of werkzeug's 600k.
# Login happens once per user during warm-up and is excluded from the timings;
# leaving it at production strength would make a 200-user warm-up take minutes.
os.environ.setdefault("TSM_PBKDF2_ITERATIONS", "1000")

CSRF_RE = re.compile(r'window\.TSM_CSRF\s*=\s*"([^"]*)"')


@dataclass
class Scenario:
    name: str
    journal: str
    busy_timeout: int
    synchronous: str


NAIVE = Scenario("naive (journal=DELETE, busy_timeout=0, synchronous=FULL)", "DELETE", 0, "FULL")
TUNED = Scenario("configured (journal=WAL, busy_timeout=10000, synchronous=NORMAL)", "WAL", 10_000, "NORMAL")


@dataclass
class Report:
    scenario: str
    mode: str
    users: int
    writes_per_user: int
    ok: int = 0
    failed: int = 0
    status_codes: dict[int, int] = field(default_factory=dict)
    latencies_ms: list[float] = field(default_factory=list)
    queue_ms: list[float] = field(default_factory=list)
    server_handler: dict = field(default_factory=dict)
    wall_s: float = 0.0
    lock_errors: int = 0
    in_flight: int = 0
    failure_samples: dict = field(default_factory=dict)
    server_exceptions: list[str] = field(default_factory=list)
    conflicts: int = 0
    note: str = ""

    def percentile(self, pct: float) -> float:
        if not self.latencies_ms:
            return 0.0
        ordered = sorted(self.latencies_ms)
        idx = min(len(ordered) - 1, max(0, int(round(pct / 100 * (len(ordered) - 1)))))
        return ordered[idx]

    @property
    def throughput(self) -> float:
        return self.ok / self.wall_s if self.wall_s else 0.0

    def render(self) -> str:
        total = self.ok + self.failed
        lines = [
            f"── {self.scenario}",
            f"   mode               : {self.mode}   users: {self.users}   writes/user: {self.writes_per_user}   in-flight: {self.in_flight or 'unbounded'}",
            f"   requests           : {total}   ok: {self.ok}   failed: {self.failed}",
            f"   wall time          : {self.wall_s:.2f} s",
            f"   write throughput   : {self.throughput:.0f} writes/s",
            f"   latency p50/p90/p99: {self.percentile(50):.0f} / {self.percentile(90):.0f} / {self.percentile(99):.0f} ms",
            f"   latency max        : {max(self.latencies_ms) if self.latencies_ms else 0:.0f} ms",
            f"   status codes       : {dict(sorted(self.status_codes.items()))}",
            f"   'database is locked': {self.lock_errors}",
            f"   version conflicts   : {self.conflicts}",
        ]
        if self.server_handler:
            sh = self.server_handler
            if "count" in sh:
                lines.append(
                    f"   server handler     : p50 {sh['p50_ms']:.1f} ms / p99 {sh['p99_ms']:.1f} ms / max {sh['max_ms']:.1f} ms "
                    f"over {sh['count']} requests ({sh['sum_ms'] / 1000:.1f} s of app CPU+IO)"
                )
            else:
                lines.append(f"   server handler     : {sh}")
        if self.queue_ms:
            q = sorted(self.queue_ms)
            lines.append(
                f"   queue wait p50/p99 : {q[len(q) // 2]:.0f} / {q[int(len(q) * 0.99)]:.0f} ms "
                f"(waiting for a free worker slot)"
            )
        if self.server_exceptions:
            uniq = sorted(set(self.server_exceptions))[:5]
            lines.append(f"   server exceptions  : {len(self.server_exceptions)} (e.g. {uniq[0][:110]})")
        for code, sample in sorted(self.failure_samples.items()):
            lines.append(f"   first HTTP {code}      : {sample}")
        if self.note:
            lines.append(f"   note               : {self.note}")
        return "\n".join(lines)


# --- environment ------------------------------------------------------------


def build_app(db_path: Path, scenario: Scenario, args):
    from tsm import create_app

    app = create_app(
        "dev",
        overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "pool_size": args.pool_size,
                "max_overflow": args.pool_overflow,
                "pool_timeout": 30,
                "connect_args": {"timeout": max(scenario.busy_timeout / 1000, 1), "check_same_thread": False},
            },
            "SQLITE_JOURNAL_MODE": scenario.journal,
            "SQLITE_BUSY_TIMEOUT_MS": scenario.busy_timeout,
            "SQLITE_SYNCHRONOUS": scenario.synchronous,
            "TESTING": False,
            "DEBUG": False,
        },
    )
    return app


def seed_db(app, users: int, writes_per_user: int, group_size: int = 1) -> dict:
    """Create `users` engineers, one plan, and `users * writes_per_user` items."""
    from tsm.db import db
    from tsm.models import Group, PlanItem, TestCase, TestPlan, User
    from tsm.security import DEFAULT_PASSWORD, ROLE_LEAD, ROLE_MEMBER, hash_password
    from tsm.services import plans as plan_service

    rng = random.Random(7)
    with app.app_context():
        db.create_all()
        group = Group(name="Bench Group", description=None)
        db.session.add(group)
        db.session.flush()

        shared_hash = hash_password(DEFAULT_PASSWORD)
        lead = User(employee_id="benchlead", name="Bench Lead", role=ROLE_LEAD, group_id=group.id)
        lead.password_hash = shared_hash
        db.session.add(lead)
        db.session.flush()

        people: list[User] = []
        for i in range(1, users + 1):
            user = User(employee_id=f"B{i:04d}", name=f"Bench User {i:03d}", role=ROLE_MEMBER, group_id=group.id)
            user.password_hash = shared_hash
            db.session.add(user)
            people.append(user)
        db.session.flush()

        plan = plan_service.create_plan(title="Benchmark round", group_id=group.id, created_by=lead.id)
        cases = [
            TestCase(
                code=f"TC-{n:06d}",
                unit=f"X123a:BIO",
                category=rng.choice(["Docking Station", "Card Reader", "USB Hub", "External SSD"]),
                usb_port=rng.choice(["USB-C/TB #1", "USB-C #2", "USB-A #1"]),
                cable_dongle="/",
                steps=f"r{rng.randint(100000, 999999)}(bench case {n}) enumerate, hot-plug, throughput",
                estimate_minutes=float(rng.choice([15, 30, 45, 60, 99])),
                fingerprint=f"bench-{n}",
                source_file="bench",
                created_by=lead.id,
            )
            for n in range(1, users * writes_per_user + 1)
        ]
        db.session.add_all(cases)
        db.session.flush()
        plan_service.add_cases_to_plan(plan.id, [c.id for c in cases])

        # Each engineer owns a disjoint slice -> realistic (no artificial row
        # contention); use --shared to force contention instead.
        items = db.session.query(PlanItem).filter(PlanItem.plan_id == plan.id).order_by(PlanItem.id).all()
        ownership: dict[str, list[int]] = {}
        for idx, item in enumerate(items):
            owner = people[idx % len(people)]
            item.assignee_id = owner.id
            ownership.setdefault(owner.employee_id, []).append(item.id)
        db.session.commit()
        return {"plan_id": plan.id, "ownership": ownership, "item_count": len(items)}


# --- db mode ----------------------------------------------------------------


def run_db_mode(db_path: Path, scenario: Scenario, seeded: dict, writes_per_user: int, shared: bool, sync_start: bool = False) -> Report:
    import sqlite3

    report = Report(scenario.name, "db", len(seeded["ownership"]), writes_per_user)
    lock = threading.Lock()
    all_items = [iid for ids in seeded["ownership"].values() for iid in ids]

    # journal_mode is persistent in the file; set it once here instead of from
    # 200 racing connections (where the PRAGMA itself would contend for the lock).
    setup = sqlite3.connect(str(db_path), timeout=30, isolation_level=None)
    setup.execute(f"PRAGMA journal_mode={scenario.journal}")
    setup.close()

    ready = threading.Semaphore(0)
    go = threading.Event()

    def worker(employee_id: str, owned: list[int]) -> None:
        conn = sqlite3.connect(str(db_path), timeout=max(scenario.busy_timeout / 1000, 0.001), isolation_level=None)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={scenario.busy_timeout}")
        conn.execute(f"PRAGMA synchronous={scenario.synchronous}")
        rng = random.Random(hash(employee_id) & 0xFFFF)
        targets = all_items if shared else owned
        ready.release()
        if sync_start and not go.wait(timeout=300):
            conn.close()
            return
        for w in range(writes_per_user):
            item_id = targets[rng.randrange(len(targets))] if shared else owned[w % len(owned)]
            payload = ("pass", None) if w % 5 else ("fail", f"bench failure {w}")
            started = time.perf_counter()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "UPDATE plan_items SET result=?, notes=?, version=version+1, executed_at=?, updated_at=? WHERE id=?",
                    (payload[0], payload[1], time.strftime("%Y-%m-%d %H:%M:%S"), time.strftime("%Y-%m-%d %H:%M:%S"), item_id),
                )
                conn.execute("COMMIT")
                elapsed = (time.perf_counter() - started) * 1000
                with lock:
                    report.ok += 1
                    report.latencies_ms.append(elapsed)
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                elapsed = (time.perf_counter() - started) * 1000
                with lock:
                    report.failed += 1
                    report.latencies_ms.append(elapsed)
                    if "locked" in str(exc) or "busy" in str(exc):
                        report.lock_errors += 1
                    report.server_exceptions.append(f"sqlite3.OperationalError: {exc}")
        conn.close()

    threads = [threading.Thread(target=worker, args=(emp, ids)) for emp, ids in seeded["ownership"].items()]
    for t in threads:
        t.start()
    if sync_start:
        for _ in threads:
            if not ready.acquire(timeout=300):
                break
    started = time.perf_counter()
    go.set()
    for t in threads:
        t.join()
    report.wall_s = time.perf_counter() - started
    return report


# --- http mode --------------------------------------------------------------


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _start_server_subprocess(db_path: Path, scenario: Scenario, args, port: int):
    """Start scripts/bench_server.py so load generation and request handling do
    not share one GIL."""
    import subprocess

    proc = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve().parent / "bench_server.py"),
            "--db", str(db_path),
            "--port", str(port),
            "--journal", scenario.journal,
            "--busy-timeout", str(scenario.busy_timeout),
            "--synchronous", scenario.synchronous,
            "--pool-size", str(args.pool_size),
            "--pool-overflow", str(args.pool_overflow),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    line = proc.stdout.readline().strip() if proc.stdout else ""
    if not line.startswith("READY"):
        rest = proc.stdout.read() if proc.stdout else ""
        raise RuntimeError(f"benchmark server did not start: {line} {rest[:800]}")
    return proc


def run_http_mode(app, db_path: Path, scenario: Scenario, args, seeded: dict, writes_per_user: int, shared: bool, read_every: int, in_flight: int = 0) -> Report:
    import requests

    from tsm.db import db
    from tsm.models import PlanItem

    server_exceptions: list[str] = []
    port = _free_port()
    proc = _start_server_subprocess(db_path, scenario, args, port)
    base = f"http://127.0.0.1:{port}"

    all_items: list[int] = []
    with app.app_context():
        all_items = [iid for (iid,) in db.session.query(PlanItem.id).order_by(PlanItem.id).all()]

    report = Report(scenario.name, "http", len(seeded["ownership"]), writes_per_user)
    report.server_exceptions = server_exceptions
    lock = threading.Lock()
    n_workers = len(seeded["ownership"])
    ready = threading.Semaphore(0)   # each worker signals "warm-up done"
    start = threading.Event()        # released once, so all users fire together
    # in_flight > 0 emulates a bounded WSGI server (waitress --threads=N):
    # 200 users stay connected, only N requests are being served at once.
    gate = threading.Semaphore(in_flight) if in_flight else None

    def login(employee_id: str):
        session = requests.Session()
        session.trust_env = False  # ignore ambient proxies for loopback traffic
        page = session.get(f"{base}/login", timeout=60)
        token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text)
        csrf = token.group(1) if token else ""
        resp = session.post(
            f"{base}/login",
            data={"employee_id": employee_id, "password": "tsm12345", "csrf_token": csrf},
            allow_redirects=False,
            timeout=60,
        )
        page = session.get(f"{base}/my-work?state=all", timeout=60)
        match = CSRF_RE.search(page.text)
        return session, (match.group(1) if match else ""), resp.status_code

    def worker(employee_id: str, owned: list[int]) -> None:
        try:
            session, csrf, login_status = login(employee_id)
        except Exception as exc:  # noqa: BLE001
            with lock:
                report.failed += writes_per_user
                report.server_exceptions.append(f"login {type(exc).__name__}: {exc}")
            ready.release()
            return
        if login_status not in (200, 302):
            with lock:
                report.failed += writes_per_user
                report.note = f"login returned HTTP {login_status}"
            ready.release()
            return
        headers = {"Content-Type": "application/json", "X-CSRFToken": csrf, "X-Requested-With": "fetch"}
        versions = {iid: 0 for iid in owned}
        rng = random.Random(hash(employee_id) & 0xFFFF)
        ready.release()
        if not start.wait(timeout=300):
            return
        for w in range(writes_per_user):
            item_id = rng.choice(all_items) if shared else owned[w % len(owned)]
            result = "pass" if w % 5 else "fail"
            notes = None if result == "pass" else f"bench failure {w}"
            payload = {"result": result, "notes": notes, "version": versions.get(item_id, 0)}
            queued_at = time.perf_counter()
            if gate:
                gate.acquire()
            started = time.perf_counter()  # latency = server time, not queue time
            try:
                try:
                    resp = session.post(f"{base}/api/items/{item_id}/result", json=payload, headers=headers, timeout=120)
                finally:
                    if gate:
                        gate.release()
                elapsed = (time.perf_counter() - started) * 1000
                if gate:
                    with lock:
                        report.queue_ms.append((started - queued_at) * 1000)
                with lock:
                    report.status_codes[resp.status_code] = report.status_codes.get(resp.status_code, 0) + 1
                    report.latencies_ms.append(elapsed)
                    if resp.status_code == 200:
                        report.ok += 1
                        versions[item_id] = resp.json().get("version", versions.get(item_id, 0) + 1)
                    else:
                        report.failed += 1
                        if resp.status_code not in report.failure_samples:
                            report.failure_samples[resp.status_code] = (
                                f"server={resp.headers.get('Server')} len={len(resp.content)} "
                                f"body={resp.text[:180]!r}"
                            )
                        if resp.status_code == 409:
                            report.conflicts += 1
                        if "locked" in resp.text.lower():
                            report.lock_errors += 1
            except Exception as exc:  # noqa: BLE001
                elapsed = (time.perf_counter() - started) * 1000
                with lock:
                    report.failed += 1
                    report.latencies_ms.append(elapsed)
                    report.server_exceptions.append(f"client {type(exc).__name__}: {exc}")
            if read_every and (w + 1) % read_every == 0:
                session.get(f"{base}/my-work?state=all", timeout=120)

    threads = [threading.Thread(target=worker, args=(emp, ids)) for emp, ids in seeded["ownership"].items()]
    # Warm up in waves: macOS caps the listen backlog at kern.ipc.somaxconn
    # (128 by default), so 200 simultaneous handshakes get refused. Waves
    # establish keep-alive connections first; the measured phase then reuses
    # them, which is also how 200 real users behave once they are signed in.
    wave = 25
    print(f"  warming up {n_workers} sessions in waves of {wave}…", flush=True)
    for i in range(0, len(threads), wave):
        batch = threads[i : i + wave]
        for t in batch:
            t.start()
        for _ in batch:
            if not ready.acquire(timeout=300):
                print("  warning: a worker never finished warm-up", flush=True)
    started = time.perf_counter()
    start.set()
    for t in threads:
        t.join()
    report.wall_s = time.perf_counter() - started
    try:
        server_stats = requests.get(f"{base}/__bench_stats", timeout=30).json()
        report.server_handler = server_stats
    except Exception as exc:  # noqa: BLE001
        report.server_handler = {"error": str(exc)}
    report.lock_errors += sum(1 for e in server_exceptions if "locked" in e.lower())
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except Exception:  # noqa: BLE001
        proc.kill()
    return report


# --- driver -----------------------------------------------------------------


def run_scenario(scenario: Scenario, args) -> Report:
    tmpdir = Path(tempfile.mkdtemp(prefix="tsm-bench-"))
    db_path = tmpdir / "bench.db"
    app = build_app(db_path, scenario, args)

    print(f"\nseeding {args.users} users x {args.writes} writes …", flush=True)
    t0 = time.perf_counter()
    seeded = seed_db(app, args.users, args.writes)
    print(f"  seeded {seeded['item_count']} plan items in {time.perf_counter() - t0:.1f}s", flush=True)

    print(f"running {args.mode} benchmark …", flush=True)
    if args.mode == "db":
        report = run_db_mode(db_path, scenario, seeded, args.writes, args.shared, args.sync_start)
    else:
        report = run_http_mode(
            app, db_path, scenario, args, seeded, args.writes, args.shared, args.read_every, args.in_flight
        )
    report.users = args.users
    report.writes_per_user = args.writes
    report.in_flight = args.in_flight if args.mode == "http" else 0
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("http", "db"), default="http")
    parser.add_argument("--users", type=int, default=200, help="concurrent users (default 200)")
    parser.add_argument("--writes", type=int, default=20, help="result submissions per user (default 20)")
    parser.add_argument("--shared", action="store_true", help="all users write the same items (worst-case contention)")
    parser.add_argument("--read-every", type=int, default=0, help="in http mode, also load /my-work every N writes")
    parser.add_argument("--journal", default=None, help="override journal mode (WAL|DELETE)")
    parser.add_argument("--busy-timeout", type=int, default=None)
    parser.add_argument("--synchronous", default=None, help="OFF|NORMAL|FULL")
    parser.add_argument("--compare", action="store_true", help="run the naive config next to the tuned config")
    parser.add_argument("--pool-size", type=int, default=10, help="SQLAlchemy pool_size (http mode)")
    parser.add_argument("--pool-overflow", type=int, default=220, help="SQLAlchemy max_overflow (http mode)")
    parser.add_argument("--sync-start", action="store_true", help="db mode: release all writers at the same instant")
    parser.add_argument("--in-flight", type=int, default=0, help="cap simultaneous requests, 0 = unbounded (emulates waitress --threads=N)")
    args = parser.parse_args()

    fd_limit = raise_fd_limit()
    print(f"process fd limit: {fd_limit}", flush=True)

    scenarios = []
    if args.compare:
        scenarios = [NAIVE, TUNED]
    else:
        scenarios = [
            Scenario(
                "custom",
                args.journal or TUNED.journal,
                args.busy_timeout if args.busy_timeout is not None else TUNED.busy_timeout,
                args.synchronous or TUNED.synchronous,
            )
        ]

    reports = []
    for scenario in scenarios:
        reports.append(run_scenario(scenario, args))

    print("\n" + "=" * 78)
    print(f"TSM SQLite concurrency benchmark - {args.users} concurrent users")
    print("=" * 78)
    for report in reports:
        print(report.render())
        print()

    if len(reports) == 2:
        naive, tuned = reports
        print("── verdict")
        print(f"   naive  : {naive.ok}/{naive.ok + naive.failed} writes ok, {naive.lock_errors} lock errors, {naive.throughput:.0f} writes/s")
        print(f"   tuned  : {tuned.ok}/{tuned.ok + tuned.failed} writes ok, {tuned.lock_errors} lock errors, {tuned.throughput:.0f} writes/s")
        if naive.lock_errors and not tuned.lock_errors:
            print("   -> WAL + busy_timeout removes the lock errors entirely.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
