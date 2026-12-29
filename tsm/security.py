"""Password hashing and role-based access control."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import wraps

from flask import abort
from flask_login import current_user
from werkzeug.security import check_password_hash, generate_password_hash

ROLE_ADMIN = "admin"
ROLE_LEAD = "lead"
ROLE_MEMBER = "member"
ROLES = (ROLE_ADMIN, ROLE_LEAD, ROLE_MEMBER)
ROLE_LABELS = {ROLE_ADMIN: "Admin", ROLE_LEAD: "Test Lead", ROLE_MEMBER: "Member"}

DEFAULT_PASSWORD = "tsm12345"
MIN_PASSWORD_LEN = 8


# Tests lower this (TSM_PBKDF2_ITERATIONS=1000) so seeding stays fast; the
# production default is werkzeug's 600k iterations.
_PBKDF2_ITERATIONS = int(os.environ.get("TSM_PBKDF2_ITERATIONS", "0") or 0)


def hash_password(raw: str) -> str:
    method = f"pbkdf2:sha256:{_PBKDF2_ITERATIONS}" if _PBKDF2_ITERATIONS else "pbkdf2:sha256"
    return generate_password_hash(raw, method=method, salt_length=16)


def verify_password(password_hash: str | None, raw: str) -> bool:
    if not password_hash:
        return False
    return check_password_hash(password_hash, raw)


def password_problem(raw: str) -> str | None:
    if len(raw) < MIN_PASSWORD_LEN:
        return f"Password must be at least {MIN_PASSWORD_LEN} characters."
    if raw.isdigit() or raw.isalpha():
        return "Password must mix letters and digits."
    return None


def roles_required(*roles: str) -> Callable:
    """Route guard: 403 for logged-in users without one of `roles`."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator
