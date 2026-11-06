"""Worksheet library unit tests: no database, no network.

Covers the build-side student split, the catalog schema, and the presign /
copy helpers with the S3 client stubbed out.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.lms_agents.tools import worksheet_library as lib  # noqa: E402
from src.lms_agents.tools.worksheet_catalog_schema import (  # noqa: E402
    WORKSHEET_ACTIVITY_TYPES,
    WorksheetCatalog,
    catalog_stats,
    load_catalog,
    seed_rows,
)

CATALOG = ROOT / "data" / "prebuilt_worksheets" / "catalog.json"
SPLIT_TOOL = ROOT / "Worksheets" / "_tools" / "split_student.py"
# Worksheets/ is a host-only tree (excluded from the api image), so the split tests run on the host.
needs_split_tool = pytest.mark.skipif(not SPLIT_TOOL.exists(), reason="Worksheets/_tools not present (api image)")


def _load_split_module():
    path = SPLIT_TOOL
    spec = importlib.util.spec_from_file_location("split_student", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SAMPLE_HTML = (
    '<!doctype html><html><head><title>Grade 3 Science · 3-ESS3-1 · Lesson Worksheet</title>'
    "<style>.keypage{page-break-before:always}.tnotes{margin:0}</style></head><body>"
    '<div class="sheet"><div class="band lesson"><h1>Designs That Beat the Weather</h1></div>'
    '<div class="body"><div class="q"><span class="qnum">1</span><span class="qtext">Q?</span></div></div>'
    '<div class="foot">Standard: 3-ESS3-1 &nbsp;&middot;&nbsp; 30 pts</div></div>'
    '<div class="sheet keypage"><div class="band tband"><p class="kicker">Teacher Page &middot; not for students</p>'
    "<h1>Answer Key &mdash; Designs That Beat the Weather</h1></div>"
    '<div class="body"><div class="key"><h2>Answer Key</h2><ol><li>secret</li></ol></div>'
    '<div class="tnotes"><b>Teacher notes.</b> misconceptions</div></div></div></body></html>'
)


@needs_split_tool
def test_split_student_removes_key_and_keeps_questions():
    split = _load_split_module()
    student = split.split_student_html(SAMPLE_HTML)
    assert student is not None
    assert "Answer Key" not in student
    assert "secret" not in student
    assert 'class="tnotes"' not in student
    assert 'class="sheet keypage"' not in student
    assert 'class="qnum"' in student
    assert "(Student)</title>" in student
    assert student.rstrip().endswith("</html>")
    assert split.is_student_safe(student)


@needs_split_tool
def test_split_student_refuses_files_without_marker():
    split = _load_split_module()
    assert split.split_student_html("<html><body><h1>no key here</h1></body></html>") is None
    assert not split.is_student_safe(SAMPLE_HTML)


@pytest.mark.skipif(not CATALOG.exists(), reason="catalog.json not built")
def test_catalog_validates_and_has_student_copies():
    catalog = load_catalog(CATALOG)
    stats = catalog_stats(catalog)
    assert stats["items"] >= 1000
    assert stats["standards"] >= 300
    assert stats["student_html"] == stats["items"], "every worksheet needs a student copy"
    rows = seed_rows(catalog)
    assert len({r["activity_id"] for r in rows}) == len(rows)
    assert {r["activity_type"] for r in rows} <= set(WORKSHEET_ACTIVITY_TYPES)
    sample = next(r for r in rows if r["activity_id"] == "ws-3-science-3-ess3-1-lesson")
    assert sample["lesson_title"] == "Designs That Beat the Weather"
    assert sample["content"]["s3"]["student_html"].startswith("derived/student/")
    assert sample["standard_description"]


def test_catalog_schema_rejects_bad_rows():
    base = {
        "source": "lulia_worksheet_library",
        "bucket": "lulia-worksheets",
        "generated_at": "2026-11-06T00:00:00+00:00",
        "items": [{
            "activity_id": "ws-3-science-x-lesson",
            "grade_level": "3", "grade_band": "3-5", "subject": "Science",
            "lesson_title": "X", "activity_type": "worksheet_lesson", "standards": [],
            "content": {"title": "X", "type": "lesson", "s3": {"teacher_html": "a.html"},
                        "question_count": 1, "size_bytes": 10},
            "estimated_minutes": 10,
        }],
    }
    with pytest.raises(Exception):
        WorksheetCatalog.model_validate(base)  # worksheet without a standard code
    base["items"][0]["standards"] = ["3-ESS3-1"]
    base["items"][0]["content"]["s3"] = {"teacher_pdf": "a.pdf"}
    with pytest.raises(Exception):
        WorksheetCatalog.model_validate(base)  # teacher_html is required


class _FakeS3:
    def __init__(self):
        self.store = {"derived/student/x.html": b"<html>student</html>"}
        self.calls = []

    def generate_presigned_url(self, op, Params=None, ExpiresIn=None):
        self.calls.append(("presign", op, Params, ExpiresIn))
        return f"https://example.test/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}"

    def get_object(self, Bucket, Key):
        import io
        return {"Body": io.BytesIO(self.store[Key])}


def test_presign_and_copy_with_stubbed_client(monkeypatch):
    fake = _FakeS3()
    monkeypatch.setenv("WORKSHEET_LIBRARY_BUCKET", "lulia-worksheets")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setattr(lib, "_client", lambda: fake)
    assert lib.is_configured()

    url = lib.presign_get("derived/student/x.html")
    assert url.startswith("https://example.test/lulia-worksheets/derived/student/x.html")
    assert fake.calls[-1][2]["ResponseContentType"] == "text/html"

    url = lib.presign_get("elementary/x.pdf", download_name='My "Sheet".pdf')
    assert 'attachment; filename="My Sheet.pdf"' == fake.calls[-1][2]["ResponseContentDisposition"]

    put = {}

    class _Storage:
        @staticmethod
        def put_bytes(bucket, key, data, content_type=None):
            put.update(bucket=bucket, key=key, data=data, content_type=content_type)

        @staticmethod
        def public_url(bucket, key):
            return f"http://minio/{bucket}/{key}"

    monkeypatch.setitem(sys.modules, "src.lms_agents.tools.storage", _Storage)
    monkeypatch.setenv("S3_BUCKET_GENERATED", "lulia-generated")
    out = lib.copy_to_generated("derived/student/x.html", "worksheets/abc/x.html")
    assert out == "http://minio/lulia-generated/worksheets/abc/x.html"
    assert put["data"] == b"<html>student</html>"
    assert put["content_type"] == "text/html"
    assert b"Answer Key" not in put["data"]


def test_disabled_when_bucket_empty(monkeypatch):
    monkeypatch.setenv("WORKSHEET_LIBRARY_BUCKET", "")
    assert not lib.is_configured()
