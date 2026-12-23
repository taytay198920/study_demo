"""Role guards. Every protected route must use one of these (spec §5)."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import abort
from flask_login import current_user, login_required

from app.utils.labels import Role


def roles_required(*roles: str) -> Callable:
    """Allow only the given roles; everyone else gets 403."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def dri_or_admin(view: Callable) -> Callable:
    """Allow admin and any DRI. Group scoping is checked inside the view."""

    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role not in (Role.ADMIN, Role.DRI):
            abort(403)
        return view(*args, **kwargs)

    return wrapper
