from __future__ import annotations
from datetime import date, timedelta
from math import floor
from .dates import parse_date


def level_threshold(level: int, base_xp: int = 100, curve: int = 2) -> int:
    """XP required to reach `level`; defaults preserve the V3 quadratic curve."""
    level = max(1, int(level))
    base_xp = max(1, int(base_xp))
    curve = min(3, max(1, int(curve)))
    return 0 if level == 1 else base_xp * ((level - 1) ** curve)


def level_from_xp(total_xp: int, base_xp: int = 100, curve: int = 2, max_level: int = 100) -> int:
    """Return the level for an XP balance using a configurable linear/quadratic/cubic curve."""
    xp = max(0, int(total_xp))
    max_level = min(500, max(2, int(max_level)))
    low, high = 1, max_level
    while low < high:
        middle = (low + high + 1) // 2
        if level_threshold(middle, base_xp, curve) <= xp:
            low = middle
        else:
            high = middle - 1
    return low


def xp_for_next_level(total_xp: int, base_xp: int = 100, curve: int = 2, max_level: int = 100) -> tuple[int, int, int]:
    xp = max(0, int(total_xp))
    cap = min(500, max(2, int(max_level)))
    level = level_from_xp(xp, base_xp, curve, cap)
    floor_xp = level_threshold(level, base_xp, curve)
    next_xp = level_threshold(level + 1, base_xp, curve) if level < cap else floor_xp + 1
    return level, max(0, xp - floor_xp), max(1, next_xp - floor_xp)


def current_streak(active_dates: set[str], today: date | None = None) -> int:
    today = today or date.today()
    cursor = today if today.isoformat() in active_dates else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in active_dates:
        count += 1
        cursor -= timedelta(days=1)
    return count


def completion_rate(completed: int, planned: int) -> float:
    return round((completed / planned) * 100, 1) if planned else 0.0


def is_scheduled(task: dict, day: date) -> bool:
    if str(task.get("Archived", "false")).lower() == "true":
        return False
    if str(task.get("Status", "Active")).lower() in {"archived", "inactive", "completed"}:
        return False
    start = parse_date(task.get("Start Date"), date.min)
    end_text = str(task.get("End Date", "")).strip()
    deadline = str(task.get("Deadline", "")).strip()
    end = parse_date(end_text, date.max) if end_text else date.max
    if day < start or day > end:
        return False
    repeat = str(task.get("Repeat Type", "One-time")).lower()
    if repeat in {"daily", "every day"}:
        return True
    if repeat in {"weekly", "selected weekdays"}:
        weekdays = task.get("Scheduled Weekdays", "")
        if isinstance(weekdays, str):
            try:
                import json
                weekdays = json.loads(weekdays) if weekdays.startswith("[") else [x.strip() for x in weekdays.split(",") if x.strip()]
            except Exception:
                weekdays = []
        if repeat == "weekly" and not weekdays:
            return day.weekday() == start.weekday()
        return day.strftime("%A") in weekdays
    if repeat == "monthly":
        return day.day == start.day
    if repeat in {"custom interval", "custom"}:
        interval = max(1, int(float(task.get("Repeat Interval Days", 1) or 1)))
        return (day - start).days % interval == 0
    if repeat == "deadline-based":
        return bool(deadline) and day == parse_date(deadline)
    return day == start
