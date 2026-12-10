from __future__ import annotations
from datetime import date
from utils.ids import new_id, stable_id


class GoalService:
    def __init__(self, store):
        self.store = store
        from .xp_service import XPService
        self.xp = XPService(store)

    def list_goals(self, user_id: str):
        return self.store.list_records("GOALS", {"User ID": user_id})

    def create(self, user_id: str, name: str, description: str, category: str, start: date,
               deadline: date | None, target: float, priority: str = "Medium", goal_type: str = "Long-term", unit: str = "steps"):
        if not name.strip():
            raise ValueError("Goal name is required.")
        target = max(0.0001, float(target))
        goal = {"Goal ID": new_id(), "User ID": user_id, "Goal Name": name.strip()[:120],
                "Description": description[:2000], "Category": category, "Start Date": start.isoformat(),
                "Deadline": deadline.isoformat() if deadline else "", "Target Value": target,
                "Current Value": 0, "Manual Base Value": 0, "Progress": 0, "Status": "Active", "Priority": priority,
                "Goal Type": goal_type, "Unit": unit}
        self.store.upsert("GOALS", goal)
        self._snapshot(goal, "created")
        return goal

    def update_progress(self, user_id: str, goal_id: str, current: float):
        goal = self.store.get("GOALS", {"Goal ID": goal_id})
        if not goal or goal.get("User ID") != user_id:
            raise PermissionError("Goal not found for this account.")
        target = max(0.0001, float(goal.get("Target Value", 1) or 1))
        previous_value = float(goal.get("Current Value", 0) or 0)
        requested_value = max(0, float(current))
        linked_tasks = {r.get("Task ID"): r for r in self.store.list_records("TASKS", {"User ID":user_id})
                        if r.get("Goal ID") == goal_id}
        completed = [r for r in self.store.list_records("TASK_COMPLETIONS", {"User ID":user_id})
                     if r.get("Completion Status") == "Completed" and r.get("Task ID") in linked_tasks]
        task_value = sum(max(0.0, float(linked_tasks[r["Task ID"]].get("Goal Progress Value", 1) or 0)) for r in completed)
        goal["Manual Base Value"] = max(0, requested_value - task_value)
        goal["Current Value"] = requested_value
        goal["Progress"] = min(100, round(requested_value / target * 100, 1))
        goal["Status"] = "Completed" if requested_value >= target else "Active"
        self.store.upsert("GOALS", goal)
        self._snapshot(goal, "manual_update")
        self._sync_milestones(goal)
        if float(goal["Current Value"]) >= target:
            settings = self.store.get("SETTINGS", {"User ID":user_id}) or {}
            reward = max(0, int(float(settings.get("XP Goal Milestone", 100) or 100)))
            self.xp.award(user_id, reward, "goal_milestone", f"Goal completed: {goal.get('Goal Name', '')}",
                          transaction_id=stable_id("xp-goal-complete", user_id, goal_id))
        return goal

    def _sync_milestones(self, goal: dict):
        rows = self.store.list_records("GOAL_MILESTONES", {"User ID":goal["User ID"]})
        changed = []
        for milestone in rows:
            if milestone.get("Goal ID") != goal["Goal ID"]:
                continue
            target = max(0.0, float(milestone.get("Target Value", 0) or 0))
            current = min(float(goal.get("Current Value", 0) or 0), target)
            milestone["Current Value"] = current
            if current >= target:
                milestone["Status"] = "Completed"
                milestone["Completed Date"] = milestone.get("Completed Date") or date.today().isoformat()
            else:
                milestone["Status"] = "Active"
                milestone["Completed Date"] = ""
            changed.append(milestone)
        # One worksheet-scoped batch instead of an API write inside the loop.
        if changed:
            self.store.upsert_many("GOAL_MILESTONES", changed)

    def _snapshot(self, goal: dict, source: str):
        from utils.dates import today_for_timezone
        settings = self.store.get("SETTINGS", {"User ID":goal["User ID"]}) or {}
        day = today_for_timezone(settings.get("Timezone") or "Asia/Kolkata").isoformat()
        self.store.upsert("GOAL_PROGRESS_HISTORY", {"Snapshot ID":stable_id("goal-progress", goal["User ID"], goal["Goal ID"], day, source),
            "User ID":goal["User ID"], "Goal ID":goal["Goal ID"], "Date":day,
            "Current Value":goal.get("Current Value", 0), "Target Value":goal.get("Target Value", 0),
            "Progress":goal.get("Progress", 0), "Source":source})

    def add_milestone(self, user_id: str, goal_id: str, name: str, target: float, deadline: date | None = None):
        goal = self.store.get("GOALS", {"Goal ID": goal_id})
        if not goal or goal.get("User ID") != user_id:
            raise PermissionError("Goal not found for this account.")
        milestone = {"Milestone ID": new_id(), "User ID": user_id, "Goal ID": goal_id,
                     "Milestone Name": name[:120], "Target Value": max(0, float(target)),
                     "Current Value": 0, "Deadline": deadline.isoformat() if deadline else "",
                     "Status": "Active", "Completed Date": ""}
        self.store.upsert("GOAL_MILESTONES", milestone)
        self._sync_milestones(goal)
        return self.store.get("GOAL_MILESTONES", {"Milestone ID": milestone["Milestone ID"]}) or milestone
