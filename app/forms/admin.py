"""Admin forms: groups (Task 9) and users (Task 10)."""

from flask_wtf import FlaskForm
from wtforms import BooleanField, RadioField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class GroupForm(FlaskForm):
    name = StringField(
        "Group name",
        validators=[DataRequired(message="Group name is required."), Length(max=64)],
        render_kw={"class": "form-control", "autofocus": True},
    )
    description = TextAreaField(
        "Description", validators=[Optional(), Length(max=500)],
        render_kw={"class": "form-control", "rows": 3},
    )
    submit = SubmitField("Save group", render_kw={"class": "btn btn-primary"})


class AssignDriForm(FlaskForm):
    dri_id = SelectField("DRI", coerce=int, validators=[DataRequired()], render_kw={"class": "form-select"})
    submit = SubmitField("Assign DRI", render_kw={"class": "btn btn-primary"})


class UserFilterForm(FlaskForm):
    """GET-only filter form, so CSRF protection is disabled for it."""

    class Meta:
        csrf = False

    search = StringField("Search", validators=[Optional(), Length(max=32)],
                         render_kw={"class": "form-control form-control-sm",
                                    "placeholder": "Employee ID or name"})
    role = SelectField("Role", validators=[Optional()], coerce=str,
                       render_kw={"class": "form-select form-select-sm"})
    group_id = SelectField("Group", validators=[Optional()], coerce=str,
                           render_kw={"class": "form-select form-select-sm"})
    status = SelectField("Status", validators=[Optional()], coerce=str,
                         choices=[("active", "Active"), ("inactive", "Inactive"),
                                  ("deleted", "Deleted"), ("all", "All")],
                         render_kw={"class": "form-select form-select-sm"})


class UserCreateForm(FlaskForm):
    employee_id = StringField("Employee ID", validators=[DataRequired(), Length(max=32)],
                              render_kw={"class": "form-control", "autofocus": True})
    name_en = StringField("English Name", validators=[DataRequired(), Length(max=64)],
                          render_kw={"class": "form-control"})
    role = SelectField("Role", validators=[DataRequired()], coerce=str,
                       render_kw={"class": "form-select"})
    group_id = SelectField("Group", validators=[Optional()], coerce=int,
                           render_kw={"class": "form-select"})
    submit = SubmitField("Create user", render_kw={"class": "btn btn-primary"})


class UserEditForm(FlaskForm):
    name_en = StringField("English Name", validators=[DataRequired(), Length(max=64)],
                          render_kw={"class": "form-control"})
    role = SelectField("Role", validators=[DataRequired()], coerce=str,
                       render_kw={"class": "form-select"})
    group_id = SelectField("Group", validators=[Optional()], coerce=int,
                           render_kw={"class": "form-select"})
    is_active = BooleanField("Active", default=True, render_kw={"class": "form-check-input"})
    submit = SubmitField("Save changes", render_kw={"class": "btn btn-primary"})


class DeleteUserForm(FlaskForm):
    confirm_employee_id = StringField("Type the employee ID to confirm",
                                      validators=[DataRequired()],
                                      render_kw={"class": "form-control"})
    unfinished = RadioField(
        "Unfinished cases",
        choices=[("unassign", "Set unfinished cases to unassigned"),
                 ("reassign", "Reassign unfinished cases to another member")],
        default="unassign",
        coerce=str,
    )
    reassign_to = SelectField("Reassign to", validators=[Optional()], coerce=int,
                              render_kw={"class": "form-select"})
    submit = SubmitField("Deactivate user", render_kw={"class": "btn btn-danger"})
