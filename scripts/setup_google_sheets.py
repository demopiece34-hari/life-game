from __future__ import annotations
import json, os, sys
from services.sheets_service import SheetsService, SheetsSetupError

def main():
    spreadsheet_id=os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID","").strip()
    raw=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON","")
    if not spreadsheet_id or not raw:
        raise SystemExit("Set GOOGLE_SHEETS_SPREADSHEET_ID and GOOGLE_SERVICE_ACCOUNT_JSON environment variables.")
    try: service_info=json.loads(raw)
    except json.JSONDecodeError as exc: raise SystemExit(f"GOOGLE_SERVICE_ACCOUNT_JSON is invalid: {exc}")
    try:
        service=SheetsService(spreadsheet_id,service_info)
        result=service.ensure_schema()
        loaded=service.load_all()
    except SheetsSetupError as exc: raise SystemExit(str(exc))
    print("LIFE GAME V4 schema setup complete.")
    print("Created tabs:",result["created"] or "none")
    print("Preserved other tabs:",result["preserved_existing_sheets"])
    print("Existing V4 records:",loaded["record_count"])
    print("Existing V4 config items:",loaded["config_count"])
    print("Google API requests in this setup run:",service.api_requests)

if __name__=="__main__": main()
