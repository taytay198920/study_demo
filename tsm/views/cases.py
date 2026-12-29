"""Test-case library: browse, search and bulk import from CSV/XLSX."""

from __future__ import annotations

from flask import Blueprint, abort, flash, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_, select

from ..db import db
from ..models import TestCase
from ..security import ROLE_ADMIN, ROLE_LEAD
from ..services import importer
from ..services.audit import record

cases_bp = Blueprint("cases", __name__, url_prefix="/cases")


def _require_manager() -> None:
    if current_user.role not in (ROLE_ADMIN, ROLE_LEAD):
        abort(403)


@cases_bp.route("/")
@login_required
def index():
    page = max(int(request.args.get("page", 1) or 1), 1)
    per_page = 25
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()

    stmt = select(TestCase).where(TestCase.is_archived.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                TestCase.code.ilike(like),
                TestCase.unit.ilike(like),
                TestCase.category.ilike(like),
                TestCase.usb_port.ilike(like),
                TestCase.steps.ilike(like),
            )
        )
    if category:
        stmt = stmt.where(TestCase.category == category)

    total = db.session.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()
    cases = db.session.execute(
        stmt.order_by(TestCase.id.desc()).limit(per_page).offset((page - 1) * per_page)
    ).scalars().all()
    categories = [
        c for (c,) in db.session.execute(
            select(TestCase.category).where(TestCase.category != "").distinct().order_by(TestCase.category)
        ).all()
    ]
    return render_template(
        "cases/list.html",
        cases=cases,
        total=total,
        page=page,
        pages=max((total + per_page - 1) // per_page, 1),
        per_page=per_page,
        q=q,
        category=category,
        categories=categories,
        endpoint="cases.index",
    )


@cases_bp.route("/<int:case_id>")
@login_required
def detail(case_id: int):
    case = db.session.get(TestCase, case_id)
    if case is None:
        abort(404)
    return render_template("cases/detail.html", case=case)


@cases_bp.route("/import", methods=["GET", "POST"])
@login_required
def import_cases():
    _require_manager()
    if request.method == "GET":
        return render_template("cases/import.html", preview=None, outcome=None)

    upload = request.files.get("file")
    preview_only = request.form.get("preview") == "1"
    if upload is None or not upload.filename:
        flash("Choose a .csv or .xlsx file first.", "warning")
        return render_template("cases/import.html", preview=None, outcome=None), 400

    raw = upload.read()
    try:
        parsed = importer.parse_upload(upload.filename, raw)
    except importer.ImportError_ as exc:
        flash(str(exc), "danger")
        return render_template("cases/import.html", preview=None, outcome=None), 400

    sample = parsed.rows[:20]
    if preview_only:
        return render_template(
            "cases/import.html",
            preview={"parsed": parsed, "sample": sample},
            outcome=None,
            filename=upload.filename,
        )

    if parsed.errors:
        flash(f"{len(parsed.errors)} row(s) failed validation - nothing was imported.", "danger")
        return render_template(
            "cases/import.html",
            preview={"parsed": parsed, "sample": sample},
            outcome=None,
            filename=upload.filename,
        ), 400

    if not parsed.rows:
        flash("No data rows found in that file.", "warning")
        return render_template("cases/import.html", preview=None, outcome=None), 400

    outcome = importer.create_cases(parsed.rows, current_user.id, upload.filename)
    record(
        "cases.import",
        target=upload.filename,
        detail=f"created={len(outcome.created)} duplicates={outcome.skipped_duplicates}",
        ip=request.remote_addr,
    )
    db.session.commit()
    flash(
        f"Imported {len(outcome.created)} case(s); skipped {outcome.skipped_duplicates} duplicate(s).",
        "success",
    )
    return render_template(
        "cases/import.html",
        preview={"parsed": parsed, "sample": sample},
        outcome=outcome,
        filename=upload.filename,
    )
