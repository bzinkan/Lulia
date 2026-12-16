"""Worksheet Library Phase 2 — library first, generation second (run inside the api container).

Covers docs/WORKSHEET_LIBRARY_PLAN.md Phase 2: approving a plan whose work orders
cite standards that exist in the library attaches the teacher's own copies of the
library sheets (``file_paths.source = 'worksheet_library'``) with zero LLM calls,
the flag-off path still generates, and ``GET /prebuilt-worksheets/week`` lists the
matches for the current week's plan.

Uses the committed Grade 3 Science catalog, offline source objects and local MinIO.
"""
from __future__ import annotations

import os
import subprocess
import uuid
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from psycopg2.extras import RealDictCursor

from tests.worksheet_shelf_fixture import PRIVATE, set_library_for, shelf

API = os.environ.get("API_BASE_FOR_TESTS", "http://api:8000")
ROOT = Path(__file__).resolve().parents[1]
CODE = "3-ESS3-1"
LESSON_ID = "ws-3-science-3-ess3-1-lesson"
REVIEW_ID = "ws-3-science-3-ess3-1-review"
QUIZ_ID = "ws-3-science-3-ess3-1-quiz"

_created_teachers: list[str] = []


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _db():
    from src.lms_agents.tools.db import get_connection
    return get_connection()


def _register(prefix: str = "wsp2") -> dict:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@lulia.example"
    res = httpx.post(
        f"{API}/api/v1/auth/register",
        json={"email": email, "password": "TestPass123", "name": "Phase 2 Teacher"},
        timeout=15,
    )
    res.raise_for_status()
    body = res.json()
    _created_teachers.append(body["teacher_id"])
    return {"teacher_id": body["teacher_id"], "headers": {"Authorization": f"Bearer {body['access_token']}"}}


def _make_class(teacher: dict, name: str = "Grade 3 Science") -> str:
    res = httpx.post(
        f"{API}/api/v1/classes/",
        json={"teacher_id": teacher["teacher_id"], "name": name, "grade_level": "3", "subject": "Science",
              "school_year": "2026-2027"},
        headers=teacher["headers"], timeout=15,
    )
    res.raise_for_status()
    body = res.json()
    return body.get("class_id") or body.get("id")


def _next_monday() -> date:
    today = date.today()
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


def _this_monday() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def _make_plan(teacher_id: str, class_id: str, week_start: date, templates=("worksheet", "worksheet", "quiz_test")) -> str:
    """A 3-day week plan where every work order cites CODE."""
    from src.lms_agents.crews.planning_crew import _store_plan

    days = ["mon", "wed", "fri"]
    daily_plans = []
    for day, template in zip(days, templates):
        offset = ["mon", "tue", "wed", "thu", "fri"].index(day)
        daily_plans.append({
            "day": day,
            "date": (week_start + timedelta(days=offset)).isoformat(),
            "objective": "Make a claim about a design that reduces a weather hazard.",
            "work_orders": [{
                "output_template_id": template,
                "standards_ids": [CODE],
                "question_count": 10,
                "variant": None, "config": {}, "accommodations": [], "confirmed": True,
            }],
        })
    plan_data = {
        "title": "Weather hazards week", "subject": "Science", "grade_level": "3",
        "rationale": "test plan", "daily_plans": daily_plans,
    }
    return _store_plan(class_id, teacher_id, "week", days, week_start, plan_data)


