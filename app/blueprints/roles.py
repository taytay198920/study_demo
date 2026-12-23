"""Role landing pages. Phase 1 renders placeholders; P2 replaces the DRI home."""

from flask import Blueprint, render_template

from app.utils.decorators import dri_or_admin, roles_required
from app.utils.labels import Role

# Blueprint() has no strict_slashes parameter: it belongs on each rule, so that both
# /admin and /admin/ resolve while url_for() keeps emitting the stable "/admin".
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
dri_bp = Blueprint("dri", __name__, url_prefix="/dri")
member_bp = Blueprint("member", __name__, url_prefix="/member")


@admin_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN)
def home():
    return render_template("admin/home.html")


@dri_bp.get("", strict_slashes=False)
@dri_or_admin
def home():
    return render_template("dri/home.html")


@member_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN, Role.DRI, Role.MEMBER)
def home():
    return render_template("member/home.html")
