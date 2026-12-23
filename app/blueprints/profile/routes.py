"""Personal information: details, avatar, password, security question (spec §M3)."""

from __future__ import annotations

from pathlib import Path

from flask import current_app, flash, redirect, render_template, send_from_directory, session, url_for
from flask_login import current_user, login_required, logout_user

from app.blueprints.profile import profile_bp
from app.extensions import db
from app.forms.profile import AvatarForm, PasswordChangeForm, ProfileForm, SecurityQuestionForm
from app.services.audit import record
from app.services.avatars import AvatarError, remove_avatar, save_avatar
from app.services.security import password_problems
from app.utils.labels import CUSTOM_QUESTION_SENTINEL
from app.utils.timeutil import fmt_dt
from app.utils.web import flash_errors, request_ip


def _me():
    """Resolve the LocalProxy to a real User (see the Task 6 note)."""
    return current_user._get_current_object()


def _redirect_back() -> redirect:
    return redirect(url_for("profile.index"))


@profile_bp.get("", strict_slashes=False)
@login_required
def index():
    user = _me()
    dri = None
    if user.group and user.group.dri_id and user.group.dri_id != user.id:
        dri = user.group.dri

    profile_form = ProfileForm(obj=user)
    security_form = SecurityQuestionForm()
    presets = [value for value, _label in security_form.security_question.choices]
    if user.security_question in presets:
        security_form.security_question.data = user.security_question
    elif user.security_question:
        # A custom question is not in the preset list: preselect the sentinel and show its text.
        security_form.security_question.data = CUSTOM_QUESTION_SENTINEL
        security_form.custom_question.data = user.security_question
    else:
        security_form.security_question.data = presets[0]

    return render_template(
        "profile/index.html",
        user=user,
        dri=dri,
        created_at=fmt_dt(user.created_at),
        last_login=fmt_dt(user.last_login_at),
        profile_form=profile_form,
        avatar_form=AvatarForm(),
        password_form=PasswordChangeForm(),
        security_form=security_form,
    )


@profile_bp.post("/details")
@login_required
def update_details():
    user = _me()
    form = ProfileForm()
    if form.validate_on_submit():
        new_name = form.name_en.data.strip()
        if not new_name:
            form.name_en.errors.append("English name is required.")
            flash_errors(form)
        elif new_name != user.name_en:
            old_name = user.name_en
            user.name_en = new_name
            record("user.profile_updated", entity_type="user", entity_id=user.id,
                   detail={"name_en": {"old": old_name, "new": new_name}},
                   actor=user, ip=request_ip())
            db.session.commit()
            flash("Profile updated.", "success")
        else:
            flash("Nothing to update.", "info")
    else:
        flash_errors(form)
    return _redirect_back()


@profile_bp.post("/avatar")
@login_required
def upload_avatar():
    user = _me()
    form = AvatarForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    try:
        filename = save_avatar(
            form.avatar.data,
            user_id=user.id,
            upload_dir=Path(current_app.config["AVATAR_DIR"]),
            max_bytes=current_app.config["AVATAR_MAX_BYTES"],
            size=current_app.config["AVATAR_SIZE"],
            allowed_extensions=current_app.config["AVATAR_ALLOWED_EXTENSIONS"],
        )
    except AvatarError as exc:
        flash(str(exc), "danger")
        return _redirect_back()

    previous = user.avatar_path
    user.avatar_path = filename
    record("user.avatar_updated", entity_type="user", entity_id=user.id,
           detail={"file": filename}, actor=user, ip=request_ip())
    db.session.commit()
    remove_avatar(previous, Path(current_app.config["AVATAR_DIR"]))
    flash("Avatar updated.", "success")
    return _redirect_back()


@profile_bp.post("/avatar/remove")
@login_required
def remove_avatar_route():
    user = _me()
    previous = user.avatar_path
    user.avatar_path = None
    record("user.avatar_removed", entity_type="user", entity_id=user.id, actor=user, ip=request_ip())
    db.session.commit()
    remove_avatar(previous, Path(current_app.config["AVATAR_DIR"]))
    flash("Avatar removed.", "info")
    return _redirect_back()


@profile_bp.post("/password")
@login_required
def change_password():
    user = _me()
    form = PasswordChangeForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    if not user.check_password(form.current_password.data):
        flash("Current password is incorrect.", "danger")
        return _redirect_back()

    problems = password_problems(form.new_password.data, employee_id=user.employee_id, name_en=user.name_en)
    if problems:
        for problem in problems:
            flash(problem, "danger")
        return _redirect_back()

    user.set_password(form.new_password.data)
    user.must_change_password = False
    user.bump_token_version()
    record("password.self_changed", entity_type="user", entity_id=user.id, actor=user, ip=request_ip())
    db.session.commit()
    logout_user()
    session.clear()
    flash("Password changed. Please log in again.", "success")
    return redirect(url_for("auth.login"))


@profile_bp.post("/security")
@login_required
def update_security():
    user = _me()
    form = SecurityQuestionForm()
    if not form.validate_on_submit():
        flash_errors(form)
        return _redirect_back()
    if not user.check_password(form.current_password.data):
        flash("Current password is incorrect.", "danger")
        return _redirect_back()

    if form.security_question.data == CUSTOM_QUESTION_SENTINEL:
        question = (form.custom_question.data or "").strip()
        if not question:
            flash("Enter your custom question.", "danger")
            return _redirect_back()
    else:
        question = form.security_question.data

    user.set_security(question[:255], form.security_answer.data)
    record("security.updated", entity_type="user", entity_id=user.id,
           detail={"question": question}, actor=user, ip=request_ip())
    db.session.commit()
    flash("Security question updated.", "success")
    return _redirect_back()


@profile_bp.get("/avatar/<path:filename>")
@login_required
def avatar_file(filename: str):
    directory = Path(current_app.config["AVATAR_DIR"])
    return send_from_directory(directory, Path(filename).name, max_age=3600)
