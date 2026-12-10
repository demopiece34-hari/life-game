from __future__ import annotations
from datetime import date, timedelta
import json
import pandas as pd
from utils.calculations import is_scheduled, completion_rate
from utils.dates import date_range


class AnalyticsService:
    def __init__(self, store):
        self.store = store

    def user_records(self, sheet: str, user_id: str):
        return self.store.list_records(sheet)

    def daily_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        tasks = self.user_records("TASKS", user_id)
        completions = self.user_records("TASK_COMPLETIONS", user_id)
        xp_rows = self.user_records("XP_HISTORY", user_id)
        focus = self.user_records("FOCUS_SESSIONS", user_id)
        habits = self.user_records("HABIT_LOGS", user_id)
        completion_map = {(r.get("Task ID"), r.get("Scheduled Date")): r for r in completions}
        xp_by_date: dict[str, int] = {}
        for row in xp_rows:
            day = row.get("Date", "")[:10]
            xp_by_date[day] = xp_by_date.get(day, 0) + int(float(row.get("XP Earned", 0) or 0)) - int(float(row.get("XP Deducted", 0) or 0))
        focus_by_date: dict[str, int] = {}
        for row in focus:
            if row.get("Session Status") == "Completed":
                day = row.get("Date", "")[:10]
                focus_by_date[day] = focus_by_date.get(day, 0) + int(float(row.get("Duration", 0) or 0))
        habit_by_date: dict[str, int] = {}
        for row in habits:
            if row.get("Completion Status") == "Completed":
                day = row.get("Date", "")[:10]
                habit_by_date[day] = habit_by_date.get(day, 0) + 1
        rows = []
        for day in date_range(start, end):
            scheduled = [t for t in tasks if is_scheduled(t, day)]
            completed = sum(1 for t in scheduled if (completion_map.get((t.get("Task ID"), day.isoformat())) or {}).get("Completion Status") == "Completed")
            rows.append({"date": day, "planned": len(scheduled), "completed": completed,
                         "completion_rate": completion_rate(completed, len(scheduled)),
                         "xp": xp_by_date.get(day.isoformat(), 0),
                         "focus_minutes": focus_by_date.get(day.isoformat(), 0),
                         "habits_completed": habit_by_date.get(day.isoformat(), 0)})
        frame = pd.DataFrame(rows, columns=["date", "planned", "completed", "completion_rate", "xp", "focus_minutes", "habits_completed"])
        if not frame.empty:
            frame["date"] = pd.to_datetime(frame["date"])
        else:
            frame["date"] = pd.to_datetime(frame["date"])
        return frame

    def daily_summary_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        """Dashboard/planner path: TASKS + DAILY_SUMMARIES only, never raw history tabs."""
        summaries = self.store.list_records("DAILY_SUMMARIES")
        by_day = {r.get("Date", "")[:10]: r for r in summaries}
        tasks = self.store.list_records("TASKS")
        rows = []
        for day in date_range(start, end):
            raw = by_day.get(day.isoformat(), {})
            planned = sum(1 for task in tasks if is_scheduled(task, day))
            completed = int(float(raw.get("Completed Tasks", 0) or 0))
            rate = completion_rate(completed, planned)
            rows.append({"date": day, "planned": planned, "completed": completed,
                         "completion_rate": rate, "xp": int(float(raw.get("XP Earned", 0) or 0)),
                         "focus_minutes": int(float(raw.get("Focus Minutes", 0) or 0)),
                         "habits_completed": int(float(raw.get("Habits Completed", 0) or 0))})
        frame = pd.DataFrame(rows, columns=["date", "planned", "completed", "completion_rate", "xp", "focus_minutes", "habits_completed"])
        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    def category_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        tasks = {r["Task ID"]: r for r in self.user_records("TASKS", user_id)}
        completions = [r for r in self.user_records("TASK_COMPLETIONS", user_id)
                       if start.isoformat() <= r.get("Scheduled Date", "")[:10] <= end.isoformat() and r.get("Completion Status") == "Completed"]
        values: dict[str, int] = {}
        for row in completions:
            category = tasks.get(row.get("Task ID"), {}).get("Category", "Other") or "Other"
            values[category] = values.get(category, 0) + 1
        return pd.DataFrame([{"category": k, "completed": v} for k, v in sorted(values.items())], columns=["category", "completed"])

    def xp_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        records = self.user_records("XP_HISTORY", user_id)
        values: dict[str, int] = {}
        for row in records:
            d = row.get("Date", "")[:10]
            if start.isoformat() <= d <= end.isoformat():
                values[d] = values.get(d, 0) + int(float(row.get("XP Earned", 0) or 0)) - int(float(row.get("XP Deducted", 0) or 0))
        cumulative = sum(int(float(r.get("XP Earned", 0) or 0)) - int(float(r.get("XP Deducted", 0) or 0))
                         for r in records if r.get("Date", "")[:10] < start.isoformat())
        rows = []
        for day in date_range(start, end):
            cumulative += values.get(day.isoformat(), 0)
            rows.append({"date": day, "xp_earned": values.get(day.isoformat(), 0), "total_xp": cumulative})
        return pd.DataFrame(rows)

    def focus_category_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        values: dict[str, int] = {}
        for row in self.user_records("FOCUS_SESSIONS", user_id):
            day = row.get("Date", "")[:10]
            if start.isoformat() <= day <= end.isoformat() and row.get("Session Status") == "Completed":
                category = row.get("Focus Category", "Other") or "Other"
                values[category] = values.get(category, 0) + int(float(row.get("Duration", 0) or 0))
        return pd.DataFrame([{"category": k, "minutes": v} for k, v in sorted(values.items())], columns=["category", "minutes"])

    def goal_progress_frame(self, user_id: str, start: date, end: date) -> pd.DataFrame:
        goals = {g.get("Goal ID"):g.get("Goal Name", "Goal") for g in self.user_records("GOALS", user_id)}
        rows = [r for r in self.user_records("GOAL_PROGRESS_HISTORY", user_id)
                if start.isoformat() <= r.get("Date", "")[:10] <= end.isoformat()]
        return pd.DataFrame([{"date":r.get("Date"), "goal":goals.get(r.get("Goal ID"),r.get("Goal ID")),
                              "current":float(r.get("Current Value",0) or 0), "target":float(r.get("Target Value",0) or 0),
                              "progress":float(r.get("Progress",0) or 0), "source":r.get("Source","")} for r in rows])

    def insights(self, daily: pd.DataFrame, categories: pd.DataFrame, user_id: str) -> list[str]:
        insights = []
        if daily.empty:
            return insights
        start = pd.to_datetime(daily["date"]).min().date()
        end = pd.to_datetime(daily["date"]).max().date()
        observed = daily[(daily["planned"] > 0) | (daily["focus_minutes"] > 0) | (daily["habits_completed"] > 0)]
        if observed.empty:
            return insights
        if (observed["planned"] > 0).any():
            task_days = observed[observed["planned"] > 0]
            weekday_rates = task_days.assign(weekday=task_days["date"].dt.day_name()).groupby("weekday")["completion_rate"].mean()
            if not weekday_rates.empty:
                insights.append(f"Most productive weekday in this range: {weekday_rates.idxmax()} ({weekday_rates.max():.0f}% average completion).")
            insights.append(f"Average tasks completed per active day: {task_days['completed'].mean():.1f}.")
        if not categories.empty:
            best = categories.sort_values("completed", ascending=False).iloc[0]
            insights.append(f"Most completed task category: {best['category']} ({int(best['completed'])} completions).")
        total_focus = int(observed["focus_minutes"].sum())
        if total_focus:
            insights.append(f"Recorded focus time: {total_focus // 60}h {total_focus % 60}m across this range.")
        if not daily.empty:
            month_group = daily.assign(month=daily["date"].dt.to_period("M").astype(str)).groupby("month")["completed"].sum()
            if not month_group.empty and month_group.max() > 0:
                insights.append(f"Most productive month in this range: {month_group.idxmax()} ({int(month_group.max())} tasks completed).")
            weeks = max(1, ((daily["date"].max() - daily["date"].min()).days + 1) / 7)
            xp_total = int(daily["xp"].sum())
            insights.append(f"Average XP earned per week in this range: {xp_total / weeks:.1f}.")
        habit_rows = self.user_records("HABIT_LOGS", user_id)
        habit_rows = [r for r in habit_rows if start.isoformat() <= r.get("Date", "")[:10] <= end.isoformat()]
        if len(habit_rows) >= 3:
            habit_ids = {h.get("Habit ID"):h.get("Habit Name", "Habit") for h in self.user_records("HABITS", user_id)}
            counts = {}
            for row in habit_rows:
                hid = row.get("Habit ID", "")
                total, done = counts.get(hid, (0,0))
                counts[hid] = (total+1, done + (1 if row.get("Completion Status") == "Completed" else 0))
            consistency = {hid:(done / total * 100, total) for hid,(total,done) in counts.items() if total >= 2}
            if consistency:
                best_habit = max(consistency, key=lambda hid: consistency[hid][0])
                insights.append(f"Most consistent logged habit: {habit_ids.get(best_habit, 'Habit')} ({consistency[best_habit][0]:.0f}% of logged days).")
        if len(observed) >= 14:
            midpoint = max(1, len(observed) // 2)
            old = observed.iloc[:midpoint]["completion_rate"].mean()
            new = observed.iloc[midpoint:]["completion_rate"].mean()
            delta = new - old
            insights.append(f"Completion rate {'improved' if delta >= 0 else 'decreased'} by {abs(delta):.1f} percentage points between the first and second half of the range.")
        postponed = [r for r in self.user_records("TASK_COMPLETIONS", user_id) if r.get("Completion Status") == "Skipped"]
        if len(postponed) >= 3:
            task_counts: dict[str, int] = {}
            tasks = {r["Task ID"]: r.get("Task Name", "Task") for r in self.user_records("TASKS", user_id)}
            for row in postponed:
                tid = row.get("Task ID", "")
                task_counts[tid] = task_counts.get(tid, 0) + 1
            most = max(task_counts, key=task_counts.get)
            if task_counts[most] >= 3:
                insights.append(f"Frequently postponed task: {tasks.get(most, 'Task')} ({task_counts[most]} skips recorded).")
        return insights

    def productivity_score(self, user_id: str, start: date, end: date, weights: dict | None = None) -> tuple[float, dict]:
        daily = self.daily_frame(user_id, start, end)
        weights = weights or {"tasks": .35, "habits": .20, "focus": .20, "goals": .15, "planning": .10}
        planned_days = daily[daily["planned"] > 0] if not daily.empty else daily
        task = float(planned_days["completion_rate"].mean()) if not planned_days.empty else 0
        habits_rows = self.user_records("HABIT_LOGS", user_id)
        habit_days = [r for r in habits_rows if start.isoformat() <= r.get("Date", "")[:10] <= end.isoformat()]
        habit = (sum(1 for r in habit_days if r.get("Completion Status") == "Completed") / len(habit_days) * 100) if habit_days else 0
        settings = self.store.get("SETTINGS", {"User ID": user_id}) or {}
        focus_target = max(1, int(float(settings.get("Daily Focus Target", 60) or 60)) * max(1, (end - start).days + 1))
        focus = min(100, float(daily["focus_minutes"].sum()) / focus_target * 100) if not daily.empty else 0
        goals = self.user_records("GOALS", user_id)
        goals = [g for g in goals if g.get("Status") != "Archived"]
        goal_score = (sum(float(g.get("Progress", 0) or 0) for g in goals) / len(goals)) if goals else 0
        planning = min(100, float((daily["planned"] > 0).sum()) / max(1, (end - start).days + 1) * 100) if not daily.empty else 0
        components = {"tasks": round(task, 1), "habits": round(habit, 1), "focus": round(focus, 1),
                      "goals": round(goal_score, 1), "planning": round(planning, 1)}
        valid_weights = {k: max(0, float(weights.get(k, 0))) for k in components}
        total_weight = sum(valid_weights.values())
        score = sum(components[k] * valid_weights[k] for k in components) / total_weight if total_weight else 0
        return round(score, 1), components
