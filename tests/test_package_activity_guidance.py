"""Reference prompts for a package must respect the approved purpose of each material."""
from copy import deepcopy
import json

import pytest

from src.lms_agents.crews.planning_crew import build_signature
from src.lms_agents.tools import lesson_collection as collection
from tests.test_package_request import outline
from tests.test_week_collection import _orders


def test_early_decoding_and_language_models_reach_package_writer_and_checker():
    early = {"grade_level": "1", "subject": "Reading", "lesson_collection": {"version": 1}}
    language = dict(early, grade_level="10", subject="Spanish II")
    for prompt in (collection.reference, collection.guidance):
        assert prompt(early).count("adult directions") == 1
        assert "one arrow" in prompt(early) and "scribe" in prompt(early)
        assert prompt(language).count("each speaker") == 1
        assert "adult directions" not in prompt(language)
        assert "adult directions" not in prompt(dict(early, subject="Math"))
        assert "adult directions" not in prompt(dict(early, grade_level="8"))
        assert not prompt(dict(early, source_only=True))
        assert not prompt(dict(language, browser_material=True))
    assert "adult directions" in collection.guidance(dict(early, lesson_collection=None))
    assert "each speaker" in collection.guidance(dict(language, lesson_collection=None))


def test_quiz_timing_checks_the_printed_limit_without_retiming_tasks():
    from src.lms_agents.tools import assessment_quality
    plan = {"purpose": "quiz", "minutes": 13, "question_count": 0, "skills": []}
    for line in ["15 minutes. Show your reasoning.", "Time allowed: 15 min.", "You have 15 minutes to finish the quiz.",
                 "Show your work. Time limit: 15 minutes.", "15-minute quiz",
                 "15 minutos. Contesta en español.", "Tiempo límite: 15 minutos.",
                 "Lee las indicaciones. Tienes 15 minutos para completar la prueba.",
                 "Duración del examen: 15 min.", "Dispones de 15 minutos.", "Prueba de 15 minutos.",
                 "Tienes 15 minutos para terminar el examen."]:
        content = {"instructions": line, "questions": []}
        issue = assessment_quality.duration_issue(content, plan)
        assert "13" in issue and "15" in issue
        assert issue in assessment_quality.assess(content, plan)["issues"]
        assert not assessment_quality.duration_issue(content, {**plan, "minutes": 15})
        assert not assessment_quality.duration_issue(content, {})
    inconsistent = {"instructions": "Tiempo: 13 minutos. Tienes 15 minutos para terminar el examen."}
    for limit in (13, 15):
        assert assessment_quality.duration_issue(inconsistent, {**plan, "minutes": limit})
    for line in ["Allow 5 minutes for part A.", "After 15 minutes, the tank is full.",
                 "15 minutes of parking costs $2.", "You have 5 minutes to check your work.",
                 "You have 15 minutes per section.", "Time limit: 13 minutes. Check for 2 minutes.",
                 "Tienes 15 minutos para la primera parte.", "El taller dura 15 minutos.",
                 "Tiempo de lectura: 15 minutos.", "15 minutos por sección.",
                 "Escribe una invitación. Duración del concierto: 15 minutos."]:
        assert not assessment_quality.duration_issue({"instructions": line}, plan)


def _unit(quiz_day="fri"):
    plan = outline(5, quiz_day=quiz_day)
    for day in plan["daily_plans"]:
        day["lesson_connections"].update(
            record=[["Day", "Sightings"], ["Mon", 3], ["Tue", 5], ["Wed", 4]],
            caption="Same garden spot for 10 minutes each morning.",
            example="Use Tue and Mon to model comparing two counts.")
        if day["day"] == quiz_day:
            day["procedures"] = [
                {"phase": "Warm-up", "description": "Read a familiar row without coaching."},
                {"phase": "Direct instruction", "description": "Use the slide deck and student slides to show where to respond."},
                {"phase": "Practice", "description": "Choose one worksheet prompt. Check the method independently."},
                {"phase": "Independent quiz", "description": "Compare Wed with Mon, give the gap, then explain the total."},
                {"phase": "Check for learning", "description": "After the quiz, reflect on how you checked a row and its unit."},
            ]
    return plan


def _refs(plan, day):
    return {o["template"]: collection.reference(o["work_order"]) for o in _orders(plan) if o["day"] == day}


def test_quiz_day_practice_uses_the_method_without_copying_the_quiz():
    plan = _unit()
    original = deepcopy(plan)
    first = _orders(plan)
    refs = _refs(plan, "fri")
    assert plan == original and build_signature(first) == build_signature(_orders(plan))
    assert "Compare Wed with Mon" in refs["quiz_test"] and "planned pair" in refs["quiz_test"]
    assert "Choose one worksheet prompt" in refs["worksheet"]
    assert "response areas empty" in refs["student_slides"]
    assert "response areas empty" not in refs["worksheet"]
    for role in ("teacher_guide", "slide_deck"):
        assert "Model the routine only" in refs[role]
    for role in ("warm_up", "teacher_guide", "slide_deck", "student_slides", "worksheet"):
        assert "quiz today" in refs[role] and "Leave the final result" in refs[role]
        assert "Compare Wed with Mon" not in refs[role]
    assert "prerequisite skills" in refs["warm_up"]
    for ref in refs.values():
        assert '["Wed", 4]' in ref and "10 minutes each morning" in ref


