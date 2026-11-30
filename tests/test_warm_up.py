"""A warm-up sheet for every day, and messages that add or drop sheets honestly (Phase 117)."""
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import day_shape, pacing_week, sheet_codes, sheet_counts, sheet_editor, week_materials
from src.lms_agents.tools.template_renderer import render_template, shape_brief
from tests.test_week_focus import FOCUS


def _day(day, topic, codes, lesson, kind="lesson", **extra):
    return {"day": day, "date": "2026-11-30", "title": f"Title {day}", "topic": topic, "standards": codes,
            "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": f"Students work the {topic} warm-up."},
                           {"phase": "Direct Instruction", "duration_minutes": 40, "description": "Model."}],
            "pacing_lesson": {"lesson_id": lesson, "kind": kind}, "work_orders": [], **extra}


WEEK = [_day("mon", "Common denominators", ["4.NF.3"], "L1", lesson_before={"topic": "Fractions on a line", "standards": ["3.NF.2"]}),
        _day("tue", "Unlike denominators", ["5.NF.1"], "L2"), _day("wed", "Unlike denominators", ["5.NF.1"], "L2"),
        _day("thu", "Module test", ["5.NF.1"], "L3", "assessment"), _day("fri", "Subtracting", ["5.NF.2"], "L4")]
COUNTS = {"warm_up": 4, "worksheet": 10, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8}


def _kinds(days):
    return [[o["output_template_id"] for o in d["work_orders"]] for d in days]


def _settle(days, include=("warm_up", "worksheet", "quiz_test")):
    return day_shape.settle_materials(deepcopy(days), list(include), COUNTS)


def test_a_warm_up_every_day_reviewing_the_lesson_before():
    settled = _settle(WEEK)
    assert _kinds(settled) == [["warm_up", "worksheet", "exit_ticket"], ["warm_up", "worksheet", "exit_ticket"],
                               ["warm_up", "exit_ticket"], ["warm_up", "quiz_test"], ["warm_up", "worksheet", "exit_ticket"]]
    warm = [d["work_orders"][0] for d in settled if d["work_orders"][0]["output_template_id"] == "warm_up"]
    assert [(o["question_count"], o["standards_ids"]) for o in warm] == [
        (4, ["3.NF.2"]), (4, ["4.NF.3"]), (4, ["5.NF.1"]), (4, ["5.NF.1"]), (4, ["5.NF.1"])]
    assert [d.get("warm_up_review", {}).get("topic") for d in settled] == [
        "Fractions on a line", "Common denominators", "Unlike denominators", "Unlike denominators", "Module test"]
    assert warm[0]["difficulty_distribution"] == {"easy": 2, "medium": 2, "hard": 0}
    assert all("warm_up" not in kinds for kinds in _kinds(_settle(WEEK, ("worksheet", "quiz_test"))))      # only when chosen


def test_a_first_day_with_no_lesson_before_never_reviews_its_own_new_skill():
    first = {k: v for k, v in WEEK[0].items() if k != "lesson_before"}
    day = _settle([first])[0]
    assert day["warm_up_review"] == {"topic": "Earlier skills students need before: Common denominators", "standards": []}
    assert day["work_orders"][0]["standards_ids"] == ["4.NF.3"]           # something to file it under


def test_the_lesson_before_the_week_comes_from_the_pacing_map():
    lessons = [{"id": "a", "title": "Lines", "target_standards": ["3.NF.2"], "periods": 1}, {"id": "b", "title": "Same", "target_standards": ["4.NF.3"], "periods": 2}]
    ref = {"lesson_id": "b", "date": "2026-11-30", "period_number": 1}
    assert pacing_week.lesson_before({"lessons": lessons}, {"mon": ref})["title"] == "Lines"
    assert pacing_week.lesson_before({"lessons": lessons}, {"mon": {**ref, "period_number": 2}})["title"] == "Same"
    assert pacing_week.lesson_before({"lessons": lessons}, {"mon": {**ref, "lesson_id": "a"}}) is None
    assert pacing_week.lesson_before({"lessons": lessons}, {}) is None
    words = pacing_week.lesson_before_words
    plain = pacing_week.lesson_before({"lessons": lessons}, {"mon": ref})
    assert words(plain, str.upper) == {"topic": "LINES", "standards": ["3.NF.2"]}
    drive = {**plain, "source": "google_drive"}
    # A Drive lesson's words need a class list to hide names; its standards never do.
    assert words(drive, str.upper, drive_text=True)["topic"] == "LINES"
    assert words(drive, str.upper) == {"topic": "The last lesson's skill", "standards": ["3.NF.2"]}
    assert words({**drive, "target_standards": []}, str.upper) is None and words(None, str.upper) is None


