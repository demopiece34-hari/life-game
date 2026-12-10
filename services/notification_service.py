from __future__ import annotations
from datetime import timedelta
from utils.dates import now_iso, today_for_timezone
from utils.ids import stable_id


class NotificationService:
    """Creates user-scoped, idempotent in-app deadline notifications."""
    def __init__(self, store):
        self.store = store

    def generate_deadline_alerts(self, user_id: str, tasks: list[dict], preferences: dict | None = None) -> list[dict]:
        user = self.store.get("USERS", {"User ID": user_id}) or {}
        today = today_for_timezone(user.get("Timezone") or "Asia/Kolkata")
        preferences = preferences or {"enabled": True, "days_before": 3}
        if not preferences.get("enabled", True):
            return self.list_notifications(user_id)
        days_before = min(30, max(0, int(float(preferences.get("days_before", 3) or 0))))
        # Load this module's notification sheet once; task completions are served
        # from the TASK_COMPLETIONS worksheet cache. No API calls occur in the loop.
        existing_notifications = self.store.list_records("NOTIFICATIONS", {"User ID": user_id})
        existing_ids = {str(row.get("Notification ID", "")) for row in existing_notifications}
        pending_notifications = []
        for task in tasks:
            if task.get("User ID") != user_id:
                continue
            if task.get("Status") in {"Archived", "Completed"} or str(task.get("Archived", "false")).lower() in {"true", "1", "yes"}:
                continue
            raw_deadline = str(task.get("Deadline", ""))[:10]
            if not raw_deadline:
                continue
            try:
                deadline = today.fromisoformat(raw_deadline)
            except ValueError:
                continue
            completion = self.store.get("TASK_COMPLETIONS", {
                "Completion ID": stable_id("task-completion", user_id, task.get("Task ID"), raw_deadline)
            })
            if completion and completion.get("Completion Status") == "Completed":
                continue
            if deadline < today:
                kind, message = "overdue", f"Overdue task: {task.get('Task Name', 'Task')} (deadline {deadline.isoformat()})"
            elif deadline == today:
                kind, message = "due_today", f"Due today: {task.get('Task Name', 'Task')}"
            elif deadline <= today + timedelta(days=days_before):
                kind, message = "due_soon", f"Deadline coming up: {task.get('Task Name', 'Task')} ({deadline.isoformat()})"
            else:
                continue
            notification_id = stable_id("deadline-notification", user_id, task.get("Task ID"), kind, raw_deadline)
            if notification_id not in existing_ids:
                pending_notifications.append({
                    "Notification ID": notification_id, "User ID": user_id, "Created Date": now_iso(user.get("Timezone") or "Asia/Kolkata"),
                    "Notification Type": kind, "Message": message, "Read Status": False,
                })
                existing_ids.add(notification_id)
        if pending_notifications:
            self.store.upsert_many("NOTIFICATIONS", pending_notifications)
            existing_notifications.extend(pending_notifications)
        return sorted(existing_notifications, key=lambda r: r.get("Created Date", ""), reverse=True)

    def list_notifications(self, user_id: str, unread_only: bool = False) -> list[dict]:
        rows = self.store.list_records("NOTIFICATIONS", {"User ID": user_id})
        if unread_only:
            rows = [r for r in rows if str(r.get("Read Status", "false")).lower() not in {"true", "1", "yes"}]
        return sorted(rows, key=lambda r: r.get("Created Date", ""), reverse=True)

    def mark_read(self, user_id: str, notification_id: str) -> None:
        row = self.store.get("NOTIFICATIONS", {"Notification ID": notification_id})
        if not row or row.get("User ID") != user_id:
            raise PermissionError("Notification not found for this account.")
        row["Read Status"] = True
        self.store.upsert("NOTIFICATIONS", row)