def _plan_assignments(plan_id: str) -> list[dict]:
    conn = _db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT assignment_id, title, status, output_template_id, standards_ids, questions,
                      answer_key, file_paths, assigned_date, day_of_week, work_order_id
               FROM assignments WHERE plan_id = %s::uuid ORDER BY assigned_date NULLS LAST, created_at""",
            (plan_id,),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


def _plan_row(plan_id: str) -> dict:
    conn = _db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT status, plan_data FROM lesson_plans WHERE plan_id = %s", (plan_id,))
        return dict(cur.fetchone())
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def migrated_and_seeded():
    subprocess.run(["python", "scripts/migrate_prebuilt_worksheets.py"], cwd=ROOT, check=True)
    subprocess.run(
        ["python", "scripts/seed_prebuilt_worksheets.py", "--grade", "3", "--subject", "Science"],
        cwd=ROOT, check=True,
    )
    yield
    # Best-effort cleanup of the rows these tests created.
    if not _created_teachers:
        return
    conn = _db()
    cur = conn.cursor()
    try:
        ids = _created_teachers
        cur.execute("DELETE FROM assignments WHERE teacher_id = ANY(%s::uuid[])", (ids,))
        cur.execute("DELETE FROM lesson_plans WHERE teacher_id = ANY(%s::uuid[])", (ids,))
        cur.execute("DELETE FROM teacher_feature_overrides WHERE teacher_id = ANY(%s::uuid[])", (ids,))
        cur.execute("DELETE FROM classes WHERE teacher_id = ANY(%s::uuid[])", (ids,))
        cur.execute("DELETE FROM teachers WHERE teacher_id = ANY(%s::uuid[])", (ids,))
        conn.commit()
    except Exception:
        conn.rollback()
    finally:
        cur.close()
        conn.close()


@pytest.fixture
def library_first(monkeypatch, shelf):
    """Default material source (library) regardless of the host's env."""
    monkeypatch.delenv("LULIA_MATERIAL_SOURCE", raising=False)


@pytest.fixture
def no_llm(monkeypatch, library_first):
    """Fail loudly if anything tries to build an LLM client or run the assignment crew."""
    import anthropic
    import openai
    from src.lms_agents.crews import assignment_crew

    calls: list[str] = []

    class _NoLLM:
        def __init__(self, *args, **kwargs):
            calls.append("LLM client")
            raise AssertionError("LLM client constructed during a library-first approval")

    def _no_crew(*args, **kwargs):
        calls.append("run_assignment_crew")
        raise AssertionError("run_assignment_crew called during a library-first approval")

    monkeypatch.setattr(anthropic, "Anthropic", _NoLLM)
    monkeypatch.setattr(openai, "OpenAI", _NoLLM)
    monkeypatch.setattr(assignment_crew, "run_assignment_crew", _no_crew)
    return calls


@pytest.fixture(scope="module")
def teacher_on():
    t = _register("wson")
    set_library_for(t["teacher_id"], True)
    t["class_id"] = _make_class(t)
    return t


@pytest.fixture(scope="module")
def teacher_off():
    t = _register("wsoff")
    set_library_for(t["teacher_id"], False)
    t["class_id"] = _make_class(t)
    return t


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------

def _assert_library_week(rows: list[dict], week_start: date) -> None:
    assert len(rows) == 3
    for row in rows:
        fp = row["file_paths"] or {}
        assert fp.get("source") == "worksheet_library", fp
        assert row["status"] == "complete"
        assert row["output_template_id"] == "worksheet"
        assert fp.get("asset_url") and "/worksheets/" in fp["asset_url"]
        assert fp.get("pdf_url") and fp["pdf_url"].endswith(".pdf")
        assert fp.get("teacher_pdf_key", "").endswith(".pdf")
        assert row["standards_ids"] == [CODE]
        # these three sheets ship source JSON, so the key and items are stored
        assert row["answer_key"] and len(row["answer_key"]) >= 8
        assert row["questions"] and len(row["questions"]) == len(row["answer_key"])
        assert all(PRIVATE in a["answer"] for a in row["answer_key"])
        assert PRIVATE not in str(row["questions"])
    # lesson on Monday, review on Wednesday, quiz on Friday — never the same sheet twice
    by_day = {row["day_of_week"]: row for row in rows}
    assert set(by_day) == {"mon", "wed", "fri"}
    assert by_day["mon"]["file_paths"]["prebuilt_activity_id"] == LESSON_ID
    assert by_day["wed"]["file_paths"]["prebuilt_activity_id"] == REVIEW_ID
    assert by_day["fri"]["file_paths"]["prebuilt_activity_id"] == QUIZ_ID
    assert by_day["mon"]["assigned_date"] == week_start
    assert by_day["wed"]["assigned_date"] == week_start + timedelta(days=2)
    assert by_day["fri"]["assigned_date"] == week_start + timedelta(days=4)
    assert by_day["mon"]["title"] == "Designs That Beat the Weather"
    assert by_day["wed"]["title"].endswith("Review")
    assert by_day["fri"]["title"].endswith("Quiz")
    assert all(row["work_order_id"] for row in rows)


