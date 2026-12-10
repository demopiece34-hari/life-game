from __future__ import annotations
import io
import json
import pandas as pd
from config import KEY_COLUMNS


class ReportService:
    EXPORT_SHEETS = ["TASKS", "TASK_COMPLETIONS", "HABITS", "HABIT_LOGS", "GOALS", "GOAL_MILESTONES",
                     "GOAL_PROGRESS_HISTORY", "XP_HISTORY", "USER_STATS", "FOCUS_SESSIONS", "MOOD_LOGS",
                     "WATER_TRACKER", "BUDGET_TRACKER", "SETTINGS", "DAILY_REVIEWS", "NOTIFICATIONS",
                     "AUDIT_LOG", "TASK_TEMPLATES", "ACHIEVEMENTS", "LIFE_WHEEL", "CHALLENGES",
                     "PROFILE", "DAILY_SUMMARIES", "WEEKLY_SUMMARIES"]

    def __init__(self, store):
        self.store = store

    def backup(self, user_id: str) -> dict:
        payload = {sheet: self.store.list_records(sheet, {"User ID": user_id}) for sheet in self.EXPORT_SHEETS}
        payload["_meta"] = {"user_id": user_id, "format_version": 1}
        return payload

    def restore_merge(self, user_id: str, payload: dict) -> dict:
        metadata = payload.get("_meta", {}) if isinstance(payload, dict) else {}
        if metadata.get("user_id") != user_id or metadata.get("format_version") != 1:
            raise ValueError("This backup does not belong to the signed-in user or uses an unsupported format.")

        # Validate the complete payload before writing anything. Sheets do not
        # support cross-tab transactions, so this prevents avoidable partial
        # imports caused by a malformed or foreign-account row.
        validated: dict[str, list[dict]] = {}
        for sheet in self.EXPORT_SHEETS:
            rows = payload.get(sheet, [])
            if not isinstance(rows, list):
                raise ValueError(f"Invalid backup data for {sheet}.")
            safe_rows = []
            required_keys = KEY_COLUMNS.get(sheet, ())
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("Backup contains an invalid record; import was stopped.")
                if any(not str(row.get(key, "")).strip() for key in required_keys):
                    raise ValueError(f"A record in {sheet} is missing its stable identifier.")
                # Single-owner mode: legacy User ID columns are retained only for
                # backward compatibility and are not used to partition records.
                safe_rows.append(row)
            validated[sheet] = safe_rows

        imported = {}
        for sheet, safe_rows in validated.items():
            if safe_rows:
                self.store.upsert_many(sheet, safe_rows)
            imported[sheet] = len(safe_rows)
        return imported

    def csv_bytes(self, records: list[dict]) -> bytes:
        return pd.DataFrame(records).to_csv(index=False).encode("utf-8-sig")

    def excel_bytes(self, user_id: str) -> bytes:
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            for sheet in self.EXPORT_SHEETS:
                frame = pd.DataFrame(self.store.list_records(sheet, {"User ID": user_id}))
                frame.to_excel(writer, sheet_name=sheet[:31], index=False)
        return output.getvalue()

    def json_bytes(self, user_id: str) -> bytes:
        return json.dumps(self.backup(user_id), ensure_ascii=False, indent=2).encode("utf-8")
