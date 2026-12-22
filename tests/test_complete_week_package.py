"""Approval, dependency and isolation checks for a complete lesson or short unit."""
from copy import deepcopy
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.lms_agents.routers import assignments, next_week
from src.lms_agents.tools import key_terms, lesson_collection as pack, plan_reviser, teacher_guide, topic_deck
from tests.test_week_collection import _preview, _edit, _mock_preview, _orders


def _complete():
    data = _preview()
    pack.add_to_lessons(data["daily_plans"], list(pack.FORMATS))
    return data


def test_topic_deck_and_guided_notes_use_their_durable_workers_and_approved_scope():
    data = _complete()
    built = _orders(data)
    monday = {b["template"]: b["work_order"] for b in built if b["day"] == "mon"}
    deck, notes = monday["slide_deck"], monday["key_terms"]
    assert teacher_guide.event_name(deck) == topic_deck.EVENT
    assert teacher_guide.event_name(notes) == key_terms.EVENT
    assert deck["slide_count"] == 11 and deck["question_count"] == topic_deck.plan(11)["questions"]
    assert notes["question_count"] == 0 and key_terms.total(notes["key_terms"]) == 6
    assert notes["key_terms"]["scope"] == "lesson" and notes["key_terms"]["groups"][0]["codes"] == ["RP.1"]
    assert notes["lesson_collection"] == monday["worksheet"]["lesson_collection"] == deck["lesson_collection"]
    assert "unit rate" in topic_deck.build_prompt(deck, topic_deck.plan(11), constraints={}, meanings={}, plans=[])[1]
    assert "unit rate" in key_terms.build_prompt(notes, notes["key_terms"], constraints={}, plans=[])[1]
    assert all(b["fresh"] for b in built if b["template"] in ("slide_deck", "key_terms"))
    assert sum(b["template"] == "slide_deck" for b in built) == 2
    assert sum(b["template"] == "key_terms" for b in built) == 2


def test_guided_notes_leave_lines_for_students_and_private_definitions_for_teacher(monkeypatch):
    from src.lms_agents.crews import assignment_crew
    work = next(b["work_order"] for b in _orders(_complete()) if b["template"] == "key_terms")
    content = {"title": "Class terms", "groups": [{"title": "", "terms": [
        {"term": "unit rate", "definition": "How much corresponds to one unit."}]}]}
    original = deepcopy(content)
    stored = []
    monkeypatch.setattr(assignment_crew, "_store_assignment", lambda *args, **kwargs: stored.append(args))
    monkeypatch.setattr(key_terms, "_constraints", lambda order: {})
    key_terms.store(work, content, {}, "id")
    assert content == original and key_terms.blank(stored[0][1])
    assert "How much corresponds" not in stored[0][4]["student_html"]
    assert "How much corresponds" in stored[0][4]["answer_key_html"]


def test_editing_core_formats_only_changes_one_day_and_respects_review(monkeypatch):
    data, saved = _complete(), []
    _mock_preview(monkeypatch, data, saved)
    edit = _edit()
    edit.core = ["warm_up", "teacher_guide", "worksheet", "quiz_test", "exit_ticket"]
    edit.additions = ["slide_deck", "key_terms"]
    result = plan_reviser.set_lesson_outline("plan", "teacher", "mon", edit)
    after = {**data, **saved[0][3]}
    monday = {b["template"]: b["work_order"] for b in _orders(after) if b["day"] == "mon"}
    assert set(monday) == set(edit.core + edit.additions)
    assert monday["quiz_test"]["assessment_plan"]["purpose"] == "quiz"
    assert result["daily_plans"][1:] == data["daily_plans"][1:]
    settled = plan_reviser._settle_revision(result["daily_plans"], data["day_shape"])
    assert {o["output_template_id"] for o in settled[0]["work_orders"]} == set(monday)


def test_only_selected_orders_receive_variants_even_after_a_regeneration():
    data = _complete()
    requests = [{"day": "mon", "template": "worksheet", "profiles": ["ell_beginner", "ell_beginner"]},
                {"day": "wed", "template": "student_slides", "profiles": ["504_extended_time"]}]
    data["collection_versions"] = pack.checked_versions(data, requests)
    for item in _orders(data):
        order = item["work_order"]
        chosen = next((r for r in requests if (r["day"], r["template"]) == (item["day"], item["template"])), None)
        if chosen:
            assert order["accommodation_versions"] == [chosen["profiles"][0]] and item["fresh"]
            source = dict(order, assignment_id=str(uuid4()), work_order=order, questions=[{}] * 5)
            revised = assignments.build_revision_work_order(source, "regenerate")
            assert revised["accommodation_versions"] == order["accommodation_versions"]
        else:
            assert not order.get("accommodation_versions")


