"""A standard is taught when the teacher says so, and a sheet being made does not count."""
from __future__ import annotations

import json
import uuid

import httpx
import pytest

from src.lms_agents.tools.class_intelligence import (
    auto_advance_position,
    get_current_curriculum_context,
    log_standards_batch,
    record_standard_covered,
)
from src.lms_agents.tools.class_standards import topic_from_wording
from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_assignment, _new_class, _register


@pytest.fixture
def course():
    teacher = _register("taught")
    class_id = _new_class(teacher)
    stem = f"TST{uuid.uuid4().hex[:8].upper()}"
    first, second, third = f"{stem}.1", f"{stem}.2", f"{stem}.3"
    unit_one, unit_two = str(uuid.uuid4()), str(uuid.uuid4())
    for unit_id, name, order, codes in ((unit_one, "Unit one", 1, [first, second]), (unit_two, "Unit two", 2, [third])):
        _sql(
            """INSERT INTO curriculum_calendar
               (calendar_id, class_id, week_number, unit_name, standards_scheduled, sort_order, generation_source)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s::jsonb, %s, 'ai_generated')""",
            unit_id, class_id, order, name, json.dumps(codes), order,
        )
    _sql(
        "INSERT INTO class_intelligence (class_id, has_curriculum, current_calendar_id) VALUES (%s::uuid, true, %s::uuid)",
        class_id, unit_one,
    )
    framework = str(uuid.uuid4())
    _sql(
        """INSERT INTO standards_frameworks (framework_id, name, tier, is_active, priority, uploaded_by)
           VALUES (%s::uuid, 'Taught test', 'custom', true, 99, %s::uuid)""",
        framework, teacher["teacher_id"],
    )
    _sql(
        """INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject)
           VALUES (%s::uuid, %s::uuid, %s, 'Add within 20. Use drawings to show it.', '1', 'Math')""",
        str(uuid.uuid4()), framework, first,
    )
    yield {
        "teacher": teacher, "class_id": class_id, "first": first, "second": second, "third": third,
        "unit_one": unit_one, "unit_two": unit_two,
    }
    _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
    _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)


def _url(course, path):
    return f"{API}/api/v1/classes/{course['class_id']}/intelligence/curriculum{path}"


def _mark(course, code, taught=True, teacher=None):
    return httpx.put(_url(course, "/standards/taught"), headers=_auth(teacher or course["teacher"]),
                     json={"code": code, "taught": taught}, timeout=15)


def _gaps(course):
    return httpx.get(_url(course, "/gaps"), headers=_auth(course["teacher"]), timeout=15).json()


def _details(course):
    return httpx.get(_url(course, "/standards"), headers=_auth(course["teacher"]), timeout=15).json()["standards"]


def _position(course):
    return str(_sql("SELECT current_calendar_id FROM class_intelligence WHERE class_id = %s::uuid", course["class_id"])[0][0])


def _status(unit_id):
    return _sql("SELECT unit_status FROM curriculum_calendar WHERE calendar_id = %s::uuid", unit_id)[0][0]


def test_making_a_sheet_does_not_count_as_taught_or_move_the_class(course):
    log_standards_batch(course["class_id"], course["teacher"]["teacher_id"],
                        [course["first"], course["second"]], "assignment_generated", str(uuid.uuid4()))
    record_standard_covered(course["class_id"], course["first"])
    record_standard_covered(course["class_id"], course["second"])
    auto_advance_position(course["class_id"])

    gaps = _gaps(course)
    assert gaps["total_covered"] == 0
    assert all(not s["covered"] for unit in gaps["units"] for s in unit["standards_list"])
    assert _position(course) == course["unit_one"]
    context = get_current_curriculum_context(course["class_id"])
    assert context["standards_to_teach"] == sorted([course["first"], course["second"]])


def test_marking_counts_and_the_class_moves_on_when_a_unit_is_finished(course):
    assert _mark(course, course["first"]).json()["taught"] is True
    assert _gaps(course)["total_covered"] == 1
    assert _position(course) == course["unit_one"], "one of two standards does not finish the unit"

    assert _mark(course, course["second"]).status_code == 200
    assert _gaps(course)["units"][0]["pct"] == 100
    assert _position(course) == course["unit_two"]
    assert _status(course["unit_one"]) == "completed"
    assert _status(course["unit_two"]) == "in_progress"


def test_marking_twice_keeps_one_mark_and_undo_reopens_the_unit(course):
    _mark(course, course["first"])
    _mark(course, course["first"])
    _mark(course, course["second"])
    assert _sql("SELECT COUNT(*) FROM class_standards_taught WHERE class_id = %s::uuid", course["class_id"]) == [(2,)]

    assert _mark(course, course["second"], taught=False).json()["taught"] is False
    assert _gaps(course)["total_covered"] == 1
    assert _status(course["unit_one"]) == "in_progress"
    assert _details(course)[course["second"]]["taught"] is False


