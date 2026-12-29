"""Data model.

Design notes for the 200-user write workload
--------------------------------------------
* ``plan_items`` is the hot table: one row per (plan, case) with the assigned
  engineer and the recorded result. Submitting a result is a **single-row UPDATE
  by primary key**, so the SQLite write lock is held for microseconds.
* ``version`` implements optimistic locking: two engineers editing the same row
  cannot silently overwrite each other (the loser gets a 409 + "reload").
* All aggregates (dashboard, progress bars) are single ``GROUP BY`` queries, so
  a page render never turns into N queries.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime

from flask_login import UserMixin
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import db
from .security import ROLE_MEMBER, hash_password
from .timeutil import utcnow

# --- enumerations -----------------------------------------------------------

PLAN_DRAFT = "draft"
PLAN_IN_PROGRESS = "in_progress"
PLAN_COMPLETED = "completed"
PLAN_ARCHIVED = "archived"
PLAN_STATUSES = (PLAN_DRAFT, PLAN_IN_PROGRESS, PLAN_COMPLETED, PLAN_ARCHIVED)
PLAN_STATUS_LABELS = {
    PLAN_DRAFT: "Draft",
    PLAN_IN_PROGRESS: "In progress",
    PLAN_COMPLETED: "Completed",
    PLAN_ARCHIVED: "Archived",
}

RESULT_PASS = "pass"
RESULT_FAIL = "fail"
RESULT_BLOCKED = "blocked"
RESULT_NA = "na"
RESULTS = (RESULT_PASS, RESULT_FAIL, RESULT_BLOCKED, RESULT_NA)
RESULT_LABELS = {
    RESULT_PASS: "Pass",
    RESULT_FAIL: "Fail",
    RESULT_BLOCKED: "Blocked",
    RESULT_NA: "N/A",
}
# "executed" == has a result; used for progress and pass-rate denominators
EXECUTED_RESULTS = RESULTS


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Group(db.Model, TimestampMixin):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", use_alter=True, name="fk_groups_lead"))

    members: Mapped[list[User]] = relationship(
        back_populates="group", foreign_keys="User.group_id", lazy="selectin"
    )
    plans: Mapped[list[TestPlan]] = relationship(back_populates="group", lazy="selectin")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Group {self.name}>"


class User(UserMixin, db.Model, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default=ROLE_MEMBER)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    group: Mapped[Group | None] = relationship(back_populates="members", foreign_keys=[group_id], lazy="joined")

    # Flask-Login
    def set_password(self, raw: str) -> None:
        self.password_hash = hash_password(raw)

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.employee_id})"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.employee_id} {self.role}>"


plan_tags = Table(
    "plan_tags",
    db.metadata,
    Column("plan_id", ForeignKey("test_plans.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)


class Tag(db.Model, TimestampMixin):
    """Free-form labels shared across groups (product line, port, build…)."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#6c757d")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Tag {self.name}>"


class TestCase(db.Model, TimestampMixin):
    """Reusable test-case library (the USB/peripheral matrix rows)."""

    __tablename__ = "test_cases"
    __test__ = False  # keep pytest from collecting this model as a test class

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(200), nullable=False, default="", index=True)
    usb_port: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    cable_dongle: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    steps: Mapped[str] = mapped_column(Text, nullable=False, default="")
    estimate_minutes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_file: Mapped[str | None] = mapped_column(String(255))
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    @staticmethod
    def compute_fingerprint(unit: str, category: str, usb_port: str, cable_dongle: str, steps: str) -> str:
        blob = "\x1f".join([unit.strip(), category.strip(), usb_port.strip(), cable_dongle.strip(), steps.strip()])
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @property
    def summary(self) -> str:
        return self.steps.strip().splitlines()[0][:120] if self.steps.strip() else self.code

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TestCase {self.code}>"


class TestPlan(db.Model, TimestampMixin):
    """One test round: a snapshot of cases assigned to a group's members."""

    __tablename__ = "test_plans"
    __test__ = False  # keep pytest from collecting this model as a test class

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=PLAN_DRAFT, index=True)
    due_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    group: Mapped[Group] = relationship(back_populates="plans", foreign_keys=[group_id], lazy="joined")
    tags: Mapped[list[Tag]] = relationship(
        secondary=plan_tags, lazy="selectin", order_by="Tag.name"
    )
    # No `items` relationship: plan items are always queried explicitly, so an
    # eagerly/dynamically loaded collection would only invite accidental N+1s.

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TestPlan {self.title}>"


class PlanItem(db.Model):
    """Hot table: assignment + execution result for one case inside one plan."""

    __tablename__ = "plan_items"
    __table_args__ = (
        UniqueConstraint("plan_id", "case_id", name="uq_plan_item_case"),
        Index("ix_plan_items_plan_assignee", "plan_id", "assignee_id"),
        Index("ix_plan_items_assignee_result", "assignee_id", "result"),
        Index("ix_plan_items_plan_result", "plan_id", "result"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("test_plans.id"), nullable=False)
    case_id: Mapped[int] = mapped_column(ForeignKey("test_cases.id"), nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    result: Mapped[str | None] = mapped_column(String(16))
    notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    plan: Mapped[TestPlan] = relationship(lazy="joined")
    case: Mapped[TestCase] = relationship(lazy="joined")
    assignee: Mapped[User | None] = relationship(lazy="joined")

    @property
    def is_executed(self) -> bool:
        return self.result in EXECUTED_RESULTS

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PlanItem {self.id} plan={self.plan_id} result={self.result}>"


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    target: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    detail: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)


class ResultLog(db.Model):
    """Append-only history of every recorded result.

    Written in the same transaction as the `plan_items` update, so the history
    can never disagree with the current value. This is what powers the per-case
    timeline and the group-wide History page.
    """

    __tablename__ = "result_logs"
    __table_args__ = (
        Index("ix_result_logs_item_created", "item_id", "created_at"),
        Index("ix_result_logs_plan_created", "plan_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("plan_items.id"), nullable=False, index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("test_plans.id"), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    result: Mapped[str | None] = mapped_column(String(16))
    previous_result: Mapped[str | None] = mapped_column(String(16))
    notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="api")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)

    actor: Mapped[User | None] = relationship(lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ResultLog item={self.item_id} result={self.result} by={self.actor_name}>"
