"""Lulia's own sheets in place of the textbook's pieces (Phase 127)."""
import json
from copy import deepcopy

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.routers.assignments import build_revision_work_order
from src.lms_agents.tools import class_textbook as ct
from src.lms_agents.tools import day_shape, pacing_week, plan_reviser, sheet_counts, textbook_match, textbook_sheets, week_materials
from tests.test_class_textbook import PIECES, _row

TITLE = "Represent Fraction Sums and Differences"
ALL = PIECES + [
    {"group": "Independent Activities", "title": f"Reteach: {TITLE} - Learn the Math and Do the Math", "component": "Differentiation: Reteach"},
    {"group": "Independent Activities", "title": f"Challenge: {TITLE}", "component": "Differentiation: Challenge"},
    {"group": "Answer Keys", "title": f"Fluency: {TITLE} - Answer Key", "component": "Differentiation: Fluency"},
]
OWN = ["warm_up", "worksheet", "challenge", "exit_ticket"]
COUNTS = sheet_counts.clean_counts(None, "6", "Mathematics")


def test_retired_reteach_is_ignored_in_textbook_matches_and_existing_plans():
    assert "reteach" not in textbook_sheets.kinds_for(ALL)
    assert textbook_sheets.of_lesson({"hmh_own": ["reteach", "challenge"]}) == ["challenge"]
    assert "reteach" not in COUNTS
    older = _week(hmh_own=["reteach", "challenge"])
    older[0]["work_orders"] = [{"output_template_id": "reteach"}, {"output_template_id": "challenge"}]
    active = week_materials.without_retired_orders(older)
    assert _kinds(active)[0] == ["challenge"]
    assert _kinds(older)[0] == ["reteach", "challenge"]
    assert "reteach" not in week_materials.named("add a reteach worksheet on Monday")


def test_a_prepared_legacy_plan_reuses_its_original_assignments():
    from src.lms_agents.crews.assignment_crew import create_pending_assignment
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("old-reteach-retry")
    teacher_id, class_id = teacher["teacher_id"], _new_class(teacher)
    data = {
        "grade_level": "6",
        "subject": "Mathematics",
        "day_shape": {"counts": {"reteach": 8, "worksheet": 10}, "level": "easier"},
        "daily_plans": [{
            "day": "mon", "date": "2026-12-07", "topic": TITLE,
            "pacing_lesson": {"hmh_own": ["reteach"]},
            "work_orders": [{"output_template_id": "reteach"}, {"output_template_id": "worksheet"}],
        }],
    }
    plan_id, = _sql(
        """INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data)
           VALUES (%s, %s, 'week', '2026-12-07', 'generating', %s) RETURNING plan_id::text""",
        class_id, teacher_id, json.dumps(data),
    )[0]
    built = planning_crew._build_plan_work_orders(plan_id, data, class_id, teacher_id, "Mathematics", "6")
    # An order prepared before retirement used the old count, job and textbook origin.
    legacy, ordinary = built
    legacy["work_order"].pop("level", None)
    legacy["work_order"].update(
        question_count=8, difficulty_distribution={"easy": 6, "medium": 2, "hard": 0},
        sheet_job="reteach", own_of_textbook=True,
    )
    entries = []
    for material in (legacy, ordinary):
        aid = create_pending_assignment(material["work_order"], assigned_date="2026-12-07")
        entries.append({"assignment_id": aid, "day": "mon", "template": material["template"], "source": "generate"})
    progress = {"materials": entries, "build_sig": planning_crew.build_signature(built)}
    _sql("UPDATE lesson_plans SET plan_data = plan_data || %s::jsonb WHERE plan_id = %s",
         json.dumps({"generation_progress": progress}), plan_id)

    retry = planning_crew.prepare_plan_materials(plan_id)
    assert [material["assignment_id"] for material in retry["materials"]] == [entry["assignment_id"] for entry in entries]
    assert _sql("SELECT COUNT(*) FROM assignments WHERE plan_id = %s", plan_id) == [(2,)]


