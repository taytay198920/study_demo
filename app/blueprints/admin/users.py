"""Admin user account management (spec §M2)."""

from __future__ import annotations

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.admin import admin_bp
from app.extensions import db
from app.forms.admin import DeleteUserForm, UserCreateForm, UserEditForm, UserFilterForm
from app.models import User
from app.services.users import (
    UNFINISHED_REASSIGN,
    UserError,
    create_user,
    delete_blockers,
    group_choices,
    history_counts,
    list_users,
    reassign_candidates,
    reset_password,
    restore_user,
    role_choices,
    soft_delete_user,
    update_user,
)
from app.utils.decorators import roles_required
from app.utils.labels import Role


def _get_user(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


def _actor() -> User:
    return current_user._get_current_object()


def _filter_form() -> UserFilterForm:
    form = UserFilterForm(request.args)
    form.role.choices = [("", "All roles")] + role_choices()
    form.group_id.choices = [("", "All groups")] + [
        (str(group_id), name) for group_id, name in group_choices(include_blank=False)
    ]
    return form


@admin_bp.get("/users")
@roles_required(Role.ADMIN)
def users():
    form = _filter_form()
    page = list_users(
        search=form.search.data,
        role=form.role.data or None,
        group_id=int(form.group_id.data) if form.group_id.data else None,
        status=form.status.data or "active",
        page=request.args.get("page", 1, type=int),
        per_page=current_app.config["PER_PAGE_USERS"],
    )
    return render_template("admin/users.html", page=page, form=form)


@admin_bp.route("/users/new", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_new():
    form = UserCreateForm()
    form.role.choices = role_choices()
    form.group_id.choices = group_choices()
    if form.validate_on_submit():
        try:
            user = create_user(
                employee_id=form.employee_id.data,
                name_en=form.name_en.data,
                role=form.role.data,
                group_id=form.group_id.data or None,
                actor=_actor(),
            )
            db.session.commit()
        except UserError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/user_form.html", form=form, user=None)
        flash(f"User {user.name_en} created. Initial password is 0000. "
              "The user must change it at first login.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=None)


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_edit(user_id: int):
    user = _get_user(user_id)
    form = UserEditForm(obj=user)
    form.role.choices = role_choices()
    form.group_id.choices = group_choices()
    if request.method == "GET":
        form.group_id.data = user.group_id or 0
    if form.validate_on_submit():
        try:
            update_user(user, name_en=form.name_en.data, role=form.role.data,
                        group_id=form.group_id.data or None, is_active=form.is_active.data,
                        actor=_actor())
            db.session.commit()
        except UserError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/user_form.html", form=form, user=user)
        flash("User updated.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=user)


@admin_bp.post("/users/<int:user_id>/reset-password")
@roles_required(Role.ADMIN)
def user_reset_password(user_id: int):
    user = _get_user(user_id)
    password = reset_password(user, actor=_actor())
    db.session.commit()
    flash(f"Password for {user.name_en} was reset to {password}.", "warning")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/delete", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def user_delete(user_id: int):
    user = _get_user(user_id)
    form = DeleteUserForm()
    form.reassign_to.choices = [(0, "— Choose —")] + [
        (candidate.id, f"{candidate.name_en} ({candidate.employee_id})")
        for candidate in reassign_candidates(user)
    ]
    blockers = delete_blockers(_actor(), user)
    context = {"form": form, "user": user, "counts": history_counts(user), "blockers": blockers}

    if request.method != "POST":
        return render_template("admin/user_delete.html", **context)

    if not form.validate_on_submit():
        flash("Please complete the confirmation form.", "danger")
        return render_template("admin/user_delete.html", **context)
    if form.confirm_employee_id.data.strip() != user.employee_id:
        flash("The employee ID you typed does not match.", "danger")
        return render_template("admin/user_delete.html", **context)
    if blockers:
        flash(" ".join(blockers), "danger")
        return render_template("admin/user_delete.html", **context)

    target = db.session.get(User, form.reassign_to.data) if form.reassign_to.data else None
    try:
        result = soft_delete_user(
            user,
            unfinished=form.unfinished.data,
            reassign_to=target if form.unfinished.data == UNFINISHED_REASSIGN else None,
            actor=_actor(),
        )
        db.session.commit()
    except UserError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return render_template("admin/user_delete.html", **context)

    flash(f"{user.name_en} was deactivated. {result['affected']} unfinished case(s) updated. "
          "Historical test records are kept.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.post("/users/<int:user_id>/restore")
@roles_required(Role.ADMIN)
def user_restore(user_id: int):
    user = _get_user(user_id)
    try:
        restore_user(user, actor=_actor())
        db.session.commit()
    except UserError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("admin.users"))
    flash(f"{user.name_en} was restored and must set a new password at next login.", "success")
    return redirect(url_for("admin.users", status="deleted"))