def test_the_sheet_is_built_from_what_it_reviews_and_the_plans_own_step():
    data = {"daily_plans": _settle(WEEK), "day_shape": {"counts": COUNTS}}
    for day, date in zip(data["daily_plans"], ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04")):
        day["date"] = date
    built = planning_crew._build_plan_work_orders("12345678-plan", data, "class", "teacher", "Mathematics", "5")
    warm = [b for b in built if b["template"] == "warm_up"]
    monday, tuesday = warm[0]["work_order"], warm[1]["work_order"]
    assert (monday["output_template_id"], monday["question_count"], monday["topic"]) == ("warm_up", 4, "Fractions on a line")
    assert tuesday["topic"] == "Common denominators" and tuesday["standards_ids"] == ["4.NF.3"]
    assert tuesday["lesson_step"] == "Students work the Unlike denominators warm-up." and tuesday["standards_origin"] == "matched"
    assert all(b["fresh"] for b in warm) and "lesson_step" not in built[1]["work_order"]


def test_the_planner_is_told_about_the_sheet_only_when_it_is_chosen():
    told = day_shape.prompt_section(50, by_lesson=True, counts=COUNTS, warm_up=True, lesson_before="Fractions on a line")
    assert "WARM-UP SHEET" in told and "4 questions" in told and "The first day's warm-up reviews: Fractions on a line." in told
    assert "WARM-UP SHEET" not in day_shape.prompt_section(50, by_lesson=True, counts=COUNTS)


def test_a_warm_up_prints_as_a_half_page_and_asks_for_nothing_long():
    questions = [{"question_number": i, "question_text": f"{i}/8 + 1/8 =", "answer": f"{i + 1}/8", "standard_code": "4.NF.3"} for i in range(1, 5)]
    content = {"title": "Adding Eighths Warm-Up", "questions": questions}
    html = render_template("warm_up", content, meta={"grade": "5", "subject": "Mathematics"})
    assert html.count("half-page ticket") == 2 and "Warm-up" in html and "Exit Ticket" not in html
    assert sheet_codes.one_ticket(html).count("half-page ticket") == 1                           # a coded copy is one student's
    assert "5/8" not in html and "5/8" in render_template("warm_up", content, answer_key=True, meta={"grade": "5"})
    brief = shape_brief("warm_up", 4, subject="ELA", grade="5", codes=["RL.5.1"])
    assert "WARM-UP SHAPE" in brief and "READING SHAPE" not in brief and "EVIDENCE SHAPE" not in shape_brief("warm_up", 4, subject="Science")


def test_the_editor_never_takes_more_questions_than_the_page_prints():
    def row(template, n):
        qs = [{"question_number": i, "question_text": f"q{i}", "answer": str(i)} for i in range(1, n + 1)]
        return {"assignment_id": "a", "status": "complete", "output_template_id": template, "content_json": {"title": "T", "questions": qs},
                "answer_key": {"answer_key": []}}

    assert [sheet_editor.editor_view(row(t, 3))["max_questions"] for t in ("exit_ticket", "warm_up", "worksheet")] == [5, 6, 40]
    edit = {"title": "T", "questions": [{"from": i, "question_text": f"q{i}", "answer": str(i)} for i in (1, 2, 3)]
            + [{"from": None, "question_text": f"n{i}", "answer": "x"} for i in range(3)]}
    with pytest.raises(sheet_editor.EditProblem, match="prints up to 5"):
        sheet_editor.apply_edit(row("exit_ticket", 3), edit)
    assert len(sheet_editor.apply_edit(row("warm_up", 3), edit)[0]["questions"]) == 6


# ---------------------------------------------------------------------------
# Sheets asked for by message
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("message, kinds", [
    ("make the warm-up a 4 question work sheet", {"warm_up", "worksheet"}), ("add a warm-up worksheet on Monday", {"warm_up"}),
    ("drop Friday's exit ticket", {"exit_ticket"}), ("give them a bell ringer", {"warm_up"}), ("student slides for Wednesday", {"student_slides"}),
    ("make it more hands-on", set()), ("a quiz instead of the exit slip", {"quiz_test", "exit_ticket"}), ("the contest", set()),
])
def test_the_kinds_of_sheet_a_message_names(message, kinds):
    assert week_materials.named(message) == kinds


def test_a_message_moves_only_the_sheets_and_days_it_names():
    week = _settle(WEEK, ("worksheet", "quiz_test"))
    clean = lambda raw, message, allowed=frozenset(): week_materials.clean_changes(raw, message, week, set(allowed))  # noqa: E731
    warm = {"day": "wed", "kind": "warm_up", "do": "add", "questions": 4}
    assert clean([warm], "add a warm-up with 4 questions on Wednesday", {"wed"}) == [{"day": "wed", "kind": "warm_up", "do": "add", "questions": 4}]
    assert clean([warm, {**warm, "day": "tue"}], "add a warm-up on Wednesday", {"wed"}) == [{"day": "wed", "kind": "warm_up", "do": "add"}]
    assert clean([{"day": "mon", "kind": "worksheet", "do": "count", "questions": 4}], "add a 4 question warm-up") == []      # not the sheet named
    assert clean([{"day": "mon", "kind": "exit_ticket", "do": "drop"}], "make the exit ticket harder") == []                   # no word for dropping
    assert clean([{"day": "mon", "kind": "exit_ticket", "do": "drop"}], "drop the exit ticket") == [{"day": "mon", "kind": "exit_ticket", "do": "drop"}]
    assert clean([{"day": "thu", "kind": "exit_ticket", "do": "drop"}], "drop the exit ticket") == []                           # Thursday has none
    assert clean([{"day": "mon", "kind": "worksheet", "do": "add"}], "add a worksheet") == []                                    # it has one
    assert clean([{"day": "mon", "kind": "warm_up", "do": "add", "questions": 40}], "a warm-up of 40 questions")[0]["questions"] == 6
    both = "a warm-up every day and no exit ticket on Wednesday"
    assert week_materials.days_meant(both, {"wed"}) == set() and week_materials.days_meant("a warm-up on Wednesday", {"wed"}) == {"wed"}
    assert [c["day"] for c in clean([{"day": d, "kind": "warm_up", "do": "add"} for d in ("mon", "tue", "wed")], both,
                                    week_materials.days_meant(both, {"wed"}))] == ["mon", "tue", "wed"]
    assert clean("junk", "add a warm-up") == [] and clean([{"day": "sat", "kind": "warm_up", "do": "add"}], "add a warm-up") == []


def test_what_was_asked_for_stays_through_every_later_settling():
    week = _settle(WEEK, ("worksheet", "quiz_test"))
    asked = week_materials.apply(week, [{"day": "wed", "kind": "warm_up", "do": "add", "questions": 5},
                                        {"day": "fri", "kind": "exit_ticket", "do": "drop"}])
    once = day_shape.settle_materials(asked, ["worksheet", "quiz_test"], COUNTS)
    twice = day_shape.settle_materials(deepcopy(once), ["worksheet", "quiz_test"], {**COUNTS, "worksheet": 8})
    for settled in (once, twice):
        assert _kinds(settled)[2] == ["warm_up", "exit_ticket"] and _kinds(settled)[4] == ["worksheet"]
        assert settled[2]["work_orders"][0]["question_count"] == 5
    assert twice[0]["work_orders"][0]["question_count"] == 8
    back = week_materials.apply(once, [{"day": "fri", "kind": "exit_ticket", "do": "add"}])
    assert _kinds(day_shape.settle_materials(back, ["worksheet", "quiz_test"], COUNTS))[4] == ["worksheet", "exit_ticket"]
    # A week whose only worksheets were dropped by message is not given one back.
    gone = week_materials.apply(_settle(WEEK[:1]), [{"day": "mon", "kind": "worksheet", "do": "drop"}])
    assert _kinds(day_shape.settle_materials(gone, ["warm_up", "worksheet", "quiz_test"], COUNTS)) == [["warm_up", "exit_ticket"]]


def test_code_says_what_changed():
    before = _settle(WEEK, ("worksheet", "quiz_test"))
    asked = week_materials.apply(before, [{"day": d, "kind": "warm_up", "do": "add"} for d in ("mon", "tue")] + [
        {"day": "fri", "kind": "exit_ticket", "do": "drop"}, {"day": "tue", "kind": "worksheet", "do": "count", "questions": 8}])
    after = day_shape.settle_materials(asked, ["worksheet", "quiz_test"], COUNTS)
    assert week_materials.described(before, after) == (
        "Added a warm-up with 4 questions on Monday and Tuesday. Took the exit ticket off Friday. "
        "Tuesday: worksheet with 8 questions now.")
    assert week_materials.described(before, before) == ""


class _Says:
    """Stands in for the model: answers with what it is given and keeps the prompt it was sent."""

    def __init__(self, answer):
        self.answer, self.prompts = answer, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.answer))], stop_reason="end_turn")