def test_old_preview_edits_and_undo_omit_retired_orders():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("old-reteach-preview")
    teacher_id, class_id = teacher["teacher_id"], _new_class(teacher)
    days = [{"day": "mon", "topic": TITLE, "work_orders": [
        {"output_template_id": "reteach", "question_count": 6},
        {"output_template_id": "worksheet", "question_count": 10},
    ]}]
    data = {"day_shape": {"by_lesson": True}, "daily_plans": days, "undo": [days, days]}
    plan_id, = _sql(
        """INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data)
           VALUES (%s, %s, 'week', '2026-12-07', 'suggested', %s) RETURNING plan_id::text""",
        class_id, teacher_id, json.dumps(data),
    )[0]

    client = TestClient(app, headers=_auth(teacher))
    for route in ("next-week", "plans"):
        response = client.get(f"/api/v1/{route}/{plan_id}")
        assert response.status_code == 200
        assert _kinds(response.json()["plan_data"]["daily_plans"]) == [["worksheet"]]

    restored = plan_reviser.undo_preview(plan_id, teacher_id)
    assert _kinds(restored["daily_plans"]) == [["worksheet"]]
    updated = plan_reviser.set_question_counts(plan_id, teacher_id, {"worksheet": 12})
    assert _kinds(updated["daily_plans"]) == [["worksheet"]]
    undone = plan_reviser.undo_preview(plan_id, teacher_id)
    assert _kinds(undone["daily_plans"]) == [["worksheet"]]
    assert undone["daily_plans"][0]["work_orders"][0]["question_count"] == 12


def _units():
    return [{"name": "Module 6: Understand +,- fractions", "lessons": [
        {"title": "L1 · Fraction sums", "target_standards": []}, {"title": "L2 · Different sizes", "target_standards": []}]}]


def _pages():
    return [{"unit_number": 6, "lesson_number": 1, "first_page": 129, "last_page": 132},
            {"unit_number": 6, "lesson_number": 2, "first_page": 133, "last_page": 136}]


def _week(**first):
    lesson = {"lesson_id": "L1", "kind": "lesson", "hmh_own": list(OWN), "textbook": {"label": "Lesson 1"}}
    phases = [{"phase": "Warm-up", "duration_minutes": 10, "description": "Students do the warm-up."},
              {"phase": "Independent Practice", "duration_minutes": 40, "description": "Students use the worksheet."}]
    return [
        {"day": "mon", "date": "2026-12-07", "topic": TITLE, "objective": "I can add fractions.", "standards": ["5.NF.1"],
         "procedures": phases, "pacing_lesson": {**lesson, **first}, "work_orders": []},
        {"day": "tue", "date": "2026-12-08", "topic": TITLE, "objective": "I can add fractions.", "standards": ["5.NF.1"],
         "procedures": phases, "pacing_lesson": {**lesson, **first}, "work_orders": []},
        {"day": "wed", "date": "2026-12-09", "topic": "Test", "standards": ["5.NF.1"], "procedures": phases,
         "pacing_lesson": {**lesson, "lesson_id": "L3", "kind": "assessment"}, "work_orders": []},
    ]


def _kinds(days):
    return [[o["output_template_id"] for o in d["work_orders"]] for d in days]


# ---------------------------------------------------------------------------
# What HMH lists decides what Lulia makes
# ---------------------------------------------------------------------------
def test_each_piece_hmh_lists_calls_for_a_sheet_and_the_teachers_pieces_for_none():
    assert textbook_sheets.kinds_for(ALL) == OWN                 # the fluency answer key is the teacher's, so no fluency sheet
    assert textbook_sheets.kinds_for(PIECES) == ["warm_up", "worksheet", "exit_ticket"]
    assert textbook_sheets.kinds_for([], True) == ["worksheet"] and textbook_sheets.kinds_for(None) == []
    assert textbook_sheets.kinds_for(["junk", {"component": "Are You Ready?"}, {"component": "Teacher eBook"}]) == []
    assert textbook_sheets.kinds_for([{"component": "Differentiation: Fluency", "group": "Independent Activities"}]) == ["fluency"]


def test_the_choice_puts_the_sheets_on_the_lesson_and_takes_hmhs_pieces_off():
    units, rows = _units(), [{**_row(6, 1, TITLE, read=True, target=["5.NF.2"], i_can="I can add fractions."), "pieces": ALL}]
    ct.enrich_units(units, rows, _pages(), "lulia")
    first, second = units[0]["lessons"]
    assert first["hmh_own"] == OWN and first["hmh_pieces"] == [] and first["book_pages"] == "129–132"
    assert second["hmh_own"] == ["worksheet"]                    # known only from the student book's contents
    assert first["target_standards"] and first["i_can"]          # what HMH says the lesson is about still comes
    assert pacing_week.textbook_lines(first) == [] and day_shape.hmh_covers(first) == set()
    ct.enrich_units(units, rows, _pages(), "print")              # and back
    first, second = units[0]["lessons"]
    assert "hmh_own" not in first and "hmh_own" not in second and first["hmh_pieces"]
    assert day_shape.hmh_covers(first) == {"worksheet", "exit_ticket"}


