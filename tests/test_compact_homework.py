from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json


def packet():
    questions = [
        dict(
            question_number=i,
            type="short_answer",
            points=1,
            question_text=f"What does {i} plus seven equal? Write the sum.",
            standard_code="Add",
            answer=str(i + 7),
        )
        for i in range(1, 9)
    ]
    return dict(
        assignment_id=str(uuid4()),
        status="complete",
        teacher_id=str(uuid4()),
        version=1,
        output_template_id="homework_packet",
        title="Adding seven",
        qa_report={"approved": True},
        work_order={"grade_level": "4", "subject": "Mathematics"},
        design_theme="retro_earth",
        content_json={
            "title": "Adding seven",
            "questions": questions,
            "instructions": "Show your working.",
            "standards_glossary": {"Add": "Use a known sum to find a related sum."},
        },
        answer_key={
            "answer_key": [dict(question_number=i, correct_answer=str(i + 7), points=1) for i in range(1, 9)]
        },
        key_corrections={"3": "ten, or 10"},
        standards_ids=["Add"],
        questions=questions,
    )


def test_writer_packet_with_no_type_and_private_solution_work():
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    for q in row["questions"]:
        del q["type"]
        q.update(difficulty="easy", solution_work="Private scratch calculation", explanation="Count on by seven.")
    row["answer_key"]["grading_notes"] = "Accept equivalent sums."
    del row["questions"][0]["points"]
    pages = compact.prepare(row)
    assert "Accept equivalent sums" in pages["answer_key_html"]
    assert "Accept equivalent sums" not in pages["student_html"]
    assert "Count on by seven" in pages["answer_key_html"]
    assert "Count on by seven" not in pages["student_html"]
    assert all("Private scratch calculation" not in v for v in pages.values())
    row["questions"][0]["question_text"] = "Write an essay explaining this answer."
    assert not compact.eligible(row)


@pytest.mark.parametrize("order", [
    {"week_version_profile": "clear_steps"},
    {"work_order_id": "ACCOM-enabled"},
    {"accommodation_profile_id": "extra_space"},
])
def test_support_copies_keep_their_original_template(order):
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    row["work_order"].update(order)
    assert not compact.eligible(row)
    assert not compact.eligible({**packet(), "work_order_id": "ACCOM-1"})


def test_render_print_and_effective_answers():
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    original = deepcopy(row)
    views = compact.prepare(row)
    assert "ten, or 10" not in views["student_html"]
    assert "ten, or 10" in views["answer_key_html"]
    assert "Use a known sum" in views["student_html"]
    assert "Friday" in views["student_html"]
    assert "8 points total" in views["answer_key_html"]
    assert "Parent/Guardian Signature" in views["student_html"]
    assert row == original
    ink = compact.prepare({**row, "design_theme": "ink_saver"})
    assert "ink-saver" in ink["student_html"]
    assert compact.digest(row, views) != compact.digest(row, ink)


@pytest.mark.parametrize(
    "field",
    [
        "sources",
        "passage",
        "worksheet_artwork",
        "analytic_rubric",
        "word_bank",
        "scaffolds",
        "_extra_answer_space",
        "_font_size_min",
    ],
)
def test_never_remove_supports_or_references_to_fit(field):
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    row["content_json"][field] = True
    assert not compact.eligible(row)


@pytest.mark.parametrize(
    "item",
    [
        {"visual": {"type": "clock"}},
        {"options": ["A", "B"]},
        {"answer_visual": "drawing"},
        {"type": "essay"},
        {"question_number": 2},
        {"question_text": "See <b>item</b>"},
    ],
)
def test_complex_questions_stay_in_the_original_layout(item):
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    row["questions"][0].update(item)
    assert not compact.eligible(row)


