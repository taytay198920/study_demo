"""Domain constants and English display labels (spec §7 UI consistency)."""

from __future__ import annotations


class Role:
    ADMIN = "admin"
    DRI = "dri"
    MEMBER = "member"
    ALL = (ADMIN, DRI, MEMBER)


ROLE_LABELS = {Role.ADMIN: "Admin", Role.DRI: "DRI", Role.MEMBER: "Member"}


class TaskStatus:
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"
    ALL = (DRAFT, IN_PROGRESS, COMPLETED, ARCHIVED)
    OPEN = (DRAFT, IN_PROGRESS)


TASK_STATUS_LABELS = {
    TaskStatus.DRAFT: "Draft",
    TaskStatus.IN_PROGRESS: "In Progress",
    TaskStatus.COMPLETED: "Completed",
    TaskStatus.ARCHIVED: "Archived",
}


class CaseStatus:
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ALL = (PENDING, IN_PROGRESS, COMPLETED)


CASE_STATUS_LABELS = {
    CaseStatus.PENDING: "Not Started",
    CaseStatus.IN_PROGRESS: "In Progress",
    CaseStatus.COMPLETED: "Completed",
}


class CaseResult:
    PASS = "pass"
    FAIL = "fail"
    BLOCKED = "blocked"
    NA = "na"
    ALL = (PASS, FAIL, BLOCKED, NA)


CASE_RESULT_LABELS = {
    CaseResult.PASS: "Pass",
    CaseResult.FAIL: "Fail",
    CaseResult.BLOCKED: "Blocked",
    CaseResult.NA: "N/A",
}

RESULT_CSS = {
    CaseResult.PASS: "text-bg-success",
    CaseResult.FAIL: "text-bg-danger",
    CaseResult.BLOCKED: "text-bg-warning",
    CaseResult.NA: "text-bg-secondary",
}


class AssignedMode:
    AUTO = "auto"
    MANUAL = "manual"
    AI = "ai"


ASSIGNED_MODE_LABELS = {AssignedMode.AUTO: "Auto", AssignedMode.MANUAL: "Manual", AssignedMode.AI: "AI"}

# Spec §M0 / D24: five preset questions plus a custom option.
SECURITY_QUESTIONS: tuple[str, ...] = (
    "What was the name of your first school?",
    "What is your favorite color?",
    "What city were you born in?",
    "What is the name of your first pet?",
    "What is your favorite movie?",
)
CUSTOM_QUESTION_SENTINEL = "__custom__"

DEFAULT_PASSWORD = "0000"
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 128
ANSWER_MIN_LENGTH = 2
