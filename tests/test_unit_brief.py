"""Approved-unit brief reuse. Only fictional material, no model or queue calls."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import db, package_request, pedagogy_director, unit_brief


def _plan():
    shape = {"period": 40, "by_lesson": True, "counts": {"worksheet": 4}}
    days = [dict(day=key, date=f"2026-12-{14+i}", topic=topic, title=topic, standards=[],
                 learning_objectives=["I can " + topic.lower() + "."],
                 lesson_connections={"evidence": "Check units.", "terms": ["meter"]},
                 procedures=[{"phase": "Warm-up", "description": "Recall yesterday's units.", "duration_minutes": 5},
                             {"phase": "Direct Instruction", "description": "Model a length.", "duration_minutes": 35}])
            for i, (key, topic) in enumerate(zip(("mon", "tue", "wed"), ("Read a ruler", "Compare lengths", "Find area")))]
    request = package_request.PackageRequest(mode="unit", quiz_day="tue", formats=[
        "worksheet", "warm_up", "student_slides", "quiz_test", "homework_packet"])
    days = package_request.prepare(days, shape, request)
    pack = pedagogy_director.load_pack("6", "Mathematics")
    brief = {
        "grade_level": "6", "subject": "Math", "_pack_id": pack["_pack_id"],
        "developmental_constraints": {"max_sentence_length_words": 12},
        "layout_directives": {"min_font_size_pt": 14, "max_problems_per_page": 1},
        "topic_scope": {"topic": "Whole unit", "includes": ["unrelated"], "excludes": ["Trigonometry"]},
        "template_recommendation": {"primary": "lesson_plan"},
        "hard_bans_inherited": ["Do not round."], "assessment_modes_banned": ["Timed drills"],
        "content_rules": {"character_name_pool": ["Private"], "banned_terms": ["calculus"]},
        "_kb_chunks": ["Private"], "_reference_exemplars": ["Private"],
        "lesson_plan_spec": {"notes": "Private"}, "pedagogy_notes": "Private",
        "class_intelligence_adjustments": {"pacing_note": "Private"},
    }
    return dict(day_shape=shape, daily_plans=days, grade_level="6", subject="Mathematics",
                pedagogy_pack_id=pack["_pack_id"], pedagogy_brief=brief)


@pytest.fixture
def unit(monkeypatch):
    teacher, group, plan = (str(uuid4()) for _ in range(3))
    data = _plan()
    built = planning_crew._build_plan_work_orders(plan, data, group, teacher, "Mathematics", "6")
    jobs = [dict(day=b["day"], template=b["template"], source="generate", assignment_id=str(uuid4())) for b in built]
    data["generation_progress"] = dict(total=len(jobs), materials=jobs, build_sig=planning_crew.build_signature(built))
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.description = []
    monkeypatch.setattr(db, "get_connection", MagicMock(return_value=conn))

    def get(day="tue", template="worksheet"):
        index = next(i for i, b in enumerate(built) if b["day"] == day and b["template"] == template)
        cur.fetchall.side_effect = [[dict(plan_data=data, assignment_id=jobs[index]["assignment_id"])], []]
        return deepcopy(built[index]["work_order"])

    with db.teacher_scope(teacher):
        yield SimpleNamespace(get=get, data=data, teacher=teacher, group=group, plan=plan, cur=cur)


def test_unit_scope_and_constraints(unit):
    order = unit.get()
    before = deepcopy(unit.data)
    brief = unit_brief.for_order(order)
    sql, params = unit.cur.execute.call_args_list[0].args
    assert "p.approved_at IS NOT NULL" in sql and "p.status='generating'" in sql and "a.status='generating'" in sql
    assert params == (unit.teacher, unit.group, unit.plan, "6", "Mathematics", order["work_order_id"])
    assert brief["topic_scope"] == {"topic": "Compare lengths", "includes": ["I can compare lengths."],
                                    "excludes": ["Trigonometry"]}
    assert brief["template_recommendation"] == {"primary": "worksheet"}
    assert brief["layout_directives"]["max_problems_per_page"] >= brief["question_count"] == order["question_count"]
    assert brief["developmental_constraints"]["max_sentence_length_words"] == 12
    assert brief["hard_bans_inherited"] == ["Do not round."]
    assert brief["content_rules"]["banned_terms"] == ["calculus"]
    assert brief["assessment_modes_banned"] == ["Timed drills"]
    assert brief["_instructional_design"] and "Private" not in str(brief)
    brief["hard_bans_inherited"].clear()
    assert unit.data == before


def test_prior_review_and_quiz_never_include_future_goals(unit):
    warm = unit_brief.for_order(unit.get("tue", "warm_up"))
    assert warm["topic_scope"]["includes"] == ["I can read a ruler."]
    quiz = unit_brief.for_order(unit.get("tue", "quiz_test"))
    assert quiz["template_recommendation"]["primary"] == "quiz_test"
    assert quiz["topic_scope"]["includes"] == ["I can read a ruler.", "I can compare lengths."]
    slides = unit_brief.for_order(unit.get("wed", "student_slides"))
    assert slides["topic_scope"]["topic"] == "Find area"


@pytest.mark.parametrize("change", [
    {"teacher_id": str(uuid4())}, {"class_id": str(uuid4())}, {"plan_id": str(uuid4())},
    {"grade_level": "4"}, {"subject": "Science"}, {"package_mode": "lesson"},
    {"lesson_collection": {}}, {"work_order_id": "unknown"}, {"question_count": 88},
    {"pedagogy_brief": {"_pack_id": "caller"}}, {"source_assignment_id": str(uuid4())},
])
def test_mismatched_material_is_not_reused(unit, change):
    assert unit_brief.for_order({**unit.get(), **change}) is None


def test_stale_plan_and_missing_owner_fall_back(unit):
    order = unit.get()
    with db.teacher_scope(str(uuid4())):
        assert unit_brief.for_order(order) is None
    unit.cur.execute.assert_not_called()
    unit.data["daily_plans"][1]["topic"] = "Changed after approval"
    assert unit_brief.for_order(order) is None
    unit.cur.fetchall.side_effect = [[]]
    assert unit_brief.for_order(order) is None
    unit.cur.execute.side_effect = RuntimeError("Unavailable")
    assert unit_brief.for_order(order) is None


@pytest.mark.parametrize("field, bad", [
    ("subject", "Science"), ("grade_level", "9"), ("_pack_id", "obsolete"),
    ("hard_bans_inherited", [{"_kb_chunks": ["private"]}]),
    ("template_recommendation", {"banned_for_this_task": ["worksheet"]}),
])
def test_stale_or_malformed_planner_guidance_falls_back(unit, field, bad):
    unit.data["pedagogy_brief"][field] = bad
    assert unit_brief.for_order(unit.get()) is None


def test_live_plan_rows_are_bound_to_teacher_and_approval():
    from tests.test_durable_package import _insert, _sql

    owner, _, plan_id = _insert(_plan())
    with db.teacher_scope(owner["teacher_id"]):
        materials = planning_crew.prepare_plan_materials(plan_id)["materials"]
        order = next(m["work_order"] for m in materials if m["template"] == "worksheet")
        assert unit_brief.for_order(order)["subject"] == "Mathematics"
        with db.teacher_scope(str(uuid4())):
            assert unit_brief.for_order(order) is None
        _sql("UPDATE lesson_plans SET approved_at=NULL WHERE plan_id=%s AND teacher_id=%s",
             plan_id, owner["teacher_id"])
        assert unit_brief.for_order(order) is None


def test_durable_worker_reuses_guidance_before_any_new_brief(monkeypatch):
    import asyncio
    from tests import test_durable_package as jobs

    owner, _, plan_id = jobs._insert(_plan())
    with db.teacher_scope(owner["teacher_id"]):
        materials = planning_crew.prepare_plan_materials(plan_id)["materials"]
    item = next(m for m in materials if m["template"] == "worksheet")
    order = item["work_order"]
    current = {"kind": "worksheet", "order": deepcopy(order)}
    prepare, prompts = jobs.crew.prepare_generation, []
    jobs._offline(monkeypatch, current, prompts)
    # Use the actual durable preparation step. The test fixture replaces only
    # the model and optional integrations after restoring this entry point.
    monkeypatch.setattr(jobs.crew, "prepare_generation", prepare)
    monkeypatch.setattr(jobs.crew, "generate_brief", lambda **kw: pytest.fail("Unexpected new brief"))
    event = SimpleNamespace(data=dict(assignment_id=item["assignment_id"], work_order=order))
    result = asyncio.run(jobs.assignment_generation._handler(jobs._ctx(event)))
    assert result["status"] == "complete"
    writer = next(text for _, role, text in prompts if role == "writer")
    assert "Do not round." in writer and "I can read a ruler." in writer
