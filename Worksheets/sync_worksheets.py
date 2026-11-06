#!/usr/bin/env python3
"""Sync the Worksheets/ content tree with the lulia-worksheets S3 bucket.

Generated worksheet output (HTML, PDF, DOCX, PNG) is NOT stored in git. The
durable home is ``s3://lulia-worksheets`` (AWS account 135775632425, us-east-1,
versioning enabled). This script mirrors ``Worksheets/`` <-> that bucket using
the Lulia AWS keys from the repo ``.env`` (IAM user ``lulia-dev``), so it works
on any machine that has the repo and a filled-in ``.env``; no AWS CLI profile
is required. See ``Worksheets/README.md`` for the storage decision.

Usage (from anywhere):
    python Worksheets/sync_worksheets.py status             # what differs, copies nothing
    python Worksheets/sync_worksheets.py push [--dry-run]   # local -> S3
    python Worksheets/sync_worksheets.py pull [--dry-run]   # S3 -> local

Rules (same as ``aws s3 sync``):
  * push copies a file when it is missing in S3, its size differs, or the local
    file is newer than the S3 object.
  * pull copies a file when it is missing locally or its size differs.
  * Nothing is ever deleted on either side. The bucket keeps old versions for
    90 days, so a bad push can be rolled back in the S3 console.
  * ``__pycache__`` and ``*.pyc`` are skipped.
"""
from __future__ import annotations

import argparse
import mimetypes
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # .../Worksheets
REPO = ROOT.parent
DEFAULT_BUCKET = os.environ.get("LULIA_WORKSHEETS_BUCKET", "lulia-worksheets")
SKIP_DIRS = {"__pycache__", ".git"}
SKIP_SUFFIXES = {".pyc"}
WORKERS = 8

FileMap = dict[str, tuple[int, float]]  # key -> (size, mtime epoch seconds)


def load_env() -> None:
    """Load AWS_* from the repo .env without overriding already-set variables."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dependency is in requirements.txt
        sys.exit("python-dotenv is required: pip install python-dotenv boto3")
    load_dotenv(REPO / ".env")


def make_client(region: str | None):
    try:
        import boto3
    except ImportError:  # pragma: no cover - dependency is in requirements.txt
        sys.exit(
            "boto3 is required. Inside the api container it is installed; on the host run: "
            "pip install boto3 python-dotenv"
        )

    key = os.environ.get("AWS_ACCESS_KEY_ID")
    secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    if not key or not secret:
        sys.exit(
            "AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY not set. Fill them in "
            f"{REPO / '.env'} (Lulia IAM user lulia-dev) or export them."
        )
    return boto3.client(
        "s3",
        region_name=region or os.environ.get("AWS_REGION", "us-east-1"),
        aws_access_key_id=key,
        aws_secret_access_key=secret,
    )


def local_files() -> FileMap:
    out: FileMap = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix in SKIP_SUFFIXES:
                continue
            st = path.stat()
            out[path.relative_to(ROOT).as_posix()] = (st.st_size, st.st_mtime)
    return out


def remote_files(s3, bucket: str) -> FileMap:
    out: FileMap = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            out[obj["Key"]] = (obj["Size"], obj["LastModified"].timestamp())
    return out


def plan_push(local: FileMap, remote: FileMap) -> list[str]:
    todo = []
    for key, (size, mtime) in local.items():
        r = remote.get(key)
        if r is None or r[0] != size or mtime > r[1]:
            todo.append(key)
    return sorted(todo)


def plan_pull(local: FileMap, remote: FileMap) -> list[str]:
    todo = []
    for key, (size, _mtime) in remote.items():
        l = local.get(key)
        if l is None or l[0] != size:
            todo.append(key)
    return sorted(todo)


def fmt_mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB"


def run_parallel(label: str, keys: list[str], fn) -> int:
    failures = 0
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fn, k): k for k in keys}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                fut.result()
                done += 1
                if done % 100 == 0 or done == len(keys):
                    print(f"  {label}: {done}/{len(keys)}")
            except Exception as exc:  # noqa: BLE001 - report and keep going
                failures += 1
                print(f"  FAILED {key}: {exc}", file=sys.stderr)
    return failures


def cmd_status(s3, bucket: str) -> int:
    local, remote = local_files(), remote_files(s3, bucket)
    to_push, to_pull = plan_push(local, remote), plan_pull(local, remote)
    only_local = sorted(set(local) - set(remote))
    only_remote = sorted(set(remote) - set(local))
    print(f"local:  {len(local)} files, {fmt_mb(sum(s for s, _ in local.values()))}")
    print(f"s3://{bucket}: {len(remote)} files, {fmt_mb(sum(s for s, _ in remote.values()))}")
    print(f"would push: {len(to_push)}   would pull: {len(to_pull)}")
    print(f"only local: {len(only_local)}   only in S3: {len(only_remote)}")
    for k in only_remote[:20]:
        print(f"  only in S3: {k}")
    return 0


def cmd_push(s3, bucket: str, dry_run: bool) -> int:
    local, remote = local_files(), remote_files(s3, bucket)
    todo = plan_push(local, remote)
    total = sum(local[k][0] for k in todo)
    print(f"push: {len(todo)} files, {fmt_mb(total)} -> s3://{bucket}")
    if dry_run:
        for k in todo:
            print(f"  would upload {k}")
        return 0

    def upload(key: str) -> None:
        ctype, _ = mimetypes.guess_type(key)
        extra = {"ContentType": ctype} if ctype else {}
        s3.upload_file(str(ROOT / key), bucket, key, ExtraArgs=extra)

    failures = run_parallel("uploaded", todo, upload)
    print(f"push done: {len(todo) - failures} ok, {failures} failed")
    return 1 if failures else 0


def cmd_pull(s3, bucket: str, dry_run: bool) -> int:
    local, remote = local_files(), remote_files(s3, bucket)
    todo = plan_pull(local, remote)
    total = sum(remote[k][0] for k in todo)
    print(f"pull: {len(todo)} files, {fmt_mb(total)} <- s3://{bucket}")
    if dry_run:
        for k in todo:
            print(f"  would download {k}")
        return 0

    def download(key: str) -> None:
        dest = ROOT / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        s3.download_file(bucket, key, str(dest))

    failures = run_parallel("downloaded", todo, download)
    print(f"pull done: {len(todo) - failures} ok, {failures} failed")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "push", "pull"])
    ap.add_argument("--bucket", default=DEFAULT_BUCKET, help=f"S3 bucket (default {DEFAULT_BUCKET})")
    ap.add_argument("--region", default=None, help="AWS region (default AWS_REGION from .env, else us-east-1)")
    ap.add_argument("--dry-run", action="store_true", help="list what would be copied, copy nothing")
    args = ap.parse_args(argv)

    load_env()
    s3 = make_client(args.region)
    if args.command == "status":
        return cmd_status(s3, args.bucket)
    if args.command == "push":
        return cmd_push(s3, args.bucket, args.dry_run)
    return cmd_pull(s3, args.bucket, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
