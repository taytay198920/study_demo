from datetime import date, datetime

from app.utils.timeutil import fmt_date, fmt_dt, now, today


def test_now_is_naive_local_time():
    value = now()
    assert isinstance(value, datetime)
    assert value.tzinfo is None


def test_today_matches_now():
    assert today() == now().date()


def test_formatters_handle_none():
    assert fmt_dt(None) == ""
    assert fmt_date(None) == ""
    assert fmt_dt(datetime(2026, 12, 24, 9, 5)) == "2026-12-24 09:05"
    assert fmt_date(date(2026, 12, 24)) == "2026-12-24"
