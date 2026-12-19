from io import BytesIO
from pathlib import Path
from PIL import Image
from services.storage_service import StorageService
from services.report_service import export_csv, export_excel, export_json, export_pdf_report

def test_avatar_and_attachment_saved_to_configured_local_path(tmp_path, monkeypatch):
    monkeypatch.setenv("LIFE_GAME_STORAGE_DIR",str(tmp_path))
    monkeypatch.delenv("GOOGLE_DRIVE_FOLDER_ID",raising=False)
    service=StorageService()
    image=Image.new("RGB",(100,80),"purple")
    stream=BytesIO()
    image.save(stream,format="PNG")
    ref=service.save_avatar(BytesIO(stream.getvalue()))
    assert Path(ref).exists()
    assert service.resolve(ref)==ref
    attach=service.save_file("notes.txt",b"hello","text/plain")
    assert Path(attach).read_bytes()==b"hello"

def test_export_formats_return_payloads():
    records=[{"record_id":"1","record_type":"task","record_date":"2026-12-19",
              "title":"Test task","status":"completed","duration_minutes":"15"}]
    assert b"Test task" in export_csv(records)
    assert export_excel(records,{}).startswith(b"PK")
    assert b"Test task" in export_json(records,{})
    assert export_pdf_report(records,{}).startswith(b"%PDF")
