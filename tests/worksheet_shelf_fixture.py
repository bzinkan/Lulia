"""Offline worksheet library source. Generated assignments still use local MinIO."""
from __future__ import annotations

import io
import json
from contextlib import closing
from types import SimpleNamespace

import fitz
import pytest

from src.lms_agents.tools import db, storage, worksheet_library as lib

PRIVATE = "ANSWER-FOR-TEACHER-ONLY"
MINIO = "http://minio:9000"


def set_library_for(teacher_id: str, enabled: bool) -> None:
    """Exercise the real flag check without toggling the global rollout."""
    with closing(db.get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO teacher_feature_overrides (teacher_id, flag_key, enabled)
               VALUES (%s::uuid, 'worksheet_library', %s)
               ON CONFLICT (teacher_id, flag_key) DO UPDATE SET enabled = EXCLUDED.enabled""",
            (teacher_id, enabled),
        )


def _pdf(marker: str) -> bytes:
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), marker)
        return doc.tobytes()


def _catalog_files():
    ids = [f"ws-3-science-3-ess3-1-{kind}" for kind in ("lesson", "review", "quiz")]
    with closing(db.get_connection()) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT activity_id, content FROM prebuilt_activities WHERE source = %s AND activity_id = ANY(%s)",
            (lib.SOURCE, ids),
        )
        catalog = dict(cur.fetchall())
    assert set(catalog) == set(ids)

    objects = {}
    for activity_id, content in catalog.items():
        keys = content["s3"]
        title = content["title"]
        items = [
            {"n": i, "q": f"Explain design {i}.", "ans": f"{PRIVATE}-{i}", "type": "short_answer", "pts": 1}
            for i in range(1, content["question_count"] + 1)
        ]
        document = {"title": title, "grade": "3", "subject": "Science", "code": "3-ESS3-1", "items": items}
        objects[keys["source_json"]] = json.dumps(document).encode()
        questions = "".join(f"<p>{item['q']}</p>" for item in items)
        objects[keys["student_html"]] = f"<title>{title} (Student)</title><h1>{title}</h1>{questions}".encode()
        objects[keys["teacher_html"]] = (
            f'<div class="sheet keypage">Answer Key</div><p class="tnotes">{PRIVATE}</p>'
        ).encode()
        objects[keys["student_pdf"]] = _pdf(f"Student {activity_id}")
        objects[keys["teacher_pdf"]] = _pdf(PRIVATE)
    return {aid: row["s3"] for aid, row in catalog.items()}, objects


@pytest.fixture
def shelf(monkeypatch, strict_client):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fixture-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fixture-secret")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("WORKSHEET_LIBRARY_BUCKET", "lulia-worksheets")
    # Keep the production signer and its configuration. Isolate the cached
    # library client and intercept every source operation before transport.
    source = lib._client.__wrapped__()
    keys, objects = _catalog_files()
    reads = []

    def read(operation, params):
        assert operation == "GetObject" and params["Bucket"] == "lulia-worksheets"
        reads.append(params["Key"])
        return {"Body": io.BytesIO(objects[params["Key"]])}

    monkeypatch.setattr(source, "_make_api_call", read)
    monkeypatch.setattr(lib, "_client", lambda: source)
    monkeypatch.setenv("S3_ENDPOINT", MINIO)
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT", MINIO)
    monkeypatch.setenv("S3_ACCESS_KEY", "minioadmin")
    monkeypatch.setenv("S3_SECRET_KEY", "minioadmin")
    monkeypatch.setenv("S3_BUCKET_GENERATED", "lulia-generated")
    monkeypatch.setattr(storage, "_backend", storage._S3Backend())
    return SimpleNamespace(client=strict_client, keys=keys, objects=objects, reads=reads)
