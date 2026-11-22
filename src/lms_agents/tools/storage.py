"""
Provider-agnostic object storage for Lulia.

Two backends, selected at runtime by environment:

  * **Azure Blob Storage** — used when ``AZURE_STORAGE_CONNECTION_STRING`` is set.
    This is the production backend on Azure Container Apps.
  * **S3 / MinIO** — used otherwise (local docker-compose dev + any legacy AWS).
    Built with the same ``S3_ENDPOINT`` / ``S3_ACCESS_KEY`` / ``S3_SECRET_KEY``
    env vars the codebase already used.

Every object-storage touch in the backend goes through the module-level
functions below. Nothing else should import ``boto3`` *for object storage* or
``azure.storage.blob`` directly — that keeps the cloud choice in exactly one
place. (boto3 is still used directly for the non-storage AWS services: Bedrock
embeddings, Polly TTS, Transcribe.)

Buckets a.k.a. Azure containers (all four must exist):
    lulia-generated  lulia-uploads  lulia-scans  lulia-activities

Public-read objects (library images, activity HTML, thumbnails, hotspot
diagrams) are served by anonymous GET via :func:`public_url`. The S3 bucket
policy / Azure container ``public-access=blob`` must allow it. Private objects
(grading scans, ingestion uploads, the TTS cache, raw video sources) are never
exposed through a public URL.

Interface
---------
    put_bytes(bucket, key, data, content_type=None)        -> None
    put_file(bucket, key, local_path, content_type=None)   -> None
    get_to_path(bucket, key, local_path)                   -> None
    get_to_fileobj(bucket, key, fileobj)                   -> None
    exists(bucket, key)                                    -> bool
    public_url(bucket, key)                                -> str
    presigned_put(bucket, key, content_type=None, expires) -> {"url", "headers"}
    size(bucket, key)                                      -> int | None
    read_public_bytes(url)                                 -> bytes | None
    list_containers()                                      -> list[str]
    backend_name()                                         -> "azure" | "s3"
"""
from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from typing import BinaryIO

# ---------------------------------------------------------------------------
# Backend selection (lazy, thread-safe singleton)
# ---------------------------------------------------------------------------

_backend = None
_lock = threading.Lock()


def _get() -> "_Backend":
    global _backend
    if _backend is not None:
        return _backend
    with _lock:
        if _backend is None:
            conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
            _backend = _AzureBackend(conn) if conn else _S3Backend()
    return _backend


# ---------------------------------------------------------------------------
# Public module API — every call-site uses these
# ---------------------------------------------------------------------------

def put_bytes(bucket: str, key: str, data: bytes, content_type: str | None = None) -> None:
    """Store raw bytes at ``bucket/key`` (overwrites)."""
    _get().put_bytes(bucket, key, data, content_type)


def put_file(bucket: str, key: str, local_path: str, content_type: str | None = None) -> None:
    """Upload a local file to ``bucket/key`` (overwrites)."""
    _get().put_file(bucket, key, local_path, content_type)


def get_to_path(bucket: str, key: str, local_path: str) -> None:
    """Download ``bucket/key`` to a local file path."""
    _get().get_to_path(bucket, key, local_path)


def get_to_fileobj(bucket: str, key: str, fileobj: BinaryIO) -> None:
    """Stream ``bucket/key`` into an open binary file object."""
    _get().get_to_fileobj(bucket, key, fileobj)


def exists(bucket: str, key: str) -> bool:
    """True if an object exists at ``bucket/key``."""
    return _get().exists(bucket, key)


def public_url(bucket: str, key: str) -> str:
    """Anonymous-GET URL for a public-read object (browser-reachable host)."""
    return _get().public_url(bucket, key)


def presigned_put(bucket: str, key: str, content_type: str | None = None, expires: int = 3600) -> dict:
    """A short-lived URL the browser can PUT directly to.

    Returns ``{"url": str, "headers": {..}}`` — the client MUST send exactly the
    returned headers on its PUT (S3 needs ``Content-Type``; Azure Block Blob
    additionally needs ``x-ms-blob-type: BlockBlob``).
    """
    return _get().presigned_put(bucket, key, content_type, expires)


def presigned_get(bucket: str, key: str, expires: int = 900, download_name: str | None = None) -> str:
    """Short-lived GET URL for one object (falls back to the public URL on backends
    without signing). ``download_name`` forces a Content-Disposition attachment."""
    return _get().presigned_get(bucket, key, expires=expires, download_name=download_name)


def read_public_bytes(url: str) -> bytes | None:
    """Fetch the bytes behind a stored public object URL, server-side.

    Handles the dev split where the browser-facing host isn't reachable from
    inside the container (MinIO ``localhost:9000`` vs ``minio:9000``). Returns
    None on any failure (callers treat this as non-fatal).
    """
    return _get().read_public_bytes(url)


