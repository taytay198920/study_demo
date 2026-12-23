"""Flask-Login user loader honouring token_version, soft delete and is_active."""

from __future__ import annotations

from app.extensions import db, login_manager
from app.models import User


@login_manager.user_loader
def load_user(identifier: str) -> User | None:
    if not identifier or "-" not in identifier:
        return None
    raw_id, _, raw_token = identifier.partition("-")
    try:
        user_id = int(raw_id)
        token_version = int(raw_token)
    except ValueError:
        return None
    user = db.session.get(User, user_id)
    if user is None or not user.is_active or user.is_deleted:
        return None
    if user.token_version != token_version:
        return None
    return user