@pytest.fixture()
def preview():
    from uuid import uuid4
    from psycopg2.extras import Json
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("warm-up")
    class_id, plan_id = _new_class(teacher), str(uuid4())
    days = _settle(WEEK, ("worksheet", "quiz_test"))
    data = {"daily_plans": days, "grade_level": "5", "subject": "Mathematics", "revision": 0, "focus": {"standards": [], "note": ""},
            "day_shape": {"period": 50, "include": ["worksheet", "quiz_test"], "by_lesson": True, "counts": COUNTS}}
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', '2026-11-30', 'suggested', %s)""", plan_id, class_id, teacher["teacher_id"], Json(data))
    return plan_id, teacher["teacher_id"], _sql


def _say(preview, message, answer):
    from src.lms_agents.tools.plan_reviser import revise_preview
    model = _Says(answer)
    return revise_preview(preview[0], preview[1], message, client=model), model


def test_a_warm_up_asked_for_in_the_preview_is_really_there(preview):
    out, model = _say(preview, "Add a 4 question warm-up worksheet on Monday", {
        "reply": "", "materials": [{"day": "mon", "kind": "warm_up", "do": "add", "questions": 4}], "days": []})
    monday = out["daily_plans"][0]
    assert [o["output_template_id"] for o in monday["work_orders"]] == ["warm_up", "worksheet", "exit_ticket"]
    assert [o["question_count"] for o in monday["work_orders"]] == [4, 10, 4] and out["changed_days"] == ["mon"]
    assert out["reply"] == "Added a warm-up with 4 questions on Monday." and "warm_up" in model.prompts[0]