def test_exit_ticket_distinguishes_a_reflection_from_a_content_check():
    plan = _unit()
    thursday = plan["daily_plans"][3]
    thursday["procedures"] = [
        {"phase": "Worksheet", "description": "Compare Tue with Wed."},
        {"phase": "Exit slip", "description": "Report the Mon and Tue counts. Explain how using the same spot helps."},
    ]
    check = _refs(plan, "thu")["exit_ticket"]
    assert "Report the Mon and Tue counts" in check and "brief independent check" in check
    assert "Compare Tue with Wed" not in check and "This exit ticket is a reflection" not in check
    reflection = _refs(plan, "fri")["exit_ticket"]
    assert "how you checked a row and its unit" in reflection
    assert "reflection" in reflection and "a new calculation" in reflection and "quiz points" in reflection
    assert "Compare Wed with Mon" not in reflection
    plan["daily_plans"][-1]["procedures"][-1] = {
        "phase": "Exit ticket – reflection", "description": "Describe your self-check."}
    assert "This exit ticket is a reflection" in _refs(plan, "fri")["exit_ticket"]
    thursday["procedures"] = [{"phase": "Exit ticket", "description": "Explain reflection of light in a mirror."}]
    assert "brief independent check" in _refs(plan, "thu")["exit_ticket"]


def test_quiz_duration_uses_only_an_unambiguous_block_and_respects_a_teacher_override():
    from src.lms_agents.tools import assessment_flow

    plan = _unit()
    day = plan["daily_plans"][-1]
    block = day["procedures"][3]
    block.update(phase="Independent application: Friday quiz", duration_minutes=20)
    order = next(item["work_order"] for item in _orders(plan) if item["template"] == "quiz_test")
    assert order["assessment_plan"]["minutes"] == 20
    assessment_flow.for_day(order, day, {"assessment_plan": {"purpose": "quiz", "minutes": 15}}, {})
    assert order["assessment_plan"]["minutes"] == 15
    assert not assessment_flow._quiz_block({**day, "package_request": None})
    for phase in ["Quiz review", "Prepare the quiz", "Quiz and discussion"]:
        assert not assessment_flow._quiz_block({**day, "procedures": [{"phase": phase, "minutes": 7}]})
    assert not assessment_flow._quiz_block({**day, "procedures": [block, block]})


def test_illustrated_quiz_and_homework_follow_the_new_outline_only():
    from src.lms_agents.tools import assessment_flow
    plan = _unit()
    for d in plan["daily_plans"]:
        assert d.pop("package_schedule") == 1
        d["homework"] = "Practice two tasks."
    last = plan["daily_plans"][-1]
    last["homework"] = "None. The independent quiz is completed in class."
    last["procedures"][3].update(phase="Independent application: illustrated quiz", duration_minutes=19)
    assert not assessment_flow._quiz_block(last)
    assert not collection.packet_nights(plan)
    for d in plan["daily_plans"]:
        d["package_schedule"] = 1
    assert assessment_flow._quiz_block(last) == 19
    jobs = {j["template"]: j["work_order"] for j in _orders(plan)}
    assert jobs["quiz_test"]["assessment_plan"]["minutes"] == 19
    assert collection.packet_nights(plan) == ["mon", "tue", "wed", "thu"]
    assert jobs["homework_packet"]["packet_nights"] == ["mon", "tue", "wed", "thu"]
    plan["daily_plans"][2]["homework"] = ""
    assert collection.packet_nights(plan) == ["mon", "tue", "thu"]


def test_short_week_uses_selected_dates_and_omits_explicit_time_off():
    plan = outline(3)
    jobs = {j["template"]: j["work_order"] for j in _orders(plan)}
    assert jobs["homework_packet"]["packet_nights"] == ["mon", "tue", "wed"]
    first, second, third = plan["daily_plans"]
    first.update(day="tue", homework=None)
    second.update(day="thu", homework="  ")
    third.update(day="fri", homework="No homework tonight.")
    assert collection.packet_nights(plan) == ["tue", "thu"]
    second["homework"] = "Complete part one."
    assert collection.packet_nights(plan) == ["thu"]
    first["homework"] = "None - quiz day."
    assert collection.packet_nights(plan) == ["thu"]
    third.pop("package_schedule")
    assert collection.packet_nights(plan) == []


def test_no_homework_on_any_selected_day_requires_review_before_dispatch():
    plan = outline(2)
    plan["daily_plans"][0]["homework"] = "No homework tonight."
    plan["daily_plans"][1]["homework"] = "None - quiz day."
    with pytest.raises(ValueError, match="Remove the homework packet"):
        _orders(plan)


def test_quiz_timing_follows_selected_jobs_without_assuming_friday():
    plan = _unit("wed")
    assert "quiz today" in _refs(plan, "wed")["worksheet"]
    assert "quiz today" not in _refs(plan, "fri")["worksheet"]
    # A mention in the activity is not enough if the teacher removed the quiz.
    wed = plan["daily_plans"][2]
    wed["work_orders"] = [w for w in wed["work_orders"] if w["output_template_id"] != "quiz_test"]
    assert "quiz today" not in _refs(plan, "wed")["worksheet"]


def test_reflection_mention_is_not_a_quiz_instruction_and_private_steps_are_excluded():
    day = _unit()["daily_plans"][-1]
    day["procedures"] = [
        {"phase": "Check for learning", "description": "After the quiz, reflect on your method."},
        {"phase": "Exit ticket", "description": "Contact teacher@example.org."},
    ]
    assert not collection.activity_directions(day, "quiz_test")
    assert collection.activity_directions(day, "exit_ticket") == ["After the quiz, reflect on your method."]
    order = {"output_template_id": "worksheet", "lesson_collection": {"version": "old", "terms": ["row"]}}
    text = collection.reference(order)
    assert "quiz today" not in text and json.loads(text[text.index("{"):]) == {"terms": ["row"]}
    assert collection.reference(dict(order, source_only=True)) == ""
