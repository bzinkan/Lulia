"""Worksheet library API smoke tests (run inside the api container, like test_prebuilt_activities).

The committed catalog and synthetic source files exercise the application in
process. Generated student copies are read back from the local MinIO service.
"""
from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import unquote, urlsplit

import fitz
import httpx
import pytest

from tests.worksheet_shelf_fixture import MINIO, PRIVATE, set_library_for, shelf

API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")
ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ID = "ws-3-science-3-ess3-1-lesson"
SAMPLE_TITLE = "Designs That Beat the Weather"


def _register(prefix: str = "wslib") -> dict:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@lulia.example"
    res = httpx.post(
        f"{API}/api/v1/auth/register",
        json={"email": email, "password": "TestPass123", "name": "Worksheet Teacher"},
        timeout=15,
    )
    res.raise_for_status()
    return res.json()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module", autouse=True)
def migrated_and_seeded():
    subprocess.run(["python", "scripts/migrate_prebuilt_worksheets.py"], cwd=ROOT, check=True)
    subprocess.run(
        ["python", "scripts/seed_prebuilt_worksheets.py", "--grade", "3", "--subject", "Science"],
        cwd=ROOT, check=True,
    )


@pytest.fixture(scope="module")
def teacher():
    t = _register()
    set_library_for(t["teacher_id"], True)
    return {"token": t["access_token"], "headers": _auth(t["access_token"]), "teacher_id": t.get("teacher_id")}


def test_enabled_probe(teacher, shelf):
    res = shelf.client.get("/api/v1/prebuilt-worksheets/enabled", headers=teacher["headers"])
    res.raise_for_status()
    body = res.json()
    assert body["configured"] is True
    assert body["enabled"] is True


def test_browse_search_and_facets(teacher, shelf):
    res = shelf.client.get(
        "/api/v1/prebuilt-worksheets",
        params={"grade_level": "3", "subject": "Science", "activity_type": "worksheet_lesson"},
        headers=teacher["headers"],
    )
    res.raise_for_status()
    body = res.json()
    assert body["total"] >= 10
    sample = next(w for w in body["worksheets"] if w["activity_id"] == SAMPLE_ID)
    assert sample["title"] == SAMPLE_TITLE
    assert sample["standards"] == ["3-ESS3-1"]
    assert sample["type_label"] == "Lesson"
    assert {f["format"] for f in sample["formats"]} >= {"student_html", "teacher_html", "teacher_pdf"}
    assert sample["whats_inside"]["question_count"] >= 8

    # teacher-language search: words from the title, not the code
    res = shelf.client.get(
        "/api/v1/prebuilt-worksheets",
        params={"q": "weather designs", "grade_level": "3"},
        headers=teacher["headers"],
    )
    res.raise_for_status()
    ids = [w["activity_id"] for w in res.json()["worksheets"]]
    assert ids and ids[0] == SAMPLE_ID

    res = shelf.client.get("/api/v1/prebuilt-worksheets/facets", headers=teacher["headers"])
    res.raise_for_status()
    facets = res.json()
    assert any(g["grade_level"] == "3" for g in facets["grades"])
    assert any(s["subject"] == "Science" and s["grade_level"] == "3" for s in facets["subjects"])
    assert {t["activity_type"] for t in facets["types"]} >= {"worksheet_lesson", "worksheet_quiz"}


def test_get_preview_and_download_urls(teacher, shelf):
    res = shelf.client.get(f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}", headers=teacher["headers"])
    res.raise_for_status()
    assert res.json()["title"] == SAMPLE_TITLE
    assert "s3" not in res.json()["content"]  # raw keys are never exposed

    res = shelf.client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/preview",
        json={"variant": "student"}, headers=teacher["headers"],
    )
    res.raise_for_status()
    url = res.json()["url"]
    assert "lulia-worksheets" in url and "derived/student/" in url and "X-Amz-Signature" in url
    keys = shelf.keys[SAMPLE_ID]
    assert unquote(urlsplit(url).path) == "/" + keys["student_html"]

    res = shelf.client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/download",
        json={"format": "pdf"}, headers=teacher["headers"],
    )
    res.raise_for_status()
    assert "response-content-disposition=attachment" in res.json()["url"].lower()
    assert unquote(urlsplit(res.json()["url"]).path) == "/" + keys["teacher_pdf"]

    student = shelf.client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/download",
        json={"format": "student_pdf"}, headers=teacher["headers"],
    )
    student.raise_for_status()
    assert unquote(urlsplit(student.json()["url"]).path) == "/" + keys["student_pdf"]

    res = shelf.client.get("/api/v1/prebuilt-worksheets/does-not-exist", headers=teacher["headers"])
    assert res.status_code == 404


def _use_count(shelf, headers) -> int:
    res = shelf.client.get(f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}", headers=headers)
    res.raise_for_status()
    return res.json()["use_count"]