def test_print_online_and_both_are_unchanged():
    for use in ("print", "online", "both"):
        units = _units()
        ct.enrich_units(units, [{**_row(6, 1, TITLE, read=True), "pieces": ALL}], _pages(), use)
        assert all("hmh_own" not in lesson for lesson in units[0]["lessons"])
        assert units[0]["lessons"][0]["hmh_pieces"] == ct.pieces_for(ALL, use)


def test_a_lesson_of_two_hmh_lessons_has_each_days_own_sheets():
    part = {"title": "A", "label": "Lesson 1", "unit": "M6", "hmh_url": None, "i_can": None, "book_pages": None, "hmh_pieces": []}
    parts = [{**part, "hmh_own": ["warm_up", "worksheet"]}, {**part, "title": "B", "label": "Lesson 2", "hmh_own": ["worksheet", "challenge"]}]
    assert textbook_match.merged(parts)["hmh_own"] == ["warm_up", "worksheet", "challenge"]
    ref = {"period_number": 2, "estimated_periods": 2, "textbook": {"label": "Lesson 1 + Lesson 2", "parts": parts}}
    pacing_week._textbook_day(ref)
    assert ref["hmh_own"] == ["worksheet", "challenge"] and ref["textbook"]["label"] == "Lesson 2"
    older = textbook_match.merged([part])                        # parts kept before this choice existed
    assert older["hmh_own"] == []


# ---------------------------------------------------------------------------
# The week's sheets
# ---------------------------------------------------------------------------
def test_the_weeks_sheets_follow_hmhs_list_whatever_pack_setup_ticks():
    settled = day_shape.settle_materials(_week(), ["student_slides"], COUNTS)
    assert _kinds(settled) == [["warm_up", "worksheet", "challenge", "student_slides", "exit_ticket"],
                               ["warm_up", "exit_ticket"],        # the lesson's second day shares its sheets
                               []]                                # a test day has no sheets of the textbook's
    counts = {o["output_template_id"]: o["question_count"] for o in settled[0]["work_orders"]}
    assert counts == {"warm_up": 4, "worksheet": 10, "challenge": 4, "student_slides": 8, "exit_ticket": 4}
    assert all("hmh_covers" not in d for d in settled)
    again = day_shape.settle_materials(settled, ["student_slides"], COUNTS)
    assert _kinds(again) == _kinds(settled)                       # settling twice adds nothing


def test_a_class_that_uses_hmhs_own_gets_no_such_sheet():
    settled = day_shape.settle_materials(_week(hmh_own=[]), ["worksheet", "quiz_test"], COUNTS)
    assert _kinds(settled)[0] == ["worksheet", "exit_ticket"]
    covered = day_shape.settle_materials(_week(hmh_own=[], book_pages="1–2"), ["worksheet"], COUNTS)
    assert _kinds(covered)[0] == [] and covered[0]["hmh_covers"] == ["worksheet"]


def test_a_second_hmh_lesson_in_one_calendar_lesson_gets_its_sheets_too():
    week = _week()[:2]
    week[1]["pacing_lesson"]["textbook"] = {"label": "Lesson 2"}
    assert _kinds(day_shape.settle_materials(week, ["worksheet"], COUNTS))[1] == ["warm_up", "worksheet", "challenge", "exit_ticket"]


def test_a_teacher_can_drop_one_and_it_stays_dropped():
    days = day_shape.settle_materials(_week(), ["worksheet"], COUNTS)
    changes = week_materials.clean_changes([{"day": "mon", "kind": "challenge", "do": "drop"}], "take the challenge sheet off Monday", days, {"mon"})
    dropped = day_shape.settle_materials(week_materials.apply(days, changes), ["worksheet"], COUNTS)
    assert "challenge" not in _kinds(dropped)[0] and "worksheet" in _kinds(dropped)[0]
    assert week_materials.described(days, dropped) == "Took the challenge sheet off Monday."


@pytest.mark.parametrize("message, kinds", [
    ("add a reteach sheet on Tuesday", set()), ("add a reteach on Tuesday", set()), ("a re-teach worksheet", {"worksheet"}),
    ("do a reteach of fractions", set()), ("make Wednesday more of a challenge", set()), ("add a challenge worksheet", {"challenge"}),
    ("add an enrichment page", {"challenge"}), ("a fluency page for Friday", {"fluency"}), ("add a worksheet", {"worksheet"}),
])
def test_the_words_a_teacher_uses(message, kinds):
    assert week_materials.named(message) == kinds


