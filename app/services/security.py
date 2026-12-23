"""Password and security-answer hashing plus password policy checks (spec §M0)."""

from __future__ import annotations

import re

from werkzeug.security import check_password_hash, generate_password_hash

from app.utils.labels import DEFAULT_PASSWORD, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_HASH_METHOD = "pbkdf2:sha256"
_SALT_LENGTH = 16
_WHITESPACE = re.compile(r"\s+")


def hash_password(raw: str) -> str:
    return generate_password_hash(raw, method=_HASH_METHOD, salt_length=_SALT_LENGTH)


def verify_password(raw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return check_password_hash(hashed, raw)


def normalize_answer(raw: str) -> str:
    """Case-insensitive, whitespace-insensitive comparison form (spec §M0)."""
    return _WHITESPACE.sub(" ", (raw or "").strip()).lower()


def hash_answer(raw: str) -> str:
    return hash_password(normalize_answer(raw))


def verify_answer(raw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return verify_password(normalize_answer(raw), hashed)


def password_problems(
    raw: str,
    *,
    employee_id: str | None = None,
    name_en: str | None = None,
) -> list[str]:
    """Return English validation messages; empty list means the password is acceptable."""
    problems: list[str] = []
    value = raw or ""
    if len(value) < PASSWORD_MIN_LENGTH:
        problems.append(f"Password must be at least {PASSWORD_MIN_LENGTH} characters.")
    if len(value) > PASSWORD_MAX_LENGTH:
        problems.append(f"Password must be {PASSWORD_MAX_LENGTH} characters or fewer.")
    if value == DEFAULT_PASSWORD:
        problems.append("Password must not be the default password 0000.")
    if employee_id and value.lower() == str(employee_id).strip().lower():
        problems.append("Password must not be your employee ID.")
    if name_en and value.lower() == name_en.strip().lower():
        problems.append("Password must not be your English name.")
    return problems
