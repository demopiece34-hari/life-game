from __future__ import annotations
import json
from config import DEFAULT_SETTINGS, MODULES

class SettingsService:
    def __init__(self, store):
        self.store = store

    def get(self, user_id: str) -> dict:
        record = {**DEFAULT_SETTINGS, **(self.store.get("SETTINGS", {"User ID": user_id}) or {})}
        for field, fallback in [("Enabled Modules", MODULES), ("Dashboard Layout", []), ("Reminder Preferences", {}),
                                ("Task Defaults", {}), ("Chart Preferences", {}), ("Productivity Weights", {})]:
            try:
                value = record.get(field, "")
                record[field] = json.loads(value) if isinstance(value, str) else value
            except Exception:
                record[field] = fallback
        return record

    def save(self, user_id: str, updates: dict) -> dict:
        current = self.get(user_id)
        current.update(updates)
        for field in ["Enabled Modules", "Dashboard Layout", "Reminder Preferences", "Task Defaults", "Chart Preferences", "Productivity Weights"]:
            if isinstance(current.get(field), (dict, list)):
                current[field] = json.dumps(current[field], ensure_ascii=False)
        current["User ID"] = user_id
        self.store.upsert("SETTINGS", current)
        return current
