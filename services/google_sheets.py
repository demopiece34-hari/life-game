"""Targeted, cached Google Sheets storage for the single-owner LIFE GAME app.

The adapter caches each worksheet independently. Reads are lazy, writes affect only
one worksheet, and explicit refreshes are the only way to force a cached reread.
Google Sheets is not transactional; multi-worksheet service workflows are reported
as separate confirmed writes.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from config import SHEETS, KEY_COLUMNS


class StorageError(RuntimeError):
    pass


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


SHEET_MODULES = {
    "TASKS": "Tasks", "TASK_COMPLETIONS": "Task completion", "XP_HISTORY": "XP system",
    "HABITS": "Habits", "HABIT_LOGS": "Habits", "GOALS": "Goals",
    "GOAL_MILESTONES": "Goals", "GOAL_PROGRESS_HISTORY": "Goals", "FOCUS_SESSIONS": "Focus",
    "DAILY_REVIEWS": "Daily review", "PROFILE": "Profile", "USERS": "Authentication",
    "USER_STATS": "Dashboard", "SETTINGS": "Settings", "DAILY_SUMMARIES": "Dashboard/Analytics",
    "WEEKLY_SUMMARIES": "Dashboard/Analytics", "TASK_TEMPLATES": "Tasks",
    "ACHIEVEMENTS": "XP system", "CHALLENGES": "Challenges", "NOTIFICATIONS": "Notifications",
    "MOOD_LOGS": "Water & Mood", "WATER_TRACKER": "Water & Mood", "BUDGET_TRACKER": "Budget",
    "LIFE_WHEEL": "Life Wheel", "AUDIT_LOG": "Audit",
}


class GoogleSheetsStore:
    def __init__(self, spreadsheet, cache_seconds: int = 60):
        self.spreadsheet = spreadsheet
        self.cache_seconds = max(5, int(cache_seconds))
        self._cache: dict[str, tuple[float, list[dict[str, str]]]] = {}
        self._row_index: dict[str, dict[tuple[str, ...], int]] = {}
        self._headers: dict[str, list[str]] = {}
        self._pending_writes: list[tuple[str, list[dict[str, Any]]]] = []
        self._worksheet_cache: dict[str, Any] = {}
        self._generation: dict[str, int] = {name: 0 for name in SHEETS}
        self._lock = threading.RLock()
        self._cache_loader = None
        self._module_name = threading.local()
        self.backend_name = "Google Sheets"
        self._usage = {
            "read_requests": 0, "write_requests": 0, "batch_requests": 0,
            "cache_hits": 0, "cache_misses": 0, "api_errors": 0,
            "by_module": {}, "last_read_at": "", "last_write_at": "",
            "daily_estimated_requests": 0, "date_key": time.strftime("%Y-%m-%d"),
        }

    @staticmethod
    def _retry(operation, attempts: int = 3):
        last_error = None
        for attempt in range(attempts):
            try:
                return operation()
            except Exception as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(0.2 * (2 ** attempt))
        raise last_error

    @classmethod
    def from_secrets(cls, secrets: Any) -> "GoogleSheetsStore":
        try:
            import gspread
            service_account = dict(secrets["gcp_service_account"])
            spreadsheet_id = str(secrets["google_sheets"]["spreadsheet_id"]).strip()
            if not spreadsheet_id:
                raise ValueError("google_sheets.spreadsheet_id is empty")
            cache_seconds = int(secrets.get("app", {}).get("cache_ttl_seconds", 60))
            client = gspread.service_account_from_dict(service_account)
            spreadsheet = client.open_by_key(spreadsheet_id)
            return cls(spreadsheet, cache_seconds=cache_seconds)
        except Exception as exc:
            raise StorageError(f"Could not connect to Google Sheets: {exc}") from exc

    def set_cache_loader(self, loader) -> None:
        """Attach Streamlit's st.cache_data loader without making the service layer depend on Streamlit."""
        self._cache_loader = loader

    @contextmanager
    def module_context(self, name: str):
        previous = getattr(self._module_name, "value", None)
        self._module_name.value = name
        try:
            yield
        finally:
            self._module_name.value = previous

    def _module_for(self, sheet: str) -> str:
        return getattr(self._module_name, "value", None) or SHEET_MODULES.get(sheet, sheet)

    def _mark_success(self, kind: str) -> None:
        key = "last_read_at" if kind == "read" else "last_write_at"
        self._usage[key] = time.strftime("%Y-%m-%d %H:%M:%S")

    def _count(self, kind: str, sheet: str, *, batch: bool = False) -> None:
        today = time.strftime("%Y-%m-%d")
        if self._usage.get("date_key") != today:
            self._usage["date_key"] = today
            self._usage["daily_estimated_requests"] = 0
        if kind == "read":
            self._usage["read_requests"] += 1
        else:
            self._usage["write_requests"] += 1
        if batch:
            self._usage["batch_requests"] += 1
        self._usage["daily_estimated_requests"] += 1
        module = self._module_for(sheet)
        summary = self._usage["by_module"].setdefault(module, {"reads": 0, "writes": 0, "batches": 0})
        summary["reads" if kind == "read" else "writes"] += 1
        if batch:
            summary["batches"] += 1

    def _worksheet(self, sheet: str):
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        if sheet in self._worksheet_cache:
            return self._worksheet_cache[sheet]
        try:
            self._count("read", sheet)  # worksheet metadata lookup
            ws = self._retry(lambda: self.spreadsheet.worksheet(sheet))
            self._mark_success("read")
            self._worksheet_cache[sheet] = ws
            return ws
        except Exception as exc:
            self._usage["api_errors"] += 1
            raise StorageError(f"Worksheet {sheet} is missing. Run the setup script or Setup & Maintenance: {exc}") from exc

    def _fetch_sheet_uncached(self, sheet: str) -> list[dict[str, str]]:
        """Fetch exactly one worksheet; used on cache misses and explicit refreshes."""
        ws = self._worksheet(sheet)
        try:
            self._count("read", sheet)
            values = self._retry(ws.get_all_values)
            self._mark_success("read")
            if not values:
                self._headers[sheet] = []
                self._row_index[sheet] = {}
                return []
            headers = values[0]
            self._headers[sheet] = headers[:]
            records: list[dict[str, str]] = []
            index: dict[tuple[str, ...], int] = {}
            key_columns = KEY_COLUMNS.get(sheet, ())
            key_positions = [headers.index(k) for k in key_columns if k in headers]
            for row_number, row in enumerate(values[1:], start=2):
                padded = row + [""] * max(0, len(headers) - len(row))
                records.append({header: padded[i] for i, header in enumerate(headers) if header})
                if key_positions and len(key_positions) == len(key_columns):
                    key = tuple(str(padded[i]).strip() for i in key_positions)
                    if any(key):
                        index[key] = row_number
            self._row_index[sheet] = index
            return records
        except Exception as exc:
            self._usage["api_errors"] += 1
            raise StorageError(f"Could not read worksheet {sheet}: {exc}") from exc

    def _read_sheet(self, sheet: str, *, force: bool = False) -> list[dict[str, str]]:
        if force:
            records = self._fetch_sheet_uncached(sheet)
            self._cache[sheet] = (time.monotonic(), [dict(r) for r in records])
            return records
        now = time.monotonic()
        cached = self._cache.get(sheet)
        if cached and now - cached[0] < self.cache_seconds:
            self._usage["cache_hits"] += 1
            return [dict(r) for r in cached[1]]
        if cached:
            # TTL expired: rotate the cache key so Streamlit's data cache cannot
            # return stale values under the previous generation.
            self._generation[sheet] = self._generation.get(sheet, 0) + 1
            self._row_index.pop(sheet, None)
        reads_before = self._usage["read_requests"]
        try:
            if self._cache_loader:
                records = self._cache_loader(self, sheet, self._generation.get(sheet, 0))
                if sheet not in self._row_index:
                    self._build_row_index(sheet, records)
            else:
                records = self._fetch_sheet_uncached(sheet)
        except Exception:
            raise
        if self._usage["read_requests"] == reads_before:
            self._usage["cache_hits"] += 1
        else:
            self._usage["cache_misses"] += 1
        records = [dict(r) for r in records]
        self._cache[sheet] = (now, records)
        return [dict(r) for r in records]

    def _build_row_index(self, sheet: str, records: list[dict[str, str]]) -> None:
        keys = KEY_COLUMNS.get(sheet, ())
        index = {}
        # Row number is only an ephemeral sheet location, never a stored record ID.
        for row_number, record in enumerate(records, start=2):
            key = tuple(str(record.get(k, "")).strip() for k in keys)
            if keys and any(key):
                index[key] = row_number
        self._row_index[sheet] = index

    def list_records(self, sheet: str, filters: dict[str, Any] | None = None,
                     use_cache: bool = True) -> list[dict[str, str]]:
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        with self._lock:
            records = self._read_sheet(sheet, force=not use_cache)
            # Single-owner mode: User ID remains in legacy-compatible columns, but
            # it is intentionally not used to partition or filter records.
            filters = {k: v for k, v in (filters or {}).items() if k != "User ID"}
            if filters:
                records = [r for r in records if all(str(r.get(k, "")) == str(v) for k, v in filters.items())]
            return records

    def get(self, sheet: str, key_values: dict[str, Any]) -> dict[str, str] | None:
        matches = self.list_records(sheet, key_values, use_cache=True)
        return matches[0] if matches else None

    def _replace_cached_records(self, sheet: str, changed: list[dict[str, Any]], deleted_keys=None) -> None:
        now = time.monotonic()
        cached = self._cache.get(sheet)
        if not cached:
            return
        rows = [dict(r) for r in cached[1]]
        keys = KEY_COLUMNS[sheet]
        for record in changed:
            key = tuple(str(record.get(k, "")).strip() for k in keys)
            found = next((i for i, row in enumerate(rows) if tuple(str(row.get(k, "")).strip() for k in keys) == key), None)
            normalized = {h: _cell(record.get(h, "")) for h in self._headers.get(sheet, SHEETS[sheet])}
            if found is None:
                rows.append(normalized)
                self._row_index.setdefault(sheet, {})[key] = len(rows) + 1
            else:
                rows[found] = {**rows[found], **normalized}
        for key in deleted_keys or []:
            rows = [r for r in rows if tuple(str(r.get(k, "")).strip() for k in keys) != tuple(key)]
        self._cache[sheet] = (now, rows)
        self._generation[sheet] = self._generation.get(sheet, 0) + 1
        if deleted_keys:
            # Physical row positions may have shifted; rebuild on next read.
            self._cache.pop(sheet, None)
            self._row_index.pop(sheet, None)

    def upsert(self, sheet: str, record: dict[str, Any]) -> None:
        self.upsert_many(sheet, [record])

    def upsert_many(self, sheet: str, records: Iterable[dict[str, Any]]) -> None:
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        records = list(records)
        if not records:
            return
        key_columns = KEY_COLUMNS[sheet]
        if any(not all(str(r.get(k, "")).strip() for k in key_columns) for r in records):
            raise StorageError(f"Missing stable key for {sheet}; required: {key_columns}")
        unique = {}
        for record in records:
            unique[tuple(str(record[k]).strip() for k in key_columns)] = record
        records = list(unique.values())
        with self._lock:
            # One cold read of this worksheet builds the ephemeral row index; future writes
            # reuse it and never reread other worksheets.
            self._read_sheet(sheet)
            ws = self._worksheet(sheet)
            headers = self._headers.get(sheet) or SHEETS[sheet][:]
            missing_headers = [column for column in SHEETS[sheet] if column not in headers]
            if missing_headers:
                # Schema evolution is limited to this one sheet and never removes columns.
                headers = headers + missing_headers
                self._count("write", sheet)
                self._retry(lambda: ws.update(range_name="A1", values=[headers]))
                self._mark_success("write")
                self._headers[sheet] = headers[:]
            key_indices = [headers.index(k) for k in key_columns]
            existing = self._row_index.setdefault(sheet, {})
            append_rows: list[list[str]] = []
            update_rows: list[tuple[int, list[str]]] = []
            for record in records:
                key = tuple(str(record[k]).strip() for k in key_columns)
                row = [_cell(record.get(h, "")) for h in headers]
                if key in existing:
                    update_rows.append((existing[key], row))
                else:
                    append_rows.append(row)
            try:
                if update_rows:
                    batch = [{"range": f"A{row_no}:{_column_letter(len(headers))}{row_no}", "values": [row]}
                             for row_no, row in update_rows]
                    self._count("write", sheet, batch=True)
                    self._retry(lambda: ws.batch_update(batch, value_input_option="RAW"))
                    self._mark_success("write")
                if append_rows:
                    self._count("write", sheet)
                    self._retry(lambda: ws.append_rows(append_rows, value_input_option="RAW"))
                    self._mark_success("write")
                    next_row = max(existing.values(), default=1) + 1
                    for row in append_rows:
                        key = tuple(str(row[i]).strip() for i in key_indices)
                        existing[key] = next_row
                        next_row += 1
                self._replace_cached_records(sheet, records)
            except Exception as exc:
                self._usage["api_errors"] += 1
                # Keep the exact stable-ID records for controlled retry. The retry
                # refreshes only this worksheet first, so an uncertain append reply
                # cannot create a duplicate row.
                self._pending_writes.append((sheet, [dict(r) for r in records]))
                raise StorageError(f"Write failed for {sheet}; it was not confirmed. The change is queued for retry: {exc}") from exc

    def append_unique(self, sheet: str, records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Append records with stable-ID dedupe, reusing the worksheet cache/index."""
        records = list(records)
        if not records:
            return []
        existing_rows = self.list_records(sheet)
        keys = KEY_COLUMNS[sheet]
        existing_keys = {tuple(str(r.get(k, "")).strip() for k in keys) for r in existing_rows}
        fresh = [r for r in records if tuple(str(r.get(k, "")).strip() for k in keys) not in existing_keys]
        if fresh:
            self.upsert_many(sheet, fresh)
        return fresh

    def delete(self, sheet: str, key_values: dict[str, Any]) -> bool:
        with self._lock:
            records = self.list_records(sheet)
            keys = KEY_COLUMNS[sheet]
            key = tuple(str(key_values.get(k, "")).strip() for k in keys)
            row_number = self._row_index.get(sheet, {}).get(key)
            if not row_number:
                return False
            try:
                ws = self._worksheet(sheet)
                self._count("write", sheet)
                self._retry(lambda: ws.delete_rows(row_number))
                self._mark_success("write")
                self._cache.pop(sheet, None)
                self._row_index.pop(sheet, None)
                return True
            except Exception as exc:
                self._usage["api_errors"] += 1
                raise StorageError(f"Delete failed for {sheet}: {exc}") from exc

    def refresh_sheet(self, sheet: str) -> list[dict[str, str]]:
        """Explicitly bypass all caches for one selected worksheet."""
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        with self._lock:
            self._generation[sheet] = self._generation.get(sheet, 0) + 1
            self._cache.pop(sheet, None)
            self._row_index.pop(sheet, None)
            records = self._fetch_sheet_uncached(sheet)
            self._cache[sheet] = (time.monotonic(), [dict(r) for r in records])
            return records

    def refresh_all(self) -> dict[str, int]:
        """Explicit full refresh. This intentionally reads every configured tab."""
        result = {}
        for sheet in SHEETS:
            result[sheet] = len(self.refresh_sheet(sheet))
        return result

    def cached_sheets(self) -> list[str]:
        now = time.monotonic()
        return sorted(sheet for sheet, (stamp, _) in self._cache.items() if now - stamp < self.cache_seconds)

    def usage_stats(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._usage))

    def sync_pending(self) -> dict[str, Any]:
        completed = 0
        failures = []
        while self._pending_writes:
            sheet, records = self._pending_writes.pop(0)
            try:
                self.refresh_sheet(sheet)  # one-sheet read reconciles uncertain prior writes
                self.upsert_many(sheet, records)
                completed += len(records)
            except Exception as exc:
                if not any(existing_sheet == sheet and existing_rows == records for existing_sheet, existing_rows in self._pending_writes):
                    self._pending_writes.insert(0, (sheet, records))
                failures.append(f"{sheet}: {exc}")
                break
        return {"pending": sum(len(rows) for _, rows in self._pending_writes),
                "synced_records": completed, "errors": failures,
                "message": (f"Synced {completed} queued records." if not failures else "Some writes remain pending; see errors.")}

    def api_status(self) -> dict[str, Any]:
        return {"connected": True, "backend": self.backend_name,
                "spreadsheet": getattr(self.spreadsheet, "title", "Configured spreadsheet"),
                "cached_sheets": self.cached_sheets(), "cache_ttl_seconds": self.cache_seconds,
                "usage": self.usage_stats(), "last_read_at": self._usage["last_read_at"],
                "last_write_at": self._usage["last_write_at"]}

    def status(self) -> dict[str, Any]:
        # No worksheets() request here; status display must not trigger a spreadsheet scan.
        return {"connected": True, "spreadsheet": getattr(self.spreadsheet, "title", "Configured spreadsheet"),
                "worksheets_cached": len(self._worksheet_cache), "backend": self.backend_name}

    def ensure_schema(self) -> dict[str, Any]:
        """Explicit setup/validation operation; intentionally scans configured tabs once."""
        report: dict[str, Any] = {"created": [], "columns_added": {}, "duplicates": [], "errors": []}
        with self._lock:
            self._count("read", "SETTINGS")  # spreadsheet worksheet-list metadata call
            existing = {ws.title: ws for ws in self._retry(self.spreadsheet.worksheets)}
            self._mark_success("read")
            self._worksheet_cache.update(existing)
            for title, required in SHEETS.items():
                try:
                    if title not in existing:
                        ws = self.spreadsheet.add_worksheet(title=title, rows=1000, cols=max(20, len(required)))
                        self._count("write", title)
                        self._retry(lambda ws=ws, required=required: ws.update(range_name="A1", values=[required]))
                        self._mark_success("write")
                        self._worksheet_cache[title] = ws
                        self._headers[title] = required[:]
                        report["created"].append(title)
                        self._cache[title] = (time.monotonic(), [])
                        self._row_index[title] = {}
                        continue
                    ws = existing[title]
                    self._count("read", title)
                    values = self._retry(ws.get_all_values)
                    self._mark_success("read")
                    headers = values[0] if values else []
                    missing = [column for column in required if column not in headers]
                    if not headers:
                        self._count("write", title)
                        self._retry(lambda ws=ws, required=required: ws.update(range_name="A1", values=[required]))
                        self._mark_success("write")
                        report["columns_added"][title] = required
                        headers = required[:]
                    elif missing:
                        new_headers = headers + missing
                        self._count("write", title)
                        self._retry(lambda ws=ws, new_headers=new_headers: ws.update(range_name="A1", values=[new_headers]))
                        self._mark_success("write")
                        report["columns_added"][title] = missing
                        headers = new_headers
                    self._headers[title] = headers[:]
                    key_fields = KEY_COLUMNS.get(title, ())
                    if key_fields and all(field in headers for field in key_fields):
                        seen = {}
                        for row_number, row in enumerate(values[1:], start=2):
                            padded = row + [""] * max(0, len(headers) - len(row))
                            key = tuple(str(padded[headers.index(field)]).strip() for field in key_fields)
                            if not any(key):
                                continue
                            if key in seen:
                                report["duplicates"].append({"sheet": title, "key_fields": list(key_fields), "key": list(key), "rows": [seen[key], row_number]})
                            else:
                                seen[key] = row_number
                    # Prime one-sheet cache after schema validation.
                    records = []
                    for row in values[1:]:
                        padded = row + [""] * max(0, len(headers) - len(row))
                        records.append({header: padded[i] for i, header in enumerate(headers) if header})
                    self._cache[title] = (time.monotonic(), records)
                    self._build_row_index(title, records)
                except Exception as exc:
                    self._usage["api_errors"] += 1
                    report["errors"].append(f"{title}: {exc}")
        return report


class LocalJSONStore:
    """Explicit local-only adapter used for development/testing, not cloud sync."""
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.backend_name = "Local development JSON (not cloud)"
        if not self.path.exists():
            self._write({"sheets": {name: [] for name in SHEETS}})

    def _read(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            payload.setdefault("sheets", {})
            for name in SHEETS:
                payload["sheets"].setdefault(name, [])
            return payload
        except Exception as exc:
            raise StorageError(f"Cannot read local development store: {exc}") from exc

    def _write(self, payload: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="lifegame-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush(); os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def ensure_schema(self) -> dict[str, Any]:
        with self._lock:
            payload = self._read()
            for name in SHEETS:
                payload["sheets"].setdefault(name, [])
            self._write(payload)
        return {"created": [], "columns_added": {}, "errors": [], "note": "Local adapter; not Google Sheets."}

    def list_records(self, sheet: str, filters: dict[str, Any] | None = None, use_cache: bool = True) -> list[dict[str, str]]:
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        records = [dict(r) for r in self._read()["sheets"].get(sheet, [])]
        filters = {k: v for k, v in (filters or {}).items() if k != "User ID"}
        if filters:
            records = [r for r in records if all(str(r.get(k, "")) == str(v) for k, v in filters.items())]
        return records

    def get(self, sheet: str, key_values: dict[str, Any]) -> dict[str, str] | None:
        matches = self.list_records(sheet, key_values)
        return matches[0] if matches else None

    def upsert(self, sheet: str, record: dict[str, Any]) -> None:
        self.upsert_many(sheet, [record])

    def upsert_many(self, sheet: str, records: Iterable[dict[str, Any]]) -> None:
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        keys = KEY_COLUMNS[sheet]
        with self._lock:
            payload = self._read(); items = payload["sheets"].setdefault(sheet, [])
            index = {tuple(str(r.get(k, "")) for k in keys): i for i, r in enumerate(items)}
            for record in records:
                if not all(str(record.get(k, "")).strip() for k in keys):
                    raise StorageError(f"Missing stable key for {sheet}: {keys}")
                key = tuple(str(record[k]) for k in keys)
                normalized = {column: _cell(record.get(column, "")) for column in SHEETS[sheet]}
                if key in index:
                    items[index[key]] = {**items[index[key]], **normalized}
                else:
                    index[key] = len(items); items.append(normalized)
            self._write(payload)

    def delete(self, sheet: str, key_values: dict[str, Any]) -> bool:
        with self._lock:
            payload = self._read(); items = payload["sheets"].get(sheet, [])
            filtered = [r for r in items if not all(str(r.get(k, "")) == str(v) for k, v in key_values.items())]
            changed = len(filtered) != len(items)
            if changed:
                payload["sheets"][sheet] = filtered; self._write(payload)
            return changed

    def refresh_sheet(self, sheet: str):
        return self.list_records(sheet)

    def refresh_all(self):
        return {sheet: len(self.refresh_sheet(sheet)) for sheet in SHEETS}

    def cached_sheets(self):
        return []

    def usage_stats(self):
        return {"read_requests": 0, "write_requests": 0, "batch_requests": 0, "cache_hits": 0,
                "cache_misses": 0, "api_errors": 0, "by_module": {}, "last_read_at": "",
                "last_write_at": "", "daily_estimated_requests": 0}

    def sync_pending(self):
        return {"pending": 0, "message": "Local development adapter; no Google Sheets sync queue."}

    def api_status(self):
        return {"connected": True, "backend": self.backend_name, "cached_sheets": [], "usage": self.usage_stats()}

    def status(self) -> dict[str, Any]:
        return {"connected": True, "backend": self.backend_name, "path": str(self.path),
                "note": "Data remains on this machine unless separately deployed/synced."}


def _column_letter(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result
