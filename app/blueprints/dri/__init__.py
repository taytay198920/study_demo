"""DRI blueprint. Phase 1 renders a placeholder home; Phase 2 adds tasks and dashboard."""

from flask import Blueprint, render_template

from app.utils.decorators import dri_or_admin

dri_bp = Blueprint("dri", __name__, url_prefix="/dri")


@dri_bp.get("", strict_slashes=False)
@dri_or_admin
def home():
    return render_template("dri/home.html")
