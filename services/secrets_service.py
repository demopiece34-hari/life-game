"""Read the existing LIFE GAME Streamlit Secrets layout without changing it.

Expected tables:
    [google_sheets] spreadsheet_id = "..."
    [gcp_service_account] service-account JSON fields...

A GEMINI_API_KEY written after [gcp_service_account] is a member of that TOML
 table. It is removed before service-account credentials are passed to google-auth.
"""
from __future__ import annotations

from typing import Any, Mapping

DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
DEFAULT_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
DEFAULT_CERTS_URI = "https://www.googleapis.com/oauth2/v1/certs"


class SecretsConfigError(ValueError):
    """A required value is missing or invalid in Streamlit Secrets."""


def _streamlit_secrets():
    try:
        import streamlit as st
        return st.secrets
    except Exception:
        return {}


def _section(secrets: Any, name: str) -> dict[str, Any]:
    try:
        value = secrets.get(name, {})
        return dict(value) if isinstance(value, Mapping) else {}
    except Exception:
        return {}


def get_spreadsheet_id() -> str:
    """Read only [google_sheets].spreadsheet_id; never substitute another ID."""
    value = _section(_streamlit_secrets(), "google_sheets").get("spreadsheet_id", "")
    return str(value or "").strip()


def get_service_account_info() -> dict[str, Any]:
    """Load and normalize [gcp_service_account] for google-auth.

    This mirrors the old app's `dict(st.secrets['gcp_service_account'])` input,
    while handling the user's existing nested Gemini key and blank optional URI
    values. No credential value is logged or returned in an error message.
    """
    info = _section(_streamlit_secrets(), "gcp_service_account")

    # TOML table scope: GEMINI_API_KEY after [gcp_service_account] belongs here.
    # It is not a service-account credential and must not be passed to google-auth.
    info.pop("GEMINI_API_KEY", None)

    if not info:
        return {}

    if not str(info.get("token_uri", "") or "").strip():
        info["token_uri"] = DEFAULT_TOKEN_URI
    if not str(info.get("auth_uri", "") or "").strip():
        info["auth_uri"] = DEFAULT_AUTH_URI
    if not str(info.get("auth_provider_x509_cert_url", "") or "").strip():
        info["auth_provider_x509_cert_url"] = DEFAULT_CERTS_URI
    if not str(info.get("client_x509_cert_url", "") or "").strip():
        info.pop("client_x509_cert_url", None)

    private_key = info.get("private_key")
    if isinstance(private_key, str):
        private_key = private_key.replace("\\n", "\n").strip()
        if private_key:
            info["private_key"] = private_key + "\n"

    return info


def validate_service_account_info(info: Mapping[str, Any]) -> None:
    """Validate essential service-account fields without exposing their contents."""
    if str(info.get("type", "")).strip() != "service_account":
        raise SecretsConfigError(
            "[gcp_service_account].type must be 'service_account'. Check the existing service-account JSON fields."
        )

    for key in ("client_email", "private_key"):
        if not str(info.get(key, "") or "").strip():
            raise SecretsConfigError(
                f"[gcp_service_account].{key} is missing. Copy that field from the existing service-account JSON."
            )

    key = str(info.get("private_key", "")).strip()
    if "-----BEGIN PRIVATE KEY-----" not in key or "-----END PRIVATE KEY-----" not in key:
        raise SecretsConfigError(
            "[gcp_service_account].private_key is not a complete PEM private key. Check its multiline formatting; do not paste the key into chat."
        )
    try:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        load_pem_private_key(key.encode("utf-8"), password=None)
    except Exception as exc:
        raise SecretsConfigError(
            "[gcp_service_account].private_key is not a valid readable PEM private key. Re-copy the private_key field from the existing service-account JSON; do not paste it into chat."
        ) from exc

    if not str(info.get("token_uri", "") or "").strip():
        raise SecretsConfigError("[gcp_service_account].token_uri is missing.")


def get_gemini_api_key() -> str:
    """Read a Gemini key from the existing table position or supported root key."""
    secrets = _streamlit_secrets()
    root_value = ""
    try:
        root_value = secrets.get("GEMINI_API_KEY", "")
    except Exception:
        pass
    account_value = _section(secrets, "gcp_service_account").get("GEMINI_API_KEY", "")
    return str(root_value or account_value or "").strip()
