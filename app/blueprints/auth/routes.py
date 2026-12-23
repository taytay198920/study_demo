"""Login and logout (spec §M0)."""

from __future__ import annotations

from datetime import timedelta

from flask import flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.blueprints.auth import auth_bp
from app.blueprints.auth.hooks import IDLE_EXEMPT_KEY, LAST_ACTIVITY_KEY
from app.extensions import db
from app.forms.auth import ChangeRequiredForm, ForgotIdForm, ForgotResetForm, LoginForm
from app.models import User
from app.services.audit import record
from app.services.security import password_problems
from app.utils.labels import CUSTOM_QUESTION_SENTINEL
from app.utils.timeutil import now
from app.utils.web import home_url, request_ip, safe_next


def _find_active_user(employee_id: str) -> User | None:
    return db.session.execute(
        db.select(User).where(
            User.employee_id == employee_id.strip(),
            User.deleted_at.is_(None),
            User.is_active.is_(True),
        )
    ).scalars().first()


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        user = _find_active_user(form.employee_id.data)
        if user is None or not user.check_password(form.password.data):
            record(
                "auth.login_failed",
                entity_type="user",
                detail={"employee_id": form.employee_id.data.strip()},
                ip=request_ip(),
            )
            db.session.commit()
            flash("Invalid employee ID or password.", "danger")
            return render_template("auth/login.html", form=form)

        remember = bool(form.remember.data)
        login_user(user, remember=remember, duration=timedelta(days=30))
        session.permanent = remember
        session[IDLE_EXEMPT_KEY] = remember
        session[LAST_ACTIVITY_KEY] = now().isoformat()
        user.last_login_at = now()
        record(
            "auth.login",
            entity_type="user",
            entity_id=user.id,
            detail={"remember": remember},
            actor=user,
            ip=request_ip(),
        )
        db.session.commit()

        destination = safe_next(request.args.get("next"), home_url(user))
        if user.must_change_password:
            return redirect(url_for("auth.change_required", next=destination))
        return redirect(destination)

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
def logout():
    if current_user.is_authenticated:
        record("auth.logout", entity_type="user", entity_id=current_user.id,
               actor=current_user, ip=request_ip())
        db.session.commit()
    session.pop(IDLE_EXEMPT_KEY, None)
    session.pop(LAST_ACTIVITY_KEY, None)
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


RESET_UID_KEY = "reset_uid"


def _resolve_question(form) -> tuple[str | None, str | None]:
    """Return (question_text, error_message) for a ChangeRequiredForm."""
    if form.security_question.data == CUSTOM_QUESTION_SENTINEL:
        custom = (form.custom_question.data or "").strip()
        if not custom:
            return None, "Enter your custom question."
        return custom[:255], None
    return form.security_question.data, None


@auth_bp.route("/change-required", methods=["GET", "POST"])
@login_required
def change_required():
    # Resolve the LocalProxy to a real User: login_user() stores its argument in
    # g._login_user, and storing the proxy would make every later current_user
    # access recurse into itself.
    user = current_user._get_current_object()
    if not user.must_change_password:
        return redirect(home_url(user))

    form = ChangeRequiredForm()
    if form.validate_on_submit():
        question, question_error = _resolve_question(form)
        problems = password_problems(
            form.new_password.data, employee_id=user.employee_id, name_en=user.name_en
        )
        if question_error:
            form.custom_question.errors.append(question_error)
        for problem in problems:
            form.new_password.errors.append(problem)
        if not question_error and not problems:
            user.set_password(form.new_password.data)
            user.set_security(question, form.security_answer.data)
            user.must_change_password = False
            user.bump_token_version()
            record(
                "password.change_required_completed",
                entity_type="user",
                entity_id=user.id,
                actor=user,
                ip=request_ip(),
            )
            db.session.commit()
            login_user(user, remember=False)  # refresh the session identifier after the bump
            session[LAST_ACTIVITY_KEY] = now().isoformat()
            session[IDLE_EXEMPT_KEY] = False
            flash("Password and security question saved.", "success")
            return redirect(safe_next(request.args.get("next"), home_url(user)))

    return render_template("auth/change_required.html", form=form, user=user)


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotIdForm()
    if form.validate_on_submit():
        employee_id = form.employee_id.data.strip()
        user = _find_active_user(employee_id)
        if user is None or not user.has_security_question:
            record("password.reset_requested", entity_type="user",
                   detail={"employee_id": employee_id, "found": False}, ip=request_ip())
            db.session.commit()
            flash("No recoverable account found for this employee ID.", "danger")
            return render_template("auth/forgot_password.html", form=form)

        session[RESET_UID_KEY] = user.id
        record("password.reset_requested", entity_type="user", entity_id=user.id,
               detail={"found": True}, ip=request_ip())
        db.session.commit()
        return redirect(url_for("auth.reset_password"))

    return render_template("auth/forgot_password.html", form=form)


@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    user_id = session.get(RESET_UID_KEY)
    user = db.session.get(User, user_id) if user_id else None
    if user is None or user.is_deleted or not user.is_active or not user.has_security_question:
        session.pop(RESET_UID_KEY, None)
        return redirect(url_for("auth.forgot_password"))

    form = ForgotResetForm()
    if form.validate_on_submit():
        problems = password_problems(
            form.new_password.data, employee_id=user.employee_id, name_en=user.name_en
        )
        for problem in problems:
            form.new_password.errors.append(problem)
        if problems:
            return render_template("auth/forgot_reset.html", form=form, question=user.security_question)

        if not user.check_security_answer(form.security_answer.data):
            record("password.reset_failed", entity_type="user", entity_id=user.id,
                   detail={"reason": "wrong_answer"}, ip=request_ip())
            db.session.commit()
            flash("Answer or password incorrect.", "danger")
            return render_template("auth/forgot_reset.html", form=form, question=user.security_question)

        user.set_password(form.new_password.data)
        user.must_change_password = False
        user.bump_token_version()
        record("password.reset_by_security_question", entity_type="user", entity_id=user.id,
               actor=user, ip=request_ip())
        db.session.commit()
        session.pop(RESET_UID_KEY, None)
        flash("Password reset. You can log in now.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_reset.html", form=form, question=user.security_question)
