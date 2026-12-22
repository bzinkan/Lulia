"""One story for a science week (Phase 176).

Brian, 2026-12-06, after the week's figures (Phase 175): "Yes, start item 3". A hand-built Cells & Tissues week read as
one story: Monday Observe, Tuesday Compare, Wednesday Test & revise, each day's question the title of its materials.
Covered here: what code keeps of the planner's step and question, a test day, a change by message, the day's work
orders, the writer's and the checker's lines, the title on every material and the line over it, a change by message
to a sheet, the teacher guide and its board, the Calendar and a sheet made on Create for a planned day.

No model, no database, no network.
Run: docker compose exec api pytest tests/test_week_story.py -v
"""
from __future__ import annotations

import json
from copy import deepcopy
from datetime import date

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import day_shape, plan_reviser
from src.lms_agents.tools import week_story as ws
from src.lms_agents.tools.template_renderer import render_template

OBSERVE = {"step": "Observe", "question": "Where does one cell end?"}
COMPARE = {"step": "Compare", "question": "How are the two tissues alike?"}


def _q(n, text, answer="the thin edge"):
    return {"question_number": n, "question_text": text, "answer": answer, "difficulty": "easy", "standard_code": "MS-LS1-2"}


def _sheet(story=None, title="Cells up close"):
    content = {"title": title, "instructions": "Look closely.",
               "questions": [_q(1, "What does a cell's edge look like?"), _q(2, "Name one part inside a cell.", "nucleus")]}
    if story:
        content[ws.FIELD] = dict(story)
        content["title"] = story["question"]
    return content


# ---------------------------------------------------------------------------
# 1. What code keeps of the planner's words
# ---------------------------------------------------------------------------
def test_a_step_is_one_of_the_list_and_old_5e_names_are_read_as_ours():
    assert ws.step("observe") == "Observe" and ws.step(" Test and revise. ") == "Test & revise"
    assert ws.step("Explore") == "Observe" and ws.step("Elaborate") == "Apply" and ws.step("evaluate") == ws.TEST_STEP
    assert ws.step("Dance") == "" and ws.step(None) == ""


def test_a_question_is_short_a_real_question_and_names_no_code_or_student():
    assert ws.question('  "where does one cell end"  ') == "Where does one cell end?"
    assert ws.question("How do cells build tissues.") == "How do cells build tissues?"
    for bad in ("Cells?", "What does MS-LS1-2 ask of us?", "What did STUDENT_3 see under the lens?",
                "Why? How?", "What " + "very " * 14 + "small things make up a cell?", "", None, "<b>What is it?</b>x?"):
        assert ws.question(bad) == "", bad
    assert ws.question("What is inside the <cell> wall?") == "What is inside the cell wall?"


def _day(name, story=None, quiz=False, kind=None, **raw):
    day = {"day": name, "title": f"{name} lesson", "topic": "cells", "procedures": [],
           "work_orders": [{"output_template_id": "quiz_test" if quiz else "worksheet"}], **raw}
    if story:
        day["story"] = story
    if kind:
        day["pacing_lesson"] = {"kind": kind}
    return day


def test_each_science_day_keeps_its_step_and_question_and_the_loose_keys_go():
    days = ws.settle([_day("mon", step="explore", question="where does one cell end"),
                      _day("tue", story={"step": "Compare", "question": "How are the two tissues alike?"}),
                      _day("wed", step="Wonder", question="Cells?")], "Science")
    assert days[0]["story"] == OBSERVE and "step" not in days[0] and "question" not in days[0]
    assert days[1]["story"] == COMPARE
    assert "story" not in days[2] and "step" not in days[2]        # no question worth printing, no story
    assert ws.settle([_day("mon", step="Observe", question="Where does one cell end?")], "Mathematics")[0].get("story") is None


def test_a_test_day_is_always_show_what_you_know():
    quiz = ws.settle([_day("fri", quiz=True, step="Observe", question="What do cells and tissues have to do with us?")], "Science")[0]
    assert quiz["story"]["step"] == ws.TEST_STEP
    paced = ws.settle([_day("thu", kind="assessment", step="Compare", question="What do we know about cells now?")], "Science")[0]
    assert paced["story"]["step"] == ws.TEST_STEP