@pytest.mark.parametrize("problem", ["points", "key-count", "total", "duplicate", "held", "uploaded"])
def test_incomplete_key_or_hold_does_not_enable_a_new_copy(problem):
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    rubric = row["answer_key"]
    if problem == "points":
        rubric["answer_key"][5]["points"] = -1
    if problem == "key-count":
        rubric["answer_key"].pop()
    if problem == "total":
        rubric["total_points"] = 9
    if problem == "duplicate":
        rubric["answer_key"][1]["question_number"] = 1
    if problem == "held":
        row["qa_report"]["defects"] = [{"severity": "blocking"}]
    if problem == "uploaded":
        row["file_paths"] = {"source": "private"}
    with pytest.raises(compact.NotCompact):
        compact.prepare(row)


@pytest.mark.parametrize("points", [None, True, False, float("inf")])
def test_never_invent_a_score_when_no_valid_points_are_available(points):
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    del row["questions"][0]["points"]
    item = row["answer_key"]["answer_key"][0]
    del item["points"]
    if points is not None:
        item["points"] = points
    with pytest.raises(compact.NotCompact):
        compact.prepare(row)


def test_oversize_cannot_be_saved():
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    for item in row["questions"]:
        item["question_text"] = "Describe how you found your unit rate. " * 12
    with pytest.raises(compact.NotCompact):
        compact.prepare(row)


def test_browser_rejects_real_overflow_and_unreadable_writing_space():
    from src.lms_agents.tools import compact_homework as compact

    row = packet()
    for q in row["questions"]:
        q["question_text"] = "Write the next step. " * 9
    assert compact.eligible(row)
    with pytest.raises(compact.NotCompact, match="room"):
        compact.prepare(row)


def test_compact_review_is_scoped_versioned_and_idempotent():
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("one-page"), _register("one-page-other")
    owner, stranger = TestClient(app, headers=_auth(teacher)), TestClient(app, headers=_auth(other))
    room = _new_class(teacher)
    row = packet()
    aid = row["assignment_id"]
    _sql(
        """INSERT INTO assignments (assignment_id,class_id,teacher_id,title,output_template_id,output_format,
            status,version,content_json,questions,answer_key,work_order,qa_report,design_theme,key_corrections,standards_ids)
            VALUES (%s,%s,%s,'Adding seven','homework_packet','html','complete',1,%s,%s,%s,%s,%s,
                    'retro_earth',%s,%s)""",
        aid,
        room,
        teacher["teacher_id"],
        Json(row["content_json"]),
        Json(row["questions"]),
        Json(row["answer_key"]),
        Json(row["work_order"]),
        Json(row["qa_report"]),
        Json(row["key_corrections"]),
        Json(row["standards_ids"]),
    )
    url = f"/api/v1/assignments/{aid}/compact-homework"
    assert stranger.post(url, json={}).status_code == 404
    assert owner.post(url, json={"teacher_id": other["teacher_id"]}).status_code == 422
    preview = owner.post(url, json={})
    assert preview.status_code == 200, preview.text
    assert "ten, or 10" not in preview.text
    token = preview.json()["review"]
    _sql("UPDATE assignments SET key_corrections=%s WHERE assignment_id=%s", Json({"3": "ten"}), aid)
    assert owner.post(url, json={"review": token}).status_code == 409
    new = owner.post(url, json={}).json()["review"]
    approval = owner.post(url, json={"review": new})
    assert approval.status_code == 200, approval.text
    saved = approval.json()
    assert saved["version"] == 2 and saved["assignment_id"] != aid
    assert owner.post(url, json={"review": new}).json()["assignment_id"] == saved["assignment_id"]
    child = owner.get("/api/v1/assignments/" + saved["assignment_id"]).json()
    assert child["class_id"] == room and child["source_assignment_id"] == aid
    assert _sql("SELECT key_corrections FROM assignments WHERE assignment_id=%s", saved["assignment_id"]) == [
        ({"3": "ten"},)
    ]
    assert child["standards_ids"] == ["Add"] and "ten · 1 pt" in child["answer_key_html"]
    assert "ten · 1 pt" not in child["student_html"]
    assert child["version"] == 2 and not child["can_compact_homework"]
    assert owner.get(f"/api/v1/assignments/{aid}").json()["version"] == 1
