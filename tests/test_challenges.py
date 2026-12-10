from datetime import date
from services.challenge_service import ChallengeService
from services.task_service import TaskService


def test_weekly_challenge_reward_is_idempotent(store, user, monkeypatch):
    import services.challenge_service as challenge_module
    monkeypatch.setattr(challenge_module, "today_for_timezone", lambda timezone_name="Asia/Kolkata": date(2026, 12, 6))
    settings = store.get("SETTINGS", {"User ID": user["User ID"]}) or {"User ID": user["User ID"]}
    settings["Weekly Challenge Task Target"] = 1
    settings["Monthly Challenge Focus Target"] = 9999
    store.upsert("SETTINGS", settings)
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name": "Finish assignment", "Start Date": date(2026, 12, 6), "Repeat Type": "One-time", "XP Reward": 0})
    tasks.complete(user["User ID"], task["Task ID"], date(2026, 12, 6))
    service = ChallengeService(store)
    first = service.current(user["User ID"])
    second = service.current(user["User ID"])
    weekly = next(row for row in first if row["Challenge Type"] == "weekly_tasks")
    assert weekly["Status"] == "Completed"
    assert str(next(row for row in second if row["Challenge Type"] == "weekly_tasks")["Reward Claimed"]).lower() in {"true", "1", "yes"}
    challenge_xp = [row for row in store.list_records("XP_HISTORY", {"User ID": user["User ID"]}) if row.get("Source") == "challenge"]
    assert len(challenge_xp) == 1
    assert int(challenge_xp[0]["XP Earned"]) == 100
