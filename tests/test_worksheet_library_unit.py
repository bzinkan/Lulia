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
BUILD_CATALOG = ROOT / "Worksheets" / "build_catalog.py"
# Worksheets/ is a host-only tree (excluded from the api image), so the build-side tests run on the host.
needs_split_tool = pytest.mark.skipif(not SPLIT_TOOL.exists(), reason="Worksheets/_tools not present (api image)")
needs_build_catalog = pytest.mark.skipif(not BUILD_CATALOG.exists(), reason="Worksheets/build_catalog.py not present (api image)")


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_split_module():
    return _load_module(SPLIT_TOOL, "split_student")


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
    assert stats["student_pdf"] == stats["items"], "every worksheet needs a student PDF"
    # every student key mirrors its teacher key under derived/student/
    for r in rows:
        s3 = r["content"]["s3"]
        assert s3["student_html"] == "derived/student/" + s3["teacher_html"], r["activity_id"]
    # unit tests carry every code in the unit; worksheets carry a plain-language description + unit
    tests = [r for r in rows if r["activity_type"] == "unit_test"]
    assert tests and all(r["standards"] for r in tests), [r["activity_id"] for r in tests if not r["standards"]]
    sheets = [r for r in rows if r["activity_type"] != "unit_test"]
    missing = [r["activity_id"] for r in sheets if not (r["standard_description"] and r["unit_title"])]
    assert not missing, missing


SAMPLE_TEST_HTML = (
    '<!doctype html><html><head><title>K ELA &middot; Unit Test</title>'
    "<style>.chip{color:#fff}.keypage{page-break-before:always}</style></head><body>"
    '<div class="sheet testsheet"><div class="band test"><p class="kicker">Unit Test</p><h1>Fluency Unit Test</h1>'
    '<div class="meta"><span class="chip">K</span><span class="chip">ELA</span><span class="chip">Reading: Fluency</span>'
    '<span class="chip">Unit Test</span><span class="chip">RF.K.4, RF.K.3.A</span></div></div>'
    '<div class="namebar"><span>Name</span></div><div class="body">'
    '<div class="q"><span class="pts">2 pts</span><span class="qnum">1</span><span class="qtext">Where?</span></div>'
    '<div class="q"><span class="pts">1 pt</span><span class="qnum">2</span><span class="qtext">What?</span></div>'
    '<div class="foot">Standards: RF.K.4 &nbsp;&middot;&nbsp; Accommodation: On-level (default)</div></div>'
    '<div class="sheet keypage"><h1>Answer Key</h1></div></body></html>'
)


@needs_build_catalog
def test_build_catalog_reads_header_codes_points_and_standards(tmp_path):
    bc = _load_module(BUILD_CATALOG, "build_catalog")
    html_path = tmp_path / "fluency__test.html"
    html_path.write_text(SAMPLE_TEST_HTML, encoding="utf-8")

    info = bc.inspect_html(html_path)
    assert info["title"] == "Fluency Unit Test"
    assert info["question_count"] == 2
    assert info["points"] == 3, "no footer total -> sum the per-item labels"
    assert info["has_key"]
    # codes sit in the header chips after the (long) <style> block; grade/subject chips drop out
    assert bc.codes_from_header(SAMPLE_TEST_HTML) == ["RF.K.4", "RF.K.3.A"]

    csv_path = tmp_path / "standards.csv"
    csv_path.write_text(
        "Standard Code,Standard Description,Domain / Strand\n"
        '"3.MD.C.5, 3.MD.C.6",Recognize area as an attribute,Measurement & Data\n'
        "D2.Eco.1.3-5,Compare the benefits and costs of individual choices,Economics\n"
        "RF.K.4,Read emergent-reader texts with purpose,Reading: Foundational Skills\n"
        "L.K.1,Demonstrate command of grammar,Language\n",
        encoding="utf-8",
    )
    index = bc.load_standards_csv(csv_path)
    assert bc.lookup_standard(index, "3.MD.C.5-6")["Standard Description"].startswith("Recognize area")
    assert bc.lookup_standard(index, "3.MD.C.6")["Standard Description"].startswith("Recognize area")
    assert bc.lookup_standard(index, "D2.Eco.1b.3-5")["Domain / Strand"] == "Economics"
    assert bc.lookup_standard(index, "L.K.1.A")["Domain / Strand"] == "Language"  # child of a catalog code
    assert bc.lookup_standard(index, "RF.K.40") is None  # no loose prefix matches
    assert bc.grade_band("K") == "K-2" and bc.grade_band("5") == "3-5" and bc.grade_band("9") == "9-12"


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