def test_the_planner_is_told_the_steps_only_for_science():
    told = ws.prompt_section("Science")
    assert "THE WEEK'S STORY" in told and '"step": "Observe", "question": "Where does one cell end?"' in told
    assert all(name in told for name in ws.STEPS) and "names no standard code" in told
    assert ws.prompt_section("Mathematics") == "" and ws.prompt_section("ELA") == ""
    source = open(planning_crew.__file__, encoding="utf-8").read()
    assert "week_story.prompt_section(subject)" in source and "week_story.settle(plan_data[\"daily_plans\"], subject)" in source


# ---------------------------------------------------------------------------
# 2. A change by message
# ---------------------------------------------------------------------------
def _week():
    return [{"day": "mon", "title": "Cells up close", "topic": "cells", "standards": [], "story": dict(OBSERVE),
             "procedures": [{"phase": "Direct Instruction", "duration_minutes": 40, "description": "Model it."}],
             "work_orders": []},
            {"day": "tue", "title": "Tissues", "topic": "tissues", "standards": [], "story": dict(COMPARE),
             "procedures": [{"phase": "Direct Instruction", "duration_minutes": 40, "description": "Model it."}],
             "work_orders": []}]


def test_the_reviser_sees_each_day_s_step_and_question():
    view = plan_reviser._model_view(_week())
    assert view[0]["step"] == "Observe" and view[0]["question"] == "Where does one cell end?"
    _, user = plan_reviser._prompts({"grade_level": "6", "subject": "Science"}, view, "make Tuesday a lab", {"tue"}, {}, "")
    assert '"question": "the question this day' in user
    _, plain = plan_reviser._prompts({"grade_level": "6", "subject": "Science"}, plan_reviser._model_view(
        [{k: v for k, v in d.items() if k != "story"} for d in _week()]), "make Tuesday a lab", {"tue"}, {}, "")
    assert '"question"' not in plain


def test_a_changed_lesson_takes_its_new_question_or_loses_the_old_one():
    days = _week()
    new_q, _ = plan_reviser.apply_changes(days, [{"day": "tue", "title": "Tissues in a lab", "topic": "tissue lab",
                                                  "question": "What can a lab show us about tissues?"}], {}, {"tue"})
    assert new_q[1]["story"] == {"step": "Compare", "question": "What can a lab show us about tissues?"}
    assert new_q[0]["story"] == OBSERVE                       # a day nobody changed keeps its story
    dropped, _ = plan_reviser.apply_changes(days, [{"day": "tue", "title": "Organs", "topic": "organs"}], {}, {"tue"})
    assert "story" not in dropped[1]                          # the old question was about the old lesson
    same, changed = plan_reviser.apply_changes(days, [{"day": "tue", "title": "Tissues", "topic": "tissues",
                                                       "procedures": [{"phase": "Direct Instruction", "duration_minutes": 40,
                                                                       "description": "Model it with a lab."}]}], {}, {"tue"})
    assert changed == ["tue"] and same[1]["story"] == COMPARE


# ---------------------------------------------------------------------------
# 3. The day's materials carry it
# ---------------------------------------------------------------------------
def test_each_lesson_sheet_of_a_day_carries_its_story_and_the_warm_up_keeps_its_own():
    def day(name, topic, story):
        return {"day": name, "date": "2026-12-07", "title": topic.title(), "topic": topic, "standards": ["MS-LS1-1"],
                "procedures": [{"phase": "Direct Instruction", "duration_minutes": 30, "description": "Model it."}],
                "work_orders": [], "story": story}
    days = day_shape.settle_materials([day("mon", "cells", OBSERVE), day("tue", "tissues", COMPARE)],
                                      ["warm_up", "worksheet", "exit_ticket", "teacher_guide"],
                                      {"warm_up": 4, "worksheet": 8, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8})
    built = planning_crew._build_plan_work_orders("12345678-plan", {"daily_plans": days}, "class", "teacher", "Science", "6")
    by = {(b["day"], b["template"]): b["work_order"].get(ws.FIELD) for b in built}
    assert by[("mon", "worksheet")] == {**OBSERVE, "day": "mon"} and by[("tue", "worksheet")] == {**COMPARE, "day": "tue"}
    assert by[("mon", "teacher_guide")] == {**OBSERVE, "day": "mon"}
    assert all(story is None for (_, template), story in by.items() if template == "warm_up")


