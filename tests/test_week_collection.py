"""The package is an editable preview. Approval still uses the ordinary durable plan jobs."""
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.routers import assignments, next_week
from src.lms_agents.tools import day_shape, lesson_collection as pack, plan_reviser as changes


def _day(day="mon", lesson="1"):
    return dict(day=day, date={"mon": "2026-12-14", "tue": "2026-12-15", "wed": "2026-12-16"}[day],
                title="Compare rates", topic="Compare rates", standards=["RP.1"],
                pacing_lesson={"lesson_id": lesson}, learning_objectives=["I can compare rates."],
                lesson_connections={"terms": ["unit rate"], "evidence": "Compare equal units."},
                work_orders=[])


def _preview():
    days = day_shape.settle_materials([_day(), _day("tue", "1"), _day("wed", "2")],
                                      ["warm_up", "worksheet", "student_slides", "quiz_test"])
    return {"revision": 1, "daily_plans": days, "day_shape": {"include": ["warm_up", "worksheet",
            "student_slides", "quiz_test"], "by_lesson": True, "period": 50}}


def _orders(data):
    return planning_crew._build_plan_work_orders("plan-123", data, "class", "teacher", "Math", "6")


def test_package_materials_reach_durable_build_with_one_shared_snapshot_and_no_duplicate_sheet():
    data = _preview()
    pack.add_to_lessons(data["daily_plans"], list(pack.ADDONS))
    built = _orders(data)
    assert planning_crew.build_signature(built) == planning_crew.build_signature(_orders(data))
    monday = {item["template"]: item["work_order"] for item in built if item["day"] == "mon"}
    assert set(monday) == {"warm_up", "worksheet", "exit_ticket", "student_slides", *pack.ADDONS}
    assert len({o["lesson_collection"]["version"] for k, o in monday.items() if k != "warm_up"}) == 1
    assert "lesson_collection" not in monday["warm_up"]
    assert all(monday[k]["output_template_id"] == k and monday[k]["teacher_id"] == "teacher" for k in pack.ADDONS)
    assert "question_text" in pack.guidance(monday["vocab_cards"])
    assert "worked example" in pack.guidance(monday["study_guide"])
    assert [item["template"] for item in built if item["day"] == "tue"] == ["warm_up", "exit_ticket"]
    assert len([item for item in built if item["template"] == "homework_packet"]) == 1
    assert len([item for item in built if item["template"] == "task_cards"]) == 2
    assert all(item["fresh"] for item in built if item["template"] in pack.ADDONS)
    again = changes._settle_revision(data["daily_plans"], data["day_shape"])
    assert [[o["output_template_id"] for o in d["work_orders"]] for d in again] == [
        [o["output_template_id"] for o in d["work_orders"]] for d in data["daily_plans"]]


def test_selective_regeneration_preserves_approved_lesson_and_visual_inputs():
    data = _preview()
    pack.add_to_lessons(data["daily_plans"], ["task_cards"])
    order = next(b["work_order"] for b in _orders(data) if b["template"] == "task_cards")
    order.update(figures=[{"letter": "A", "caption": "A chart"}], instructional_supports=["short_steps"])
    source = dict(order, assignment_id=str(uuid4()), work_order=order, questions=[{}] * 6)
    revised = assignments.build_revision_work_order(source, "regenerate")
    for key in ("lesson_collection", "collection_item", "figures", "instructional_supports"):
        assert revised[key] == order[key]
    assert revised["source_assignment_id"] == source["assignment_id"]


def _edit():
    return next_week.LessonOutlineRequest(revision=1, objectives=["I can compare costs."],
        terms=["unit rate", "price"], example="Compare 3 pencils for $6 with 2 for $5.",
        visual="Label both scales.", fact="One dollar has 100 cents.", source="Class price table",
        evidence="Compare prices for one pencil.", additions=["task_cards"])


def _mock_preview(monkeypatch, data, saved):
    monkeypatch.setattr(changes, "_load_plan", lambda plan, owner:
                        {"plan_data": data, "class_id": "class"} if owner == "teacher" else None)
    monkeypatch.setattr(changes, "_save", lambda *args: saved.append(args))
    monkeypatch.setattr(changes, "_outline_roster", lambda owner: SimpleNamespace(
        hide=lambda value: value.replace("PrivateName", "STUDENT_1_1")))


def test_edit_one_outline_persists_reviewed_inputs_and_preserves_other_days_and_undo(monkeypatch):
    data, saved = _preview(), []
    original = deepcopy(data)
    _mock_preview(monkeypatch, data, saved)
    changed = changes.set_lesson_outline("plan", "teacher", "mon", _edit())
    assert data == original and changed["revision"] == 2 and changed["can_undo"]
    plan, owner, revision, updates = saved[0]
    assert (plan, owner, revision) == ("plan", "teacher", 1)
    assert updates["undo"] == [original["daily_plans"]]
    assert updates["daily_plans"][1:] == original["daily_plans"][1:]
    before, after = _orders(data), _orders({**data, **updates})
    assert [o for o in before if o["day"] != "mon"] == [o for o in after if o["day"] != "mon"]
    assert before[0] == after[0]  # warm-up is intentionally from a different lesson
    assert after[1]["work_order"]["lesson_collection"]["example"] == _edit().example
    assert after[1]["work_order"]["lesson_collection"]["version"] != before[1]["work_order"]["lesson_collection"]["version"]