def test_prepare_plan_materials_attaches_library_worksheets(teacher_on, no_llm):
    from src.lms_agents.crews.planning_crew import finalize_plan, prepare_plan_materials

    week_start = _next_monday()
    plan_id = _make_plan(teacher_on["teacher_id"], teacher_on["class_id"], week_start)

    prep = prepare_plan_materials(plan_id)
    materials = prep["materials"]
    assert prep["total"] == 3 and len(materials) == 3
    assert all(m["source"] == "library" and m["dispatch"] is False for m in materials)
    assert no_llm == []

    _assert_library_week(_plan_assignments(plan_id), week_start)

    progress = _plan_row(plan_id)["plan_data"]["generation_progress"]
    assert progress["total"] == 3
    assert all(a["status"] == "complete" and a["source"] == "library" for a in progress["assignments"])

    # A step retry re-zips the same rows and must not re-dispatch generation.
    again = prepare_plan_materials(plan_id)
    assert [m["assignment_id"] for m in again["materials"]] == [m["assignment_id"] for m in materials]
    assert all(m["dispatch"] is False for m in again["materials"])
    assert len(_plan_assignments(plan_id)) == 3

    final = finalize_plan(plan_id)
    assert final["status"] == "complete"
    assert _plan_row(plan_id)["status"] == "complete"
    assert no_llm == []


def test_approve_plan_sync_path_uses_library(teacher_on, no_llm):
    from src.lms_agents.crews.planning_crew import approve_plan

    week_start = _next_monday() + timedelta(days=7)
    plan_id = _make_plan(teacher_on["teacher_id"], teacher_on["class_id"], week_start)

    result = approve_plan(plan_id)
    assert result["status"] == "complete"
    assert result["total_generated"] == 3
    assert all(a["source"] == "library" and a["status"] == "complete" for a in result["assignments"])
    assert {a["prebuilt_activity_id"] for a in result["assignments"]} == {LESSON_ID, REVIEW_ID, QUIZ_ID}
    assert no_llm == []

    _assert_library_week(_plan_assignments(plan_id), week_start)
    assert _plan_row(plan_id)["status"] == "complete"


@pytest.mark.parametrize("purpose", ["quiz", "unit_test", "exam"])
def test_custom_assessment_keeps_teacher_plan_in_both_approval_paths(teacher_on, library_first, monkeypatch, purpose):
    from src.lms_agents.crews import assignment_crew, planning_crew
    from src.lms_agents.tools.assessment_plan import week_settings

    settings = week_settings({"purpose": purpose, "question_count": 7, "total_points": 15}, "3")
    owner, group = teacher_on["teacher_id"], teacher_on["class_id"]
    day = {"day": "fri", "work_orders": [{"output_template_id": "quiz_test", "standards_ids": [CODE],
                                           "question_count": 7, "config": {"question_count": 7}}]}
    plan = {"title": "Weather hazards", "subject": "Science", "grade_level": "3", "daily_plans": [day],
            "day_shape": {"assessment_plan": settings}}
    plan_id = planning_crew._store_plan(group, owner, "week", ["fri"], _next_monday(), plan)
    durable, = planning_crew._build_plan_work_orders(plan_id, plan, group, owner, "Science", "3")
    assert durable["fresh"]

    calls = []

    def generate(order):
        calls.append(order)
        return {"assignment_id": str(uuid.uuid4()), "title": "Weather hazards"}

    monkeypatch.setattr(assignment_crew, "run_assignment_crew", generate)
    result = planning_crew.approve_plan(plan_id)
    assert result["total_generated"] == 1
    assert len(calls) == 1
    for order in (durable["work_order"], calls[0]):
        assert order["assessment_plan"]["purpose"] == purpose
        assert order["assessment_plan"]["question_count"] == 7
        assert order["assessment_plan"]["total_points"] == 15


