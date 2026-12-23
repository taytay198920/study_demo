"""Test group. One group has at most one DRI; one user belongs to at most one group."""

from __future__ import annotations

from app.extensions import db
from app.utils.timeutil import now


class Group(db.Model):
    __tablename__ = "groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    # use_alter breaks the users<->groups FK cycle for create_all/Alembic.
    dri_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", use_alter=True, name="fk_groups_dri_id"),
        nullable=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    dri = db.relationship("User", foreign_keys=[dri_id], post_update=True)
    members = db.relationship("User", foreign_keys="User.group_id", back_populates="group")
    tasks = db.relationship("Task", back_populates="group")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Group {self.name}>"
