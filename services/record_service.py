from __future__ import annotations
from datetime import date, datetime, timezone
import json, uuid

def make_record(record_type, title, **kwargs):
    now = datetime.now(timezone.utc).isoformat()
    details = kwargs.pop("details", {})
    tags = kwargs.pop("tags", [])
    record = {
        "record_id": uuid.uuid4().hex, "record_type": record_type, "parent_id": kwargs.pop("parent_id",""),
        "record_date": str(kwargs.pop("record_date", date.today().isoformat())), "title": str(title),
        "category": str(kwargs.pop("category","Personal")), "status": str(kwargs.pop("status","active")),
        "numeric_value": kwargs.pop("numeric_value",""), "unit": kwargs.pop("unit",""),
        "target_value": kwargs.pop("target_value",""), "start_time": kwargs.pop("start_time",""),
        "end_time": kwargs.pop("end_time",""), "duration_minutes": kwargs.pop("duration_minutes",""),
        "tags_json": json.dumps(tags, ensure_ascii=False), "notes_text": str(kwargs.pop("notes_text","")),
        "details_json": json.dumps(details, ensure_ascii=False), "created_at": now, "updated_at": now
    }
    record.update({k:v for k,v in kwargs.items() if k in record})
    return record

def parse_json(value, fallback=None):
    try: return json.loads(value) if value else (fallback if fallback is not None else {})
    except Exception: return fallback if fallback is not None else {}

def queue_record(ctx, record):
    rid=record["record_id"]
    existing=ctx["record_rows"].get(rid)
    ctx["records_by_id"][rid]=record
    ctx["pending_records"][rid]={"record":record,"row":existing}
    ctx["dirty"]=True

def archive_record(ctx, record):
    updated=dict(record); updated["status"]="deleted"
    updated["updated_at"]=datetime.now(timezone.utc).isoformat()
    queue_record(ctx,updated)

def save_config(ctx, key, value):
    ctx["settings"][key]=value
    ctx["pending_configs"][key]=value
    ctx["dirty"]=True

def list_records(ctx, record_type=None, include_archived=False):
    rows=list(ctx["records_by_id"].values())
    if record_type: rows=[r for r in rows if r.get("record_type")==record_type]
    if not include_archived: rows=[r for r in rows if r.get("status")!="deleted"]
    return sorted(rows,key=lambda r:(r.get("record_date",""),r.get("created_at","")),reverse=True)