@pytest.mark.parametrize("case", ["missing", "source", "reader", "invalid", "unknown", "repeated"])
def test_cannot_request_hidden_or_ineligible_accommodations(case):
    data = _complete()
    row = {"day": "mon", "template": "worksheet", "profiles": ["ell_beginner"]}
    if case == "missing":
        row["day"] = "tue"
    if case == "source":
        data["humanities_days"] = {"mon": {}}
    if case == "reader":
        data["reader_lesson_date"] = "2026-12-14"
    if case == "invalid":
        row["template"] = "slide_deck"
    if case == "unknown":
        row["profiles"] = ["other-owner"]
    with pytest.raises(ValueError):
        pack.checked_versions(data, [row] * (2 if case == "repeated" else 1))


def test_approval_requires_preview_revision_for_new_version_requests():
    with pytest.raises(ValidationError):
        next_week.NextWeekApproveRequest(collection_versions=[
            {"day": "mon", "template": "worksheet", "profiles": ["ell_beginner"]}])


def test_pack_approval_fans_out_once_and_finds_only_current_teachers_support_copies(monkeypatch):
    from fastapi.testclient import TestClient
    from psycopg2.extras import Json
    from src.lms_agents.crews import assignment_crew as crew, planning_crew
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.main import app
    from src.lms_agents.tools import accommodation_engine
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    sent = []

    async def send(event):
        sent.append(event)

    monkeypatch.setattr(inngest_client, "send", send)
    monkeypatch.setattr(accommodation_engine, "apply_modifications", lambda content, *_: content)
    monkeypatch.setattr(crew, "render_python_view", lambda template, *_: f"<article>{template}</article>")
    monkeypatch.setattr(crew, "record_made", lambda *_: None)
    monkeypatch.setattr(planning_crew, "_run_quality_safely", lambda *_: None)
    monkeypatch.setattr(next_week, "current_quality", lambda *_: None)
    teacher, other = _register("lesson-bundle"), _register("other-bundle")
    class_id, plan_id = _new_class(teacher), str(uuid4())
    data = _complete()
    data.update(grade_level="6", subject="Math", daily_plans=data["daily_plans"][:1])
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, 'suggested', %s)""",
         plan_id, class_id, teacher["teacher_id"], "2026-12-14", Json(data))
    client = TestClient(app, headers=_auth(teacher))
    base = f"/api/v1/next-week/{plan_id}"
    selection = {"day": "mon", "template": "worksheet", "profiles": ["ell_beginner"]}
    body = {"revision": 1, "collection_versions": [selection], "illustrated_worksheet_days": ["mon"]}
    wrong = {**body, "collection_versions": [{**selection, "day": "wed"}]}
    assert client.put(f"{base}/approve", json=wrong).status_code == 409
    assert not sent
    assert client.put(f"{base}/approve", json=body).status_code == 200
    assert len(sent) == 1
    prepared = planning_crew.prepare_plan_materials(plan_id)
    again = planning_crew.prepare_plan_materials(plan_id)
    assert [x["assignment_id"] for x in prepared["materials"]] == [x["assignment_id"] for x in again["materials"]]
    assert {teacher_guide.event_name(x["work_order"]) for x in prepared["materials"]} == {
        topic_deck.EVENT, key_terms.EVENT, "assignment/generation.requested"}
    sheet = next(x for x in prepared["materials"] if x["template"] == "worksheet")
    order = sheet["work_order"]
    assert order["illustrate_worksheet"] and order["accommodation_versions"] == ["ell_beginner"]
    stored = crew.finalize_assignment(order, {}, {"title": "Unit prices", "questions": []},
                                      {}, {}, {}, sheet["assignment_id"])
    child = stored["accommodation_versions"][0]["assignment_id"]
    rows = _sql("""SELECT source_assignment_id::text, output_template_id, file_paths->>'student_html'
                   FROM assignments WHERE assignment_id = %s AND teacher_id = %s""", child, teacher["teacher_id"])
    assert rows == [(sheet["assignment_id"], "worksheet", "<article>worksheet</article>")]
    shown = client.get(base).json()["assignments"]
    item = next(x for x in shown if x["assignment_id"] == sheet["assignment_id"])
    assert item["support_copies"] == [{"profile": "ell_beginner", "assignment_id": child}]
    plan = {"plan_data": {"collection_versions": {"mon": {"worksheet": ["ell_beginner"]}}},
            "class_id": class_id, "plan_id": plan_id}
    next_week._attach_versions([item], plan, other["teacher_id"])
    assert item["support_copies"] == [{"profile": "ell_beginner"}]
    replacement = {**item, "assignment_id": str(uuid4())}
    next_week._attach_versions([replacement], plan, teacher["teacher_id"])
    assert replacement["support_copies"] == [{"profile": "ell_beginner"}]
    assert TestClient(app, headers=_auth(other)).get(base).status_code == 403
