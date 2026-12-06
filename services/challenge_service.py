from __future__ import annotations
from datetime import date, timedelta
from utils.ids import stable_id
from utils.dates import now_iso, today_for_timezone
from .xp_service import XPService


class ChallengeService:
    """Idempotent weekly task and monthly focus challenges."""
    def __init__(self, store):
        self.store = store
        self.xp = XPService(store)

    def current(self, user_id: str) -> list[dict]:
        settings = self.store.get("SETTINGS", {"User ID":user_id}) or {}
        today = today_for_timezone(settings.get("Timezone") or "Asia/Kolkata")
        monday = today - timedelta(days=today.weekday())
        week_key = f"{monday.isocalendar().year}-W{monday.isocalendar().week:02d}"
        month_key = today.strftime("%Y-%m")
        definitions = [
            ("weekly_tasks", week_key, "Weekly consistency", max(1,int(float(settings.get("Weekly Challenge Task Target",10) or 10))), 100),
            ("monthly_focus", month_key, "Monthly focus minutes", max(1,int(float(settings.get("Monthly Challenge Focus Target",600) or 600))), 250),
        ]
        rows = []
        for kind, period, title, target, reward in definitions:
            cid = stable_id("challenge", user_id, kind, period)
            existing = self.store.get("CHALLENGES", {"Challenge ID":cid}) or {}
            rows.append({**existing, "Challenge ID":cid, "User ID":user_id, "Challenge Type":kind,
                         "Period Key":period, "Title":title, "Target":target, "Reward XP":reward,
                         "Status":existing.get("Status","Active"), "Reward Claimed":existing.get("Reward Claimed",False)})
        task_start = today - timedelta(days=today.weekday())
        task_end = task_start + timedelta(days=6)
        completions = [r for r in self.store.list_records("TASK_COMPLETIONS", {"User ID":user_id}, use_cache=False)
                       if r.get("Completion Status") == "Completed" and task_start.isoformat() <= r.get("Scheduled Date","")[:10] <= task_end.isoformat()]
        focus = [r for r in self.store.list_records("FOCUS_SESSIONS", {"User ID":user_id}, use_cache=False)
                 if r.get("Session Status") == "Completed" and r.get("Date","")[:10].startswith(month_key)]
        values = {"weekly_tasks":len(completions), "monthly_focus":sum(int(float(r.get("Duration",0) or 0)) for r in focus)}
        for row in rows:
            row["Current Value"] = values[row["Challenge Type"]]
            row["Status"] = "Completed" if row["Current Value"] >= int(row["Target"]) else "Active"
            row["Updated At"] = now_iso()
            self.store.upsert("CHALLENGES", row)
            if row["Status"] == "Completed" and str(row.get("Reward Claimed", "false")).lower() not in {"true","1","yes"}:
                self.xp.award(user_id, int(row["Reward XP"]), "challenge", f"Challenge completed: {row['Title']}",
                              transaction_id=stable_id("xp-challenge", user_id, row["Challenge ID"]))
                row["Reward Claimed"] = True
                self.store.upsert("CHALLENGES", row)
        return rows
