"""Admin home overview and the audit log browser (spec §M5, §7)."""

from __future__ import annotations

from flask import render_template, request

from app.blueprints.admin import admin_bp
from app.services.audit import distinct_actions, list_logs
from app.services.system_stats import overview
from app.utils.decorators import roles_required
from app.utils.labels import Role


@admin_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN)
def home():
    return render_template("admin/home.html", stats=overview(), recent=list_logs(per_page=20).items)


@admin_bp.get("/audit")
@roles_required(Role.ADMIN)
def audit():
    action = request.args.get("action") or None
    page = list_logs(action=action, page=request.args.get("page", 1, type=int), per_page=30)
    return render_template("admin/audit.html", page=page, actions=distinct_actions(), action=action)
