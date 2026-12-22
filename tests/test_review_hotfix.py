"""Regression coverage for assignment class checks and accommodated generation."""
import json
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.routers import accommodations, assignments
from src.lms_agents.tools import accommodation_engine
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def teaching_data():
    owner, other, class_id = (str(uuid4()) for _ in range(3))
    try:
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            for teacher in (owner, other):
                cur.execute(
                    "INSERT INTO teachers (teacher_id, email, name) VALUES (%s, %s, 'Review test')",
                    (teacher, f"{teacher}@example.test"),
                )
            cur.execute(
                """INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year)
                   VALUES (%s, %s, 'Review class', 'Math', '4', '2026-2027')""",
                (class_id, owner),
            )
        yield owner, other, class_id
    finally:
        with closing(get_connection()) as conn, conn, conn.cursor() as cur:
            cur.execute("DELETE FROM assignments WHERE teacher_id IN (%s, %s)", (owner, other))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s, %s)", (owner, other))


def _client(router, teacher_id):
    app = FastAPI()
    app.state.limiter = assignments.limiter
    app.dependency_overrides[assignments.require_teacher] = lambda: teacher_id
    app.include_router(router, prefix="/api/v1")
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("class_kind", "status"), [("malformed", 422), ("unknown", 404), ("foreign", 403)],
)
def test_rejected_class_does_not_create_or_dispatch_assignment(teaching_data, monkeypatch, class_kind, status):
    owner, other, class_id = teaching_data
    requested_class = {"malformed": "bad-class-id", "unknown": str(uuid4()), "foreign": class_id}[class_kind]
    dispatch = AsyncMock()
    monkeypatch.setattr(assignments, "dispatch_generation", dispatch)

    with _client(assignments.router, other) as client:
        response = client.post("/api/v1/assignments/generate", json={"class_id": requested_class})

    assert response.status_code == status, response.text
    dispatch.assert_not_called()
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM assignments WHERE teacher_id IN (%s, %s)", (owner, other))
        assert cur.fetchone()[0] == 0


