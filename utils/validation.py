import json
def validate_record(record):
    required=["record_id","record_type","record_date","title"]
    missing=[k for k in required if not str(record.get(k,"")).strip()]
    if missing: raise ValueError("Required fields missing: "+", ".join(missing))
    if len(str(record.get("title",""))) > 300: raise ValueError("Title is too long (max 300 characters).")
    return True

def parse_custom_json(value):
    try:
        result=json.loads(value or "{}")
        if not isinstance(result,dict): raise ValueError("Custom fields must be a JSON object.")
        return result
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
