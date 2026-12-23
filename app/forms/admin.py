"""Admin forms: groups (Task 9) and users (Task 10)."""

from flask_wtf import FlaskForm
from wtforms import SelectField, StringField, SubmitField, TextAreaField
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