@pytest.mark.parametrize("saved_content", [False, True])
def test_generate_accommodation_keeps_template_and_theme(teaching_data, monkeypatch, saved_content):
    owner, _, class_id = teaching_data
    original_id = str(uuid4())
    questions = [{"question_number": 1, "question_text": "Determine the sum.", "answer": "7"}]
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id,
                                        output_format, design_theme, questions, content_json, status)
               VALUES (%s, %s, %s, 'Addition', 'exit_ticket', 'html', 'modern_clean', %s, %s, 'complete')""",
            (original_id, class_id, owner,
             Json([{**questions[0], "question_text": "Stale question."}] if saved_content else questions),
             Json({"questions": questions}) if saved_content else None),
        )

    adapted = {"title": "Addition", "questions": [{**questions[0], "question_text": "Add the numbers."}]}

    from src.lms_agents.tools.llm_usage import current_context
    responses = iter([adapted, {"supports_ok": True, "verified_numbers": [1]}])
    contexts = []

    def reply(**kwargs):
        contexts.append(current_context())
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(next(responses)))])

    model = Mock(side_effect=reply)
    monkeypatch.setattr(accommodation_engine, "get_client", lambda **_: SimpleNamespace(
        messages=SimpleNamespace(create=model),
    ))
    monkeypatch.setattr(accommodation_engine, "llm_api_key", lambda: "stub")
    monkeypatch.setattr(accommodations, "get_profile", lambda *_: {
        "name": "Larger, simpler text", "modifications": {"simplify_language": True, "larger_font": True},
    })
    with _client(accommodations.router, owner) as client:
        response = client.post("/api/v1/accommodations/generate", json={
            "assignment_id": original_id, "profiles": ["reading"],
        })

    assert response.status_code == 200, response.text
    assert model.call_count == 2
    writer, checker = (call.kwargs for call in model.call_args_list)
    assert "Determine the sum." in writer["messages"][0]["content"]
    assert "Stale question." not in writer["messages"][0]["content"]
    assert writer["model"] != checker["model"]
    assert [ctx["agent"] for ctx in contexts] == ["accommodation", "accommodation_review"]
    assert all(str(ctx["teacher_id"]) == owner and str(ctx["assignment_id"]) == original_id for ctx in contexts)
    assert owner not in repr(model.call_args_list) and original_id not in repr(model.call_args_list)
    checked = json.loads(checker["messages"][0]["content"])
    assert checked["adapted"]["questions"] == adapted["questions"]
    assert checked["original"]["questions"] == questions
    expected = {**adapted, "questions": [{**adapted["questions"][0], "points": 1}],
                "instructions": "", "_font_size_min": 14}
    version = response.json()["accommodation_versions"][0]
    assert version["status"] == "complete"
    assert "Add the numbers." in version["student_html"]
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "SELECT teacher_id, output_template_id, design_theme, content_json, answer_key "
            "FROM assignments WHERE assignment_id = %s",
            (version["assignment_id"],),
        )
        saved = cur.fetchone()
        assert saved[:4] == (owner, "exit_ticket", "modern_clean", expected)
        key = saved[4]
        assert key["total_points"] == 1
        item, = key["answer_key"]
        assert (item["question_number"], item["correct_answer"], item["points"]) == (1, "7", 1)


def test_format_only_profile_skips_model(monkeypatch):
    get_client = Mock()
    monkeypatch.setattr(accommodation_engine, "get_client", get_client)
    content = {"title": "Addition", "questions": [{"answer": "7"}]}

    result = accommodation_engine.apply_modifications(content, {"modifications": {"larger_font": True}})

    assert result["questions"] == content["questions"]
    get_client.assert_not_called()


def test_layout_only_accommodation_saves_printable_variants_for_a_classless_sheet(teaching_data, monkeypatch):
    owner, _, _ = teaching_data
    original_id = str(uuid4())
    content = {"title": "Addition", "instructions": "Show your thinking.", "questions": [
        {"question_number": 1, "question_text": "Add the numbers.", "answer": "7"},
    ]}
    key = {"answer_key": [{"question_number": 1, "correct_answer": "seven", "points": 3}]}
    work_order = {"grade_level": "4", "subject": "Math", "teacher_id": owner}
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO assignments (assignment_id, teacher_id, title, output_template_id, output_format,
                                        design_theme, content_json, work_order, questions, answer_key, status)
               VALUES (%s, %s, 'Addition', 'worksheet', 'html', 'retro_earth', %s, %s, %s, %s, 'complete')""",
            (original_id, owner, Json(content), Json(work_order), Json(content["questions"]), Json(key)),
        )

    get_client = Mock()
    monkeypatch.setattr(accommodation_engine, "get_client", get_client)
    monkeypatch.setattr(accommodations, "get_profile", lambda *_: {
        "name": "Larger print", "modifications": {"larger_font": True, "font_size_min": 18},
    })
    with _client(accommodations.router, owner) as client:
        response = client.post("/api/v1/accommodations/generate", json={
            "assignment_id": original_id, "profiles": ["larger-print"],
        })

    assert response.status_code == 200, response.text
    get_client.assert_not_called()
    version = response.json()["accommodation_versions"][0]
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "SELECT class_id, content_json, work_order, answer_key, file_paths FROM assignments WHERE assignment_id = %s",
            (version["assignment_id"],),
        )
        class_id, stored, stored_order, stored_key, paths = cur.fetchone()
    assert class_id is None
    assert stored == {**content, "_font_size_min": 18}
    assert stored_order == work_order
    assert stored_key == key
    assert paths["parent_assignment_id"] == original_id
    assert paths["student_html"] == version["student_html"]
    assert paths["answer_key_html"] == version["answer_key_html"]
    assert ">seven<" in paths["answer_key_html"] and ">seven<" not in paths["student_html"]


def test_generate_accommodation_refuses_legacy_html_without_editable_questions(teaching_data, monkeypatch):
    owner, _, _ = teaching_data
    original_id = str(uuid4())
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO assignments (assignment_id, teacher_id, title, output_template_id, output_format, file_paths)
               VALUES (%s, %s, 'Old worksheet', 'worksheet', 'html', %s)""",
            (original_id, owner, Json({"student_html": "<p>Read the story.</p>"})),
        )

    get_client = Mock()
    monkeypatch.setattr(accommodation_engine, "get_client", get_client)
    with _client(accommodations.router, owner) as client:
        response = client.post("/api/v1/accommodations/generate", json={
            "assignment_id": original_id, "profiles": ["iep_reading_reduced"],
        })

    assert response.status_code == 409, response.text
    get_client.assert_not_called()
    with closing(get_connection()) as conn, conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM assignments WHERE teacher_id = %s", (owner,))
        assert cur.fetchone()[0] == 1
