from __future__ import annotations
from datetime import date
from utils.ids import new_id, stable_id
from utils.dates import now_iso
from .xp_service import XPService


class HabitService:
    def __init__(self, store):
        self.store = store
        self.xp = XPService(store)

    def list_habits(self, user_id: str, active_only: bool = True):
        rows = self.store.list_records("HABITS", {"User ID": user_id})
        return [r for r in rows if r.get("Active Status", "TRUE").lower() in {"true", "yes", "1"}] if active_only else rows

    def create(self, user_id: str, name: str, category: str, frequency: str, target: float, start_date: date, unit: str = "times", xp_reward: int = 5):
        if not name.strip():
            raise ValueError("Habit name is required.")
        habit = {"Habit ID": new_id(), "User ID": user_id, "Habit Name": name.strip()[:100],
                 "Category": category, "Frequency": frequency, "Target": max(0.1, float(target)),
                 "Start Date": start_date.isoformat(), "Active Status": True, "Unit": unit,
                 "XP Reward": max(0, min(1000, int(xp_reward)))}
        self.store.upsert("HABITS", habit)
        return habit

    def log(self, user_id: str, habit_id: str, day: date, value: float, notes: str = "") -> tuple[bool, dict]:
        habit = self.store.get("HABITS", {"Habit ID": habit_id})
        if not habit or habit.get("User ID") != user_id:
            raise PermissionError("Habit not found for this account.")
        lid = stable_id("habit-log", user_id, habit_id, day.isoformat())
        existing = self.store.get("HABIT_LOGS", {"Log ID": lid})
        try:
            previous = float(existing.get("Value", 0)) if existing else 0
        except (ValueError, TypeError):
            previous = 0
        target = max(0.1, float(habit.get("Target", 1) or 1))
        was_completed = bool(existing and existing.get("Completion Status") == "Completed")
        completed = was_completed or float(value) >= target
        if was_completed:
            reward = max(0, int(float(existing.get("XP Awarded", 0) or 0)))
        else:
            reward = int(habit.get("XP Reward", 5) or 0) if completed else 0
        final_value = max(previous, float(value)) if was_completed else max(0, float(value))
        record = {"Log ID": lid, "User ID": user_id, "Habit ID": habit_id, "Date": day.isoformat(),
                  "Value": final_value, "Completion Status": "Completed" if completed else "In Progress",
                  "Notes": notes[:1000], "XP Awarded": reward if completed else 0}
        self.store.upsert("HABIT_LOGS", record)
        if completed and not was_completed:
            from .summary_service import SummaryService
            SummaryService(self.store).adjust(day, **{"Habits Completed": 1})
        if completed:
            # Stable transaction replay repairs stats if a prior attempt failed
            # after the log was saved but before XP_HISTORY / USER_STATS finished.
            self.xp.award(user_id, reward, "habit", f"Habit completed: {habit.get('Habit Name', '')}",
                          transaction_id=stable_id("xp-habit", lid), transaction_date=day.isoformat())
        stats = self.xp.stats(user_id)
        completed_logs = [r for r in self.store.list_records("HABIT_LOGS", {"User ID": user_id})
                          if r.get("Completion Status") == "Completed"]
        stats["Total Habits Completed"] = len(completed_logs)
        stats["Updated At"] = now_iso()
        self.store.upsert("USER_STATS", stats)
        return existing is None, record
