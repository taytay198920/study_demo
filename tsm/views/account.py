"""Self-service profile: name and password."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..db import db
from ..security import MIN_PASSWORD_LEN, password_problem, verify_password
from ..services.audit import record

account_bp = Blueprint("account", __name__, url_prefix="/account")


@account_bp.route("/", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        current_user.name = (request.form.get("name") or "").strip()[:64] or current_user.name
        record("profile.update", target=current_user.employee_id)
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("account.profile"))
    return render_template("account/profile.html", min_len=MIN_PASSWORD_LEN)


@account_bp.route("/password", methods=["POST"])
@login_required
def change_password():
    current_pw = request.form.get("current_password") or ""
    new_pw = request.form.get("new_password") or ""
    confirm_pw = request.form.get("confirm_password") or ""

    if not verify_password(current_user.password_hash, current_pw):
        flash("Current password is incorrect.", "danger")
    elif new_pw != confirm_pw:
        flash("New passwords do not match.", "danger")
    elif (problem := password_problem(new_pw)):
        flash(problem, "danger")
    else:
        current_user.set_password(new_pw)
        record("password.change", target=current_user.employee_id)
        db.session.commit()
        flash("Password changed.", "success")
        return redirect(url_for("account.profile"))
    return redirect(url_for("account.profile"))
