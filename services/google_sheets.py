"""Google Sheets storage adapter and explicit local-development adapter.

Google Sheets is the production backend. LocalJSONStore is provided only for
local development and automated tests; it is never reported as cloud storage.
"""
from __future__ import annotations
import json
import os
import tempfile
import threading
import time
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


class GoogleSheetsStore:
    def __init__(self, spreadsheet, cache_seconds: int = 5):
        self.spreadsheet = spreadsheet
        self.cache_seconds = cache_seconds
        self._cache: dict[str, tuple[float, list[dict[str, str]]]] = {}
        self._lock = threading.RLock()
        self.backend_name = "Google Sheets"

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
            client = gspread.service_account_from_dict(service_account)
            spreadsheet = client.open_by_key(spreadsheet_id)
            return cls(spreadsheet)
        except Exception as exc:
            raise StorageError(f"Could not connect to Google Sheets: {exc}") from exc

    def ensure_schema(self) -> dict[str, Any]:
        report: dict[str, Any] = {"created": [], "columns_added": {}, "duplicates": [], "errors": []}
        with self._lock:
            existing = {ws.title: ws for ws in self.spreadsheet.worksheets()}
            for title, required in SHEETS.items():
                try:
                    if title not in existing:
                        ws = self.spreadsheet.add_worksheet(title=title, rows=1000, cols=max(20, len(required)))
                        self._retry(lambda: ws.update(range_name="A1", values=[required]))
                        report["created"].append(title)
                        continue
                    ws = existing[title]
                    values = self._retry(ws.get_all_values)
                    headers = values[0] if values else []
                    missing = [column for column in required if column not in headers]
                    if not headers:
                        self._retry(lambda: ws.update(range_name="A1", values=[required]))
                        report["columns_added"][title] = required
                    elif missing:
                        new_headers = headers + missing
                        self._retry(lambda: ws.update(range_name="A1", values=[new_headers]))
                        report["columns_added"][title] = missing
                    key_fields = KEY_COLUMNS.get(title, ())
                    if key_fields and all(field in headers for field in key_fields):
                        seen_keys = {}
                        for row_number, row in enumerate(values[1:], start=2):
                            padded = row + [""] * max(0, len(headers) - len(row))
                            key = tuple(str(padded[headers.index(field)]).strip() for field in key_fields)
                            if not any(key):
                                continue
                            if key in seen_keys:
                                report["duplicates"].append({"sheet":title, "key_fields":list(key_fields),
                                    "key":list(key), "rows":[seen_keys[key], row_number]})
                            else:
                                seen_keys[key] = row_number
                except Exception as exc:
                    report["errors"].append(f"{title}: {exc}")
            self._cache.clear()
        return report

    def _worksheet(self, sheet: str):
        if sheet not in SHEETS:
            raise StorageError(f"Unknown worksheet: {sheet}")
        try:
            return self.spreadsheet.worksheet(sheet)
        except Exception as exc:
            raise StorageError(f"Worksheet {sheet} is missing. Run setup first: {exc}") from exc

    def list_records(self, sheet: str, filters: dict[str, Any] | None = None, use_cache: bool = True) -> list[dict[str, str]]:
        with self._lock:
            now = time.monotonic()
            cached = self._cache.get(sheet)
            if use_cache and cached and now - cached[0] < self.cache_seconds:
                records = [dict(row) for row in cached[1]]
            else:
                ws = self._worksheet(sheet)
                values = self._retry(ws.get_all_values)
                if not values:
                    records = []
                else:
                    headers = values[0]
                    records = []
                    for row in values[1:]:
                        padded = row + [""] * max(0, len(headers) - len(row))
                        records.append({header: padded[i] for i, header in enumerate(headers) if header})
                self._cache[sheet] = (now, [dict(row) for row in records])
            if filters:
                records = [r for r in records if all(str(r.get(k, "")) == str(v) for k, v in filters.items())]
            return records

    def get(self, sheet: str, key_values: dict[str, Any]) -> dict[str, str] | None:
        matches = self.list_records(sheet, key_values, use_cache=False)
        return matches[0] if matches else None

    def upsert(self, sheet: str, record: dict[str, Any]) -> None:
        self.upsert_many(sheet, [record])

    def upsert_many(self, sheet: str, records: Iterable[dict[str, Any]]) -> None:
        records = list(records)
        if not records:
            return
        key_columns = KEY_COLUMNS[sheet]
        if any(not all(str(r.get(k, "")).strip() for k in key_columns) for r in records):
            raise StorageError(f"Missing stable key for {sheet}; required: {key_columns}")
        deduplicated = {}
        for record in records:
            key = tuple(str(record[k]) for k in key_columns)
            deduplicated[key] = record
        records = list(deduplicated.values())
        with self._lock:
            ws = self._worksheet(sheet)
            values = self._retry(ws.get_all_values)
            if not values:
                headers = SHEETS[sheet][:]
                self._retry(lambda: ws.update(range_name="A1", values=[headers]))
                values = [headers]
            headers = values[0]
            # Setup may have appended new columns; include any schema fields not yet present.
            missing = [col for col in SHEETS[sheet] if col not in headers]
            if missing:
                headers = headers + missing
                self._retry(lambda: ws.update(range_name="A1", values=[headers]))
            key_indices = [headers.index(k) for k in key_columns]
            existing: dict[tuple[str, ...], int] = {}
            for row_number, row in enumerate(values[1:], start=2):
                padded = row + [""] * max(0, len(headers) - len(row))
                existing[tuple(str(padded[i]) for i in key_indices)] = row_number
            append_rows: list[list[str]] = []
            update_rows: list[tuple[int, list[str]]] = []
            for record in records:
                key = tuple(str(record[k]) for k in key_columns)
                row = [_cell(record.get(h, "")) for h in headers]
                if key in existing:
                    update_rows.append((existing[key], row))
                else:
                    append_rows.append(row)
            if update_rows:
                batch = [{"range":f"A{row_number}:{_column_letter(len(headers))}{row_number}", "values":[row]}
                         for row_number, row in update_rows]
                self._retry(lambda: ws.batch_update(batch, value_input_option="RAW"))
            if append_rows:
                self._retry(lambda: ws.append_rows(append_rows, value_input_option="RAW"))
            self._cache.pop(sheet, None)

    def delete(self, sheet: str, key_values: dict[str, Any]) -> bool:
        with self._lock:
            ws = self._worksheet(sheet)
            values = self._retry(ws.get_all_values)
            if not values:
                return False
            headers = values[0]
            for row_number, row in enumerate(values[1:], start=2):
                padded = row + [""] * max(0, len(headers) - len(row))
                record = dict(zip(headers, padded))
                if all(str(record.get(k, "")) == str(v) for k, v in key_values.items()):
                    self._retry(lambda: ws.delete_rows(row_number))
                    self._cache.pop(sheet, None)
                    return True
            return False

    def status(self) -> dict[str, Any]:
        try:
            title = self.spreadsheet.title
            worksheet_count = len(self.spreadsheet.worksheets())
            return {"connected": True, "spreadsheet": title, "worksheets": worksheet_count, "backend": self.backend_name}
        except Exception as exc:
            return {"connected": False, "error": str(exc), "backend": self.backend_name}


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
                handle.flush()
                os.fsync(handle.fileno())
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
        records = self._read()["sheets"].get(sheet, [])
        result = [dict(r) for r in records]
        if filters:
            result = [r for r in result if all(str(r.get(k, "")) == str(v) for k, v in filters.items())]
        return result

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
            payload = self._read()
            items = payload["sheets"].setdefault(sheet, [])
            index = {tuple(str(r.get(k, "")) for k in keys): i for i, r in enumerate(items)}
            for record in records:
                if not all(str(record.get(k, "")).strip() for k in keys):
                    raise StorageError(f"Missing stable key for {sheet}: {keys}")
                key = tuple(str(record[k]) for k in keys)
                normalized = {column: _cell(record.get(column, "")) for column in SHEETS[sheet]}
                if key in index:
                    items[index[key]] = {**items[index[key]], **normalized}
                else:
                    index[key] = len(items)
                    items.append(normalized)
            self._write(payload)

    def delete(self, sheet: str, key_values: dict[str, Any]) -> bool:
        with self._lock:
            payload = self._read()
            items = payload["sheets"].get(sheet, [])
            filtered = [r for r in items if not all(str(r.get(k, "")) == str(v) for k, v in key_values.items())]
            changed = len(filtered) != len(items)
            if changed:
                payload["sheets"][sheet] = filtered
                self._write(payload)
            return changed

    def status(self) -> dict[str, Any]:
        return {"connected": True, "backend": self.backend_name, "path": str(self.path), "note": "Data remains on this machine unless separately deployed/synced."}


def _column_letter(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result