def test_the_writer_is_told_the_question_and_the_sheet_takes_it_as_its_title():
    order = {"topic": "tissues", ws.FIELD: {**COMPARE, "day": "tue"}}
    told = ws.writer_block(order)
    assert 'TODAY\'S QUESTION: "How are the two tissues alike?"' in told and "Tuesday · Compare" in told
    assert "find what is alike and what is different" in told and "the Topic decides" in told
    assert ws.writer_block({"topic": "tissues"}) == ""
    content = ws.attach({"title": "A title the writer chose", "questions": []}, order)
    assert content["title"] == "How are the two tissues alike?" and content[ws.FIELD]["day"] == "tue"
    assert ws.attach({"title": "Kept"}, {}) == {"title": "Kept"}


def test_a_change_keeps_the_question_unless_the_teacher_retitled_the_sheet():
    sheet = _sheet({**COMPARE, "day": "tue"})
    revised = ws.carry(sheet, {"title": "Tissue practice", "questions": []})
    assert revised["title"] == COMPARE["question"] and revised[ws.FIELD]["step"] == "Compare"
    retitled = ws.carry({**sheet, "title": "My own title"}, {"title": "My own title", "questions": []})
    assert retitled["title"] == "My own title" and retitled[ws.FIELD]["question"] == COMPARE["question"]
    assert ws.FIELD not in ws.carry({}, {"questions": [], ws.FIELD: COMPARE})
    assert "Keep it as the title" in ws.refine_block(sheet) and ws.refine_block({"questions": []}) == ""