def test_flag_off_falls_back_to_generation(teacher_off, library_first, monkeypatch):
    import anthropic
    import openai
    from src.lms_agents.crews import assignment_crew
    from src.lms_agents.crews.planning_crew import approve_plan, prepare_plan_materials

    class _NoLLM:
        def __init__(self, *args, **kwargs):
            raise AssertionError("the stubbed crew must not build an LLM client")

    crew_calls: list[dict] = []

    def _fake_crew(work_order, *args, **kwargs):
        crew_calls.append(work_order)
        return {"assignment_id": str(uuid.uuid4()), "title": f"Generated {work_order['output_template_id']}"}

    monkeypatch.setattr(anthropic, "Anthropic", _NoLLM)
    monkeypatch.setattr(openai, "OpenAI", _NoLLM)
    monkeypatch.setattr(assignment_crew, "run_assignment_crew", _fake_crew)

    # Durable path: pending rows are created and flagged for dispatch.
    plan_id = _make_plan(teacher_off["teacher_id"], teacher_off["class_id"], _next_monday())
    prep = prepare_plan_materials(plan_id)
    assert prep["total"] == 3
    assert all(m["dispatch"] is True and m["source"] == "generate_fallback" for m in prep["materials"])
    rows = _plan_assignments(plan_id)
    assert len(rows) == 3
    assert all(r["status"] == "generating" for r in rows)
    assert all((r["file_paths"] or {}).get("source") != "worksheet_library" for r in rows)

    # Sync path: the assignment crew runs once per work order.
    plan_id2 = _make_plan(teacher_off["teacher_id"], teacher_off["class_id"], _next_monday() + timedelta(days=7))
    result = approve_plan(plan_id2)
    assert len(crew_calls) == 3
    assert all(a.get("source") != "library" for a in result["assignments"])
    assert [wo["output_template_id"] for wo in crew_calls] == ["worksheet", "worksheet", "quiz_test"]
    assert crew_calls[-1]["assessment_plan"]["purpose"] == "quiz"


def test_week_endpoint_lists_matches_for_current_plan(teacher_on, shelf):
    plan_id = _make_plan(teacher_on["teacher_id"], teacher_on["class_id"], _this_monday())

    res = shelf.client.get(
        "/api/v1/prebuilt-worksheets/week",
        params={"class_id": teacher_on["class_id"]}, headers=teacher_on["headers"],
    )
    res.raise_for_status()
    body = res.json()
    assert body["plan"] and body["plan"]["plan_id"] == plan_id
    assert body["plan"]["week_start_date"] == _this_monday().isoformat()
    assert body["standards"] and body["standards"][0]["code"] == CODE
    ids = {m["activity_id"] for m in body["standards"][0]["matches"]}
    assert ids >= {LESSON_ID, REVIEW_ID, QUIZ_ID}
    assert body["total_matches"] >= 3
    assert all(m["grade_level"] == "3" for m in body["standards"][0]["matches"])

    # No plan this week -> plan is null, nothing to show.
    other = _register("wsnoplan")
    set_library_for(other["teacher_id"], True)
    res = shelf.client.get("/api/v1/prebuilt-worksheets/week", headers=other["headers"])
    res.raise_for_status()
    assert res.json() == {"plan": None, "standards": [], "total_matches": 0}

    # Naming a different teacher's class must not reveal the plan.
    foreign = shelf.client.get(
        "/api/v1/prebuilt-worksheets/week",
        params={"class_id": teacher_on["class_id"]}, headers=other["headers"],
    )
    foreign.raise_for_status()
    assert foreign.json() == {"plan": None, "standards": [], "total_matches": 0}

    # Flag off -> the endpoint is gated like the rest of the router.
    gated = _register("wsgate")
    set_library_for(gated["teacher_id"], False)
    res = shelf.client.get("/api/v1/prebuilt-worksheets/week", headers=gated["headers"])
    assert res.status_code == 403


def test_list_filter_matches_every_code_spelling(teacher_on, shelf):
    res = shelf.client.get(
        "/api/v1/prebuilt-worksheets",
        params={"standard_code": "ngss.3-ESS3-1", "grade_level": "3"},
        headers=teacher_on["headers"],
    )
    res.raise_for_status()
    assert res.json()["total"] == 0  # unknown prefixes are not stripped

    res = shelf.client.get(
        "/api/v1/prebuilt-worksheets",
        params={"standard_code": "CCSS.3-ESS3-1", "grade_level": "3"},
        headers=teacher_on["headers"],
    )
    res.raise_for_status()
    ids = {w["activity_id"] for w in res.json()["worksheets"]}
    assert ids >= {LESSON_ID, REVIEW_ID, QUIZ_ID}
