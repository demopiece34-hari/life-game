from __future__ import annotations
import json, os
from datetime import datetime, timezone
from typing import Any
from config import DATA_SHEET, CONFIG_SHEET, DATA_HEADERS, CONFIG_HEADERS
from services.secrets_service import get_spreadsheet_id, get_service_account_info

INITIAL_PAGE_SIZE = 10000

class SheetsSetupError(RuntimeError): pass
class SheetsService:
    """Two-tab, batch-oriented Google Sheets store. Existing unrelated tabs are never edited."""
    def __init__(self, spreadsheet_id: str | None = None, service_account_info: dict | None = None,
                 scopes: list[str] | None = None):
        self.spreadsheet_id = spreadsheet_id or os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID")
        self.service_account_info = service_account_info or get_service_account_info()
        if not self.spreadsheet_id or not self.service_account_info:
            raise SheetsSetupError("Configure [google_sheets].spreadsheet_id and [gcp_service_account] in Streamlit Secrets.")
        try:
            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build
            creds = Credentials.from_service_account_info(
                self.service_account_info,
                scopes=scopes or ["https://www.googleapis.com/auth/spreadsheets",
                                  "https://www.googleapis.com/auth/drive.file"]
            )
            self.api = build("sheets", "v4", credentials=creds, cache_discovery=False)
            self.credentials = creds
        except Exception as exc:
            raise SheetsSetupError(f"Google service-account authentication failed: {exc}") from exc
        self.last_read_at = None
        self.last_read_sheets = []
        self.last_read_count = 0
        self.api_reads = 0
        self.api_writes = 0
        self.api_requests = 0
        self._row_by_id: dict[str, int] = {}
        self._config_row: dict[str, int] = {}
        self._next_data_row = 2
        self._next_config_row = 2
        self._next_page_row = 2
        self._history_has_more = False

    def _spreadsheet(self):
        return self.api.spreadsheets()

    def ensure_schema(self) -> dict[str, Any]:
        # Metadata is inspected only to create the two new tabs when absent.
        # Existing non-V4 tabs are never deleted, renamed or read.
        meta = self._spreadsheet().get(
            spreadsheetId=self.spreadsheet_id, fields="sheets.properties(sheetId,title)"
        ).execute()
        self.api_requests += 1
        existing = {s["properties"]["title"]: s["properties"]["sheetId"] for s in meta.get("sheets", [])}
        requests = [{"addSheet": {"properties": {"title": name}}}
                    for name in (DATA_SHEET, CONFIG_SHEET) if name not in existing]
        if requests:
            self._spreadsheet().batchUpdate(
                spreadsheetId=self.spreadsheet_id, body={"requests": requests}
            ).execute()
            self.api_writes += 1
            self.api_requests += 1
        return {"created": [n for n in (DATA_SHEET, CONFIG_SHEET) if n not in existing],
                "preserved_existing_sheets": sorted(set(existing) - {DATA_SHEET, CONFIG_SHEET})}

    @staticmethod
    def _rows_to_dicts(values, headers):
        if not values: return []
        out = []
        for row in values[1:]:
            padded = list(row) + [""] * (len(headers) - len(row))
            item = dict(zip(headers, padded[:len(headers)]))
            if any(str(v).strip() for v in item.values()):
                out.append(item)
        return out

    def load_all(self) -> dict[str, Any]:
        # A single batchGet retrieves both default worksheets.
        ranges = [f"'{DATA_SHEET}'!A1:R{INITIAL_PAGE_SIZE+1}", f"'{CONFIG_SHEET}'!A:C"]
        response = self._spreadsheet().values().batchGet(
            spreadsheetId=self.spreadsheet_id, ranges=ranges, majorDimension="ROWS"
        ).execute()
        self.api_reads += 1
        self.api_requests += 1
        value_ranges = response.get("valueRanges", [])
        data_values = value_ranges[0].get("values", []) if len(value_ranges) > 0 else []
        config_values = value_ranges[1].get("values", []) if len(value_ranges) > 1 else []
        header_writes = []
        if not data_values:
            header_writes.append({"range": f"'{DATA_SHEET}'!A1:R1", "values": [DATA_HEADERS]})
            data_values = [DATA_HEADERS]
        elif data_values[0][:len(DATA_HEADERS)] != DATA_HEADERS:
            raise SheetsSetupError(f"{DATA_SHEET} schema mismatch; no data was changed.")
        if not config_values:
            header_writes.append({"range": f"'{CONFIG_SHEET}'!A1:C1", "values": [CONFIG_HEADERS]})
            config_values = [CONFIG_HEADERS]
        elif config_values[0][:len(CONFIG_HEADERS)] != CONFIG_HEADERS:
            raise SheetsSetupError(f"{CONFIG_SHEET} schema mismatch; no data was changed.")
        if header_writes:
            self._spreadsheet().values().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"valueInputOption": "RAW", "data": header_writes}
            ).execute()
            self.api_writes += 1
            self.api_requests += 1
        records = self._rows_to_dicts(data_values, DATA_HEADERS)
        configs = self._rows_to_dicts(config_values, CONFIG_HEADERS)
        self._row_by_id = {str(r["record_id"]): i + 2 for i, r in enumerate(
            [dict(zip(DATA_HEADERS, list(row)+[""]*(18-len(row)))) for row in data_values[1:]]
        ) if r.get("record_id")}
        self._config_row = {str(r["config_key"]): i + 2 for i, r in enumerate(
            [dict(zip(CONFIG_HEADERS, list(row)+[""]*(3-len(row)))) for row in config_values[1:]]
        ) if r.get("config_key")}
        self._history_has_more = len(data_values) >= INITIAL_PAGE_SIZE + 1
        self._next_page_row = INITIAL_PAGE_SIZE + 2 if self._history_has_more else max(2, len(data_values) + 1)
        self._next_data_row = self._next_page_row
        self._next_config_row = max(2, len(config_values) + 1)
        self.last_read_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        self.last_read_sheets = [DATA_SHEET, CONFIG_SHEET]
        self.last_read_count = len(records) + len(configs)
        return {"records": records, "configs": configs, "read_at": self.last_read_at,
                "worksheet_names": self.last_read_sheets, "record_count": len(records),
                "config_count": len(configs), "history_has_more": self._history_has_more,
                "next_page_row": self._next_page_row}

    def load_more_history(self, page_size: int = INITIAL_PAGE_SIZE) -> dict[str, Any]:
        if not self._history_has_more:
            return {"records": [], "record_count": 0, "history_has_more": False,
                    "read_at": self.last_read_at, "worksheet_names": []}
        start_row = self._next_page_row
        end_row = start_row + page_size - 1
        response = self._spreadsheet().values().batchGet(
            spreadsheetId=self.spreadsheet_id,
            ranges=[f"'{DATA_SHEET}'!A{start_row}:R{end_row}"],
            majorDimension="ROWS"
        ).execute()
        self.api_reads += 1
        self.api_requests += 1
        value_ranges = response.get("valueRanges", [])
        values = value_ranges[0].get("values", []) if value_ranges else []
        records = []
        for offset, row in enumerate(values):
            padded = list(row) + [""] * (len(DATA_HEADERS) - len(row))
            record = dict(zip(DATA_HEADERS, padded[:len(DATA_HEADERS)]))
            if not record.get("record_id"):
                continue
            records.append(record)
            self._row_by_id[str(record["record_id"])] = start_row + offset
        self._history_has_more = len(values) >= page_size
        self._next_page_row = start_row + len(values)
        self._next_data_row = max(self._next_data_row, self._next_page_row)
        self.last_read_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        self.last_read_sheets = [DATA_SHEET]
        self.last_read_count = len(records)
        return {"records": records, "record_count": len(records), "history_has_more": self._history_has_more,
                "next_page_row": self._next_page_row, "read_at": self.last_read_at,
                "worksheet_names": [DATA_SHEET]}

    def sync_changes(self, pending_records: dict[str, dict], pending_configs: dict[str, Any]) -> dict[str, Any]:
        updates = []
        pending_append = []
        now = datetime.now(timezone.utc).isoformat()
        for rid, item in pending_records.items():
            record = dict(item["record"])
            record["updated_at"] = now
            row = item.get("row") or self._row_by_id.get(rid)
            if row is None and self._history_has_more:
                # Older rows have not all been read, so use Sheets append rather than guessing
                # the last row and potentially overwriting unloaded history.
                pending_append.append((rid, record))
                continue
            if row is None:
                row = self._next_data_row
                self._next_data_row += 1
                self._row_by_id[rid] = row
            values = [[record.get(h, "") for h in DATA_HEADERS]]
            updates.append({"range": f"'{DATA_SHEET}'!A{row}:R{row}", "values": values})
        for key, value in pending_configs.items():
            row = self._config_row.get(key)
            if row is None:
                row = self._next_config_row
                self._next_config_row += 1
                self._config_row[key] = row
            serialized = json.dumps(value, ensure_ascii=False)
            updates.append({"range": f"'{CONFIG_SHEET}'!A{row}:C{row}",
                            "values": [[key, serialized, now]]})

        if not updates and not pending_append:
            return {"written": 0, "message": "No pending changes.", "api_calls": 0}

        append_count = 0
        if pending_append:
            append_values = [[record.get(h, "") for h in DATA_HEADERS] for _, record in pending_append]
            append_result = self._spreadsheet().values().append(
                spreadsheetId=self.spreadsheet_id,
                range=f"'{DATA_SHEET}'!A:R",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": append_values}
            ).execute()
            self.api_writes += 1
            self.api_requests += 1
            append_count = len(pending_append)
            updated_range = (append_result.get("updates") or {}).get("updatedRange", "")
            import re
            match = re.search(r"!A(\d+):", updated_range)
            if not match:
                raise RuntimeError("Google Sheets appended rows, but did not return their row range. Do not retry blindly; refresh and reconcile first.")
            first_row = int(match.group(1))
            for offset, (rid, record) in enumerate(pending_append):
                row = first_row + offset
                self._row_by_id[rid] = row
                self._next_data_row = max(self._next_data_row, row + 1)

        updated_cells = 0
        api_calls = 1 if pending_append else 0
        if updates:
            result = self._spreadsheet().values().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"valueInputOption": "RAW", "data": updates}
            ).execute()
            self.api_writes += 1
            self.api_requests += 1
            updated_cells = result.get("totalUpdatedCells", 0)
            api_calls += 1
        return {"written": len(updates) + append_count, "append_rows": append_count,
                "updated_cells": updated_cells, "updated_at": now, "api_calls": api_calls}


def create_sheets_service() -> SheetsService:
    """Create the Google Sheets client from the user's Streamlit Secrets layout."""
    spreadsheet_id = get_spreadsheet_id()
    service_account_info = get_service_account_info()
    if not spreadsheet_id:
        raise SheetsSetupError("Add [google_sheets].spreadsheet_id to Streamlit Secrets.")
    if not service_account_info:
        raise SheetsSetupError("Add the downloaded Google service-account JSON fields under [gcp_service_account] in Streamlit Secrets.")
    return SheetsService(spreadsheet_id=spreadsheet_id, service_account_info=service_account_info)
