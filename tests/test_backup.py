import json, pytest
from services.backup_service import parse_backup, create_backup

def test_backup_round_trip():
    payload=create_backup([{"record_id":"a","record_type":"task"}],{"assistant_name":"Coach"})
    restored=parse_backup(payload)
    assert restored["records"][0]["record_id"]=="a"
    assert restored["settings"]["assistant_name"]=="Coach"

def test_backup_rejects_duplicate_ids():
    payload=json.dumps({"records":[{"record_id":"x","record_type":"task"},{"record_id":"x","record_type":"task"}],"settings":{}})
    with pytest.raises(ValueError,match="duplicate"):
        parse_backup(payload)

def test_backup_requires_record_id():
    with pytest.raises(ValueError):
        parse_backup('{"records":[{"record_type":"task"}],"settings":{}}')