def test_use_creates_student_safe_assignment(teacher, shelf):
    before = _use_count(shelf, teacher["headers"])
    res = shelf.client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/use",
        json={}, headers=teacher["headers"],
    )
    res.raise_for_status()
    body = res.json()
    assert body["credits_charged"] == 0
    assert body["title"] == SAMPLE_TITLE
    # the copy lives under the new assignment's own folder in the generated bucket
    assert f"/worksheets/{body['assignment_id']}/" in body["asset_url"]
    assert body["asset_url"].endswith(".html")
    assert body["pdf_url"] and body["pdf_url"].endswith(".pdf")
    assert body["answer_key_items"] >= 8  # answer key came from the source JSON
    assert _use_count(shelf, teacher["headers"]) == before + 1

    keys = shelf.keys[SAMPLE_ID]
    assert PRIVATE not in res.text
    assert set(shelf.reads) == {keys["student_html"], keys["student_pdf"], keys["source_json"]}
    listed = shelf.client.get("/api/v1/assignments/mine", headers=teacher["headers"])
    listed.raise_for_status()
    assert body["assignment_id"] in {row["assignment_id"] for row in listed.json()["items"]}

    owner = shelf.client.get(f"/api/v1/assignments/{body['assignment_id']}", headers=teacher["headers"])
    owner.raise_for_status()
    assert owner.json()["teacher_id"] == teacher["teacher_id"]
    assert PRIVATE in owner.json()["answer_key"][0]["answer"]
    assert PRIVATE not in str(owner.json()["questions"])

    # the copied student file must never contain the answer key (student-safety test, plan section 1.3)
    assert all(body[field].startswith(MINIO + "/lulia-generated/worksheets/") for field in ("asset_url", "pdf_url"))
    internal = body["asset_url"]
    html = httpx.get(internal, timeout=30)
    assert html.status_code == 200, f"copied student HTML not readable: {html.status_code} {internal}"
    assert html.content == shelf.objects[keys["student_html"]]
    assert PRIVATE not in html.text
    assert "Answer Key" not in html.text
    assert 'class="sheet keypage"' not in html.text
    assert 'class="tnotes"' not in html.text
    assert "(Student)</title>" in html.text
    assert "<h1>Designs That Beat the Weather</h1>" in html.text
    pdf = httpx.get(body["pdf_url"], timeout=30)
    pdf.raise_for_status()
    assert pdf.content == shelf.objects[keys["student_pdf"]]
    with fitz.open(stream=pdf.content, filetype="pdf") as document:
        text = document[0].get_text()
        assert f"Student {SAMPLE_ID}" in text
        assert PRIVATE not in text


def test_tenant_isolation_on_use(monkeypatch, shelf):
    from src.lms_agents.tools import worksheet_library as lib

    client = shelf.client
    attach = Mock(wraps=lib.attach_worksheet_as_assignment)
    monkeypatch.setattr(lib, "attach_worksheet_as_assignment", attach)
    a = _register("wsa")
    b = _register("wsb")
    for person in (a, b):
        set_library_for(person["teacher_id"], True)
    # the classes router is mounted at "/" so the URL needs the trailing slash; the body's
    # teacher_id is a legacy field the handler ignores in favour of the bearer token
    cls = httpx.post(
        f"{API}/api/v1/classes/",
        json={"teacher_id": b["teacher_id"], "name": "B's class", "grade_level": "3", "subject": "Science",
              "school_year": "2026-2027"},
        headers=_auth(b["access_token"]), timeout=15,
    )
    assert cls.status_code in (200, 201), cls.text
    class_id = cls.json().get("class_id") or cls.json().get("id")
    assert class_id

    # teacher A cannot "use" a worksheet into teacher B's class
    res = client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/use",
        json={"class_id": class_id}, headers=_auth(a["access_token"]),
    )
    assert res.status_code == 404
    assert "class" in res.json().get("detail", "").lower()
    attach.assert_not_called()
    assert shelf.reads == []

    # ...while B can, and the assignment lands on B's class with B's title
    res = client.post(
        f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/use",
        json={"class_id": class_id, "title": "Weather designs, period 2"}, headers=_auth(b["access_token"]),
    )
    assert res.status_code == 200, res.text
    assert res.json()["class_id"] == class_id
    assert res.json()["title"] == "Weather designs, period 2"
    attach.assert_called_once()
    assert attach.call_args.args[2:4] == (b["teacher_id"], class_id)
    path = f"/api/v1/assignments/{res.json()['assignment_id']}"
    private = client.get(path, headers=_auth(b["access_token"]))
    private.raise_for_status()
    assert PRIVATE in private.json()["answer_key"][0]["answer"]
    denied = client.get(path, headers=_auth(a["access_token"]))
    # _public_edition hides existence with a generic 403 in legacy Compose
    # and a generic 404 under tenant policies. Compare with a missing row too.
    absent = client.get(f"/api/v1/assignments/{uuid.uuid4()}", headers=_auth(a["access_token"]))
    expected = 404 if os.environ.get("DB_TENANT_POLICIES") == "1" else 403
    assert denied.status_code == absent.status_code == expected
    assert denied.json() == absent.json()
    assert PRIVATE not in denied.text


def test_flag_off_returns_403(shelf):
    t = _register("wsoff")
    set_library_for(t["teacher_id"], False)
    headers = _auth(t["access_token"])
    res = shelf.client.get("/api/v1/prebuilt-worksheets", headers=headers)
    assert res.status_code == 403
    probe = shelf.client.get("/api/v1/prebuilt-worksheets/enabled", headers=headers)
    probe.raise_for_status()
    assert probe.json()["enabled"] is False
    assert probe.json()["configured"] is True
    for action in ("preview", "download", "use"):
        path = f"/api/v1/prebuilt-worksheets/{SAMPLE_ID}/{action}"
        assert shelf.client.post(path, json={}).status_code == 401
        denied = shelf.client.post(path, headers=headers, json={})
        assert denied.status_code == 403
    assert shelf.reads == []
