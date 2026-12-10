from services.report_service import ReportService
from services.settings_service import SettingsService


def test_user_scoped_backup_and_excel(store, user):
    store.upsert("TASKS", {"Task ID":"task-a", "User ID":user["User ID"], "Task Name":"Mine"})
    store.upsert("TASKS", {"Task ID":"task-b", "User ID":"other-user", "Task Name":"Not mine"})
    service = ReportService(store)
    backup = service.backup(user["User ID"])
    assert len(backup["TASKS"]) == 1
    assert b"Mine" in service.json_bytes(user["User ID"])
    assert b"Not mine" not in service.json_bytes(user["User ID"])
    assert service.excel_bytes(user["User ID"]).startswith(b"PK")


def test_settings_persist_modules_and_weights(store, user):
    settings = SettingsService(store)
    settings.save(user["User ID"], {"Enabled Modules":["Tasks","Goals"], "Productivity Weights":{"tasks":.5,"goals":.5}})
    result = settings.get(user["User ID"])
    assert result["Enabled Modules"] == ["Tasks","Goals"]
    assert result["Productivity Weights"]["goals"] == .5


def test_restore_merge_is_non_destructive_and_updates_by_stable_id(store, user):
    uid = user["User ID"]
    store.upsert("TASKS", {"Task ID":"task-existing", "User ID":uid, "Task Name":"Before import"})
    store.upsert("TASKS", {"Task ID":"task-not-in-backup", "User ID":uid, "Task Name":"Keep me"})
    service = ReportService(store)
    payload = {"_meta":{"user_id":uid,"format_version":1},
               "TASKS":[{"Task ID":"task-existing","User ID":uid,"Task Name":"Updated from backup"}]}
    result = service.restore_merge(uid, payload)
    assert result["TASKS"] == 1
    assert store.get("TASKS", {"Task ID":"task-existing"})["Task Name"] == "Updated from backup"
    assert store.get("TASKS", {"Task ID":"task-not-in-backup"})["Task Name"] == "Keep me"


def test_restore_merge_validates_all_rows_before_any_write(store, user):
    uid = user["User ID"]
    store.upsert("TASKS", {"Task ID":"task-local", "User ID":uid, "Task Name":"Original"})
    service = ReportService(store)
    payload = {"_meta":{"user_id":uid,"format_version":1},
               "TASKS":[{"Task ID":"task-local","User ID":uid,"Task Name":"Should not apply"}],
               "HABITS":[{"Habit ID":"foreign-habit","User ID":"another-user","Habit Name":"Foreign"}]}
    try:
        service.restore_merge(uid, payload)
        assert False, "foreign account data must be rejected"
    except ValueError:
        pass
    assert store.get("TASKS", {"Task ID":"task-local"})["Task Name"] == "Original"
    assert store.list_records("HABITS", {"User ID":uid}) == []


def test_settings_persist_accent_color(store, user):
    settings = SettingsService(store)
    settings.save(user["User ID"], {"Accent Color":"#ff5500"})
    assert settings.get(user["User ID"])["Accent Color"] == "#ff5500"


def test_settings_defaults_and_reminder_preferences_round_trip(store, user):
    settings = SettingsService(store)
    settings.save(user["User ID"], {
        "Task Defaults":{"Category":"Learning","Priority":"High","Difficulty":"Hard","XP Reward":75,
                         "Estimated Duration":45,"Repeat Type":"Daily"},
        "Reminder Preferences":{"enabled":False,"days_before":7},
        "Chart Preferences":{"default_days":90},
    })
    result = settings.get(user["User ID"])
    assert result["Task Defaults"]["XP Reward"] == 75
    assert result["Reminder Preferences"]["enabled"] is False
    assert result["Chart Preferences"]["default_days"] == 90
