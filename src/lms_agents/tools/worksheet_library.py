"""Access to the prebuilt worksheet library bucket (s3://lulia-worksheets).

The library bucket is private and lives in Lulia's AWS account; it is NOT the
app's MinIO/S3 object store (tools/storage.py). Teachers never get a public
URL into it: previews and downloads use short-lived presigned GETs, and "Use"
copies the student-safe objects into the app's own generated bucket through
tools/storage.py, exactly like generated assignments.

Config (see .env.example):
    WORKSHEET_LIBRARY_BUCKET        default lulia-worksheets; empty string disables the feature
    WORKSHEET_LIBRARY_PRESIGN_TTL   seconds, default 900
    AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_REGION   the lulia-dev IAM user
"""
from __future__ import annotations

import logging
import mimetypes
import os
from functools import lru_cache
from typing import Optional

log = logging.getLogger(__name__)

DEFAULT_BUCKET = "lulia-worksheets"


def bucket_name() -> str:
    return os.environ.get("WORKSHEET_LIBRARY_BUCKET", DEFAULT_BUCKET).strip()


def presign_ttl() -> int:
    try:
        return max(60, int(os.environ.get("WORKSHEET_LIBRARY_PRESIGN_TTL", "900")))
    except ValueError:
        return 900


def is_configured() -> bool:
    """True when a bucket and the Lulia AWS keys are present."""
    return bool(bucket_name() and os.environ.get("AWS_ACCESS_KEY_ID") and os.environ.get("AWS_SECRET_ACCESS_KEY"))


@lru_cache(maxsize=1)
def _client():
    import boto3  # lazy: the host may not have it, the api container does
    from botocore.config import Config

    # SigV4 is mandatory for buckets created after 2020; without this botocore
    # falls back to SigV2-style presigned URLs in us-east-1, which the bucket rejects.
    return boto3.client(
        "s3",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


def reset_client() -> None:
    """Drop the cached client (tests swap credentials / stub boto3)."""
    _client.cache_clear()


def guess_content_type(key: str) -> str:
    ctype, _ = mimetypes.guess_type(key)
    if key.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return ctype or "application/octet-stream"


def presign_get(key: str, ttl: Optional[int] = None, *, download_name: Optional[str] = None) -> str:
    """Short-lived GET URL for one library object. ``download_name`` forces a
    Content-Disposition attachment so browsers save instead of render."""
    params = {"Bucket": bucket_name(), "Key": key, "ResponseContentType": guess_content_type(key)}
    if download_name:
        safe = download_name.replace('"', "")
        params["ResponseContentDisposition"] = f'attachment; filename="{safe}"'
    return _client().generate_presigned_url("get_object", Params=params, ExpiresIn=ttl or presign_ttl())


def head(key: str) -> Optional[dict]:
    """Object metadata, or None when it does not exist."""
    try:
        meta = _client().head_object(Bucket=bucket_name(), Key=key)
    except Exception as exc:  # botocore ClientError 404 or network
        log.info("worksheet_library.head miss %s: %s", key, exc)
        return None
    return {"size": meta.get("ContentLength"), "content_type": meta.get("ContentType"), "etag": meta.get("ETag")}


def get_bytes(key: str) -> bytes:
    obj = _client().get_object(Bucket=bucket_name(), Key=key)
    return obj["Body"].read()


def copy_to_generated(key: str, dest_key: str, *, content_type: Optional[str] = None) -> str:
    """Copy one library object into the app's generated bucket and return its
    public URL (the same place generated assignment files live)."""
    from src.lms_agents.tools import storage

    data = get_bytes(key)
    bucket = os.environ.get("S3_BUCKET_GENERATED", "lulia-generated")
    storage.put_bytes(bucket, dest_key, data, content_type or guess_content_type(key))
    return storage.public_url(bucket, dest_key)
