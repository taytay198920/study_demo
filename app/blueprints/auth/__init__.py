"""Auth blueprint. Importing this package registers the Flask-Login user loader."""

from flask import Blueprint

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

from . import loader  # noqa: E402,F401  (registers @login_manager.user_loader)
