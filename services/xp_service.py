from __future__ import annotations
from datetime import date
from utils.ids import stable_id, new_id
from utils.calculations import level_from_xp
from utils.dates import now_iso, today_for_timezone

ACHIEVEMENT_RULES = [
    ("first_task", "First Steps", 1, 10),
    ("tasks_10", "Momentum Builder", 10, 30),
    ("tasks_100", "Century Club", 100, 150),
    ("streak_7", "One Week Consistent", 7, 50),
    ("streak_30", "Thirty Day Rhythm", 30, 200),
    ("focus_10", "Focus Starter", 10, 30),
    ("focus_100_sessions", "Deep Work Pro", 100, 150),
    ("goal_achiever", "Goal Achiever", 1, 100),
    ("weekly_perfect", "Weekly Planner", 100, 100),
]


class XPService:
    def __init__(self, store):
        self.store = store

    def stats(self, user_id: str) -> dict:
        row = self.store.get("USER_STATS", {"User ID": user_id}) or {}
        defaults = {"Current Level": 1, "Total XP": 0, "Current Streak": 0, "Best Streak": 0,
                    "Total Tasks Completed": 0, "Total Focus Minutes": 0, "Total Habits Completed": 0,
                    "Weekly Completion Rate": 0}
        for key, value in defaults.items():
            try:
                row[key] = type(value)(row.get(key, value) or value)
            except (ValueError, TypeError):
                row[key] = value
        settings = self.store.get("SETTINGS", {"User ID": user_id}) or {}
        try:
            row["Current Level"] = level_from_xp(
                row["Total XP"],
                max(1, int(float(settings.get("Level Base XP", 100) or 100))),
                min(3, max(1, int(float(settings.get("Level Curve", 2) or 2)))),
                min(500, max(2, int(float(settings.get("Level Cap", 100) or 100)))),
            )
        except (TypeError, ValueError):
            row["Current Level"] = level_from_xp(row["Total XP"])
        return row

    def award(self, user_id: str, amount: int, source: str, description: str,
              task_id: str = "", transaction_id: str | None = None, transaction_date: str | None = None,
              update_stats: bool = True, update_summary: bool = True) -> bool:
        amount = max(0, int(amount))
        if not transaction_id:
            transaction_id = new_id()
        existing = self.store.get("XP_HISTORY", {"Transaction ID": transaction_id})
        if existing and existing.get("User ID") != user_id:
            raise PermissionError("XP transaction ID belongs to another account.")
        settings = self.store.get("SETTINGS", {"User ID": user_id}) or {}
        if not existing:
            try:
                multiplier = max(0.0, min(5.0, float(settings.get("XP Multiplier", 1) or 1)))
            except (ValueError, TypeError):
                multiplier = 1.0
            awarded = int(round(amount * multiplier))
            record_date = transaction_date or today_for_timezone(settings.get("Timezone") or "Asia/Kolkata").isoformat()
            self.store.upsert("XP_HISTORY", {
                "Transaction ID": transaction_id, "User ID": user_id, "Date": record_date,
                "Source": source, "Task ID": task_id, "XP Earned": awarded, "XP Deducted": 0,
                "Description": description,
            })
            # Increment the compact daily summary from this newly appended ledger
            # transaction. Never scan the complete XP_HISTORY worksheet here.
            if update_summary:
                from .summary_service import SummaryService
                SummaryService(self.store).adjust(record_date, **{"XP Earned": awarded})
        if not update_stats:
            return existing is None
        # Rebuild the balance from the unique transaction ledger even for an
        # already-seen transaction. This repairs a prior interrupted write
        # where XP_HISTORY succeeded but USER_STATS did not.
        ledger = self.store.list_records("XP_HISTORY", {"User ID": user_id})
        total = sum(int(float(r.get("XP Earned", 0) or 0)) - int(float(r.get("XP Deducted", 0) or 0)) for r in ledger)
        stats = self.stats(user_id)
        stats["Total XP"] = max(0, total)
        try:
            level_base = max(1, int(float(settings.get("Level Base XP", 100) or 100)))
            level_curve = min(3, max(1, int(float(settings.get("Level Curve", 2) or 2))))
            level_cap = min(500, max(2, int(float(settings.get("Level Cap", 100) or 100))))
        except (TypeError, ValueError):
            level_base, level_curve, level_cap = 100, 2, 100
        stats["Current Level"] = level_from_xp(stats["Total XP"], level_base, level_curve, level_cap)
        stats["Updated At"] = now_iso(settings.get("Timezone") or "Asia/Kolkata")
        self.store.upsert("USER_STATS", stats)
        return existing is None

    def check_achievements(self, user_id: str) -> list[str]:
        stats = self.stats(user_id)
        sessions = [r for r in self.store.list_records("FOCUS_SESSIONS", {"User ID":user_id})
                    if r.get("Session Status") == "Completed"]
        completed_goals = [r for r in self.store.list_records("GOALS", {"User ID":user_id})
                           if r.get("Status") == "Completed"]
        weekly_rate = float(stats.get("Weekly Completion Rate", 0) or 0)
        achievements = self.store.list_records("ACHIEVEMENTS", {"User ID": user_id})
        known = {r.get("Achievement Code") for r in achievements}
        values = {
            "first_task": int(stats["Total Tasks Completed"]), "tasks_10": int(stats["Total Tasks Completed"]),
            "tasks_100": int(stats["Total Tasks Completed"]), "streak_7": int(stats["Current Streak"]),
            "streak_30": int(stats["Current Streak"]), "focus_10": int(stats["Total Focus Minutes"]),
            "focus_100_sessions": len(sessions), "goal_achiever": len(completed_goals),
            "weekly_perfect": 100 if weekly_rate >= 100 and int(stats["Total Tasks Completed"]) > 0 else 0,
        }
        unlocked = []
        for code, name, threshold, reward in ACHIEVEMENT_RULES:
            if values.get(code, 0) >= threshold:
                aid = stable_id("achievement", user_id, code)
                if code not in known:
                    self.store.upsert("ACHIEVEMENTS", {"Achievement ID": aid, "User ID": user_id,
                        "Achievement Code": code, "Achievement Name": name, "Unlocked Date": today_for_timezone().isoformat(),
                        "XP Reward": reward})
                    unlocked.append(name)
                self.award(user_id, reward, "achievement", f"Achievement: {name}", transaction_id=stable_id("xp-achievement", user_id, code))
        return unlocked
