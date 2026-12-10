from datetime import date
from services.task_service import TaskService
from services.goal_service import GoalService


def test_task_create_complete_and_duplicate_xp(store, user):
    goals = GoalService(store)
    goal = goals.create(user["User ID"], "Read 10 books", "", "Learning", date(2026,1,1), None, 10)
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Read chapter", "XP Reward":25,
        "Repeat Type":"Daily", "Start Date":date(2026,1,1), "Goal ID":goal["Goal ID"], "Goal Progress Value":1})
    created, _ = tasks.complete(user["User ID"], task["Task ID"], date(2026,1,2))
    duplicate, _ = tasks.complete(user["User ID"], task["Task ID"], date(2026,1,2))
    assert created is True
    assert duplicate is False
    xp_rows = store.list_records("XP_HISTORY", {"User ID":user["User ID"]})
    assert sum(int(r["XP Earned"]) for r in xp_rows if r.get("Source") == "task") == 25
    assert sum(int(r["XP Earned"]) for r in xp_rows) == 25
    # Achievement history is evaluated on-demand from the Challenges page.
    from services.xp_service import XPService
    XPService(store).check_achievements(user["User ID"])
    xp_rows = store.list_records("XP_HISTORY", {"User ID":user["User ID"]})
    assert sum(int(r["XP Earned"]) for r in xp_rows) == 35
    saved_goal = store.get("GOALS", {"Goal ID":goal["Goal ID"]})
    assert float(saved_goal["Current Value"]) == 1
    stats = store.get("USER_STATS", {"User ID":user["User ID"]})
    assert int(stats["Total Tasks Completed"]) == 1


def test_delete_preserves_task_history(store, user):
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Historical task", "Start Date":date.today()})
    tasks.complete(user["User ID"], task["Task ID"], date.today())
    try:
        tasks.delete(user["User ID"], task["Task ID"])
        assert False, "delete should refuse a task with history"
    except ValueError:
        pass
    tasks.archive(user["User ID"], task["Task ID"])
    assert tasks.list_tasks(user["User ID"]) == []
    assert len(tasks.list_tasks(user["User ID"], include_archived=True)) == 1


def test_task_user_isolation(store, user):
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Private task", "Start Date":date.today()})
    try:
        tasks.complete("another-user", task["Task ID"], date.today())
        assert False
    except PermissionError:
        pass


def test_retry_repairs_xp_after_interrupted_stats_write(store, user):
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Resilient completion", "Start Date":date(2026,12,6), "XP Reward":40})
    original_upsert = store.upsert
    fail_once = {"armed": True}
    def flaky_upsert(sheet, record):
        if sheet == "USER_STATS" and fail_once["armed"]:
            fail_once["armed"] = False
            raise RuntimeError("simulated interrupted stats write")
        return original_upsert(sheet, record)
    store.upsert = flaky_upsert
    try:
        tasks.complete(user["User ID"], task["Task ID"], date(2026,12,6))
        assert False, "first call should simulate a storage interruption"
    except RuntimeError:
        pass
    store.upsert = original_upsert
    created, _ = tasks.complete(user["User ID"], task["Task ID"], date(2026,12,6))
    assert created is False
    transactions = [r for r in store.list_records("XP_HISTORY", {"User ID": user["User ID"]}) if r.get("Source") == "task"]
    assert len(transactions) == 1
    stats = store.get("USER_STATS", {"User ID": user["User ID"]})
    assert int(stats["Total XP"]) == 40
    from services.xp_service import XPService
    XPService(store).check_achievements(user["User ID"])
    stats = store.get("USER_STATS", {"User ID": user["User ID"]})
    assert int(stats["Total XP"]) == 50  # 40 task XP + the one-time First Steps achievement


def test_selected_weekdays_schedule_only_selected_days(store, user):
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Selected weekday task", "Start Date":date(2026,12,7),
        "Repeat Type":"Selected weekdays", "Scheduled Weekdays":["Monday","Wednesday"]})
    monday = tasks.scheduled_tasks(user["User ID"], date(2026,12,7))
    tuesday = tasks.scheduled_tasks(user["User ID"], date(2026,12,8))
    wednesday = tasks.scheduled_tasks(user["User ID"], date(2026,12,9))
    assert any(row["Task ID"] == task["Task ID"] for row in monday)
    assert all(row["Task ID"] != task["Task ID"] for row in tuesday)
    assert any(row["Task ID"] == task["Task ID"] for row in wednesday)


def test_task_edit_preserves_identity_and_original_creation_date(store, user):
    tasks = TaskService(store)
    first = tasks.save_task(user["User ID"], {"Task Name":"Initial name", "Start Date":date(2026,12,1)})
    changed = tasks.save_task(user["User ID"], {"Task Name":"Edited name", "Start Date":date(2026,12,1),
        "Priority":"High", "Repeat Type":"Daily"}, task_id=first["Task ID"])
    assert changed["Task ID"] == first["Task ID"]
    assert changed["Created Date"] == first["Created Date"]
    assert changed["Task Name"] == "Edited name"
    assert changed["Priority"] == "High"


def test_repair_uses_historical_xp_after_task_reward_was_edited(store, user):
    from utils.ids import stable_id
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Keep earned value", "Start Date":date(2026,12,6), "XP Reward":25})
    _, completion = tasks.complete(user["User ID"], task["Task ID"], date(2026,12,6))
    task_tx = stable_id("xp-task", completion["Completion ID"])
    store.delete("XP_HISTORY", {"Transaction ID":task_tx})
    tasks.save_task(user["User ID"], {"Task Name":"Keep earned value", "Start Date":date(2026,12,6), "XP Reward":100}, task_id=task["Task ID"])
    created, _ = tasks.complete(user["User ID"], task["Task ID"], date(2026,12,6))
    repaired = store.get("XP_HISTORY", {"Transaction ID":task_tx})
    assert created is False
    assert int(repaired["XP Earned"]) == 25
