"""Admin test group management (spec §M1)."""

from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.admin import admin_bp
from app.extensions import db
from app.forms.admin import AssignDriForm, GroupForm
from app.models import Group, User
from app.services.groups import (
    GroupError,
    assign_dri,
    create_group,
    delete_group,
    deletion_blockers,
    dri_candidates,
    list_groups,
    member_count,
    task_count,
    update_group,
)
from app.utils.decorators import roles_required
from app.utils.labels import Role


def _get_group(group_id: int) -> Group:
    group = db.session.get(Group, group_id)
    if group is None:
        abort(404)
    return group


@admin_bp.get("/groups")
@roles_required(Role.ADMIN)
def groups():
    search = (request.args.get("search") or "").strip()
    page = list_groups(search=search, page=request.args.get("page", 1, type=int), per_page=20)
    rows = [
        {
            "group": group,
            "members": member_count(group),
            "tasks": task_count(group),
            "blockers": deletion_blockers(group),
        }
        for group in page.items
    ]
    return render_template("admin/groups.html", page=page, rows=rows, search=search)


@admin_bp.route("/groups/new", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_new():
    form = GroupForm()
    if form.validate_on_submit():
        try:
            group = create_group(name=form.name.data, description=form.description.data,
                                 actor=current_user._get_current_object())
            db.session.commit()
        except GroupError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/group_form.html", form=form, group=None)
        flash(f"Group {group.name} created.", "success")
        return redirect(url_for("admin.groups"))
    return render_template("admin/group_form.html", form=form, group=None)


@admin_bp.route("/groups/<int:group_id>/edit", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_edit(group_id: int):
    group = _get_group(group_id)
    form = GroupForm(obj=group)
    if form.validate_on_submit():
        try:
            update_group(group, name=form.name.data, description=form.description.data,
                         actor=current_user._get_current_object())
            db.session.commit()
        except GroupError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/group_form.html", form=form, group=group)
        flash("Group updated.", "success")
        return redirect(url_for("admin.groups"))
    return render_template("admin/group_form.html", form=form, group=group)


@admin_bp.post("/groups/<int:group_id>/delete")
@roles_required(Role.ADMIN)
def group_delete(group_id: int):
    group = _get_group(group_id)
    try:
        delete_group(group, actor=current_user._get_current_object())
        db.session.commit()
    except GroupError as exc:
        db.session.rollback()
        flash(f"This group cannot be deleted. {exc}", "danger")
        return redirect(url_for("admin.groups"))
    flash("Group deleted.", "success")
    return redirect(url_for("admin.groups"))


@admin_bp.route("/groups/<int:group_id>/dri", methods=["GET", "POST"])
@roles_required(Role.ADMIN)
def group_dri(group_id: int):
    group = _get_group(group_id)
    candidates = dri_candidates(group)
    form = AssignDriForm()
    form.dri_id.choices = [(u.id, f"{u.name_en} ({u.employee_id}) — {u.display_role}") for u in candidates]

    if form.validate_on_submit():
        user = db.session.get(User, form.dri_id.data)
        if user is None or user.id not in {candidate.id for candidate in candidates}:
            flash("That user is not eligible to be a DRI of this group.", "danger")
            return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
        try:
            result = assign_dri(group, user=user, actor=current_user._get_current_object())
            db.session.commit()
        except GroupError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
        if result["promoted"]:
            flash(f"{user.name_en} was promoted to DRI of {group.name}.", "success")
        else:
            flash(f"{user.name_en} is now the DRI of {group.name}.", "success")
        for demoted in result["demoted"]:
            flash(f"{demoted.name_en} is no longer a DRI and became a member.", "info")
        return redirect(url_for("admin.groups"))

    if group.dri_id:
        form.dri_id.data = group.dri_id
    return render_template("admin/group_dri.html", form=form, group=group, candidates=candidates)