def test_any_class_can_ask_for_one_by_message():
    days = [{"day": "mon", "topic": "Sums", "standards": ["5.NF.1"], "work_orders": []}]
    changes = week_materials.clean_changes([{"day": "mon", "kind": "challenge", "do": "add", "questions": 40}],
                                           "add a challenge sheet with 40 questions on Monday", days, {"mon"})
    out = day_shape.settle_materials(week_materials.apply(days, changes), ["quiz_test"], COUNTS)
    order = next(o for o in out[0]["work_orders"] if o["output_template_id"] == "challenge")
    assert order["question_count"] == 8                          # held to what a sheet of its kind prints
    assert "challenge (" in plan_reviser._prompts({"daily_plans": []}, [], "x", set(), {"standards": []}, "")[1]


# ---------------------------------------------------------------------------
# What the planner and the writer are told
# ---------------------------------------------------------------------------
def test_the_planner_is_told_lulias_sheets_and_nothing_of_the_publishers():
    ref = {"date": "2026-12-07", "title": "L1", "objective": "L1", "kind": "lesson", "period_number": 1, "estimated_periods": 1,
           "book_pages": "129–132", "hmh_own": list(OWN), "textbook": {"title": TITLE}, "i_can": "I can add."}
    day = pacing_week.pacing_model_days({"mon": ref}, lambda t: t)["mon"]
    assert "from_textbook" not in day and len(day["lulia_sheets"]) == 4 and day["lulia_sheets"][2].startswith("challenge sheet (")
    assert day["title"] == TITLE and day["objective"] == "I can add."      # the facts are what the week is planned from
    assert "129" not in json.dumps(day) and "HMH" not in json.dumps(day)
    plain = pacing_week.pacing_model_days({"mon": {**ref, "hmh_own": []}}, lambda t: t)["mon"]
    assert "lulia_sheets" not in plain and plain["from_textbook"] == ["Student book pp. 129–132"]


def test_each_sheet_is_built_as_a_worksheet_with_its_own_job():
    data = {"daily_plans": day_shape.settle_materials(_week(), ["worksheet"], COUNTS), "day_shape": {"counts": COUNTS}}
    built = planning_crew._build_plan_work_orders("12345678-plan", data, "class", "teacher", "Mathematics", "6")
    by_kind = {b["template"]: b for b in built if b["day"] == "mon"}
    assert list(by_kind) == ["warm_up", "worksheet", "challenge", "exit_ticket"]
    challenge, sheet = (by_kind[k]["work_order"] for k in ("challenge", "worksheet"))
    assert challenge["output_template_id"] == sheet["output_template_id"] == "worksheet"
    assert challenge["sheet_job"] == "challenge"
    assert (challenge["question_count"], challenge["difficulty_distribution"]) == (4, {"easy": 0, "medium": 1, "hard": 3})
    assert "sheet_job" not in sheet and all(b["fresh"] for b in built)
    assert all(b["work_order"]["own_of_textbook"] for b in built if b["day"] != "wed")
    assert challenge["topic"].startswith(TITLE) and "I can add fractions." in challenge["topic"]
    other = {"daily_plans": day_shape.settle_materials(_week(hmh_own=[]), ["worksheet"], COUNTS), "day_shape": {"counts": COUNTS}}
    assert all("own_of_textbook" not in b["work_order"] and "sheet_job" not in b["work_order"]
               for b in planning_crew._build_plan_work_orders("12345678-plan", other, "class", "teacher", "Mathematics", "6"))


def test_the_writer_is_told_the_job_and_to_write_it_all_itself():
    block = textbook_sheets.writer_block({"sheet_job": "challenge", "own_of_textbook": True})
    assert "same grade-level content" in block and "Never copy" in block and '": Challenge"' in block
    assert textbook_sheets.writer_block({}) == "" and textbook_sheets.writer_block({"sheet_job": "nonsense"}) == ""
    warm = textbook_sheets.writer_block({"own_of_textbook": True})
    assert "THIS SHEET'S JOB" not in warm and "Never copy" in warm


