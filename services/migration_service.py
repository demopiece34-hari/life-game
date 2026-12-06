from __future__ import annotations
import json
from pathlib import Path
from datetime import date
from utils.ids import stable_id
from utils.dates import now_iso
from config import LEGACY_TASKS
from utils.calculations import level_from_xp


class MigrationService:
    """Idempotently import the legacy single-user data.json into the new schema."""
    def __init__(self, store):
        self.store = store

    def migrate(self, source_path: str | Path, user: dict) -> dict:
        path = Path(source_path)
        if not path.exists():
            raise FileNotFoundError(f"Legacy file not found: {path}")
        legacy = json.loads(path.read_text(encoding="utf-8"))
        uid = user["User ID"]
        summary = {"tasks": 0, "completions": 0, "reviews": 0, "xp_records": 0,
                   "habits": 0, "goals": 0, "water_records": 0, "budget_records": 0, "mood_records": 0}
        user_updates = dict(user)
        if legacy.get("name"):
            user_updates["Display Name"] = legacy.get("name")
        if legacy.get("avatar"):
            user_updates["Avatar"] = legacy.get("avatar")
        self.store.upsert("USERS", user_updates)
        old_settings = self.store.get("SETTINGS", {"User ID":uid}) or {"User ID":uid}
        old_settings["Theme"] = legacy.get("theme", old_settings.get("Theme", "Dark"))
        self.store.upsert("SETTINGS", old_settings)

        task_names: dict[str, tuple[str, str, int, str, list[str]]] = {}
        for group, (category, names, xp) in LEGACY_TASKS.items():
            for name in names:
                repeat = "Selected weekdays" if group == "Weekend" else "Daily"
                days = ["Saturday", "Sunday"] if group == "Weekend" else []
                task_names[name] = (category, repeat, xp, group, days)
        for name in legacy.get("custom_tasks", []) or []:
            task_names[str(name)] = ("Personal", "Daily", int((legacy.get("custom_task_xp") or {}).get(name, 10)), "Custom", [])
        for name in legacy.get("dream_steps", []) or []:
            task_names[str(name)] = ("Goals", "One-time", 20, "Dream Steps", [])

        task_ids = {}
        task_records = []
        legacy_goal_id = stable_id("legacy-dream-goal", uid) if legacy.get("dream") else ""
        for name, (category, repeat, xp, group, days) in task_names.items():
            tid = stable_id("legacy-task", uid, name)
            task_ids[name] = tid
            task_records.append({"Task ID": tid, "User ID": uid, "Task Name": name, "Description": f"Imported from legacy category: {group}",
                "Category": category, "Priority": "Medium", "XP Reward": xp, "Estimated Duration": 0,
                "Difficulty": "Medium", "Repeat Type": repeat, "Scheduled Weekdays": days,
                "Start Date": legacy.get("start_date", date.today().isoformat()), "End Date": "", "Deadline": "",
                "Status": "Active", "Archived": False, "Created Date": now_iso(), "Updated Date": now_iso(),
                "Goal ID": legacy_goal_id if group == "Dream Steps" else "", "Parent Task ID": "", "Repeat Interval Days": 1, "Goal Progress Value": 1,
                "Tags": ["legacy-import", group], "Is Template": False})
        self.store.upsert_many("TASKS", task_records)
        summary["tasks"] = len(task_records)

        for day, statuses in (legacy.get("temp_progress") or {}).items():
            if not isinstance(statuses, dict):
                continue
            for name, checked in statuses.items():
                if name not in task_ids:
                    continue
                cid = stable_id("task-completion", uid, task_ids[name], day)
                record = {"Completion ID": cid, "User ID": uid, "Task ID": task_ids[name], "Scheduled Date": day,
                    "Completed Date": f"{day}T00:00:00", "Completion Status": "Completed" if checked else "Skipped",
                    "XP Awarded": int(task_names[name][2]) if checked else 0, "Duration": 0,
                    "Notes": "Imported from legacy daily checkboxes", "Verification Status": "Legacy self-report"}
                self.store.upsert("TASK_COMPLETIONS", record)
                summary["completions"] += 1

        for day, score in (legacy.get("history") or {}).items():
            review_id = stable_id("legacy-review", uid, day)
            self.store.upsert("DAILY_REVIEWS", {"Review ID": review_id, "User ID": uid, "Date": day,
                "Completed Tasks": "", "Planned Tasks": "", "Completion Rate": score,
                "XP Earned": 0, "Mood": (legacy.get("moods") or {}).get(day, ""),
                "Daily Reflection": "Imported legacy final-save score; task-level details were not present.",
                "Tomorrow Plan": "", "Focus Minutes": 0, "Habit Completion Rate": 0})
            summary["reviews"] += 1

        old_xp = max(0, int(legacy.get("xp", 0) or 0))
        old_stats = self.store.get("USER_STATS", {"User ID": uid}) or {"User ID": uid}
        try:
            base_xp = max(1, int(float(old_settings.get("Level Base XP", 100) or 100)))
            level_curve = min(3, max(1, int(float(old_settings.get("Level Curve", 2) or 2))))
            level_cap = min(500, max(2, int(float(old_settings.get("Level Cap", 100) or 100))))
        except (TypeError, ValueError):
            base_xp, level_curve, level_cap = 100, 2, 100
        old_stats.update({"Total XP": old_xp, "Current Level": level_from_xp(old_xp, base_xp, level_curve, level_cap),
            "Current Streak": int(legacy.get("streak", 0) or 0), "Best Streak": int(legacy.get("best_streak", 0) or 0),
            "Legacy Points Balance": max(0, int(legacy.get("points", 0) or 0)),
            "Total Tasks Completed": sum(1 for r in self.store.list_records("TASK_COMPLETIONS", {"User ID": uid}, use_cache=False) if r.get("Completion Status") == "Completed"),
            "Updated At": now_iso()})
        self.store.upsert("USER_STATS", old_stats)
        for index, badge_name in enumerate(legacy.get("badges", []) or []):
            if not str(badge_name).strip():
                continue
            code = f"legacy_badge_{stable_id(str(badge_name))[:12]}"
            self.store.upsert("ACHIEVEMENTS", {"Achievement ID":stable_id("legacy-achievement", uid, badge_name),
                "User ID":uid, "Achievement Code":code, "Achievement Name":str(badge_name)[:120],
                "Unlocked Date":legacy.get("start_date", date.today().isoformat()), "XP Reward":0})

        if old_xp:
            tx = stable_id("legacy-xp-balance", uid)
            self.store.upsert("XP_HISTORY", {"Transaction ID": tx, "User ID": uid,
                "Date": legacy.get("start_date", date.today().isoformat()), "Source": "legacy_import",
                "Task ID": "", "XP Earned": old_xp, "XP Deducted": 0,
                "Description": "Imported XP balance snapshot; not a per-day breakdown."})
            summary["xp_records"] = 1

        for day, glasses in (legacy.get("water_logs") or {}).items():
            self.store.upsert("WATER_TRACKER", {"Water Record ID": stable_id("legacy-water", uid, day),
                "User ID": uid, "Date": day, "Target": 8, "Total Intake": glasses,
                "Progress": round(min(100, float(glasses or 0) / 8 * 100), 1)})
            summary["water_records"] += 1

        for day, mood in (legacy.get("moods") or {}).items():
            self.store.upsert("MOOD_LOGS", {"Mood Log ID": stable_id("legacy-mood", uid, day),
                "User ID": uid, "Date": day, "Mood": mood, "Energy Level": 5,
                "Notes": "Imported mood record; energy level was not captured."})
            summary["mood_records"] += 1

        money = legacy.get("money") or {}
        for kind in ("income", "expense"):
            for index, item in enumerate(money.get(kind, []) or []):
                txid = stable_id("legacy-budget", uid, kind, index, item.get("date", ""), item.get("amount", 0), item.get("note", ""))
                self.store.upsert("BUDGET_TRACKER", {"Transaction ID": txid, "User ID": uid,
                    "Date": item.get("date", date.today().isoformat()), "Type": kind.title(),
                    "Category": "Legacy", "Amount": item.get("amount", 0), "Description": item.get("note", "")})
                summary["budget_records"] += 1

        if legacy.get("dream"):
            gid = legacy_goal_id
            dream_done = sum(1 for r in self.store.list_records("TASK_COMPLETIONS", {"User ID": uid}, use_cache=False)
                             if r.get("Completion Status") == "Completed" and r.get("Task ID") in [task_ids.get(s) for s in legacy.get("dream_steps", [])])
            dream_target = max(1, len(legacy.get("dream_steps", []) or []))
            self.store.upsert("GOALS", {"Goal ID": gid, "User ID": uid, "Goal Name": str(legacy["dream"])[:120],
                "Description": "Imported from the legacy Dream page.", "Category": "Personal",
                "Start Date": legacy.get("start_date", date.today().isoformat()), "Deadline": "",
                "Target Value": max(1, len(legacy.get("dream_steps", []) or [])),
                "Current Value": dream_done, "Manual Base Value": 0,
                "Progress": round(min(100, dream_done / dream_target * 100), 1),
                "Status": "Completed" if dream_done >= dream_target else "Active", "Priority": "High", "Goal Type": "Long-term", "Unit": "steps"})
            summary["goals"] += 1

        return summary
