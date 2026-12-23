"""Tags, tasks (test rounds), imported test cases and import batches."""

from __future__ import annotations

from app.extensions import db
from app.utils.labels import TaskStatus
from app.utils.timeutil import now

task_tags = db.Table(
    "task_tags",
    db.Column("task_id", db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Tag(db.Model):
    __tablename__ = "tags"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    color = db.Column(db.String(16), nullable=False, default="#6c757d")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Tag {self.name}>"


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (db.Index("ix_tasks_group_status", "group_id", "status"),)

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(128), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(16), nullable=False, default=TaskStatus.DRAFT)
    due_date = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    source_filename = db.Column(db.String(255), nullable=True)
    case_count = db.Column(db.Integer, nullable=False, default=0)
    estimate_total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    group = db.relationship("Group", back_populates="tasks")
    creator = db.relationship("User", foreign_keys=[created_by])
    tags = db.relationship("Tag", secondary=task_tags, lazy="selectin")
    cases = db.relationship("TestCase", back_populates="task", cascade="all, delete-orphan")
    assignments = db.relationship("Assignment", back_populates="task", cascade="all, delete-orphan")
    batches = db.relationship("ImportBatch", back_populates="task", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Task {self.id} {self.title!r} {self.status}>"


class ImportBatch(db.Model):
    __tablename__ = "import_batches"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(16), nullable=False)  # csv | xlsx
    row_count = db.Column(db.Integer, nullable=False, default=0)
    ok_count = db.Column(db.Integer, nullable=False, default=0)
    error_count = db.Column(db.Integer, nullable=False, default=0)
    error_log = db.Column(db.Text, nullable=True)  # JSON array
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    task = db.relationship("Task", back_populates="batches")


class TestCase(db.Model):
    """One imported test case inside one task (spec §4.1). Columns mirror the template."""

    __tablename__ = "test_cases"
    __table_args__ = (
        db.Index("ix_test_cases_task_row", "task_id", "row_no"),
        db.Index("ix_test_cases_task_fp", "task_id", "fingerprint"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    row_no = db.Column(db.Integer, nullable=False, default=1)
    unit = db.Column(db.String(64), nullable=False)
    cable_dongle = db.Column(db.String(64), nullable=True)
    category = db.Column(db.String(64), nullable=True)
    usb_port = db.Column(db.String(64), nullable=True)
    schedule_test = db.Column(db.Text, nullable=False)
    tstt_estimate = db.Column(db.Numeric(8, 2), nullable=True)  # minutes (spec D14)
    fingerprint = db.Column(db.String(64), nullable=True)
    extra_json = db.Column(db.Text, nullable=True)
    import_batch_id = db.Column(db.Integer, db.ForeignKey("import_batches.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    task = db.relationship("Task", back_populates="cases")
    batch = db.relationship("ImportBatch")
    assignment = db.relationship(
        "Assignment", back_populates="test_case", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TestCase {self.task_id}#{self.row_no} {self.unit}>"
