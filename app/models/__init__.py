"""Import every model so mappers register for Alembic and db.create_all()."""

from app.models.assignment import Assignment
from app.models.audit import AuditLog
from app.models.catalog import ImportBatch, Tag, Task, TestCase, task_tags
from app.models.group import Group
from app.models.user import User

__all__ = [
    "Assignment",
    "AuditLog",
    "Group",
    "ImportBatch",
    "Tag",
    "Task",
    "TestCase",
    "User",
    "task_tags",
]
