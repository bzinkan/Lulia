"""Worksheet library API smoke tests (run inside the api container, like test_prebuilt_activities).

Needs: Postgres, the migration + seed (run by the fixture), the worksheet_library
flag enabled, and the AWS keys in .env so presigning works. ``use`` copies one
real object from s3://lulia-worksheets into MinIO.
"""
from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import httpx
import pytest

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
    subprocess.run(["python", "scripts/migrate_prebuilt_worksheets.py", "--enable"], cwd=ROOT, check=True)
    subprocess.run(
        ["python", "scripts/seed_prebuilt_worksheets.py", "--grade", "3", "--subject", "Science"],
        cwd=ROOT, check=True,
    )


@pytest.fixture(scope="module")
def teacher():
    t = _register()
    return {"token": t["access_token"], "headers": _auth(t["access_token"]), "teacher_id": t.get("teacher_id")}


def test_enabled_probe(teacher):
    res = httpx.get(f"{API}/api/v1/prebuilt-worksheets/enabled", headers=teacher["headers"], timeout=15)
    res.raise_for_status()
    body = res.json()
    assert body["configured"] is True
    assert body["enabled"] is True


def test_browse_search_and_facets(teacher):
    res = httpx.get(
        f"{API}/api/v1/prebuilt-worksheets",
        params={"grade_level": "3", "subject": "Science", "activity_type": "worksheet_lesson"},
        headers=teacher["headers"], timeout=15,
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
    res = httpx.get(
        f"{API}/api/v1/prebuilt-worksheets",
        params={"q": "weather designs", "grade_level": "3"},
        headers=teacher["headers"], timeout=15,
    )
    res.raise_for_status()
    ids = [w["activity_id"] for w in res.json()["worksheets"]]
    assert ids and ids[0] == SAMPLE_ID

    res = httpx.get(f"{API}/api/v1/prebuilt-worksheets/facets", headers=teacher["headers"], timeout=15)
    res.raise_for_status()
    facets = res.json()
    assert any(g["grade_level"] == "3" for g in facets["grades"])
    assert any(s["subject"] == "Science" and s["grade_level"] == "3" for s in facets["subjects"])
    assert {t["activity_type"] for t in facets["types"]} >= {"worksheet_lesson", "worksheet_quiz"}


def test_get_preview_and_download_urls(teacher):
    res = httpx.get(f"{API}/api/v1/prebuilt-worksheets/{SAMPLE_ID}", headers=teacher["headers"], timeout=15)
    res.raise_for_status()
    assert res.json()["title"] == SAMPLE_TITLE
    assert "s3" not in res.json()["content"]  # raw keys are never exposed

    res = httpx.post(
        f"{API}/api/v1/prebuilt-worksheets/{SAMPLE_ID}/preview",
        json={"variant": "student"}, headers=teacher["headers"], timeout=15,
    )
    res.raise_for_status()
    url = res.json()["url"]
    assert "lulia-worksheets" in url and "derived/student/" in url and "X-Amz-Signature" in url

    res = httpx.post(
        f"{API}/api/v1/prebuilt-worksheets/{SAMPLE_ID}/download",
        json={"format": "pdf"}, headers=teacher["headers"], timeout=15,
    )
    res.raise_for_status()
    assert "response-content-disposition=attachment" in res.json()["url"].lower()

    res = httpx.get(f"{API}/api/v1/prebuilt-worksheets/does-not-exist", headers=teacher["headers"], timeout=15)
    assert res.status_code == 404


def test_use_creates_student_safe_assignment(teacher):
    res = httpx.post(
        f"{API}/api/v1/prebuilt-worksheets/{SAMPLE_ID}/use",
        json={}, headers=teacher["headers"], timeout=60,
    )
    res.raise_for_status()
    body = res.json()
    assert body["credits_charged"] == 0
    assert body["title"] == SAMPLE_TITLE
    assert body["asset_url"] and "/worksheets/" in body["asset_url"]

    listed = httpx.get(f"{API}/api/v1/assignments", headers=teacher["headers"], timeout=15)
    if listed.status_code == 200:
        ids = [a.get("assignment_id") for a in (listed.json() if isinstance(listed.json(), list) else listed.json().get("assignments", []))]
        assert body["assignment_id"] in ids

    # the copied student file must never contain the answer key
    internal = body["asset_url"].replace("localhost:9000", "minio:9000")
    html = httpx.get(internal, timeout=30)
    if html.status_code == 200:
        assert "Answer Key" not in html.text
        assert 'class="sheet keypage"' not in html.text
        assert "<h1>Designs That Beat the Weather</h1>" in html.text


def test_tenant_isolation_on_use():
    a = _register("wsa")
    b = _register("wsb")
    cls = httpx.post(
        f"{API}/api/v1/classes",
        json={"name": "B's class", "grade_level": "3", "subject": "Science"},
        headers=_auth(b["access_token"]), timeout=15,
    )
    if cls.status_code not in (200, 201):
        pytest.skip(f"class creation unavailable: {cls.status_code}")
    class_id = cls.json().get("class_id") or cls.json().get("id")
    res = httpx.post(
        f"{API}/api/v1/prebuilt-worksheets/{SAMPLE_ID}/use",
        json={"class_id": class_id}, headers=_auth(a["access_token"]), timeout=60,
    )
    assert res.status_code == 404


def test_flag_off_returns_403():
    subprocess.run(["python", "scripts/migrate_prebuilt_worksheets.py", "--disable"], cwd=ROOT, check=True)
    try:
        t = _register("wsoff")
        res = httpx.get(f"{API}/api/v1/prebuilt-worksheets", headers=_auth(t["access_token"]), timeout=15)
        assert res.status_code == 403
        probe = httpx.get(f"{API}/api/v1/prebuilt-worksheets/enabled", headers=_auth(t["access_token"]), timeout=15)
        assert probe.json()["enabled"] is False
    finally:
        subprocess.run(["python", "scripts/migrate_prebuilt_worksheets.py", "--enable"], cwd=ROOT, check=True)
