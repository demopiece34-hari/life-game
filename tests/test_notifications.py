from datetime import date
from services.notification_service import NotificationService
from services.task_service import TaskService


def test_deadline_notifications_are_user_scoped_and_idempotent(store, user, monkeypatch):
    import services.notification_service as notification_module
    monkeypatch.setattr(notification_module, "today_for_timezone", lambda timezone_name="Asia/Kolkata": date(2026, 12, 6))
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Submit project", "Start Date":date(2026,12,6), "Deadline":date(2026,12,6), "XP Reward":0})
    service = NotificationService(store)
    first = service.generate_deadline_alerts(user["User ID"], [task])
    second = service.generate_deadline_alerts(user["User ID"], [task])
    assert len(first) == len(second) == 1
    assert first[0]["Notification Type"] == "due_today"
    try:
        service.mark_read("another-user", first[0]["Notification ID"])
        assert False, "another account must not read this notification"
    except PermissionError:
        pass
    service.mark_read(user["User ID"], first[0]["Notification ID"])
    assert service.list_notifications(user["User ID"], unread_only=True) == []


def test_deadline_reminders_can_be_disabled(store, user, monkeypatch):
    import services.notification_service as notification_module
    monkeypatch.setattr(notification_module, "today_for_timezone", lambda timezone_name="Asia/Kolkata": date(2026, 12, 6))
    tasks = TaskService(store)
    task = tasks.save_task(user["User ID"], {"Task Name":"Reminder opt out", "Start Date":date(2026,12,6), "Deadline":date(2026,12,6), "XP Reward":0})
    rows = NotificationService(store).generate_deadline_alerts(user["User ID"], [task], {"enabled":False,"days_before":3})
    assert rows == []
    assert store.list_records("NOTIFICATIONS", {"User ID":user["User ID"]}) == []