def size(bucket: str, key: str) -> int | None:
    """Bytes stored at ``bucket/key``, or None when nothing is there. For a file
    the browser or a device PUT directly, which the API never saw."""
    return _get().size(bucket, key)


def list_containers() -> list[str]:
    """List bucket/container names (health-check probe)."""
    return _get().list_containers()


def delete(bucket: str, key: str) -> None:
    """Delete the object at ``bucket/key``. No-op if it doesn't exist."""
    _get().delete(bucket, key)


def backend_name() -> str:
    return _get().name


# ---------------------------------------------------------------------------
# Backend base
# ---------------------------------------------------------------------------

class _Backend:
    name = "base"

    def put_bytes(self, bucket, key, data, content_type=None): raise NotImplementedError
    def put_file(self, bucket, key, local_path, content_type=None): raise NotImplementedError
    def get_to_path(self, bucket, key, local_path): raise NotImplementedError
    def get_to_fileobj(self, bucket, key, fileobj): raise NotImplementedError
    def exists(self, bucket, key): raise NotImplementedError
    def size(self, bucket, key): raise NotImplementedError
    def public_url(self, bucket, key): raise NotImplementedError
    def presigned_put(self, bucket, key, content_type=None, expires=3600): raise NotImplementedError
    def presigned_get(self, bucket, key, expires=900, download_name=None): return self.public_url(bucket, key)
    def read_public_bytes(self, url): raise NotImplementedError
    def list_containers(self): raise NotImplementedError
    def delete(self, bucket, key): raise NotImplementedError


# ---------------------------------------------------------------------------
# Azure Blob backend
# ---------------------------------------------------------------------------

class _AzureBackend(_Backend):
    name = "azure"

    def __init__(self, connection_string: str):
        from azure.storage.blob import BlobServiceClient  # lazy import
        self._svc = BlobServiceClient.from_connection_string(connection_string)
        # e.g. https://stluliadev4936.blob.core.windows.net
        self._account_url = self._svc.url.rstrip("/")
        self._account_name = self._svc.account_name
        # account key is needed only for SAS signing
        self._account_key = getattr(self._svc.credential, "account_key", None)

    def _content_settings(self, content_type):
        if not content_type:
            return None
        from azure.storage.blob import ContentSettings
        return ContentSettings(content_type=content_type)

    def put_bytes(self, bucket, key, data, content_type=None):
        bc = self._svc.get_blob_client(container=bucket, blob=key)
        bc.upload_blob(data, overwrite=True, content_settings=self._content_settings(content_type))

    def put_file(self, bucket, key, local_path, content_type=None):
        bc = self._svc.get_blob_client(container=bucket, blob=key)
        with open(local_path, "rb") as f:
            bc.upload_blob(f, overwrite=True, content_settings=self._content_settings(content_type))

    def get_to_path(self, bucket, key, local_path):
        bc = self._svc.get_blob_client(container=bucket, blob=key)
        with open(local_path, "wb") as f:
            bc.download_blob().readinto(f)

    def get_to_fileobj(self, bucket, key, fileobj):
        bc = self._svc.get_blob_client(container=bucket, blob=key)
        bc.download_blob().readinto(fileobj)

    def exists(self, bucket, key):
        return self._svc.get_blob_client(container=bucket, blob=key).exists()

    def size(self, bucket, key):
        try:
            return int(self._svc.get_blob_client(container=bucket, blob=key).get_blob_properties().size)
        except Exception:  # noqa: BLE001 - not there
            return None

    def public_url(self, bucket, key):
        return f"{self._account_url}/{bucket}/{key}"

    def presigned_put(self, bucket, key, content_type=None, expires=3600):
        from azure.storage.blob import generate_blob_sas, BlobSasPermissions
        if not self._account_key:
            raise RuntimeError("Azure SAS requires an account-key connection string")
        sas = generate_blob_sas(
            account_name=self._account_name,
            container_name=bucket,
            blob_name=key,
            account_key=self._account_key,
            permission=BlobSasPermissions(create=True, write=True),
            expiry=datetime.now(timezone.utc) + timedelta(seconds=expires),
        )
        headers = {"x-ms-blob-type": "BlockBlob"}
        if content_type:
            headers["Content-Type"] = content_type
        return {"url": f"{self._account_url}/{bucket}/{key}?{sas}", "headers": headers}

    def read_public_bytes(self, url):
        try:
            prefix = self._account_url + "/"
            if url.startswith(prefix):
                container, _, blob = url[len(prefix):].partition("/")
                bc = self._svc.get_blob_client(container=container, blob=blob)
                return bc.download_blob().readall()
            import httpx
            r = httpx.get(url, timeout=30)
            return r.content if r.status_code == 200 else None
        except Exception:
            return None

    def list_containers(self):
        return [c.name for c in self._svc.list_containers()]

    def delete(self, bucket, key):
        try:
            self._svc.get_blob_client(container=bucket, blob=key).delete_blob()
        except Exception:
            pass  # already gone / not found — treat as success