def test_the_job_reaches_the_writers_prompt(monkeypatch):
    from tests.test_topic_boundary import MATCHED, WO, _content_prompt
    challenge = _content_prompt(monkeypatch, {**WO, "sheet_job": "challenge", "own_of_textbook": True}, MATCHED)["user"]
    assert "deeper thinking about the TOPIC" in challenge and "WRITE IT ALL YOURSELF" in challenge
    plain = _content_prompt(monkeypatch, dict(WO), MATCHED)["user"]
    assert "THIS SHEET'S JOB" not in plain and "WRITE IT ALL YOURSELF" not in plain


def test_made_again_it_keeps_its_job():
    source = {"assignment_id": "a" * 8, "teacher_id": "t", "class_id": "c", "output_template_id": "worksheet", "title": "T",
              "questions": [{}] * 6, "work_order": {"topic": TITLE, "sheet_job": "reteach", "own_of_textbook": True}}
    again = build_revision_work_order(source, "regenerate")
    assert again["sheet_job"] == "reteach" and again["own_of_textbook"] is True and again["question_count"] == 6
    plain = build_revision_work_order({**source, "work_order": {"topic": TITLE}}, "regenerate")
    assert "sheet_job" not in plain and "own_of_textbook" not in plain


def test_counts_for_the_new_sheets_are_the_classes():
    assert (COUNTS["challenge"], COUNTS["fluency"]) == (4, 12)
    young = sheet_counts.clean_counts(None, "1", "Mathematics")
    assert (young["challenge"], young["fluency"]) == (3, 8)
    settled = day_shape.settle_materials(_week(), ["worksheet"], {**COUNTS, "challenge": 6})
    assert next(o for o in settled[0]["work_orders"] if o["output_template_id"] == "challenge")["question_count"] == 6
    assert sheet_counts.for_order({"output_template_id": "challenge"}, "challenge", COUNTS) == 4


# ---------------------------------------------------------------------------
# The class's choice
# ---------------------------------------------------------------------------
def test_the_choice_is_kept_on_the_class():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("own-sheets"), _register("own-sheets-other")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))
    put = lambda **body: client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, **body})  # noqa: E731
    saved = put(hmh_use="lulia")
    assert saved.status_code == 200 and saved.json()["hmh_use"] == "lulia"
    assert client.get(f"/api/v1/textbook/classes/{class_id}").json()["hmh_use"] == "lulia"
    assert client.get("/api/v1/next-week/focus", params={"class_id": class_id}).json()["class_settings"]["hmh_use"] == "lulia"
    kept = put(question_counts={"reteach": 8, "challenge": 5})
    assert kept.status_code == 200 and kept.json()["question_counts"]["challenge"] == 5 and "reteach" not in kept.json()["question_counts"] and kept.json()["hmh_use"] == "lulia"
    assert put(question_counts={"challenge": 99}).status_code == 422 and put(hmh_use="theirs").status_code == 422
    assert put(hmh_use="print").json()["hmh_use"] == "print"
    assert TestClient(app, headers=_auth(other)).put(
        "/api/v1/next-week/class-settings", json={"class_id": class_id, "hmh_use": "lulia"}).status_code in (403, 404)


def test_nothing_of_hmhs_pages_is_kept_or_sent():
    """Decision 56: facts only. A piece is a title, a label and a heading, whatever the browser sends."""
    piece = ct.clean_pieces([{"title": "Reteach: X", "component": "Differentiation: Reteach", "group": "G",
                              "text": "Plot (3, -2) on the grid.", "url": "https://www.hmhco.com/x.pdf"}])
    assert piece == [{"title": "Reteach: X", "component": "Differentiation: Reteach", "group": "G"}]
    order = textbook_sheets.mark({"question_count": 6, "topic": TITLE}, "challenge", {"hmh_own": deepcopy(OWN)})
    assert set(order) == {"question_count", "topic", "sheet_job", "difficulty_distribution", "own_of_textbook"}


