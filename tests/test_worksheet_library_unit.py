"""Worksheet library unit tests: no database, no network.

Covers the build-side student split, the catalog schema, and the presign /
copy helpers with the S3 client stubbed out.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# The attach helper wraps JSON columns in psycopg2's Json adapter. The host that
# runs these unit tests may not have psycopg2 (the api image does), so provide a
# stand-in with the same `.adapted` attribute when it is missing.
try:  # pragma: no cover - exercised only on hosts without psycopg2
    import psycopg2.extras  # noqa: F401
except ImportError:  # pragma: no cover
    class _JsonStub:
        def __init__(self, adapted):
            self.adapted = adapted

    _extras = types.ModuleType("psycopg2.extras")
    _extras.Json = _JsonStub
    _pkg = types.ModuleType("psycopg2")
    _pkg.extras = _extras
    sys.modules.setdefault("psycopg2", _pkg)
    sys.modules.setdefault("psycopg2.extras", _extras)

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

    # `from src.lms_agents.tools import storage` reads the package attribute when the
    # real module was already imported by another test, so stub both places.
    monkeypatch.setitem(sys.modules, "src.lms_agents.tools.storage", _Storage)
    import src.lms_agents.tools as _tools_pkg
    monkeypatch.setattr(_tools_pkg, "storage", _Storage, raising=False)
    monkeypatch.setenv("S3_BUCKET_GENERATED", "lulia-generated")
    out = lib.copy_to_generated("derived/student/x.html", "worksheets/abc/x.html")
    assert out == "http://minio/lulia-generated/worksheets/abc/x.html"
    assert put["data"] == b"<html>student</html>"
    assert put["content_type"] == "text/html"
    assert b"Answer Key" not in put["data"]


def test_disabled_when_bucket_empty(monkeypatch):
    monkeypatch.setenv("WORKSHEET_LIBRARY_BUCKET", "")
    assert not lib.is_configured()


# ---------------------------------------------------------------------------
# Phase 2: code spellings, subject aliases, and the shared attach helper
# ---------------------------------------------------------------------------

def test_candidate_codes_cover_prefixes_and_sub_standards():
    assert lib.normalize_standard_code("CCSS.Math.Content.3.NF.A.2") == "3.NF.A.2"
    assert lib.normalize_standard_code("CCSS.ELA-Literacy.RL.3.1") == "RL.3.1"
    assert lib.normalize_standard_code("3-ESS3-1") == "3-ESS3-1"
    out = lib.candidate_codes(["CCSS.Math.Content.3.NF.A.2a", "3-ESS3-1", None, ""])
    assert out == ["CCSS.Math.Content.3.NF.A.2a", "CCSS.Math.Content.3.NF.A.2", "3.NF.A.2a", "3.NF.A.2", "3-ESS3-1"]
    assert lib.candidate_codes(["3.NF.A.2.b"]) == ["3.NF.A.2.b", "3.NF.A.2"]
    # NGSS dot spelling finds the dashed catalog code; dashed stays as-is
    assert lib.candidate_codes(["3.ESS3.1"]) == ["3.ESS3.1", "3-ESS3-1"]
    assert lib.candidate_codes(["MS.LS1.4", "3-5-ETS1-1"]) == ["MS.LS1.4", "MS-LS1-4", "3-5-ETS1-1"]
    assert lib.candidate_codes([]) == []


def test_library_subjects_alias_class_subjects():
    assert lib.library_subjects("Mathematics") == ["Mathematics", "Math"]
    assert lib.library_subjects("English Language Arts") == ["English Language Arts", "ELA"]
    assert lib.library_subjects("Science") == ["Science"]
    assert lib.library_subjects("Art") == ["Art"]
    assert lib.library_subjects(None) == []


class _FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))

    def close(self):
        pass


class _FakeConn:
    def __init__(self):
        self.executed = []
        self.committed = 0
        self.rolled_back = 0

    def cursor(self, *args, **kwargs):
        return _FakeCursor(self)

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1


_ROW = {
    "activity_id": "ws-3-science-3-ess3-1-quiz",
    "activity_type": "worksheet_quiz",
    "lesson_title": "Designs That Beat the Weather",
    "standards": ["3-ESS3-1"],
    "content": {
        "title": "Designs That Beat the Weather",
        "s3": {
            "student_html": "derived/student/x.html",
            "student_pdf": "derived/student/x.pdf",
            "teacher_pdf": "elementary/x.pdf",
            "teacher_html": "elementary/x.html",
            "source_json": "elementary/x.json",
        },
    },
}


def test_attach_worksheet_as_assignment_builds_the_teacher_copy(monkeypatch):
    import datetime as _dt

    copies = []
    monkeypatch.setattr(lib, "copy_to_generated", lambda key, dest, content_type=None: copies.append((key, dest)) or f"http://minio/lulia-generated/{dest}")
    monkeypatch.setattr(lib, "source_items", lambda row: [
        {"n": 1, "q": "Which design blocks wind?", "type": "mc", "opts": ["A", "B"], "ans": "A", "pts": 1},
        {"n": 2, "q": "Explain.", "type": "short", "ans": "roof straps", "pts": 2},
    ])
    conn = _FakeConn()

    out = lib.attach_worksheet_as_assignment(
        conn, _ROW, "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222",
        plan_id="33333333-3333-3333-3333-333333333333", work_order_id="WO-1-fri-01", day="fri",
        assigned_date=_dt.date(2026, 11, 13),
    )

    assert out["credits_charged"] == 0
    assert out["title"] == "Designs That Beat the Weather — Quiz"   # quiz sheets get a suffix
    assert out["answer_key_items"] == 2 and out["teacher_pdf_available"] is True
    assert out["source_prebuilt_activity_id"] == _ROW["activity_id"]
    aid = out["assignment_id"]
    assert copies == [
        ("derived/student/x.html", f"worksheets/{aid}/Designs_That_Beat_the_Weather_Quiz.html"),
        ("derived/student/x.pdf", f"worksheets/{aid}/Designs_That_Beat_the_Weather_Quiz.pdf"),
    ]
    assert out["asset_url"].endswith(".html") and out["pdf_url"].endswith(".pdf")
    assert conn.committed == 1 and conn.rolled_back == 0

    # The helper runs the INSERT and then bumps prebuilt_activities.use_count.
    sql, params = next(e for e in conn.executed if "INSERT INTO assignments" in e[0])
    assert "'worksheet'" in sql and "'complete'" in sql
    assert any("use_count = COALESCE(use_count, 0) + 1" in e[0] for e in conn.executed)
    assert params[0] == aid
    assert params[3] == "33333333-3333-3333-3333-333333333333"   # plan_id
    assert params[4] == "WO-1-fri-01"
    assert params[5] == "Designs That Beat the Weather — Quiz"
    assert params[6].adapted == ["3-ESS3-1"]                      # standards_ids (psycopg2 Json)
    assert [q["question_text"] for q in params[7].adapted] == ["Which design blocks wind?", "Explain."]
    assert params[7].adapted[0]["options"] == ["A", "B"]
    assert [a["answer"] for a in params[8].adapted] == ["A", "roof straps"]
    file_paths = params[9].adapted
    assert file_paths["source"] == "worksheet_library"
    assert file_paths["prebuilt_activity_id"] == _ROW["activity_id"]
    assert file_paths["teacher_pdf_key"] == "elementary/x.pdf"
    assert file_paths["plan_id"] == "33333333-3333-3333-3333-333333333333"
    assert params[10] == "fri" and params[11] == _dt.date(2026, 11, 13)


def test_attach_worksheet_as_assignment_refuses_without_student_copy_and_wraps_copy_errors(monkeypatch):
    row = {**_ROW, "content": {"title": "X", "s3": {"teacher_html": "a.html"}}}
    with pytest.raises(ValueError):
        lib.attach_worksheet_as_assignment(_FakeConn(), row, "t", None)

    def _boom(*args, **kwargs):
        raise OSError("bucket unreachable")

    monkeypatch.setattr(lib, "copy_to_generated", _boom)
    conn = _FakeConn()
    with pytest.raises(lib.LibraryCopyError):
        lib.attach_worksheet_as_assignment(conn, _ROW, "t", None)
    assert conn.executed == [] and conn.committed == 0
