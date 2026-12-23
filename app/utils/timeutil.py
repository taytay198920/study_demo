"""Single source of truth for timestamps: naive local time in Asia/Shanghai."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Shanghai")


def now() -> datetime:
    """Current local time as a naive datetime (safe for SQLite DateTime columns)."""
    return datetime.now(LOCAL_TZ).replace(tzinfo=None)


def today() -> date:
    return now().date()


def fmt_dt(value: datetime | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return value.strftime(fmt) if value else ""


def fmt_date(value: date | None) -> str:
    return value.strftime("%Y-%m-%d") if value else ""
