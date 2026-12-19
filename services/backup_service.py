from __future__ import annotations
import json
from services.report_service import export_json

def create_backup(records, settings):
    return export_json(records, settings)

def parse_backup(payload):
    data=json.loads(payload.decode("utf-8") if isinstance(payload,bytes) else payload)
    if not isinstance(data,dict) or not isinstance(data.get("records"),list) or not isinstance(data.get("settings"),dict):
        raise ValueError("Invalid backup format.")
    seen=set()
    for r in data["records"]:
        if not isinstance(r,dict) or not r.get("record_id") or not r.get("record_type"):
            raise ValueError("Backup contains an invalid record.")
        if r["record_id"] in seen: raise ValueError("Backup contains duplicate record IDs.")
        seen.add(r["record_id"])
    return data