def test_lulia_never_says_a_sheet_changed_when_it_did_not(preview):
    # The model claims a sheet and lists one in a day; only code decides, and only code reports.
    out, _ = _say(preview, "Add a warm-up on Monday", {
        "reply": "I added a 4-question warm-up to Monday.", "materials": [],
        "days": [{"day": "mon", "title": "Title mon", "topic": "Common denominators", "work_orders": [
            {"output_template_id": "worksheet", "question_count": 4}]}]})
    assert out["applied"] is False and "warm-up" not in out["reply"] and out["reply"].endswith("The sheets stay as they were.")
    assert [o["question_count"] for o in out["daily_plans"][0]["work_orders"]] == [10, 4]


def test_every_day_is_every_day_even_beside_a_named_one(preview):
    out, model = _say(preview, "Add a 3 question warm-up every day and drop Wednesday's exit ticket", {"reply": "", "days": [], "materials": [
        {"day": d, "kind": "warm_up", "do": "add", "questions": 3} for d in ("mon", "tue", "wed", "thu", "fri")]
        + [{"day": "wed", "kind": "exit_ticket", "do": "drop"}]})
    assert out["reply"] == ("Added a warm-up with 3 questions on Monday, Tuesday, Wednesday, Thursday and Friday. "
                            "Took the exit ticket off Wednesday.")
    assert "Change the lessons of only these days: Wednesday." in model.prompts[0]
    asked, _ = _say(preview, "Why is there no quiz on Monday?", {"reply": "It is not a test day.", "materials": [], "days": []})
    assert asked["reply"] == "It is not a test day." and asked["applied"] is False


def test_a_day_changed_by_message_keeps_all_of_its_sheets(preview):
    _say(preview, "Add student slides and a warm-up on Monday", {"reply": "", "days": [], "materials": [
        {"day": "mon", "kind": "student_slides", "do": "add"}, {"day": "mon", "kind": "warm_up", "do": "add"}]})
    out, _ = _say(preview, "Make Monday more hands-on", {"reply": "Monday now uses strips.", "materials": [], "days": [
        {"day": "mon", "title": "Strips", "topic": "Common denominators", "procedures": [
            {"phase": "Warm-up", "duration_minutes": 10, "description": "Review."},
            {"phase": "Build", "duration_minutes": 40, "description": "Fold strips."}]}]})
    assert [o["output_template_id"] for o in out["daily_plans"][0]["work_orders"]] == ["warm_up", "worksheet", "student_slides", "exit_ticket"]
    assert out["reply"] == "Monday now uses strips."


def test_the_class_keeps_what_next_week_makes_for_it():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth, _new_class, _register
    teacher = _register("warm-up-settings")
    client, class_id = TestClient(app, headers=_auth(teacher)), _new_class(teacher)
    saved = client.put("/api/v1/next-week/class-settings", json={
        "class_id": class_id, "materials": ["warm_up", "worksheet", "quiz_test"], "question_counts": {"warm_up": 5}}).json()
    assert saved["materials"] == ["warm_up", "worksheet", "quiz_test"] and saved["question_counts"]["warm_up"] == 5
    assert client.get("/api/v1/next-week/focus", params={"class_id": class_id}).json()["class_settings"]["materials"] == saved["materials"]
    assert client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "materials": ["video"]}).status_code == 422
    assert sheet_counts.choices("5", "Mathematics")["warm_up"] == [2, 3, 4, 5, 6] and FOCUS
