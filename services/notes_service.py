from __future__ import annotations
from pathlib import Path
import io

def extract_text(filename, content):
    suffix=Path(filename).suffix.lower()
    if suffix==".txt": return content.decode("utf-8",errors="replace")
    if suffix==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if suffix==".docx":
        from docx import Document
        doc=Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)
    raise ValueError("Supported imports: PDF, DOCX, TXT.")
