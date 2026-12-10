import json
from services.migration_service import MigrationService


def test_legacy_migration_is_repeatable_and_preserves_original(store, user, tmp_path):
    payload = {"name":"Legacy Player", "avatar":"🧑", "xp":250, "points":75, "streak":3, "best_streak":5,
        "start_date":"2026-08-14", "custom_tasks":["Practice typing"], "custom_task_xp":{"Practice typing":15},
        "dream":"Learn Python", "dream_steps":["Finish basics"],
        "temp_progress":{"2026-12-05":{"Wake 5:30":True,"Practice typing":True}},
        "history":{"2026-12-05":80}, "water_logs":{"2026-12-05":6}, "moods":{"2026-12-05":"🙂 Good"},
        "money":{"income":[{"date":"2026-12-05","amount":100,"note":"Allowance"}],"expense":[]}}
    path = tmp_path / "data.json"
    original = json.dumps(payload)
    path.write_text(original)
    service = MigrationService(store)
    result1 = service.migrate(path, user)
    result2 = service.migrate(path, user)
    assert result1["tasks"] > 0
    assert len(store.list_records("TASKS", {"User ID":user["User ID"]})) == result1["tasks"]
    assert len(store.list_records("DAILY_REVIEWS", {"User ID":user["User ID"]})) == 1
    assert len(store.list_records("XP_HISTORY", {"User ID":user["User ID"]})) == 1
    assert path.read_text() == original
    assert store.get("USERS", {"User ID":user["User ID"]})["Display Name"] == "Legacy Player"
    assert int(store.get("USER_STATS", {"User ID":user["User ID"]})["Legacy Points Balance"]) == 75
