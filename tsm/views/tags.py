"""Tag management (admin + test leads)."""

from __future__ import annotations

import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from ..db import db
from ..models import Tag
from ..services.audit import record

tags_bp = Blueprint("tags", __name__, url_prefix="/tags")

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_COLORS = ["#2f5bd7", "#1a7f4b", "#b26205", "#c62f38", "#6b7683", "#7048b6", "#0d7d8c"]


def _require_manager() -> None:
    if current_user.role not in ("admin", "lead"):
        abort(403)


@tags_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    _require_manager()
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()[:32]
        color = (request.form.get("color") or "").strip()
        if not name:
            flash("Tag name is required.", "danger")
        elif not COLOR_RE.match(color or ""):
            flash("Colour must be a hex value like #2f5bd7.", "danger")
        elif db.session.execute(select(Tag.id).where(Tag.name == name)).first():
            flash(f"Tag {name} already exists.", "danger")
        else:
            tag = Tag(name=name, color=color, created_by=current_user.id)
            db.session.add(tag)
            record("tag.create", target=name, ip=request.remote_addr)
            db.session.commit()
            flash(f"Created tag {name}.", "success")
        return redirect(url_for("tags.index"))

    tags = db.session.execute(select(Tag).order_by(Tag.name)).scalars().all()
    return render_template("tags/index.html", tags=tags, colors=DEFAULT_COLORS)


@tags_bp.route("/<int:tag_id>/delete", methods=["POST"])
@login_required
def delete(tag_id: int):
    if current_user.role != "admin":
        abort(403)
    tag = db.session.get(Tag, tag_id)
    if tag is None:
        abort(404)
    db.session.delete(tag)
    record("tag.delete", target=tag.name, ip=request.remote_addr)
    db.session.commit()
    flash(f"Deleted tag {tag.name}.", "success")
    return redirect(url_for("tags.index"))
