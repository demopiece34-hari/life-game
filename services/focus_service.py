from __future__ import annotations
from datetime import datetime, date, timezone
from utils.ids import new_id, stable_id
from utils.dates import now_iso, today_for_timezone
from .xp_service import XPService


def _parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class FocusService:
    def __init__(self, store):
        self.store = store
        self.xp = XPService(store)

    def active(self, user_id: str):
        rows = self.store.list_records("FOCUS_SESSIONS", {"User ID": user_id})
        active = [r for r in rows if r.get("Session Status") in {"Running", "Paused"}]
        return max(active, key=lambda r: r.get("Start Time", "")) if active else None

    def start(self, user_id: str, category: str, target_minutes: int, task_id: str = ""):
        if self.active(user_id):
            raise ValueError("A focus session is already active or paused.")
        if task_id:
            task = self.store.get("TASKS", {"Task ID":task_id})
            if not task or task.get("User ID") != user_id:
                raise PermissionError("The linked task does not belong to this account.")
        settings = self.store.get("SETTINGS", {"User ID": user_id}) or {}
        timezone_name = settings.get("Timezone") or "Asia/Kolkata"
        started = now_iso(timezone_name)
        row = {"Session ID": new_id(), "User ID": user_id, "Date": today_for_timezone(timezone_name).isoformat(),
               "Start Time": started, "End Time": "", "Duration": 0, "Focus Category": category,
               "Related Task ID": task_id, "Session Status": "Running", "Target Minutes": max(1, int(target_minutes)),
               "Accumulated Seconds": 0, "Last Resumed At": started, "Interrupted Count": 0, "Notes": ""}
        self.store.upsert("FOCUS_SESSIONS", row)
        return row

    def elapsed_seconds(self, session: dict) -> int:
        accumulated = int(float(session.get("Accumulated Seconds", 0) or 0))
        if session.get("Session Status") == "Running":
            try:
                delta = datetime.now().astimezone() - _parse_iso(session["Last Resumed At"])
                accumulated += max(0, int(delta.total_seconds()))
            except Exception:
                pass
        return accumulated

    def pause(self, user_id: str, session: dict):
        if session.get("User ID") != user_id or session.get("Session Status") != "Running":
            raise ValueError("No running session to pause.")
        session["Accumulated Seconds"] = self.elapsed_seconds(session)
        session["Session Status"] = "Paused"
        session["Last Resumed At"] = ""
        self.store.upsert("FOCUS_SESSIONS", session)
        return session

    def resume(self, user_id: str, session: dict):
        if session.get("User ID") != user_id or session.get("Session Status") != "Paused":
            raise ValueError("No paused session to resume.")
        session["Session Status"] = "Running"
        session["Last Resumed At"] = now_iso()
        self.store.upsert("FOCUS_SESSIONS", session)
        return session

    def finish(self, user_id: str, session: dict, completed: bool = True):
        session_id = session.get("Session ID", "")
        stored = self.store.get("FOCUS_SESSIONS", {"Session ID":session_id}) if session_id else None
        if not stored or stored.get("User ID") != user_id:
            raise PermissionError("Focus session not found for this account.")
        session = stored
        status = session.get("Session Status")
        if status == "Completed":
            if completed:
                self._sync_focus_stats(user_id)
                minutes = max(0, int(float(session.get("Duration", 0) or 0)))
                self._award_focus_xp(user_id, session_id, minutes)
                return session
            raise ValueError("This focus session is already completed.")
        if status == "Interrupted":
            if not completed:
                return session
            raise ValueError("An interrupted focus session cannot be changed to completed.")
        if status not in {"Running", "Paused"}:
            raise ValueError("Session is not active.")
        seconds = self.elapsed_seconds(session)
        minutes = max(0, seconds // 60)
        session["Accumulated Seconds"] = seconds
        session["End Time"] = now_iso()
        session["Duration"] = minutes
        session["Session Status"] = "Completed" if completed else "Interrupted"
        session["Last Resumed At"] = ""
        self.store.upsert("FOCUS_SESSIONS", session)
        if completed:
            from .summary_service import SummaryService
            SummaryService(self.store).adjust(session.get("Date", today_for_timezone().isoformat()), **{"Focus Minutes": minutes})
            self._sync_focus_stats(user_id)
            self._award_focus_xp(user_id, session_id, minutes)
        return session

    def _sync_focus_stats(self, user_id: str):
        sessions = [r for r in self.store.list_records("FOCUS_SESSIONS", {"User ID":user_id})
                    if r.get("Session Status") == "Completed"]
        total_minutes = sum(max(0, int(float(r.get("Duration", 0) or 0))) for r in sessions)
        stats = self.xp.stats(user_id)
        stats["Total Focus Minutes"] = total_minutes
        stats["Updated At"] = now_iso()
        self.store.upsert("USER_STATS", stats)

    def _award_focus_xp(self, user_id: str, session_id: str, minutes: int):
        if minutes >= 25:
            reward = (minutes // 25) * 5
            self.xp.award(user_id, reward, "focus", f"Completed {minutes} focus minutes",
                          transaction_id=stable_id("xp-focus", session_id))
