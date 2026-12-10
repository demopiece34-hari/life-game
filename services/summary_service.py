"""Incremental daily summaries used by the dashboard to avoid history scans."""
from __future__ import annotations
from datetime import date
from utils.ids import stable_id
from utils.dates import now_iso


class SummaryService:
    def __init__(self, store):
        self.store = store

    def adjust(self, day: str | date, **deltas) -> dict:
        day_value = day.isoformat() if isinstance(day, date) else str(day)[:10]
        summary_id = stable_id("daily-summary", day_value)
        row = self.store.get("DAILY_SUMMARIES", {"Summary ID": summary_id}) or {
            "Summary ID": summary_id, "Date": day_value, "Planned Tasks": 0,
            "Completed Tasks": 0, "Completion Rate": 0, "XP Earned": 0,
            "Focus Minutes": 0, "Habits Completed": 0, "Productivity Score": 0,
        }
        for field, delta in deltas.items():
            if field not in {"Planned Tasks", "Completed Tasks", "XP Earned", "Focus Minutes", "Habits Completed"}:
                continue
            row[field] = max(0, int(float(row.get(field, 0) or 0)) + int(delta))
        planned = max(0, int(float(row.get("Planned Tasks", 0) or 0)))
        completed = max(0, int(float(row.get("Completed Tasks", 0) or 0)))
        row["Completion Rate"] = round(min(100, completed / planned * 100), 1) if planned else 0
        row["Updated At"] = now_iso()
        self.store.upsert("DAILY_SUMMARIES", row)
        return row

    def set_planned(self, day: str | date, count: int) -> dict:
        day_value = day.isoformat() if isinstance(day, date) else str(day)[:10]
        summary_id = stable_id("daily-summary", day_value)
        row = self.store.get("DAILY_SUMMARIES", {"Summary ID": summary_id}) or {
            "Summary ID": summary_id, "Date": day_value, "Completed Tasks": 0,
            "XP Earned": 0, "Focus Minutes": 0, "Habits Completed": 0,
        }
        row["Planned Tasks"] = max(0, int(count))
        completed = max(0, int(float(row.get("Completed Tasks", 0) or 0)))
        row["Completion Rate"] = round(min(100, completed / count * 100), 1) if count else 0
        row["Updated At"] = now_iso()
        self.store.upsert("DAILY_SUMMARIES", row)
        return row
    def reconcile_task_day(self, day: str | date, completions=None, xp_history=None) -> dict:
        """Reconcile one date from caller-provided/cached completion and XP rows.

        Callers in the task workflow pass these already-cached worksheets, so no
        new read request is made. Both daily counters are written in one upsert.
        """
        day_value = day.isoformat() if isinstance(day, date) else str(day)[:10]
        rows = completions if completions is not None else self.store.list_records("TASK_COMPLETIONS")
        completed_count = sum(1 for r in rows if r.get("Scheduled Date", "")[:10] == day_value
                              and r.get("Completion Status") == "Completed")
        summary_id = stable_id("daily-summary", day_value)
        row = self.store.get("DAILY_SUMMARIES", {"Summary ID": summary_id}) or {
            "Summary ID": summary_id, "Date": day_value, "Planned Tasks": 0,
            "Completed Tasks": 0, "Completion Rate": 0, "XP Earned": 0,
            "Focus Minutes": 0, "Habits Completed": 0, "Productivity Score": 0,
        }
        ledger = xp_history if xp_history is not None else self.store.list_records("XP_HISTORY")
        xp_total = sum(int(float(r.get("XP Earned", 0) or 0)) - int(float(r.get("XP Deducted", 0) or 0))
                       for r in ledger if r.get("Date", "")[:10] == day_value)
        planned = max(0, int(float(row.get("Planned Tasks", 0) or 0)))
        changed = (int(float(row.get("Completed Tasks", 0) or 0)) != completed_count
                   or int(float(row.get("XP Earned", 0) or 0)) != xp_total)
        if changed:
            row["Completed Tasks"] = completed_count
            row["XP Earned"] = xp_total
            row["Completion Rate"] = round(min(100, completed_count / planned * 100), 1) if planned else 0
            row["Updated At"] = now_iso()
            self.store.upsert("DAILY_SUMMARIES", row)
        return row