# ---------------------------------------------------------------------------
# S3 / MinIO backend
# ---------------------------------------------------------------------------

class _S3Backend(_Backend):
    name = "s3"

    def _client(self):
        import boto3  # lazy import
        return boto3.client(
            "s3",
            endpoint_url=os.environ.get("S3_ENDPOINT"),
            aws_access_key_id=os.environ.get("S3_ACCESS_KEY"),
            aws_secret_access_key=os.environ.get("S3_SECRET_KEY"),
        )

    def put_bytes(self, bucket, key, data, content_type=None):
        kw = {"Bucket": bucket, "Key": key, "Body": data}
        if content_type:
            kw["ContentType"] = content_type
        self._client().put_object(**kw)

    def put_file(self, bucket, key, local_path, content_type=None):
        extra = {"ContentType": content_type} if content_type else None
        self._client().upload_file(local_path, bucket, key, ExtraArgs=extra)

    def delete(self, bucket, key):
        try:
            self._client().delete_object(Bucket=bucket, Key=key)
        except Exception:
            pass  # already gone / not found — treat as success

    def get_to_path(self, bucket, key, local_path):
        self._client().download_file(bucket, key, local_path)

    def get_to_fileobj(self, bucket, key, fileobj):
        self._client().download_fileobj(bucket, key, fileobj)

    def exists(self, bucket, key):
        from botocore.exceptions import ClientError
        try:
            self._client().head_object(Bucket=bucket, Key=key)
            return True
        except ClientError:
            return False

    def size(self, bucket, key):
        from botocore.exceptions import ClientError
        try:
            return int(self._client().head_object(Bucket=bucket, Key=key)["ContentLength"])
        except ClientError:
            return None

    def _public_client(self):
        """A client that signs for the address the browser (or a scan device) uses.
        SigV4 includes the host, so a URL signed for the in-network MinIO name is
        rejected once it is sent to the public one. On AWS both are unset."""
        import boto3  # lazy import
        return boto3.client(
            "s3",
            endpoint_url=self._public_endpoint() if os.environ.get("S3_ENDPOINT") else None,
            aws_access_key_id=os.environ.get("S3_ACCESS_KEY"),
            aws_secret_access_key=os.environ.get("S3_SECRET_KEY"),
        )

    def _public_endpoint(self):
        return (os.environ.get("S3_PUBLIC_ENDPOINT")
                or os.environ.get("S3_ENDPOINT")
                or "http://localhost:9000")

    def public_url(self, bucket, key):
        return f"{self._public_endpoint().rstrip('/')}/{bucket}/{key}"

    def presigned_put(self, bucket, key, content_type=None, expires=3600):
        params = {"Bucket": bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type
        url = self._public_client().generate_presigned_url("put_object", Params=params, ExpiresIn=expires)
        headers = {"Content-Type": content_type} if content_type else {}
        return {"url": url, "headers": headers}

    def presigned_get(self, bucket, key, expires=900, download_name=None):
        # Sign against the PUBLIC endpoint: the browser sends the request to that
        # host and SigV4 includes it, so a URL signed for the in-network MinIO
        # hostname would be rejected once rewritten. On AWS both are unset.
        import boto3  # lazy import
        try:
            client = boto3.client(
                "s3",
                endpoint_url=self._public_endpoint() if os.environ.get("S3_ENDPOINT") else None,
                aws_access_key_id=os.environ.get("S3_ACCESS_KEY"),
                aws_secret_access_key=os.environ.get("S3_SECRET_KEY"),
            )
            params = {"Bucket": bucket, "Key": key}
            if download_name:
                safe = str(download_name).replace('"', "")
                params["ResponseContentDisposition"] = f'attachment; filename="{safe}"'
            return client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires)
        except Exception:  # noqa: BLE001 - a public URL beats no URL
            return self.public_url(bucket, key)

    def read_public_bytes(self, url):
        try:
            pub = os.environ.get("S3_PUBLIC_ENDPOINT")
            internal = os.environ.get("S3_ENDPOINT")
            if pub and not internal and url.startswith(pub.rstrip("/") + "/"):
                # On AWS the public address is a CDN over private buckets: read the
                # object itself with the task's role instead of going out and back.
                bucket, _, key = url[len(pub.rstrip("/")) + 1:].partition("/")
                return self._client().get_object(Bucket=bucket, Key=key.split("?")[0])["Body"].read()
            if pub and internal and url.startswith(pub):
                url = internal + url[len(pub):]
            import httpx
            r = httpx.get(url, timeout=30)
            return r.content if r.status_code == 200 else None
        except Exception:
            return None

    def list_containers(self):
        return [b["Name"] for b in self._client().list_buckets().get("Buckets", [])]