def test_a_refine_keeps_the_day_s_question_as_the_title(monkeypatch):
    from src.lms_agents.tools import assignment_refiner as refiner
    from tests.test_chat_first_phase1 import TEACHER_ID, ScriptedClaude, _FakeConn, _all_ok, _inserted, _row

    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    content = _sheet({**OBSERVE, "day": "mon"})
    content["scaffolds"] = {}
    changed = deepcopy(content)
    changed.pop(ws.FIELD)
    changed["title"] = "Cell Edges Practice"
    changed["questions"][1]["question_text"] = "Name the part that holds a cell's genes."
    fake = ScriptedClaude([changed], [_all_ok([changed["questions"][1]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    row = _row(content, standards_ids=["MS-LS1-1"], pack_id="g68_science")
    row["work_order"].update({"topic": "cells", "grade_level": "6", "subject": "Science"})
    out = refiner.refine_assignment(row, TEACHER_ID, "make question 2 about genes", client=object())
    assert out["applied"] is True
    assert "TODAY'S QUESTION" in fake.edit_calls()[0]["user"]
    _, _, stored, _, _ = _inserted(sink)
    assert stored["title"] == OBSERVE["question"] and stored[ws.FIELD]["step"] == "Observe"


def test_an_accommodation_copy_keeps_the_story():
    source = open(crew.__file__, encoding="utf-8").read()
    assert "modified = week_story.carry(content_output, modified)" in source
    assert source.count("week_story.attach(") == 2


# ---------------------------------------------------------------------------
# 4. The checker
# ---------------------------------------------------------------------------
def test_the_checker_knows_the_title_is_the_day_s_question(monkeypatch):
    seen = []

    def call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen.append(f"{system}\n{user}")
        return json.dumps({"defects": []})
    monkeypatch.setattr(crew, "_call_claude", call)
    order = {"teacher_id": "", "subject": "Science", "grade_level": "6", "topic": "cells", "output_template_id": "worksheet",
             "question_count": 2}
    content = _sheet({**OBSERVE, "day": "mon"})
    crew.run_qa_agent(None, order, {"standards": []}, content, {"answer_key": []})
    assert '"todays_question"' in seen[-1] and "never report it as unanswered or as off topic" in seen[-1]
    assert crew.printed_view(content, None, "worksheet")["todays_question"] == OBSERVE
    assert "todays_question" not in crew.printed_view(_sheet(), None, "worksheet")


# ---------------------------------------------------------------------------
# 5. Where it prints
# ---------------------------------------------------------------------------
def test_a_sheet_prints_the_question_as_its_title_under_the_day_and_step():
    workbook = render_template("worksheet", _sheet({**COMPARE, "day": "tue"}), meta={"grade": "6", "subject": "Science"})
    assert '<div class="lk-step">Tuesday · Compare</div><h1>How are the two tissues alike?' in workbook
    field = render_template("worksheet", _sheet({**COMPARE, "day": "tue"}), meta={"grade": "8", "subject": "Science"})
    assert "Grade 8 · Science · Tuesday · Compare" in field and "lk-step" not in field.split("</style>")[-1]
    classic = render_template("worksheet", _sheet({**COMPARE, "day": "tue"}))
    assert "Lulia Lesson Lab · Worksheet · Tuesday · Compare" in classic and "How are the two tissues alike?" in classic
    quiz = render_template("quiz_test", _sheet({**COMPARE, "day": "tue"}), meta={"grade": "6", "subject": "Science"})
    assert "Tuesday · Compare" in quiz
    plain = render_template("worksheet", _sheet(), meta={"grade": "6", "subject": "Science"})
    assert 'class="lk-step"' not in plain and "Cells up close" in plain


def test_a_half_page_prints_the_question_as_its_title_with_no_extra_line():
    ticket = render_template("exit_ticket", _sheet({**COMPARE, "day": "tue"}), meta={"grade": "6", "subject": "Science"})
    assert "How are the two tissues alike?" in ticket and 'class="lk-step"' not in ticket


def test_the_guide_names_today_s_question_and_the_board_shows_it():
    from src.lms_agents.tools import teacher_guide_pages as pages
    from tests.test_teacher_guide import _content
    content = ws.attach(_content(), {ws.FIELD: {**OBSERVE, "day": "mon"}})
    assert content["title"] == OBSERVE["question"]
    slides = pages.board_slides(content)
    asked = [s for s in slides if s["step"] == "question"]
    assert len(asked) == 1 and "Where does one cell end?" in asked[0]["html"] and "Monday · Observe" in asked[0]["html"]
    html = pages.render_guide(content, {"grade_level": "6", "subject": "Science"})
    assert "Today’s question" in html and "Monday · Observe" in html
    assert "Today’s question" not in pages.render_guide(_content(), {"grade_level": "5", "subject": "Mathematics"})
    asks_it = ws.attach(_content(hook="Where does one cell end?"), {ws.FIELD: {**OBSERVE, "day": "mon"}})
    assert not [s for s in pages.board_slides(asks_it) if s["step"] == "question"]      # the opening already asks it
    assert ws.same_question("Today: where does ONE cell end?!", OBSERVE["question"]) and not ws.same_question("Cells", "Why?")
    told = ws.guide_block({ws.FIELD: {**OBSERVE, "day": "mon"}})
    assert "Pose it as direct instruction opens" in told and "look closely" in told and ws.guide_block({}) == ""


def test_the_calendar_and_a_sheet_made_on_create_for_the_day_carry_it(monkeypatch):
    from src.lms_agents.routers import teacher_calendar
    from src.lms_agents.tools import roster_privacy, today_lesson

    lesson = teacher_calendar._lesson_from_day({"title": "Cells", "story": dict(OBSERVE)}, "p1", "approved")
    assert lesson["story"] == OBSERVE
    assert "story" not in teacher_calendar._lesson_from_day({"title": "Cells"}, "p1", "approved")

    found = {"source": "plan", "date": "2026-12-08", "plan": {"plan_id": "p1", "story": dict(COMPARE)}}

    class Lessons:
        def __init__(self, *args):
            pass

        def on(self, day):
            return found

    monkeypatch.setattr(today_lesson, "_Lessons", Lessons)
    monkeypatch.setattr(today_lesson, "shown", lambda f: {"title": "Tissues"})
    monkeypatch.setattr(today_lesson, "_for_model", lambda f, roster: {"topic": "tissues", "objective": "", "codes": [],
                                                                      "textbook": None})
    monkeypatch.setattr(today_lesson, "day_figures", lambda *args: [])
    monkeypatch.setattr(roster_privacy, "load_roster", lambda cur, teacher_id: None)
    made = today_lesson.for_create(None, "t", "c", date(2026, 12, 8))
    assert made["story"] == {**COMPARE, "day": "tue"}
    found["source"] = "pacing"
    assert "story" not in today_lesson.for_create(None, "t", "c", date(2026, 12, 8))
