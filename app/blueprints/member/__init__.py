"""Member blueprint. The home page stays blank in v1 (spec §M5)."""

from flask import Blueprint, render_template

from app.utils.decorators import roles_required
from app.utils.labels import Role

member_bp = Blueprint("member", __name__, url_prefix="/member")


@member_bp.get("", strict_slashes=False)
@roles_required(Role.ADMIN, Role.DRI, Role.MEMBER)
def home():
    return render_template("member/home.html")
