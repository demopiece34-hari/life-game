from __future__ import annotations
import os, uuid
from pathlib import Path
from PIL import Image, ImageOps
from io import BytesIO

class StorageService:
    """Persistent file storage. Google Drive is optional; local path is for non-persistent hosting only."""
    def __init__(self, drive_folder_id=None):
        configured = None
        try:
            import streamlit as st
            configured = st.secrets.get("storage", {}).get("drive_folder_id")
        except Exception:
            pass
        self.drive_folder_id = drive_folder_id or configured or os.getenv("GOOGLE_DRIVE_FOLDER_ID")
        self.local_dir = Path(os.getenv("LIFE_GAME_STORAGE_DIR", "data/uploads"))
        self.local_dir.mkdir(parents=True, exist_ok=True)

    def save_avatar(self, uploaded_file):
        image = Image.open(uploaded_file).convert("RGB")
        image = ImageOps.fit(image, (512, 512), method=Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=90, optimize=True)
        payload = buffer.getvalue()
        if self.drive_folder_id:
            try:
                return self._save_to_drive(payload, f"life_game_v4_avatar_{uuid.uuid4().hex[:8]}.jpg", "image/jpeg")
            except Exception as exc:
                raise RuntimeError("Google Drive avatar upload failed. Verify Drive API access and the configured folder permissions.") from exc
        path = self.local_dir / f"assistant_avatar_{uuid.uuid4().hex[:8]}.jpg"
        path.write_bytes(payload)
        return str(path)

    def save_file(self, filename, payload, content_type="application/octet-stream"):
        safe_name = Path(filename).name.replace(" ", "_")
        if self.drive_folder_id:
            try:
                return self._save_to_drive(payload, f"lg4_{uuid.uuid4().hex[:8]}_{safe_name}", content_type)
            except Exception as exc:
                raise RuntimeError("Google Drive attachment upload failed. Verify Drive API access and the configured folder permissions.") from exc
        path = self.local_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"
        path.write_bytes(payload)
        return str(path)

    @staticmethod
    def _credentials(scopes):
        from google.oauth2.service_account import Credentials
        from services.secrets_service import get_service_account_info, validate_service_account_info
        info = get_service_account_info()
        validate_service_account_info(info)
        return Credentials.from_service_account_info(info, scopes=scopes)

    def _save_to_drive(self, payload, filename, mimetype):
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaInMemoryUpload
        creds = self._credentials(["https://www.googleapis.com/auth/drive.file"])
        drive = build("drive", "v3", credentials=creds, cache_discovery=False)
        file = drive.files().create(
            body={"name": filename, "parents": [self.drive_folder_id]},
            media_body=MediaInMemoryUpload(payload, mimetype=mimetype, resumable=False),
            fields="id,name"
        ).execute()
        return "drive:" + file["id"]

    def resolve(self, reference):
        if not reference:
            return None
        if str(reference).startswith("drive:"):
            try:
                from googleapiclient.discovery import build
                creds = self._credentials(["https://www.googleapis.com/auth/drive.readonly"])
                drive = build("drive", "v3", credentials=creds, cache_discovery=False)
                content = drive.files().get_media(fileId=reference.split(":", 1)[1]).execute()
                return BytesIO(content)
            except Exception:
                return None
        p = Path(reference)
        return str(p) if p.exists() else None
