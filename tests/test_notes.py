from services.notes_service import extract_text

def test_txt_import():
    assert "hello" in extract_text("note.txt",b"hello life game")
