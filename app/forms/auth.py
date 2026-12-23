from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Optional

from app.utils.labels import ANSWER_MIN_LENGTH, CUSTOM_QUESTION_SENTINEL, SECURITY_QUESTIONS


def security_question_choices() -> list[tuple[str, str]]:
    return [(q, q) for q in SECURITY_QUESTIONS] + [(CUSTOM_QUESTION_SENTINEL, "Custom…")]


class LoginForm(FlaskForm):
    employee_id = StringField(
        "Employee ID",
        validators=[DataRequired(message="Employee ID is required."), Length(max=32)],
        render_kw={"autofocus": True, "autocomplete": "username"},
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Password is required.")],
        render_kw={"autocomplete": "current-password"},
    )
    remember = BooleanField("Remember me", default=False)
    submit = SubmitField("Log in")


class ChangeRequiredForm(FlaskForm):
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems so the message
        # users see is specific ("must not be the default password 0000").
        validators=[DataRequired()],
        render_kw={"autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"autocomplete": "new-password"},
    )
    security_question = SelectField(
        "Security Question", choices=security_question_choices(), validators=[DataRequired()]
    )
    custom_question = StringField(
        "Custom Question",
        validators=[Optional(), Length(max=255)],
        render_kw={"placeholder": "Write your own question"},
    )
    security_answer = StringField(
        "Security Answer", validators=[DataRequired(), Length(min=ANSWER_MIN_LENGTH, max=255)]
    )
    submit = SubmitField("Save and continue")


class ForgotIdForm(FlaskForm):
    employee_id = StringField(
        "Employee ID", validators=[DataRequired(), Length(max=32)], render_kw={"autofocus": True}
    )
    submit = SubmitField("Continue")


class ForgotResetForm(FlaskForm):
    security_answer = StringField(
        "Your Answer", validators=[DataRequired(), Length(min=ANSWER_MIN_LENGTH, max=255)]
    )
    new_password = PasswordField(
        "New Password",
        # Length policy lives in services.security.password_problems so the message
        # users see is specific ("must not be the default password 0000").
        validators=[DataRequired()],
        render_kw={"autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")],
        render_kw={"autocomplete": "new-password"},
    )
    submit = SubmitField("Reset password")
