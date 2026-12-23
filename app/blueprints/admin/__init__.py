"""Admin blueprint: groups, users, audit and the admin home."""

from flask import Blueprint

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

from . import groups, system, users  # noqa: E402,F401
