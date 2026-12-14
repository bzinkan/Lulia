"""Short-lived, session-bound downloads. No raw S3 GET grant leaves the API."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import hmac
import json
import logging
import os
import re
from urllib.parse import quote, urlsplit

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from src.lms_agents.tools.auth import _jwt_secret, require_teacher
from src.lms_agents.tools.browser_sessions import cookie_name

# Activated only on authenticated dashboard reads, never in Google export jobs.
_reader = ContextVar("file_reader", default=None)
GRANT_SECONDS = 900
_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
    "gif": "image/gif", "pdf": "application/pdf", "mp4": "video/mp4", "webm": "video/webm",
}


def _cipher() -> Fernet:
    key = hmac.digest(_jwt_secret().encode(), b"lulia/private-file/v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def _binding(request: Request, teacher_id: str) -> str:
    # A local non-browser client can instead use its authenticated bearer.
    credential = request.cookies.get(cookie_name()) or request.headers.get("authorization", "")
    return hashlib.sha256(f"{teacher_id}\0{credential}".encode()).hexdigest()


@contextmanager
def on_behalf_of(request, teacher_id):
    token = _reader.set(_binding(request, teacher_id))
    try:
        yield
    finally:
        _reader.reset(token)


async def file_session(request: Request, teacher_id: str = Depends(require_teacher)):
    with on_behalf_of(request, teacher_id):
        yield teacher_id


def active() -> bool:
    return _reader.get() is not None


def link(bucket: str, key: str, *, download_name: str | None = None, video: str | None = None) -> str:
    """The caller must first verify the resource belongs to this session."""
    if not active() or not key or ".." in key.split("/") or key.startswith(("/", "quarantine/")):
        raise ValueError("File is unavailable")
    content = json.dumps([_reader.get(), bucket, key, download_name, video]).encode()
    token = _cipher().encrypt(content).decode()
    origin = (os.getenv("API_URL") or "http://localhost:8000").rstrip("/")
    return f"{origin}/api/v1/assignments/files/{token}"


def _range(header: str | None, size: int) -> tuple[int, int] | None:
    if not header:
        return None
    match = re.fullmatch(r"bytes=(\d{0,19})-(\d{0,19})", header)
    if match and any(match.groups()) and size:
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(size - 1, int(last)) if first and last else size - 1
        if start <= end:
            return start, end
    raise HTTPException(416, "Invalid range", headers={"Content-Range": f"bytes */{size}"})


def _still_visible(video, key, teacher_id):
    # A public video can be made private again before its playback grant expires.
    from src.lms_agents.tools.google_integration_sync import transaction
    with transaction() as cur:
        cur.execute("""SELECT 1 FROM videos WHERE video_id=%s AND (file_url=%s OR thumbnail_url=%s)
                        AND (teacher_id=%s OR (scope='public' AND status IN ('ready','complete')))""",
                    (video, key, key, teacher_id))
        return bool(cur.fetchone())


def download(request: Request, token: str, teacher_id: str):
    """Every read, including a video seek, requires the original live session."""
    from src.lms_agents.tools import storage

    denied = HTTPException(404, "File unavailable")
    try:
        owner, bucket, key, name, video = json.loads(_cipher().decrypt(token.encode(), ttl=GRANT_SECONDS))
    except (ValueError, InvalidToken):
        raise denied from None
    if not (request.cookies.get(cookie_name()) or request.headers.get("authorization")):
        raise denied
    matches = hmac.compare_digest(owner, _binding(request, teacher_id))
    logging.getLogger(__name__).info("file_session_check", extra={"session_match": matches})
    if not matches:
        raise denied
    if video and not _still_visible(video, key, teacher_id):
        raise denied
    size = storage.size(bucket, key)
    if size is None:
        raise denied
    span = _range(request.headers.get("range"), size)
    mime = _TYPES.get(key.rsplit(".", 1)[-1].lower(), "application/octet-stream")
    headers = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer",
               "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-site",
               "Accept-Ranges": "bytes", "Content-Length": str(size)}
    if span:
        start, end = span
        headers.update({"Content-Length": str(end - start + 1), "Content-Range": f"bytes {start}-{end}/{size}"})
    if name or mime == "application/octet-stream":
        headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(name or "download", safe="")
    if mime != "application/pdf":
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    try:
        body = storage.open_stream(bucket, key, span)
    except Exception:
        raise denied from None
    return StreamingResponse(body.iter_chunks(128 * 1024), status_code=206 if span else 200,
                             media_type=mime, headers=headers, background=BackgroundTask(body.close))


def image_object(value: str, teacher_id, image_id) -> tuple[str, str]:
    """Recognize stored keys and the exact layout of pre-migration library URLs."""
    path = urlsplit(value).path.lstrip("/")
    bucket, _, key = path.partition("/")
    if (bucket not in ("lulia-generated", "lulia-uploads")
            or not key.startswith((f"images/{teacher_id}/{image_id}/", f"private/{teacher_id}/images/{image_id}/"))
            or not re.fullmatch(r"[A-Za-z0-9_.-]+", key.split("/", 3 + int(key.startswith("private/")))[-1])
            or ".." in key.split("/")):
        raise ValueError("Image unavailable")
    return bucket, key


def image_links(row: dict, teacher_id) -> dict:
    result = dict(row)
    for field in ("storage_url", "thumbnail_url"):
        try:
            result[field] = link(*image_object(row.get(field) or "", teacher_id, row["image_id"]))
        except ValueError:
            result[field] = None
    return result


def video_links(row: dict) -> dict:
    result = dict(row)
    for field in ("thumbnail_url", "file_url"):
        value = row.get(field)
        if not value:
            continue
        if row.get("hosting_type") in ("youtube_embed", "external_url"):
            result[field] = value if value.startswith("https://") else None
            continue
        # Keep public-domain library files independent of private teacher uploads.
        if value.startswith("library/pd/") and row.get("scope") == "public":
            from src.lms_agents.tools import storage
            result[field] = storage.public_url("lulia-generated", value)
            continue
        if re.fullmatch(r"(?:library/uploads|videos|thumbnails|private/[\da-f-]+/videos)/[\da-f-]+\.(?:jpg|mp4)", value):
            result[field] = link("lulia-generated", value, video=str(row["video_id"]))
        else:
            result[field] = None
    return result
