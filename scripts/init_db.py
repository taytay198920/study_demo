#!/usr/bin/env python3
"""Create the schema and seed demo data.

    .venv/bin/python scripts/init_db.py --reset
    .venv/bin/python scripts/init_db.py --reset --users 200 --cases 5000
    .venv/bin/python scripts/init_db.py --csv testcases.csv --repeat 40

Default logins (password in brackets):
    admin    [admin12345]  system administrator
    lead01   [tsm12345]    test lead of the seeded group
    E0001... [tsm12345]    members
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tsm import create_app  # noqa: E402
from tsm.db import db  # noqa: E402
from tsm.models import Group, TestPlan, User  # noqa: E402
from tsm.security import DEFAULT_PASSWORD, ROLE_ADMIN, ROLE_LEAD, ROLE_MEMBER, hash_password  # noqa: E402
from tsm.services import assigner, importer  # noqa: E402
from tsm.services import plans as plan_service  # noqa: E402
from tsm.timeutil import local_today  # noqa: E402

UNITS = ["X123a:BIO", "X123a:FIO", "X123b:BIO", "X124a:BIO", "X125c:FIO"]
CATEGORIES = ["Docking Station", "Card Reader", "USB Hub", "External SSD", "Webcam", "Audio Dongle", "Keyboard/Mouse"]
PORTS = ["USB-C/TB #1", "USB-C/TB #2", "USB-C #1", "USB-C #2", "USB-A #1", "USB-A #2", "USB-A #3"]
CABLES = ["/", "A214", "C-1m", "C-2m", "A-to-C 1m", "TB4 cable"]


def _synthetic_rows(count: int, rng: random.Random) -> list[dict]:
    rows = []
    for i in range(count):
        unit = rng.choice(UNITS)
        category = rng.choice(CATEGORIES)
        port = rng.choice(PORTS)
        cable = rng.choice(CABLES)
        rows.append(
            {
                "unit": unit,
                "category": category,
                "usb_port": port,
                "cable_dongle": cable,
                "steps": (
                    f"r{rng.randint(100000, 999999)}({unit} <WGT Peri {port}><{category}>"
                    f"device #{i + 1} cable={cable}) - enumerate, hot-plug 20x, "
                    f"throughput check, sleep/resume, re-plug under load"
                ),
                "estimate_minutes": float(rng.choice([15, 20, 30, 45, 60, 81, 99, 120])),
            }
        )
    return rows


def seed(
    users: int,
    cases: int,
    csv_path: Path | None,
    repeat: int,
    plan_count: int,
    group_name: str,
    assign: bool,
    seed_value: int,
) -> None:
    rng = random.Random(seed_value)

    group = Group(name=group_name, description="Seeded group")
    db.session.add(group)
    db.session.flush()

    # One pbkdf2 hash reused for every seeded account: identical demo passwords,
    # but seeding 200 users stays instant instead of taking ~30 s of hashing.
    member_hash = hash_password(DEFAULT_PASSWORD)
    admin = User(employee_id="admin", name="System Admin", role=ROLE_ADMIN, group_id=None)
    admin.password_hash = hash_password("admin12345")
    db.session.add(admin)

    lead = User(employee_id="lead01", name="Test Lead", role=ROLE_LEAD, group_id=group.id)
    lead.password_hash = member_hash
    db.session.add(lead)
    db.session.flush()
    group.lead_id = lead.id

    members: list[User] = []
    for i in range(1, max(users, 1) + 1):
        user = User(
            employee_id=f"E{i:04d}",
            name=f"Engineer {i:03d}",
            role=ROLE_MEMBER,
            group_id=group.id,
        )
        user.password_hash = member_hash
        db.session.add(user)
        members.append(user)
    db.session.flush()

    # --- case library ------------------------------------------------------
    rows: list[dict] = []
    source = "seeded"
    if csv_path and csv_path.exists():
        parsed = importer.parse_upload(csv_path.name, csv_path.read_bytes())
        base = [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in parsed.rows
        ]
        source = csv_path.name
        if parsed.errors:
            print(f"  warning: {len(parsed.errors)} invalid row(s) in {csv_path.name} were skipped")
        for _ in range(max(repeat, 1)):
            # copies! extending with the same dict objects would make every
            # "variant" mutate one row and collapse into a single fingerprint
            rows.extend(dict(row) for row in base)
        for idx, row in enumerate(rows):
            row["steps"] = f"{row['steps']} [variant {idx + 1}]"
    rows.extend(_synthetic_rows(max(cases - len(rows), 0), rng))
    rows = rows[:cases] if cases else rows

    outcome = importer.create_cases(rows, admin.id, source)
    db.session.flush()
    print(f"  cases: created {len(outcome.created)} (source={source})")

    # --- plans -------------------------------------------------------------
    member_ids = [lead.id] + [m.id for m in members]
    all_case_ids = [c.id for c in outcome.created]
    for p in range(plan_count):
        plan = plan_service.create_plan(
            title=f"{group_name} round {p + 1}" if plan_count > 1 else f"{group_name} compatibility round",
            group_id=group.id,
            created_by=lead.id,
            due_date=local_today().replace(day=min(28, local_today().day)),
            notes="Seeded by scripts/init_db.py",
        )
        if all_case_ids:
            added = plan_service.add_cases_to_plan(plan.id, all_case_ids)
            print(f"  plan #{plan.id}: {added} case(s)")
        if assign:
            result = assigner.auto_assign(plan.id, member_ids, strategy=assigner.STRATEGY_BALANCED)
            print(f"  plan #{plan.id}: auto-assigned {result.assigned} case(s) over {len(result.per_member)} engineer(s)")
    db.session.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first")
    parser.add_argument("--users", type=int, default=8, help="members to create (default 8)")
    parser.add_argument("--cases", type=int, default=120, help="total cases in the library (default 120)")
    parser.add_argument("--csv", type=Path, default=None, help="seed from a real CSV (e.g. testcases.csv)")
    parser.add_argument("--repeat", type=int, default=1, help="how many times to repeat the CSV rows")
    parser.add_argument("--plans", type=int, default=1, help="plans to create (default 1)")
    parser.add_argument("--group", default="USB Test", help="group name")
    parser.add_argument("--no-assign", action="store_true", help="skip auto-assignment")
    parser.add_argument("--seed", type=int, default=20261229, help="RNG seed")
    parser.add_argument("--config", default="dev", help="dev|prod|test")
    args = parser.parse_args()

    app = create_app(args.config)
    with app.app_context():
        if args.reset:
            print("dropping tables…")
            db.drop_all()
        print("creating tables…")
        db.create_all()
        if db.session.query(User.id).first() is not None:
            print("database already has users - nothing to do (use --reset to rebuild)")
            return 0
        print(f"seeding: users={args.users} cases={args.csv and 'csv' or args.cases} plans={args.plans}")
        seed(
            users=args.users,
            cases=args.cases,
            csv_path=args.csv,
            repeat=args.repeat,
            plan_count=args.plans,
            group_name=args.group,
            assign=not args.no_assign,
            seed_value=args.seed,
        )
        # Build the header-only .numbers template used by the report export.
        try:
            from tsm.services import exporter

            template = exporter.build_report_template()
            print(f"  report template: {template}")
        except Exception as exc:  # noqa: BLE001
            print(f"  report template skipped: {exc}")

        from tsm.db import sqlite_status

        status = sqlite_status()
        print(
            f"done. sqlite: journal_mode={status['journal_mode']} busy_timeout={status['busy_timeout']}ms "
            f"synchronous={status['synchronous']}"
        )
        print("login: admin / admin12345  ·  lead01 / tsm12345  ·  E0001 / tsm12345")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
