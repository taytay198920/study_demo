# Test Management System (TMS)

Internal test-task management for macOS. Flask 3 + Bootstrap 5 + SQLite.

## Requirements

- Python 3.13 (a local virtualenv is expected at `.venv`)
- No internet access needed at runtime: Bootstrap CSS/JS and the icon font are vendored in `static/`

## Setup

```bash
cd /Users/taylor/Desktop/study_demo
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app run.py db upgrade     # create/upgrade the schema
.venv/bin/flask --app run.py init-db        # create admin 0000/0000 + assets/report_template.numbers
.venv/bin/flask --app run.py run --port 5001
```

Open http://127.0.0.1:5001 and log in with employee ID `0000` and password `0000`.
You will be asked to set a new password and a security question on first login.

For LAN access use `--host 0.0.0.0` and allow the port in macOS System Settings → Network → Firewall.

## Roles

| Role | Can do |
|---|---|
| Admin | Manage test groups, assign DRIs, create/edit/deactivate users, read the audit log |
| DRI | Manage group members, create tasks, import cases, assign work, dashboard, export reports (Phases 2–4) |
| Member | View and execute their own test cases (Phases 2–3) |

## Tests

```bash
.venv/bin/pytest -q
```

## Operations

```bash
.venv/bin/flask --app run.py create-user --employee-id 1001 --name Loren --role member --group Docking
.venv/bin/flask --app run.py make-report-template --force
```

Data lives in `instance/app.db`; avatars in `uploads/avatars/`. Back up both (a snapshot script arrives in Phase 4).

## Phase status

- **Phase 1 (this repository state)**: authentication, profile, admin group/user management, audit log
- Phase 2: Excel/CSV import, tasks, tags, assignment
- Phase 3: case execution, DRI dashboard, history
- Phase 4: report export (.numbers/.xlsx/.csv), backups, polish
