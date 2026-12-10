from __future__ import annotations
import argparse
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.google_sheets import GoogleSheetsStore
from services.migration_service import MigrationService


def main():
    parser = argparse.ArgumentParser(description="Import the old LIFE GAME data.json into Google Sheets.")
    parser.add_argument("legacy_json", help="Path to old data.json")
    parser.add_argument("--secrets", default=str(ROOT / ".streamlit" / "secrets.toml"))
    parser.add_argument("--user-id", required=True, help="Existing LIFE GAME V3 user ID")
    args = parser.parse_args()
    with Path(args.secrets).open("rb") as handle:
        secrets = tomllib.load(handle)
    store = GoogleSheetsStore.from_secrets(secrets)
    store.ensure_schema()
    user = store.get("USERS", {"User ID": args.user_id})
    if not user:
        raise SystemExit("User ID not found in USERS. Create/sign in to the app once, then copy your User ID from the account record.")
    summary = MigrationService(store).migrate(args.legacy_json, user)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
