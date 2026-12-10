from datetime import date, datetime, timedelta, timezone
from services.focus_service import FocusService
from services.habit_service import HabitService
from services.analytics_service import AnalyticsService
from services.task_service import TaskService


def test_focus_session_survives_reload_and_rewards_once(store, user):
    service = FocusService(store)
    session = service.start(user["User ID"], "Study", 25)
    session["Last Resumed At"] = (datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat()
    store.upsert("FOCUS_SESSIONS", session)
    finished = service.finish(user["User ID"], session, completed=True)
    assert finished["Session Status"] == "Completed"
    assert int(finished["Duration"]) >= 30
    # Simulate the user retrying the same completion with a stale page copy.
    service.finish(user["User ID"], session, completed=True)
    stats = store.get("USER_STATS", {"User ID": user["User ID"]})
    assert int(stats["Total Focus Minutes"]) == int(finished["Duration"])
    rows = [r for r in store.list_records("XP_HISTORY", {"User ID": user["User ID"]}) if r.get("Source") == "focus"]
    assert len(rows) == 1


def test_interrupted_focus_session_is_not_counted(store, user):
    service = FocusService(store)
    session = service.start(user["User ID"], "Reading", 25)
    session["Last Resumed At"] = (datetime.now(timezone.utc) - timedelta(minutes=35)).isoformat()
    store.upsert("FOCUS_SESSIONS", session)
    result = service.finish(user["User ID"], session, completed=False)
    stats = store.get("USER_STATS", {"User ID": user["User ID"]})
    assert result["Session Status"] == "Interrupted"
    assert int(stats.get("Total Focus Minutes", 0) or 0) == 0
    assert not [r for r in store.list_records("XP_HISTORY", {"User ID": user["User ID"]}) if r.get("Source") == "focus"]


def test_habit_completion_and_xp_are_unique(store, user):
    habits = HabitService(store)
    habit = habits.create(user["User ID"], "Read", "Learning", "Daily", 10, date(2026, 1, 1), "pages", 7)
    habits.log(user["User ID"], habit["Habit ID"], date(2026, 12, 6), 10)
    habits.log(user["User ID"], habit["Habit ID"], date(2026, 12, 6), 3)
    logs = store.list_records("HABIT_LOGS", {"User ID": user["User ID"]})
    assert len(logs) == 1
    assert logs[0]["Completion Status"] == "Completed"
    assert float(logs[0]["Value"]) == 10
    habit_xp = [r for r in store.list_records("XP_HISTORY", {"User ID": user["User ID"]}) if r.get("Source") == "habit"]
    assert len(habit_xp) == 1
    assert int(habit_xp[0]["XP Earned"]) == 7


def test_analytics_insights_use_valid_dates_and_actual_records(store, user):
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name": "Read book", "Category": "Learning", "Start Date": date(2026, 12, 1), "Repeat Type": "Daily", "XP Reward": 10})
    tasks.complete(user["User ID"], task["Task ID"], date(2026, 12, 5))
    analytics = AnalyticsService(store)
    daily = analytics.daily_frame(user["User ID"], date(2026, 12, 1), date(2026, 12, 6))
    assert str(daily["date"].dtype).startswith("datetime64")
    insights = analytics.insights(daily, analytics.category_frame(user["User ID"], date(2026, 12, 1), date(2026, 12, 6)), user["User ID"])
    assert any("weekday" in item.lower() for item in insights)
    score, components = analytics.productivity_score(user["User ID"], date(2026, 12, 1), date(2026, 12, 6))
    assert 0 <= score <= 100
    assert set(components) == {"tasks", "habits", "focus", "goals", "planning"}


def test_habit_reward_repair_keeps_original_reward_after_edit(store, user):
    from utils.ids import stable_id
    habits = HabitService(store)
    habit = habits.create(user["User ID"], "Practice", "Learning", "Daily", 5, date(2026, 1, 1), "minutes", 7)
    _, log = habits.log(user["User ID"], habit["Habit ID"], date(2026, 12, 6), 5)
    tx_id = stable_id("xp-habit", log["Log ID"])
    store.delete("XP_HISTORY", {"Transaction ID":tx_id})
    habit["XP Reward"] = 20
    store.upsert("HABITS", habit)
    habits.log(user["User ID"], habit["Habit ID"], date(2026, 12, 6), 5)
    assert int(store.get("XP_HISTORY", {"Transaction ID":tx_id})["XP Earned"]) == 7
