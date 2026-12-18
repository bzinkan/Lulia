"""Class defaults are bounded, scoped and lower priority than a teacher request."""
from uuid import uuid4

from src.lms_agents.tools import class_supports as supports

PREFS = {supports.FIELD: ["worked_example", "everyday_context", "reasoning"]}


def test_defaults_only_keep_known_choices_and_yield_to_teacher():
    assert supports.selected({supports.FIELD: ["unknown", "reasoning", "reasoning", {}]}) == ["reasoning"]
    assert supports.selected({supports.FIELD: "reasoning"}) == []
    for prompt in ("Just the questions please", "Ignore class preferences", "Questions only"):
        assert not supports.for_request(PREFS, prompt)
    assert supports.for_request(PREFS, "No worked examples and no word problems.") == ["reasoning"]
    assert supports.for_request(PREFS, "skip explanations") == ["worked_example", "everyday_context"]
    assert supports.for_request(PREFS, "fractions") == PREFS[supports.FIELD]


def test_examples_use_existing_tutorial_path_but_never_replace_selected_support():
    order = {"output_template_id": "worksheet", "question_count": 3}
    supports.apply(order, PREFS)
    assert order["student_support"] == "tutorial" and order["question_count"] == 3
    assert "familiar" in supports.guidance(order)
    assert "different example" not in supports.guidance(order)
    for mode in ("questions_only", "reading", "tutorial"):
        order = {"output_template_id": "worksheet", "student_support": mode}
        supports.apply(order, PREFS)
        assert order["student_support"] == mode and "worked_example" not in supports.selected(order)
    for fields in ({"output_template_id": "quiz_test"}, {"reader_source": True}, {"browser_material": True},
                   {"no_standards": True}, {"shape_reference": True}, {"assessment_plan": {"purpose": "test"}}):
        order = {"output_template_id": "worksheet", **fields}
        supports.apply(order, PREFS)
        assert not supports.selected(order) and "student_support" not in order


def test_week_order_carries_snapshot_without_touching_old_weeks_or_teacher_edits():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders

    def build(shape, changed=False):
        order = {"output_template_id": "worksheet", "variant": "worksheet", "question_count": 5,
                 "config": {"teacher_changed": changed}}
        day = {"day": "mon", "date": "2026-12-07", "topic": "Cells", "objective": "I can model a cell.",
               "standards": ["6.LS.1"], "work_orders": [order]}
        plan = {"daily_plans": [day], "day_shape": shape}
        return _build_plan_work_orders(str(uuid4()), plan, "class", "teacher", "Science", "6")[0]

    result = build(PREFS)
    assert result["fresh"] and result["work_order"]["student_support"] == "tutorial"
    assert supports.selected(result["work_order"]) == PREFS[supports.FIELD]
    assert supports.FIELD not in build({})["work_order"]
    assert supports.FIELD not in build(PREFS, True)["work_order"]


def test_save_read_and_clear_are_scoped_to_one_teachers_class():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("supports")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    endpoint = "/api/v1/next-week/class-settings"
    payload = {"class_id": class_id, "grouping": ["partner"], **PREFS}
    saved = client.put(endpoint, json=payload)
    assert saved.status_code == 200 and saved.json()[supports.FIELD] == PREFS[supports.FIELD]
    invalid = client.put(endpoint, json={**payload, supports.FIELD: ["free form student details"]})
    assert invalid.status_code == 422
    other = TestClient(app, headers=_auth(_register("other-supports")))
    assert other.put(endpoint, json={**payload, supports.FIELD: []}).status_code in (403, 404)
    focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id}).json()
    assert focus["class_settings"][supports.FIELD] == PREFS[supports.FIELD]
    cleared = client.put(endpoint, json={"class_id": class_id, supports.FIELD: []})
    assert cleared.json()[supports.FIELD] == [] and cleared.json()["grouping"] == ["partner"]
