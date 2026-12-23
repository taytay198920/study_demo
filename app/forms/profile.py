from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional

from app.forms.auth import security_question_choices
from app.utils.labels import ANSWER_MIN_LENGTH


class ProfileForm(FlaskForm):
    name_en = StringField(
        "English Name",
        validators=[DataRequired(message="English name is required."), Length(min=1, max=64)],
        render_kw={"class": "form-control"},
    )
    submit = SubmitField("Save changes", render_kw={"class": "btn btn-primary"})


class AvatarForm(FlaskForm):
    avatar = FileField(
        "Avatar",
        validators=[
            FileRequired(message="Choose an image file to upload."),
            FileAllowed(["jpg", "jpeg", "png", "webp"],
                        message="Unsupported file type. Use JPG, PNG or WEBP."),
        ],
        render_kw={"class": "form-control", "accept": "image/png,image/jpeg,image/webp"},
    )
    submit = SubmitField("Upload avatar", render_kw={"class": "btn btn-outline-primary"})


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField(
        "Current Password", validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "current-password"},
    )
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems (see app/forms/auth.py).
        validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"class": "form-control", "autocomplete": "new-password"},
    )
    submit = SubmitField("Change password", render_kw={"class": "btn btn-primary"})


class SecurityQuestionForm(FlaskForm):
    current_password = PasswordField(
        "Current Password", validators=[DataRequired()],
        render_kw={"class": "form-control", "autocomplete": "current-password"},
    )
    security_question = SelectField(
        "Security Question", choices=security_question_choices(), validators=[DataRequired()],
        render_kw={"class": "form-select"},
    )
    custom_question = StringField(
        "Custom Question", validators=[Optional(), Length(max=255)], render_kw={"class": "form-control"}
    )
    security_answer = StringField(
        "Security Answer",
        validators=[DataRequired(message="Answer is required."), Length(min=ANSWER_MIN_LENGTH, max=255)],
        render_kw={"class": "form-control"},
    )
    submit = SubmitField("Save security question", render_kw={"class": "btn btn-primary"})
