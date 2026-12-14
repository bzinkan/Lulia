"""HTTP ownership, allowlists and source privacy across Reader handoffs."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.lms_agents.config import feature_flags
from src.lms_agents.inngest.client import inngest_client
from src.lms_agents.routers import create
from src.lms_agents.tools import auth, reader_sources as reader
from src.lms_agents.tools.google_integration_sync import transaction

ARTICLE = {"kind": "article", "action": "comprehension", "title": "Wetlands",
           "blocks": [{"id": 3, "text": "Wetlands slow flood waters."}]}


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.setenv("DEV_AUTH_BYPASS", "0")
    monkeypatch.setenv("LULIA_READER_SOURCES", "public")
    app = FastAPI()
    app.include_router(create.router)
    teacher, other, classroom = (str(uuid4()) for _ in range(3))
    with transaction() as cur:
        for tid in (teacher, other):
            cur.execute("INSERT INTO teachers(teacher_id,email,name) VALUES(%s,%s,'Teacher')",
                        (tid, f"{tid}@test.example"))
        cur.execute("INSERT INTO classes(class_id,teacher_id,name,subject,grade_level,school_year) "
                    "VALUES (%s,%s,'Lab','Science','5','2026-2027')", (classroom, teacher))
        cur.execute("INSERT INTO students(class_id,class_number,display_name) VALUES (%s,1,'Rowan Sparks')",
                    (classroom,))

    def headers(tid):
        return {"Authorization": "Bearer " + auth.make_token(tid, f"{tid}@test.example")}

    client = TestClient(app, headers=headers(teacher))
    send = AsyncMock(return_value=["queued"])
    monkeypatch.setattr(inngest_client, "send", send)

    def post(source, *, tid=teacher, **kwargs):
        body = {"action": "from_reader", "class_id": classroom, "reader_source": source, **kwargs}
        return client.post("/create/turns", json=body, headers=headers(tid))

    try:
        yield SimpleNamespace(**locals())
    finally:
        with transaction() as cur:
            cur.execute("DELETE FROM assignments WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))


def test_reader_rollout_is_opt_in_and_separate(monkeypatch):
    for name in ("LULIA_READER_SOURCES", "LULIA_READER_GRADE_SUPPORT", "LULIA_READER_GRADE_FILL"):
        monkeypatch.delenv(name, raising=False)
    assert feature_flags.reader_sources_mode() == "off"
    assert not feature_flags.reader_grade_support()
    assert not feature_flags.reader_grade_fill()
    monkeypatch.setenv("LULIA_READER_SOURCES", "public")
    monkeypatch.setenv("LULIA_READER_GRADE_FILL", "on")
    assert feature_flags.reader_sources_mode() == "public"
    assert feature_flags.reader_grade_fill() and not feature_flags.reader_grade_support()


@pytest.mark.parametrize("invalid", [
    {"kind": "gradebook"}, {"action": "fill_grades"}, {"action": "quiz_test"},
    {"level": "easier"}, {"raw_url": "https://example.org"}, {"blocks": []},
    {"blocks": [{"id": 1, "text": "x" * 20000}, {"id": 2, "text": "x"}]},
    {"blocks": [{"id": 1, "text": "x"}, {"id": 1, "text": "y"}]},
    {"blocks": [{"id": True, "text": "x"}]}, {"blocks": [{"id": 1, "text": " "}]},
    {"blocks": [{"id": 1, "text": "A", "score": 5}]},
    {"kind": "pdf", "action": "worksheet", "blocks": [{"id": i+1, "text": "test"} for i in range(11)]},
])
def test_strict_variants(invalid):
    with pytest.raises(ValidationError):
        reader.ReaderSource.model_validate({**ARTICLE, **invalid})


def test_reject_conflicting_or_unauthorized_turn(lab, monkeypatch):
    assert lab.post(ARTICLE, tid=lab.other).status_code == 404
    for args in ({"action": "make"}, {"template_id": "quiz_test"}, {"thread_id": str(uuid4())},
                 {"video_id": "aaaabbbbccc"}, {"question_count": 13}, {"source_ids": ["123"]}):
        assert lab.post(ARTICLE, **args).status_code in (400, 422)
    monkeypatch.setenv("LULIA_READER_SOURCES", "off")
    assert lab.post(ARTICLE).status_code == 403
    lab.send.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("title", "Rowan"), ("focus", "Rowan Sparks"), ("attribution", "me@example.org"),
    ("blocks", [{"id": 1, "text": "Rowan scored 3/10"}]),
    ("blocks", [{"id": 1, "text": "Student ID: 2034932"}]),
    ("blocks", [{"id": 1, "text": "Student Name | Score | Points Possible"}]),
    ("blocks", [{"id": 1, "text": "https://example.org/?token=private"}]),
])
def test_no_names_scores_or_private_links(lab, field, value):
    response = lab.post({**ARTICLE, field: value})
    assert response.status_code == 422
    assert "Rowan" not in response.text and "example.org" not in response.text
    lab.send.assert_not_called()


def test_article_creates_real_assignment_only_from_chosen_blocks(lab):
    result = lab.post(ARTICLE)
    assert result.status_code == 200, result.text
    body = result.json()
    payload = lab.send.call_args.args[0].data["work_order"]
    assert payload["teacher_id"] == lab.teacher and payload["class_id"] == lab.classroom
    assert payload["reader_source"]["blocks"] == ARTICLE["blocks"]
    assert "slow flood waters" not in result.text
    assert payload["output_template_id"] == "worksheet"
    assert body["artifact"]["assignment_id"] == body["message"]["artifact_id"]
    assert lab.client.get("/create/threads/" + body["thread_id"], headers=lab.headers(lab.other)).status_code == 404


def test_invalid_schema_never_echoes_source_text(lab):
    private = {**ARTICLE, "blocks": [{"id": 1, "text": "Rowan Sparks", "extra": 3}]}
    for source in (private, {**ARTICLE, "action": "fill_grades", "title": "Rowan Sparks"}):
        result = lab.post(source)
        assert result.status_code == 422 and "Rowan" not in result.text and "Wetlands" not in result.text
    assert lab.post(ARTICLE, scores=[{"name": "Rowan Sparks"}]).status_code == 422
    lab.send.assert_not_called()


def test_reader_revision_and_community_privacy():
    from src.lms_agents.routers import assignments
    from src.lms_agents.tools import community, humanities_sources
    row = {"teacher_id": str(uuid4()), "assignment_id": str(uuid4()), "output_template_id": "worksheet",
           "work_order": {"reader_source": ARTICLE, "topic": "Wetlands"},
           "content_json": {"questions": [{"question_text": "Where?"}]}}
    revised = assignments.build_revision_work_order(row, "make_easier")
    assert revised.get("reader_source") == ARTICLE
    assert revised["has_kb_coverage"] is False
    assert not humanities_sources.shareable_source_material(row)
    with pytest.raises(community.NeedsReview):
        community.student_material(row)


def test_class_subject_checked_against_roster(lab):
    with transaction() as cur:
        cur.execute("UPDATE classes SET subject='Rowan Sparks' WHERE class_id=%s", (lab.classroom,))
    assert lab.post(ARTICLE).status_code == 200
    assert "Rowan" not in str(lab.send.call_args.args[0].data["work_order"])


def test_reader_rejects_archived_class(lab):
    with transaction() as cur:
        cur.execute("UPDATE classes SET archived_at=NOW() WHERE class_id=%s", (lab.classroom,))
    assert lab.post(ARTICLE).status_code == 404
    lab.send.assert_not_called()


@pytest.mark.parametrize("paragraphs", [
    ["Name,Score\nStudent A,7/10\nStudent B,3/10"],
    ["First name\tLast name\tQuiz 4\tPoints possible\nJane\tSmith\t1\t5"],
    ["Student", "Quiz 2", "Adams, John  10/12", "Stone, Tom  6/12"],
    ["Alex Finch, 91%\nDale Hill, 72%"],
    ["Student name | Earned points | Grade\nJohn Smith | 9 | A"],
    ["Learner Name\nAssignment score\nMaya Test\n92%"],
])
def test_report_without_roster_matches_is_still_private(lab, paragraphs):
    source = dict(ARTICLE, kind="pdf", action="worksheet",
                  blocks=[{"id": i+1, "text": text} for i, text in enumerate(paragraphs)])
    response = lab.post(source)
    assert response.status_code == 422
    lab.send.assert_not_awaited()


def test_fraction_and_sports_readings_are_not_reports():
    assert not reader.looks_like_report("Name three animals. A goal gives a team one point. The score was 2/3.")
    assert not reader.looks_like_report("Rainfall, 50%\nHumidity, 70%")
    assert not reader.looks_like_report("Excerpt from page 2\nExcerpt from page 5")
    assert reader.looks_like_report("Alex Page 90\nMaya Page 76")
