"""One-time repair after the private CDN policy is active, before reopening writes.

Run from the project root with python -m scripts.repair_private_materials.
Uses a maintenance connection with unrestricted visibility. Defaults to a
read-only inventory. Apply only in a maintenance window after taking a DB
snapshot and invalidating old CDN paths. Set LULIA_RECOVERY_KEY to an
independently retained Fernet key, never a credential from the web app.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import hashlib
from io import BytesIO
import json
import os
import re
from uuid import uuid4

from cryptography.fernet import Fernet
import psycopg2
from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools import community, db, private_files, storage


# Follow the chain even when a recipient edited the sheet in their own class.
# Same-owner versions without an external ancestor are left alone. Missing
# ancestors are ambiguous: keep a recoverable snapshot instead of inferring ownership.
CANDIDATES = """
WITH RECURSIVE roots AS (
    SELECT a.assignment_id, p.assignment_id IS NULL AS missing
    FROM assignments a LEFT JOIN assignments p ON p.assignment_id=a.source_assignment_id
    WHERE a.source_assignment_id IS NOT NULL AND
          (p.assignment_id IS NULL OR a.teacher_id IS DISTINCT FROM p.teacher_id)
), affected AS (
    SELECT * FROM roots
    UNION
    SELECT a.assignment_id, f.missing FROM assignments a
      JOIN affected f ON a.source_assignment_id=f.assignment_id
), flags AS (
    SELECT assignment_id, bool_or(missing) AS missing FROM affected GROUP BY assignment_id
), originals AS (
    SELECT file_paths->>'original_file' AS object, count(DISTINCT teacher_id) AS owners
    FROM assignments WHERE file_paths ? 'original_file' AND source_assignment_id IS NULL GROUP BY 1
)
SELECT to_jsonb(a) AS item, f.assignment_id IS NOT NULL AS inherited,
       f.missing, originals.owners, p.key_corrections AS source_fixes
FROM assignments a LEFT JOIN flags f ON f.assignment_id=a.assignment_id
LEFT JOIN originals ON originals.object=a.file_paths->>'original_file'
LEFT JOIN assignments p ON p.assignment_id=a.source_assignment_id
WHERE f.assignment_id IS NOT NULL OR
      (a.visibility='public' AND NOT EXISTS (
           SELECT 1 FROM community_worksheets w WHERE w.assignment_id=a.assignment_id
      )) OR
      (a.file_paths ? 'original_file' AND
       (a.file_paths ? 'original_url' OR a.visibility='public'
        OR (a.file_paths->>'original_file' LIKE 'uploads/%'
            AND a.file_paths->>'verified_owner' IS DISTINCT FROM a.teacher_id::text)))
