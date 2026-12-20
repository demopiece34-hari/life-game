"""Read-only Google Sheets credential/permission preflight using Streamlit Secrets.

This script intentionally does not create tabs or write spreadsheet values.
Run it only in an environment where the same Streamlit Secrets are available.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.sheets_service import create_sheets_service, SheetsSetupError


def main():
    try:
        service = create_sheets_service()
        result = service.test_connection_readonly()
    except SheetsSetupError as exc:
        raise SystemExit(str(exc)) from exc

    print("Google Sheets read-only metadata check: PASSED")
    print("Spreadsheet title:", result.get("spreadsheet_title") or "(not returned)")
    print("Existing worksheet names:", ", ".join(result.get("worksheet_names", [])) or "(none returned)")
    print("API requests made: 1 read")
    print("No worksheets or cell values were created, changed, or deleted.")


if __name__ == "__main__":
    main()