# ---------------------------------------------------------------------------
# A whole week, from what HMH lists to the sheets that are made
# ---------------------------------------------------------------------------
def test_a_week_planned_from_hmh_makes_lulias_own_sheets(monkeypatch):
    from datetime import date, timedelta
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("own-week")
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '6', subject = 'Math', name = '6th Grade Math' WHERE class_id = %s::uuid", class_id)
    client = TestClient(app, headers=_auth(teacher))
    names = [(1, "Graph Rational Numbers on the Coordinate Plane", "A" * 32), (2, "Find Distance on the Coordinate Plane", "B" * 32)]
    module = {"kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IM_NL20_G6", "name": "Into Math: Grade 6"},
              "lessons": [{"unit_label": "Module 11", "unit_name": "Coordinate Plane", "label": f"Lesson {n}", "title": t, "ref": r}
                          for n, t, r in names]}
    url = f"/api/v1/textbook/classes/{class_id}"
    assert client.put(f"{url}/hmh", json={"reading": module}).status_code == 200
    for n, title, ref in names:
        pieces = [{**p, "title": p["title"].replace(TITLE, title)} for p in (ALL if n == 1 else PIECES)]
        lesson = {**module, "lessons": [], "lesson": {
            "ref": ref, "unit_label": "Module 11", "unit_name": "Coordinate Plane", "label": f"Lesson {n}", "title": title,
            "i_can": "I can graph points.", "standards": [], "standards_shown": True, "pieces": pieces}}
        assert client.put(f"{url}/hmh", json={"reading": lesson}).status_code == 200
    keys = [lesson["key"] for unit in client.get(f"{url}/shelf").json()["units"] for lesson in unit["lessons"]]
    assert client.put(f"{url}/plan", json={"keys": keys, "periods": 2}).status_code == 200

    today = date.today()
    monday = (today + timedelta(days=7 - today.weekday())).isoformat()
    look = lambda: client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": monday}).json()["pacing"]  # noqa: E731
    assert look()["lessons"][0]["hmh_pieces"] and "hmh_own" not in look()["lessons"][0]
    assert client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "hmh_use": "lulia"}).status_code == 200
    pacing = look()
    assert [lesson["hmh_own"] for lesson in pacing["lessons"]] == [OWN, ["warm_up", "worksheet", "exit_ticket"]]

    seen = {}

    class Model:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            seen["prompt"] = kwargs["messages"][0]["content"]
            days = [{"day": d, "title": "T", "topic": "T", "standards": [],
                     "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Warm-up sheet.", "standards_addressed": []},
                                    {"phase": "Independent Practice", "duration_minutes": 40, "description": "The worksheet.", "standards_addressed": []}],
                     "work_orders": [{"output_template_id": "worksheet", "question_count": 2, "config": {}, "accommodations": []}]}
                    for d in ("mon", "tue", "wed", "thu")]
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"daily_plans": days}))], usage=None)

    monkeypatch.setattr(planning_crew, "_get_client", lambda: Model())
    monkeypatch.setattr(planning_crew, "generate_brief", lambda **kwargs: None)
    from src.lms_agents.routers import next_week
    monkeypatch.setattr(next_week.lesson_standards, "needs_match", lambda lesson: False)
    days = [{"date": d["date"], "lesson_id": d["lesson_id"]} for d in pacing["days"] if d["lesson_id"]][:4]
    made = client.post("/api/v1/next-week/preview", json={
        "class_id": class_id, "week_start": monday, "days": len(days), "include": ["quiz_test"], "period_length_minutes": 50,
        "pacing": {"revision": pacing["revision"], "days": days}})
    assert made.status_code == 200, made.text
    plan = made.json()
    plan = plan.get("plan") or plan
    daily = plan.get("daily_plans") or plan["plan_data"]["daily_plans"]
    assert _kinds(daily) == [["warm_up", "worksheet", "challenge", "exit_ticket"], ["warm_up", "exit_ticket"],
                             ["warm_up", "worksheet", "exit_ticket"], ["warm_up", "exit_ticket"]]
    assert "lulia_sheets" in seen["prompt"] and textbook_sheets.PLANNER_RULE in seen["prompt"] and "WARM-UP SHEET" in seen["prompt"]
    assert "from_textbook\":" not in seen["prompt"] and "Problem of the Day:" not in seen["prompt"]

    daily[0]["work_orders"].append({"output_template_id": "reteach"})
    _sql("UPDATE lesson_plans SET plan_data = jsonb_set(plan_data, '{daily_plans}', %s::jsonb) WHERE plan_id = %s::uuid",
         json.dumps(daily), plan["plan_id"])
    rows = planning_crew.prepare_plan_materials(str(plan["plan_id"]))
    assert rows["total"] == 11 and all(m["dispatch"] for m in rows["materials"])
    stored = _sql("SELECT output_template_id, COUNT(*) FROM assignments WHERE plan_id = %s::uuid GROUP BY 1", plan["plan_id"])
    assert dict(stored) == {"warm_up": 4, "worksheet": 3, "exit_ticket": 4}      # the challenge is a worksheet
    retry = planning_crew.prepare_plan_materials(str(plan["plan_id"]))
    assert [m["assignment_id"] for m in retry["materials"]] == [m["assignment_id"] for m in rows["materials"]]
