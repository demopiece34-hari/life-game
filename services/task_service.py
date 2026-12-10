from __future__ import annotations
from datetime import date, datetime
from utils.ids import new_id, stable_id
from utils.dates import now_iso
from utils.calculations import is_scheduled, completion_rate, current_streak
from utils.dates import today_for_timezone
from utils.validation import clean_text
from .xp_service import XPService

TASK_STATUSES = {"Active", "In Progress", "Completed", "Skipped", "Archived"}
PRIORITIES = {"Low", "Medium", "High", "Urgent"}


class TaskService:
    def __init__(self, store):
        self.store = store
        self.xp = XPService(store)

    def list_tasks(self, user_id: str, include_archived: bool = False) -> list[dict]:
        rows = self.store.list_records("TASKS", {"User ID": user_id})
        if not include_archived:
            rows = [r for r in rows if str(r.get("Archived", "FALSE")).lower() not in {"true", "yes", "1"} and r.get("Status") != "Archived"]
        return rows

    def save_task(self, user_id: str, values: dict, task_id: str | None = None) -> dict:
        name = clean_text(values.get("Task Name"), 120)
        if not name:
            raise ValueError("Task name is required.")
        priority = values.get("Priority", "Medium")
        if priority not in PRIORITIES:
            raise ValueError("Invalid priority.")
        if "XP Reward" in values:
            default_reward = values.get("XP Reward", 10)
        else:
            user_settings = self.store.get("SETTINGS", {"User ID":user_id}) or {}
            difficulty_key = str(values.get("Difficulty", "Medium")).lower()
            default_reward = user_settings.get({"easy":"XP Easy","hard":"XP Hard"}.get(difficulty_key, "XP Medium"), 25)
        reward = max(0, min(10000, int(float(default_reward or 0))))
        estimated = max(0, min(1440, int(values.get("Estimated Duration", 0))))
        repeat = values.get("Repeat Type", "One-time")
        old = self.store.get("TASKS", {"Task ID": task_id}) if task_id else None
        status_value = values.get("Status", (old or {}).get("Status", "Active"))
        if status_value not in {"Active", "In Progress", "Completed", "Skipped", "Archived"}:
            raise ValueError("Invalid task status.")
        allowed_repeat = {"One-time", "Daily", "Weekly", "Selected weekdays", "Monthly", "Custom interval", "Deadline-based"}
        if repeat not in allowed_repeat:
            raise ValueError("Invalid repeat schedule.")
        now = now_iso()
        if old and old.get("User ID") != user_id:
            raise PermissionError("You cannot edit this task.")
        goal_id = str(values.get("Goal ID", (old or {}).get("Goal ID", "")) or "")
        parent_id = str(values.get("Parent Task ID", (old or {}).get("Parent Task ID", "")) or "")
        # Goal ID is stored by reference without reading GOALS from the Tasks module.
        # Goal existence/progress is reconciled when the Goals module is opened/updated.
        if parent_id:
            parent = self.store.get("TASKS", {"Task ID": parent_id})
            if not parent or parent.get("User ID") != user_id:
                raise PermissionError("The parent task does not belong to this account.")
        record = {
            **(old or {}), "Task ID": task_id or new_id(), "User ID": user_id, "Task Name": name,
            "Description": clean_text(values.get("Description", ""), 2000),
            "Category": clean_text(values.get("Category", "Personal"), 80) or "Personal",
            "Priority": priority, "XP Reward": reward, "Estimated Duration": estimated,
            "Difficulty": values.get("Difficulty", "Medium"), "Repeat Type": repeat,
            "Scheduled Weekdays": values.get("Scheduled Weekdays", []),
            "Start Date": str(values.get("Start Date") or date.today().isoformat()),
            "End Date": str(values.get("End Date") or ""), "Deadline": str(values.get("Deadline") or ""),
            "Status": status_value, "Archived": status_value == "Archived",
            "Created Date": (old or {}).get("Created Date", now), "Updated Date": now,
            "Goal ID": goal_id, "Parent Task ID": parent_id,
            "Repeat Interval Days": max(1, int(values.get("Repeat Interval Days", 1) or 1)),
            "Goal Progress Value": max(0, float(values.get("Goal Progress Value", 1) or 0)),
            "Tags": values.get("Tags", []), "Is Template": bool(values.get("Is Template", False)),
        }
        self.store.upsert("TASKS", record)
        # Single-user low-call mode: routine task edits write TASKS only.
        # AUDIT_LOG remains in the schema for legacy history, but is not appended
        # on every normal task operation.
        return record

    def scheduled_tasks(self, user_id: str, day: date) -> list[dict]:
        return [task for task in self.list_tasks(user_id) if is_scheduled(task, day)]

    def completion(self, user_id: str, task_id: str, scheduled_date: date) -> dict | None:
        cid = stable_id("task-completion", user_id, task_id, scheduled_date.isoformat())
        row = self.store.get("TASK_COMPLETIONS", {"Completion ID": cid})
        return row if row and row.get("User ID") == user_id else None

    def complete(self, user_id: str, task_id: str, scheduled_date: date, duration: int = 0, notes: str = "") -> tuple[bool, dict]:
        task = self.store.get("TASKS", {"Task ID": task_id})
        if not task or task.get("User ID") != user_id:
            raise PermissionError("Task not found for this account.")
        cid = stable_id("task-completion", user_id, task_id, scheduled_date.isoformat())
        existing = self.store.get("TASK_COMPLETIONS", {"Completion ID": cid})
        created = not (existing and existing.get("Completion Status") == "Completed")
        # On repair/replay, use the reward frozen in the original completion
        # record, not the task's current reward after an edit.
        if not created:
            reward = max(0, int(float(existing.get("XP Awarded", 0) or 0)))
        else:
            reward = max(0, int(float(task.get("XP Reward", 0) or 0)))
        completion = existing if not created else {
            "Completion ID": cid, "User ID": user_id, "Task ID": task_id,
            "Scheduled Date": scheduled_date.isoformat(), "Completed Date": now_iso(),
            "Completion Status": "Completed", "XP Awarded": reward, "Duration": max(0, int(duration)),
            "Notes": clean_text(notes, 1000), "Verification Status": "Self-reported",
        }
        if created:
            self.store.upsert("TASK_COMPLETIONS", completion)
        # Replay the stable XP transaction even on a duplicate click. XPService
        # repairs USER_STATS from the ledger if an earlier write was interrupted.
        transaction_id = stable_id("xp-task", cid)
        self.xp.award(user_id, reward, "task", f"Completed: {task.get('Task Name', '')}", task_id,
                      transaction_id, scheduled_date.isoformat(), update_stats=False, update_summary=False)
        goal_id = task.get("Goal ID", "")
        if goal_id:
            # Recompute from durable completion records. A retry repairs goal
            # progress instead of applying the same completion twice.
            self._increment_goal(user_id, goal_id)
        self._refresh_user_stats(user_id)
        from .summary_service import SummaryService
        # These two worksheets are already cached in this completion workflow.
        # Reconcile both counters with one DAILY_SUMMARIES write.
        cached_completions = self.store.list_records("TASK_COMPLETIONS")
        cached_xp = self.store.list_records("XP_HISTORY")
        SummaryService(self.store).reconcile_task_day(scheduled_date, cached_completions, cached_xp)
        return created, completion

    def mark_skipped(self, user_id: str, task_id: str, scheduled_date: date, notes: str = "") -> dict:
        task = self.store.get("TASKS", {"Task ID": task_id})
        if not task or task.get("User ID") != user_id:
            raise PermissionError("Task not found for this account.")
        cid = stable_id("task-completion", user_id, task_id, scheduled_date.isoformat())
        existing = self.store.get("TASK_COMPLETIONS", {"Completion ID": cid})
        if existing and existing.get("Completion Status") == "Completed":
            raise ValueError("A completed task cannot be changed to skipped; use an authorized correction workflow.")
        record = {"Completion ID": cid, "User ID": user_id, "Task ID": task_id,
                  "Scheduled Date": scheduled_date.isoformat(), "Completed Date": "",
                  "Completion Status": "Skipped", "XP Awarded": 0, "Duration": 0,
                  "Notes": clean_text(notes, 1000), "Verification Status": "Self-reported"}
        self.store.upsert("TASK_COMPLETIONS", record)
        return record

    def archive(self, user_id: str, task_id: str, archived: bool = True) -> None:
        task = self.store.get("TASKS", {"Task ID": task_id})
        if not task or task.get("User ID") != user_id:
            raise PermissionError("Task not found for this account.")
        task["Archived"] = archived
        task["Status"] = "Archived" if archived else "Active"
        task["Updated Date"] = now_iso()
        self.store.upsert("TASKS", task)

    def delete(self, user_id: str, task_id: str) -> None:
        task = self.store.get("TASKS", {"Task ID": task_id})
        if not task or task.get("User ID") != user_id:
            raise PermissionError("Task not found for this account.")
        if self.store.list_records("TASK_COMPLETIONS", {"Task ID": task_id}):
            raise ValueError("This task has history. Archive it instead to preserve records.")
        self.store.delete("TASKS", {"Task ID": task_id})

    def duplicate(self, user_id: str, task_id: str) -> dict:
        task = self.store.get("TASKS", {"Task ID": task_id})
        if not task or task.get("User ID") != user_id:
            raise PermissionError("Task not found for this account.")
        clone = dict(task)
        clone.pop("Task ID", None)
        clone["Task Name"] = f"{task.get('Task Name', 'Task')} (copy)"
        return self.save_task(user_id, clone)

    def _increment_goal(self, user_id: str, goal_id: str) -> None:
        goal = self.store.get("GOALS", {"Goal ID": goal_id})
        if not goal or goal.get("User ID") != user_id:
            return
        user_tasks = {r.get("Task ID"): r for r in self.list_tasks(user_id, include_archived=True)
                      if r.get("Goal ID") == goal_id}
        completions = [r for r in self.store.list_records("TASK_COMPLETIONS", {"User ID": user_id})
                       if r.get("Completion Status") == "Completed" and r.get("Task ID") in user_tasks]
        task_contribution = sum(max(0.0, float(user_tasks[r["Task ID"]].get("Goal Progress Value", 1) or 0)) for r in completions)
        manual_base = max(0.0, float(goal.get("Manual Base Value", 0) or 0))
        previous_value = float(goal.get("Current Value", 0) or 0)
        current = manual_base + task_contribution
        target = max(0.0001, float(goal.get("Target Value", 1) or 1))
        goal["Current Value"] = current
        goal["Progress"] = min(100, round(current / target * 100, 1))
        goal["Status"] = "Completed" if current >= target else "Active"
        self.store.upsert("GOALS", goal)
        day = today_for_timezone().isoformat()
        self.store.upsert("GOAL_PROGRESS_HISTORY", {"Snapshot ID":stable_id("goal-progress", user_id, goal_id, day, "task_completion"),
            "User ID":user_id, "Goal ID":goal_id, "Date":day, "Current Value":current,
            "Target Value":target, "Progress":goal["Progress"], "Source":"task_completion"})
        if current >= target:
            goal_settings = self.store.get("SETTINGS", {"User ID":user_id}) or {}
            reward = max(0, int(float(goal_settings.get("XP Goal Milestone", 100) or 100)))
            self.xp.award(user_id, reward, "goal_milestone", f"Goal completed: {goal.get('Goal Name', '')}",
                          transaction_id=stable_id("xp-goal-complete", user_id, goal_id))
        from .goal_service import GoalService
        GoalService(self.store)._sync_milestones(goal)

    def _refresh_user_stats(self, user_id: str):
        rows = [r for r in self.store.list_records("TASK_COMPLETIONS", {"User ID":user_id})
                if r.get("Completion Status") == "Completed"]
        active_dates = {r.get("Scheduled Date", "")[:10] for r in rows if r.get("Scheduled Date")}
        today = today_for_timezone()
        current = current_streak(active_dates, today)
        best = 0
        run = 0
        previous = None
        for raw in sorted(active_dates):
            try:
                from datetime import date as _date
                day = _date.fromisoformat(raw)
            except Exception:
                continue
            run = run + 1 if previous and (day - previous).days == 1 else 1
            best = max(best, run)
            previous = day
        stats = self.xp.stats(user_id)
        # XP_HISTORY is the one additional worksheet required by XP calculation.
        # It is loaded once and reused from cache; retries can repair a partially
        # completed stats write without double-adding a reward.
        ledger = self.store.list_records("XP_HISTORY")
        stats["Total XP"] = max(0, sum(
            int(float(r.get("XP Earned", 0) or 0)) - int(float(r.get("XP Deducted", 0) or 0))
            for r in ledger
        ))
        from utils.calculations import level_from_xp
        settings = self.store.get("SETTINGS", {"User ID": user_id}) or {}
        stats["Current Level"] = level_from_xp(stats["Total XP"], int(float(settings.get("Level Base XP",100) or 100)),
            int(float(settings.get("Level Curve",2) or 2)), int(float(settings.get("Level Cap",100) or 100)))
        stats["Current Streak"] = current
        stats["Best Streak"] = max(best, int(stats.get("Best Streak", 0)))
        stats["Total Tasks Completed"] = len(rows)
        start = today - __import__("datetime").timedelta(days=6)
        tasks = self.list_tasks(user_id)
        planned = completed = 0
        completion_set = {(r.get("Task ID"), r.get("Scheduled Date", "")[:10]) for r in rows}
        for offset in range(7):
            day = start + __import__("datetime").timedelta(days=offset)
            scheduled = [t for t in tasks if is_scheduled(t, day)]
            planned += len(scheduled)
            completed += sum(1 for t in scheduled if (t.get("Task ID"), day.isoformat()) in completion_set)
        stats["Weekly Completion Rate"] = completion_rate(completed, planned)
        stats["Updated At"] = now_iso()
        self.store.upsert("USER_STATS", stats)

    def _audit(self, user_id: str, action: str, entity: str, entity_id: str, details: str) -> None:
        self.store.upsert("AUDIT_LOG", {"Event ID": new_id(), "User ID": user_id,
            "Timestamp": now_iso(), "Action": action, "Entity": entity,
            "Entity ID": entity_id, "Details": details[:500]})
