from services.record_service import make_record, queue_record, archive_record, save_config, list_records

def make_ctx():
    return {"record_rows":{},"records_by_id":{},"pending_records":{},"pending_configs":{},"settings":{},"dirty":False}

def test_record_ids_are_unique():
    assert make_record("task","A")["record_id"] != make_record("task","B")["record_id"]

def test_queue_and_archive_are_soft_operations():
    ctx=make_ctx(); row=make_record("task","Assignment")
    queue_record(ctx,row)
    assert row["record_id"] in ctx["pending_records"]
    archive_record(ctx,row)
    assert ctx["records_by_id"][row["record_id"]]["status"]=="deleted"
    assert not list_records(ctx,"task")

def test_config_change_is_queued():
    ctx=make_ctx()
    save_config(ctx,"assistant_name","Coach")
    assert ctx["pending_configs"]["assistant_name"]=="Coach"
    assert ctx["dirty"]
