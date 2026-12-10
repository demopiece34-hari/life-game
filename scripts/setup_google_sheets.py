from __future__ import annotations
import argparse
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 compatibility
    import tomli as tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.google_sheets import GoogleSheetsStore


def main():
    parser = argparse.ArgumentParser(description="Create and validate LIFE GAME V3 Google Sheets worksheets.")
    parser.add_argument("--secrets", default=str(ROOT / ".streamlit" / "secrets.toml"), help="Path to Streamlit secrets.toml")
    args = parser.parse_args()
    secrets_path = Path(args.secrets)
    if not secrets_path.exists():
        raise SystemExit(f"Secrets file not found: {secrets_path}. Copy .streamlit/secrets.toml.example and fill it first.")
    with secrets_path.open("rb") as handle:
        secrets = tomllib.load(handle)
    if not secrets.get("google_sheets", {}).get("spreadsheet_id"):
        raise SystemExit("Missing [google_sheets].spreadsheet_id in the secrets file.")
    store = GoogleSheetsStore.from_secrets(secrets)
    status = store.status()
    print(f"Connected to: {status.get('spreadsheet', 'unknown spreadsheet')}")
    report = store.ensure_schema()
    print("Created worksheets:", ", ".join(report.get("created", [])) or "none")
    for sheet, columns in report.get("columns_added", {}).items():
        print(f"Added columns to {sheet}: {', '.join(columns)}")
    duplicates = report.get("duplicates", [])
    if duplicates:
        print("Duplicate stable IDs found (not changed):")
        for item in duplicates:
            print(f" - {item.get('sheet')} · {item.get('key')} · rows {item.get('rows')}")
    if report.get("errors"):
        print("Setup errors:")
        for error in report["errors"]:
            print(" -", error)
        raise SystemExit(1)
    print("Google Sheets schema ready. Existing rows were not deleted.")


if __name__ == "__main__":
    main()
