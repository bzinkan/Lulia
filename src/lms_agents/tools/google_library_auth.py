"""Credentials for the LIBRARY Google identity (a service account), used to create
the pre-made content decks in the shared "Lulia Library Decks" drive.

This is deliberately separate from tools/google_auth.py (which handles per-teacher
OAuth). Bulk library decks must NOT be owned by a teacher — they live in an
org-owned Shared Drive created by the service account, so they survive forever and
are shareable to every teacher.

Env:
  GOOGLE_LIBRARY_SA_JSON   - the service-account key JSON (string). Injected from
                             Key Vault secret `google-library-sa-json`.
  GOOGLE_LIBRARY_SA_FILE   - alternatively, a path to the key file (local/dev).
  GOOGLE_LIBRARY_DRIVE_ID  - the Shared Drive id (defaults to the known library drive).
"""
from __future__ import annotations

import json
import os

# Scopes validated end-to-end (create in Shared Drive + Slides edit + public share).
LIBRARY_SCOPES = [
    "https://www.googleapis.com/auth/presentations",
    "https://www.googleapis.com/auth/drive",
]

# The "Lulia Library Decks" Shared Drive.
DEFAULT_LIBRARY_DRIVE_ID = "0AJF3bVyrMOjbUk9PVA"


def library_drive_id() -> str:
    return os.environ.get("GOOGLE_LIBRARY_DRIVE_ID", DEFAULT_LIBRARY_DRIVE_ID)


def _load_sa_info() -> dict:
    raw = os.environ.get("GOOGLE_LIBRARY_SA_JSON")
    if raw:
        return json.loads(raw)
    path = os.environ.get("GOOGLE_LIBRARY_SA_FILE")
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    raise RuntimeError(
        "Library SA credentials not configured "
        "(set GOOGLE_LIBRARY_SA_JSON or GOOGLE_LIBRARY_SA_FILE)."
    )


def get_library_credentials(scopes: list[str] | None = None):
    """Service-account Credentials for the library identity."""
    from google.oauth2 import service_account
    return service_account.Credentials.from_service_account_info(
        _load_sa_info(), scopes=scopes or LIBRARY_SCOPES
    )


def get_library_services():
    """Return (drive_v3, slides_v1) clients authed as the library service account."""
    from googleapiclient.discovery import build
    creds = get_library_credentials()
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    slides = build("slides", "v1", credentials=creds, cache_discovery=False)
    return drive, slides
