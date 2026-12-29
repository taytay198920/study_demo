"""Login / logout."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..db import db
from ..models import User
from ..security import verify_password
from ..services.audit import record
from ..timeutil import utcnow

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    if request.method == "POST":
        employee_id = (request.form.get("employee_id") or "").strip()
        password = request.form.get("password") or ""
        user = db.session.execute(
            db.select(User).where(User.employee_id == employee_id, User.is_active.is_(True))
        ).scalar_one_or_none()

        if user is None or not verify_password(user.password_hash, password):
            record("login.failed", target=employee_id, ip=request.remote_addr)
            db.session.commit()
            flash("Invalid employee ID or password.", "danger")
            return render_template("auth/login.html", employee_id=employee_id), 401

        login_user(user, remember=request.form.get("remember") == "1")
        user.last_login_at = utcnow()
        record("login.success", target=user.employee_id, ip=request.remote_addr)
        db.session.commit()

        nxt = request.args.get("next") or ""
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("main.index"))

    return render_template("auth/login.html", employee_id="")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    record("logout", target=current_user.employee_id, ip=request.remote_addr)
    db.session.commit()
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