def test_a_unit_with_no_standards_does_not_move_on_by_itself(course):
    empty = str(uuid.uuid4())
    _sql(
        """INSERT INTO curriculum_calendar (calendar_id, class_id, week_number, unit_name, standards_scheduled, sort_order)
           VALUES (%s::uuid, %s::uuid, 0, 'Pacing note', '[]'::jsonb, 0)""",
        empty, course["class_id"],
    )
    _sql("UPDATE class_intelligence SET current_calendar_id = %s::uuid WHERE class_id = %s::uuid", empty, course["class_id"])
    auto_advance_position(course["class_id"])
    assert _position(course) == empty


def test_a_code_outside_the_curriculum_is_refused(course):
    response = _mark(course, "NOT.IN.THIS.CLASS")
    assert response.status_code == 404
    assert _sql("SELECT COUNT(*) FROM class_standards_taught WHERE class_id = %s::uuid", course["class_id"]) == [(0,)]


def test_another_teacher_cannot_read_or_mark_a_class(course):
    other = _register("taughtother")
    assert _mark(course, course["first"], teacher=other).status_code == 403
    assert httpx.get(_url(course, "/standards"), headers=_auth(other), timeout=15).status_code == 403


def test_a_standard_shows_its_wording_and_only_its_real_sheets(course):
    teacher_id, class_id = course["teacher"]["teacher_id"], course["class_id"]
    tagged = json.dumps([course["first"]])

    original = _new_assignment(teacher_id, class_id)
    newer = _new_assignment(teacher_id, class_id)
    draft = _new_assignment(teacher_id, class_id)
    other_class = _new_assignment(teacher_id, _new_class(course["teacher"]))
    untagged = _new_assignment(teacher_id, class_id)
    for aid in (original, newer, draft, other_class):
        _sql("UPDATE assignments SET standards_ids = %s::jsonb WHERE assignment_id = %s::uuid", tagged, aid)
    _sql("UPDATE assignments SET source_assignment_id = %s::uuid, version = 2 WHERE assignment_id = %s::uuid", original, newer)
    _sql("UPDATE assignments SET status = 'prepared', prepared_at = NOW() WHERE assignment_id = %s::uuid", draft)

    detail = _details(course)
    first = detail[course["first"]]
    assert first["description"] == "Add within 20. Use drawings to show it."
    assert [s["assignment_id"] for s in first["sheets"]] == [newer]
    assert first["sheets_count"] == 1
    assert untagged not in {s["assignment_id"] for s in first["sheets"]}
    assert detail[course["second"]]["description"] is None
    assert detail[course["second"]]["sheets"] == []


def test_make_a_sheet_makes_one_on_that_standard(course):
    """The button says make, so it makes (Phase 130). Nothing reaches a model here: the job cannot be queued."""
    response = httpx.post(
        f"{API}/api/v1/create/turns", headers=_auth(course["teacher"]), timeout=20,
        json={"class_id": course["class_id"], "action": "from_standard", "standard_code": course["first"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message"]["kind"] == "make" and body["message"]["artifact_id"]
    assert [c["code"] for c in body["context"]["codes"]] == [course["first"]] and body["context"]["topic"] == "Add within 20"
    made = _sql("SELECT work_order->>'topic', work_order->'standards_ids' FROM assignments WHERE teacher_id = %s::uuid",
                course["teacher"]["teacher_id"])
    assert made == [("Add within 20", [course["first"]])]


def test_make_a_sheet_refuses_a_standard_outside_the_class(course):
    response = httpx.post(
        f"{API}/api/v1/create/turns", headers=_auth(course["teacher"]), timeout=20,
        json={"class_id": course["class_id"], "action": "from_standard", "standard_code": "NOT.IN.THIS.CLASS"},
    )
    assert response.status_code == 400
    assert "curriculum" in response.json()["error"]


@pytest.mark.parametrize("wording, topic", [
    ("Cells are the fundamental unit of life.", "Cells are the fundamental unit of life"),
    ("Find a percent (e.g., 30% of a quantity). Solve problems.", "Find a percent (e.g., 30% of a quantity)"),
    ("Name shapes, e.g. a circle, and sort them. Then draw.", "Name shapes, e.g. a circle, and sort them"),
    ("", ""),
    (None, ""),
])
def test_a_standards_first_sentence_is_its_topic(wording, topic):
    assert topic_from_wording(wording) == topic


def test_a_long_wording_is_cut_at_a_word():
    topic = topic_from_wording("word " * 80)
    assert len(topic) <= 180
    assert topic.endswith("word")
