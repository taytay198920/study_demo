"""Operational commands: flask init-db / create-user / make-report-template."""

from __future__ import annotations

import shutil
from pathlib import Path

import click
from flask import Flask, current_app

from app.extensions import db
from app.models import Group, User
from app.services.audit import record
from app.services.users import UserError, create_user
from app.utils.labels import DEFAULT_PASSWORD, ROLE_LABELS, Role


def _report_template(source: Path, dest: Path) -> None:
    """Copy the report template and strip every data row, keeping the header.

    numbers-parser's signature is delete_row(num_rows=k, start_row=i); the first
    argument is a count, not a row number (spec appendix B).
    """
    from numbers_parser import Document  # imported lazily: heavy dependency

    if not source.exists():
        raise click.ClickException(f"Report template source not found: {source}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    document = Document(str(dest))
    table = document.sheets[0].tables[0]
    data_rows = table.num_rows - table.num_header_rows
    if data_rows > 0:
        table.delete_row(num_rows=data_rows, start_row=table.num_header_rows)
    document.save(str(dest))


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    @click.option("--admin-id", default="0000", show_default=True)
    @click.option("--admin-name", default="Admin", show_default=True)
    @click.option("--password", default=DEFAULT_PASSWORD, show_default=True,
                  help="Initial admin password.")
    @click.option("--skip-report-template", is_flag=True,
                  help="Do not generate the report template.")
    def init_db(admin_id: str, admin_name: str, password: str, skip_report_template: bool) -> None:
        """Bootstrap the database: create the first admin and the report template."""
        try:
            db.session.execute(db.select(User).limit(1))
        except Exception as exc:  # noqa: BLE001 - any driver error means "not migrated"
            raise click.ClickException(
                "Database tables are missing. Run `flask --app run.py db upgrade` first."
            ) from exc

        existing = db.session.execute(
            db.select(User).where(User.employee_id == admin_id, User.deleted_at.is_(None))
        ).scalars().first()
        if existing is not None:
            click.echo(f"Admin {admin_id} already exists — nothing to do.")
        else:
            admin = User(employee_id=admin_id, name_en=admin_name, role=Role.ADMIN)
            admin.set_password(password)
            admin.must_change_password = True
            db.session.add(admin)
            db.session.flush()
            record("user.created", entity_type="user", entity_id=admin.id,
                   detail={"employee_id": admin_id, "role": Role.ADMIN, "via": "init-db"})
            db.session.commit()
            click.echo(f"Admin account created: {admin_id} / {password} (must change at first login).")

        if not skip_report_template:
            dest = Path(current_app.config["REPORT_TEMPLATE_PATH"])
            source = Path(current_app.config["REPORT_TEMPLATE_SOURCE"])
            if dest.exists():
                click.echo(f"Report template already exists: {dest}")
            else:
                _report_template(source, dest)
                click.echo(f"Report template written: {dest}")

    @app.cli.command("create-user")
    @click.option("--employee-id", required=True)
    @click.option("--name", required=True, help="English name.")
    @click.option("--role", required=True, type=click.Choice(Role.ALL))
    @click.option("--group", "group_name", default=None, help="Group name (required for member/dri).")
    @click.option("--password", default=DEFAULT_PASSWORD, show_default=True)
    def create_user_command(employee_id: str, name: str, role: str, group_name: str | None,
                            password: str) -> None:
        """Create a user account from the command line."""
        group_id = None
        if group_name:
            group = db.session.execute(
                db.select(Group).where(Group.name == group_name)
            ).scalars().first()
            if group is None:
                raise click.ClickException(f"Group not found: {group_name}")
            group_id = group.id
        try:
            user = create_user(employee_id=employee_id, name_en=name, role=role, group_id=group_id)
        except UserError as exc:
            raise click.ClickException(str(exc)) from exc
        if password != DEFAULT_PASSWORD:
            user.set_password(password)
        db.session.commit()
        click.echo(f"Created {user.name_en} ({user.employee_id}) as {ROLE_LABELS[user.role]} "
                   f"with password {password}.")

    @app.cli.command("make-report-template")
    @click.option("--source", "source_path", default=None, type=click.Path(path_type=Path))
    @click.option("--dest", "dest_path", default=None, type=click.Path(path_type=Path))
    @click.option("--force", is_flag=True, help="Overwrite an existing template.")
    def make_report_template(source_path: Path | None, dest_path: Path | None, force: bool) -> None:
        """Generate the header-only .numbers template used by the report exporter."""
        source = Path(source_path or current_app.config["REPORT_TEMPLATE_SOURCE"])
        dest = Path(dest_path or current_app.config["REPORT_TEMPLATE_PATH"])
        if dest.exists() and not force:
            click.echo(f"Template already exists: {dest} (use --force to overwrite)")
            return
        _report_template(source, dest)
        click.echo(f"Wrote header-only report template: {dest}")
