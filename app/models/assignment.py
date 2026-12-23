"""Assignment: the single execution record per (task, test case)."""

from __future__ import annotations

from app.extensions import db
from app.utils.labels import CaseStatus
from app.utils.timeutil import now


class Assignment(db.Model):
    __tablename__ = "assignments"
    __table_args__ = (
        db.UniqueConstraint("task_id", "test_case_id", name="uq_assignments_task_case"),
        db.Index("ix_assignments_task_assignee", "task_id", "assignee_id"),
        db.Index("ix_assignments_assignee_status", "assignee_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    test_case_id = db.Column(db.Integer, db.ForeignKey("test_cases.id"), nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    status = db.Column(db.String(16), nullable=False, default=CaseStatus.PENDING)
    result = db.Column(db.String(8), nullable=True)  # pass | fail | blocked | na
    radar_notes = db.Column(db.Text, nullable=True)
    internal_note = db.Column(db.Text, nullable=True)
    time_spent = db.Column(db.Numeric(8, 2), nullable=True)
    assigned_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    assigned_mode = db.Column(db.String(8), nullable=True)  # auto | manual | ai
    assigned_at = db.Column(db.DateTime, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    task = db.relationship("Task", back_populates="assignments")
    test_case = db.relationship("TestCase", back_populates="assignment")
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    assigned_by_user = db.relationship("User", foreign_keys=[assigned_by])

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Assignment task={self.task_id} case={self.test_case_id} {self.status}>"
