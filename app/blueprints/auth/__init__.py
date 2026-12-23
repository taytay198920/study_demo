"""Auth blueprint. Importing this package registers the user loader and routes."""

from flask import Blueprint

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

from . import loader  # noqa: E402,F401  (registers @login_manager.user_loader)
from . import routes  # noqa: E402,F401  (attaches routes to auth_bp)
