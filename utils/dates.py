from __future__ import annotations
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def today_for_timezone(timezone_name: str = "Asia/Kolkata") -> date:
    try:
        return datetime.now(ZoneInfo(timezone_name)).date()
    except Exception:
        return date.today()


def now_iso(timezone_name: str = "Asia/Kolkata") -> str:
    try:
        return datetime.now(ZoneInfo(timezone_name)).isoformat(timespec="seconds")
    except Exception:
        return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_date(value: object, fallback: date | None = None) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except Exception:
        return fallback or date.today()


def date_range(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)
