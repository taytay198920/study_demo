"""User account: authentication, role, group link, soft delete, security question."""

from __future__ import annotations

from flask_login import UserMixin

from app.extensions import db
from app.services.security import hash_answer, hash_password, verify_answer, verify_password
from app.utils.labels import ROLE_LABELS, Role
from app.utils.timeutil import now


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.Index(
            "uq_users_employee_id_active",
            "employee_id",
            unique=True,
            sqlite_where=db.text("deleted_at IS NULL"),
            postgresql_where=db.text("deleted_at IS NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(32), nullable=False, index=True)
    name_en = db.Column(db.String(64), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default=Role.MEMBER)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=True, index=True)
    avatar_path = db.Column(db.String(255), nullable=True)
    security_question = db.Column(db.String(255), nullable=True)
    security_answer_hash = db.Column(db.String(255), nullable=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=True)
    password_changed_at = db.Column(db.DateTime, nullable=True)
    token_version = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)
    last_login_at = db.Column(db.DateTime, nullable=True)

    group = db.relationship("Group", foreign_keys=[group_id], back_populates="members")

    # --- Flask-Login -----------------------------------------------------
    def get_id(self) -> str:
        """Identifier carries token_version so password changes kill old sessions."""
        return f"{self.id}-{self.token_version}"

    # --- password / security question ------------------------------------
    def set_password(self, raw: str) -> None:
        self.password_hash = hash_password(raw)
        self.password_changed_at = now()

    def check_password(self, raw: str) -> bool:
        return verify_password(raw, self.password_hash)

    def set_security(self, question: str, answer: str) -> None:
        self.security_question = (question or "").strip()[:255]
        self.security_answer_hash = hash_answer(answer)

    def check_security_answer(self, raw: str) -> bool:
        return verify_answer(raw, self.security_answer_hash)

    @property
    def has_security_question(self) -> bool:
        return bool(self.security_question and self.security_answer_hash)

    # --- lifecycle --------------------------------------------------------
    def bump_token_version(self) -> None:
        self.token_version = (self.token_version or 0) + 1

    def soft_delete(self) -> None:
        self.deleted_at = now()
        self.is_active = False
        self.bump_token_version()

    def restore(self) -> None:
        self.deleted_at = None
        self.is_active = True
        self.must_change_password = True
        self.bump_token_version()

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_dri(self) -> bool:
        return self.role == Role.DRI

    @property
    def initials(self) -> str:
        parts = [part for part in (self.name_en or "?").split() if part]
        if not parts:
            return "?"
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    @property
    def display_role(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User {self.employee_id} {self.name_en} {self.role}>"