ORDER BY a.assignment_id
"""


def assignment_repair(item, *, inherited, missing=False, owners=1, source_fixes=None):
    """Choose a private active replacement. Original records are archived first."""
    paths = item.get("file_paths") or {}
    key = paths.get("original_file") if isinstance(paths, dict) else None
    owner = item.get("teacher_id")
    base = {"visibility":"private", "shared_at":None, "version": (item.get("version") or 1) + 1}
    if (not inherited and not missing and not key and item.get("visibility") == "public"):
        # A legacy publication is not itself an edition. Rebuild only reviewed,
        # complete originals with a verifiable student view. Preserve originals
        # whose student view is ambiguous in the owner's private library.
        if (owner and item.get("shared_at") and item.get("status") == "complete"
                and not item.get("source_assignment_id")):
            try:
                return "publish_student", community.student_material(item)
            except community.NeedsReview:
                pass
        return "private_review", {"visibility":"private", "shared_at":None}
    if (not inherited and not missing and owner and owners == 1 and key
            and re.fullmatch(r"uploads/[\da-f-]+\.[a-z0-9]+", key)):
        # No S3 rename required. The prefix is now private. Delete shared URLs
        # and regenerate previews only after verifying this exact owner.
        clean = {k: paths[k] for k in ("filename","content_type","extracted_text","original_file") if k in paths}
        clean["verified_owner"] = owner
        return "verified_upload", {**base,"file_paths":clean}
    scrubbed = {**base, "source_assignment_id":None, "work_order_id":None, "pack_id":None,
                "key_corrections":{}, "answer_key":[], "qa_report":{}, "rubric":{},
                "standards_ids":[], "standards_tier":None, "design_theme":"retro_earth",
                "output_format":"pdf", "output_template_id":"worksheet"}
    if not missing and not key and inherited and owner:
        try:
            # Project the recipient's version, never overwrite with the source.
            safe = community.student_material(item)
            # A different correction may be local or a previous source value.
            # Save the complete edition for a reviewer in either case.
            fixes = item.get("key_corrections") or {}
            manual = any((source_fixes or {}).get(k) != value for k, value in fixes.items())
            if manual:
                safe["work_order"]["corrections_for_review"] = True
            return "student_copy_review" if manual else "student_copy", {**scrubbed, **safe}
        except community.NeedsReview:
            pass
    return "quarantine", {**scrubbed, "title":"Copy awaiting privacy review", "status":"quarantined",
                          "questions":[], "content_json":{}, "work_order":{"quarantined":True}, "file_paths":{}}


def changes(cur):
    cur.execute(CANDIDATES)
    for row in cur.fetchall():
        item = row.pop("item")
        action, values = assignment_repair(item, **row)
        yield action, "assignments", "assignment_id", item, values

    # Plans are re-rendered on demand. Old public links are invalid even for the owner.
    cur.execute("""SELECT to_jsonb(p) AS item FROM lesson_plans p
                   WHERE pdf_path IS NOT NULL AND pdf_path NOT LIKE 'private/%'""")
    for row in cur.fetchall():
        yield "plan", "lesson_plans", "plan_id", row["item"], {"pdf_path":None}

    cur.execute("""SELECT to_jsonb(i) AS item FROM teacher_images i
                   WHERE storage_url LIKE 'http%' OR thumbnail_url LIKE 'http%'""")
    for row in cur.fetchall():
        item = row["item"]
        try:
            values = {k: "/".join(private_files.image_object(item[k], item["teacher_id"], item["image_id"]))
                      for k in ("storage_url", "thumbnail_url") if item.get(k)}
            action = "image"
        except ValueError:
            action = "quarantine"
            values = {"storage_url":"quarantine/unverified", "thumbnail_url":"quarantine/unverified"}
        yield action, "teacher_images", "image_id", item, values


def backup(cipher, table, item, key, action):
    """Write and verify before replacing any active data. Never log file names or text."""
    data = json.dumps({"table":table, "record":item, "action":action}, sort_keys=True).encode()
    bucket = "lulia-generated"
    path = f"quarantine/v1/{table}/{item[key]}/{hashlib.sha256(data).hexdigest()}-{uuid4()}.bin"
    storage.put_bytes(bucket, path, cipher.encrypt(data), "application/octet-stream")
    check = BytesIO()
    storage.get_to_fileobj(bucket, path, check)
    if cipher.decrypt(check.getvalue()) != data:
        raise RuntimeError("Recovery verification failed")


def run(conn, *, apply=False, cipher=None):
    counts = Counter()
    if apply and not cipher:
        raise RuntimeError("An independent recovery key is required")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SET LOCAL row_security = off")  # refuses a partial view under forced RLS
        if apply:
            cur.execute("LOCK TABLE assignments, community_worksheets, lesson_plans, teacher_images "
                        "IN SHARE ROW EXCLUSIVE MODE NOWAIT")
        for action, table, key, item, values in changes(cur):
            counts[action] += 1
            if not apply:
                continue
            if action == "publish_student":
                # This inserts an independent edition. The original stays unchanged.
                community.publish(cur, item[key], values)
                continue
            backup(cipher, table, item, key, action)
            # All identifiers originate from the closed mappings above.
            assignments = ", ".join(f"{field}=%s" for field in values)
            params = [Json(v) if isinstance(v, (dict,list)) else v for v in values.values()]
            cur.execute(f"UPDATE {table} SET {assignments} WHERE {key}=%s", (*params, item[key]))
            if cur.rowcount != 1:
                raise RuntimeError("Row count changed during repair")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write verified backups and apply the reviewed inventory")
    args = parser.parse_args()
    cipher = Fernet(os.environ["LULIA_RECOVERY_KEY"].encode()) if args.apply else None
    options = db._db_kwargs()
    options.pop("connection_factory", None)
    with closing(psycopg2.connect(**options)) as conn, conn:
        conn.set_session(readonly=not args.apply, isolation_level="REPEATABLE READ")
        result = run(conn, apply=args.apply, cipher=cipher)
    print(json.dumps({"applied":args.apply, "counts":result}, sort_keys=True))


if __name__ == "__main__":
    main()