@pytest.mark.parametrize("case", ["stale", "roster", "contact", "reader", "sources", "missing"])
def test_invalid_edits_cannot_change_an_outline(monkeypatch, case):
    data, saved, edit = _preview(), [], _edit()
    if case == "stale":
        data["revision"] += 1
    elif case == "roster":
        edit.fact = "PrivateName has a question."
    elif case == "contact":
        edit.example = "Send to test@example.org"
    elif case == "reader":
        data["reader_lesson_date"] = "2026-12-14"
    elif case == "sources":
        data["humanities_days"] = {"mon": {"source_set_id": "keep"}}
    _mock_preview(monkeypatch, data, saved)
    with pytest.raises(changes.PlanProblem):
        changes.set_lesson_outline("plan", "teacher", "fri" if case == "missing" else "mon", edit)
    assert not saved


def test_vocabulary_cards_are_study_material_and_escape_the_model_text():
    from src.lms_agents.tools.template_renderer import render_vocab_cards
    html = render_vocab_cards({"title": "A & B", "questions": [
        {"question_number": 1, "question_text": "<script>word</script>", "answer": "A < b",
         "explanation": "<img src=x>"}]}, {})
    assert "A &amp; B" in html and "A &lt; b" in html and "<script>word" not in html and "<img src=x>" not in html


def test_lesson_preview_api_scopes_edits_and_approval_to_exact_saved_revision(monkeypatch):
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    sent = []

    async def send(event):
        sent.append(event)

    monkeypatch.setattr(inngest_client, "send", send)
    teacher, other = _register("outline-owner"), _register("outline-other")
    class_id, plan_id = _new_class(teacher), str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, 'suggested', %s)""",
         plan_id, class_id, teacher["teacher_id"], "2026-12-14", Json(_preview()))
    client = TestClient(app, headers=_auth(teacher))
    base = f"/api/v1/next-week/{plan_id}"
    path = f"{base}/days/mon/outline"
    body = _edit().model_dump()
    assert TestClient(app, headers=_auth(other)).put(path, json=body).status_code == 403
    assert client.put(path, json={**body, "additions": ["video"]}).status_code == 422
    edited = client.put(path, json=body)
    assert edited.status_code == 200 and edited.json()["revision"] == 2
    repeated = client.put(path, json={**body, "revision": 2}).json()
    assert not repeated["applied"] and repeated["revision"] == 2
    assert client.put(path, json=body).status_code == 409
    assert client.put(f"{base}/approve", json={"revision": 1}).status_code == 409
    assert not sent
    reopened = client.get("/api/v1/next-week/latest", params={"class_id": class_id, "plan_id": plan_id}).json()["plan"]
    assert reopened["daily_plans"][0]["collection_additions"] == ["task_cards"]
    assert client.put(f"{base}/approve", json={"revision": 2}).status_code == 200
    assert len(sent) == 1 and str(sent[0].data["plan_id"]) == plan_id
    assert client.put(path, json={**body, "revision": 2}).status_code == 409
    assert client.put(f"{base}/approve", json={"revision": 2}).status_code == 409
    assert len(sent) == 1


def test_only_week_extras_inherit_relevant_class_supports_and_keep_their_format():
    from src.lms_agents.tools import class_supports

    data = _preview()
    data["day_shape"]["instructional_supports"] = ["clear_steps", "worked_example", "reasoning"]
    pack.add_to_lessons(data["daily_plans"], list(pack.ADDONS))
    for item in _orders(data):
        if item["template"] in pack.ADDONS:
            order = item["work_order"]
            expected = ["clear_steps"] if item["template"] == "vocab_cards" else ["clear_steps", "reasoning"]
            assert order["instructional_supports"] == expected and "student_support" not in order
            assert sum(order["difficulty_distribution"].values()) == order["question_count"]
    for props in ({}, {"collection_item": "task_cards", "student_support": "questions_only"},
                  {"collection_item": "task_cards", "topic": "Skip class preferences"},
                  {"collection_item": "task_cards", "assessment_plan": {"purpose": "test"}}):
        order = {"output_template_id": "task_cards", **props}
        class_supports.apply(order, data["day_shape"])
        assert "instructional_supports" not in order


def test_combined_lesson_keeps_addons_and_existing_accommodation_choices():
    lesson = _day()
    lesson.pop("pacing_lesson")
    lesson["work_orders"] = [{"output_template_id": "quiz_test"}]
    include = ["worksheet", "quiz_test"]
    days = day_shape.settle_materials([lesson], include)
    pack.add_to_lessons(days, ["task_cards"])
    extra = days[0]["work_orders"][-1]
    assert extra["output_template_id"] == "task_cards"
    extra["accommodations"] = ["ell"]
    assert day_shape.settle_materials(days, include)[0]["work_orders"][-1] == extra


def test_changing_topic_removes_facts_that_belong_to_previous_topic():
    data = _preview()
    pack.add_to_lessons(data["daily_plans"], ["study_guide"])
    days, changed = changes.apply_changes(data["daily_plans"], [
        {"day": "mon", "topic": "Percentages", "learning_objectives": ["I can compare percentages."]},
    ], {}, {"mon"})
    assert changed == ["mon"]
    assert days[0]["lesson_connections"] == {}
    assert days[0]["objective"] == "I can compare percentages."
    assert days[0]["collection_additions"] == ["study_guide"]
    assert days[1:] == data["daily_plans"][1:]
