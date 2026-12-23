"""Audit trail for sensitive operations (spec §7)."""

from __future__ import annotations

import json

from app.extensions import db
from app.utils.timeutil import now


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(64), nullable=False, index=True)
    entity_type = db.Column(db.String(32), nullable=True)
    entity_id = db.Column(db.String(32), nullable=True)
    detail = db.Column(db.Text, nullable=True)  # JSON object
    ip = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now, index=True)

    actor = db.relationship("User", foreign_keys=[actor_id])

    @property
    def detail_data(self) -> dict:
        if not self.detail:
            return {}
        try:
            return json.loads(self.detail)
        except (TypeError, ValueError):  # pragma: no cover - corrupt row tolerance
            return {"raw": self.detail}

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AuditLog {self.action} {self.entity_type}:{self.entity_id}>"
