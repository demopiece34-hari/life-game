"""Read and normalize LIFE GAME V4 credentials from Streamlit Secrets safely."""
from __future__ import annotations

import json
import os
from typing import Any

DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
DEFAULT_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
DEFAULT_CERTS_URI = "https://www.googleapis.com/oauth2/v1/certs"


def _streamlit_secrets():
    try:
        import streamlit as st
        return st.secrets
    except Exception:
        return {}


def get_spreadsheet_id() -> str:
    secrets = _streamlit_secrets()
    try:
        value = secrets.get("google_sheets", {}).get("spreadsheet_id", "")
    except Exception:
        value = ""
    return str(value or os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "")).strip()


def get_service_account_info() -> dict[str, Any]:
    secrets = _streamlit_secrets()
    info: dict[str, Any] = {}
    try:
        info = dict(secrets.get("gcp_service_account", {}))
    except Exception:
        info = {}

    # Also support a JSON environment variable for local/script deployments.
    if not info:
        raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        if raw:
            try:
                info = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON.") from exc

    # Some users place GEMINI_API_KEY after [gcp_service_account] in TOML.
    # That makes it a member of this table; remove it before passing the dict to google-auth.
    info.pop("GEMINI_API_KEY", None)

    if not info:
        return {}

    # Google-auth requires token_uri. Recover from an empty TOML value by using
    # Google's documented OAuth token endpoint. Optional blank metadata is omitted.
    if not str(info.get("token_uri", "")).strip():
        info["token_uri"] = DEFAULT_TOKEN_URI
    if not str(info.get("auth_uri", "")).strip():
        info["auth_uri"] = DEFAULT_AUTH_URI
    if not str(info.get("auth_provider_x509_cert_url", "")).strip():
        info["auth_provider_x509_cert_url"] = DEFAULT_CERTS_URI
    if not str(info.get("client_x509_cert_url", "")).strip():
        info.pop("client_x509_cert_url", None)

    private_key = info.get("private_key")
    if isinstance(private_key, str):
        private_key = private_key.replace("\\n", "\n").strip()
        if private_key:
            info["private_key"] = private_key + "\n"

    return info


def get_gemini_api_key() -> str:
    secrets = _streamlit_secrets()
    value = ""
    try:
        value = secrets.get("GEMINI_API_KEY", "")
    except Exception:
        pass
    if not value:
        try:
            value = secrets.get("ai", {}).get("api_key", "")
        except Exception:
            pass
    if not value:
        try:
            # Backward compatibility with the exact placement in the shared TOML:
            # a key written after [gcp_service_account] belongs to that table.
            value = secrets.get("gcp_service_account", {}).get("GEMINI_API_KEY", "")
        except Exception:
            pass
    return str(value or os.getenv("GEMINI_API_KEY", "") or os.getenv("AI_API_KEY", "")).strip()
