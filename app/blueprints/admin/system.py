"""Admin home. The overview counters and audit browser arrive in Task 11."""

from flask import render_template

from app.blueprints.admin import admin_bp
from app.utils.decorators import roles_required
from app.utils.labels import Role


@admin_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN)
def home():
    return render_template("admin/home.html")
