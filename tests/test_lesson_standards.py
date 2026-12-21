"""Standards for calendar lessons that name none and have no HMH lesson (Phase 109)."""
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.tools import lesson_standards as ls


def _lesson(title, **extra):
    return {"id": str(uuid4()), "title": title, "objective": title, "periods": 1, "target_standards": [], "review_standards": [],
            "hmh_url": None, "kind": "lesson", "archived": False, **extra}


def test_a_lesson_is_known_by_its_units_number_and_its_words():
    assert ls.lesson_key("Module 6", "Adding fractions · Unlike denominators") == "unit 6|adding fractions unlike denominators"
    assert ls.lesson_key("Module 6: Add and Subtract Fractions", "Adding fractions -- Unlike denominators") == ls.lesson_key(
        "Mod 6", "Adding fractions · Unlike denominators")
    assert ls.lesson_key("October 2026", "PEMDAS") != ls.lesson_key("Module 5", "PEMDAS")


def test_review_and_test_days_are_told_from_lessons():
    for title in ("Review", "review", "Test", "Test Mod 5", "Go over test", "Module 4 quiz", "Test corrections", "review · Test review"):
        assert ls.names_no_skill(title), title
    for title in ("Quiz quiz trade", "Powers of ten quiz", "Simplifying fraction test", "Review adding fractions", "Spiral review games",
                  "L2 graph polygons", "Math game", "Module 6"):
        assert not ls.names_no_skill(title), title


def test_the_order_is_the_teacher_then_the_calendar_then_hmh_then_lulia():
    unit = {"name": "Module 6", "lessons": [
        _lesson("Own codes", target_standards=["5.NF.2"]),
        _lesson("From HMH", target_standards=["5.NF.1"], standards_from="textbook"),
        _lesson("Matched"), _lesson("Chosen", target_standards=["5.NF.1"]), _lesson("Emptied", target_standards=["5.NF.1"]),
        _lesson("Nothing fits"), _lesson("New"),
    ]}
    key = lambda title: ls.lesson_key("Module 6", title)    # noqa: E731
    ls.enrich_units([unit], {
        key("Own codes"): {"codes": ["5.NF.9"], "source": "lulia"}, key("From HMH"): {"codes": ["5.NF.9"], "source": "lulia"},
        key("Matched"): {"codes": ["5.NF.1"], "source": "lulia"}, key("Chosen"): {"codes": ["5.NF.7"], "source": "teacher"},
        key("Emptied"): {"codes": [], "source": "teacher"}, key("Nothing fits"): {"codes": [], "source": "lulia"},
    })
    got = {lesson["title"]: (lesson["target_standards"], lesson.get("standards_from")) for lesson in unit["lessons"]}
    assert got == {
        "Own codes": (["5.NF.2"], None), "From HMH": (["5.NF.1"], "textbook"), "Matched": (["5.NF.1"], "lulia"),
        "Chosen": (["5.NF.7"], "teacher"), "Emptied": ([], "teacher"), "Nothing fits": ([], ls.NOTHING_FIT), "New": ([], None),
    }
    assert [lesson["title"] for lesson in unit["lessons"] if ls.needs_match(lesson)] == ["New"]


def test_a_review_or_test_day_takes_the_lessons_since_the_last_test():
    unit = {"name": "Module 5", "lessons": [
        _lesson("Volume", target_standards=["5.MD.3"]), _lesson("Formula", target_standards=["5.MD.5"]), _lesson("review"),
        _lesson("test", kind="assessment"), _lesson("Go over test"),
        _lesson("GCF/LCM", target_standards=["6.NS.4"]), _lesson("Simplifying fraction test", kind="assessment"), _lesson("Review")]}
    ls.enrich_units([unit], {})
    got = {lesson["title"]: lesson["target_standards"] for lesson in unit["lessons"]}
    assert got["review"] == ["5.MD.3", "5.MD.5"] and got["test"] == ["5.MD.3", "5.MD.5"]
    assert got["Go over test"] == ["5.MD.3", "5.MD.5"]         # the day after a test looks back at it
    assert got["Review"] == ["6.NS.4"]                         # a later review does not reach back past the test
    assert got["Simplifying fraction test"] == []              # it names its own skill, so it waits for a match
    first = {"name": "Module 1", "lessons": [_lesson("Review")]}
    ls.enrich_units([first], {})
    assert first["lessons"][0]["target_standards"] == [] and "standards_from" not in first["lessons"][0]


CATALOG = [
    {"code": "5.NF.1", "grade": "5", "domain": "Fractions", "other_grade": False,
     "description": "Add and subtract fractions with unlike denominators (including mixed numbers)."},
    {"code": "5.MD.3", "grade": "5", "domain": "Measurement", "other_grade": False, "description": "Recognize volume as an attribute of solid figures."},
    {"code": "5.MD.4", "grade": "5", "domain": "Measurement", "other_grade": False, "description": "Measure volumes by counting unit cubes."},
    {"code": "6.NS.4", "grade": "6", "domain": "Number", "other_grade": True, "description": "Find the greatest common factor of two whole numbers."},
]


def test_the_match_with_no_model_is_narrow():
    assert ls.keyword_codes("Subtract mixed numbers", CATALOG) == ["5.NF.1"]
    assert ls.keyword_codes("Use cubes to build · Shapes to intro volume · Start L1", CATALOG) in ([], ["5.MD.4"])
    assert ls.keyword_codes("Mod 5 volume", CATALOG) == []            # one word, two standards: not clear
    assert ls.keyword_codes("greatest common factor", CATALOG) == []  # another grade is never reached this way
    assert ls.keyword_codes("Test Mod 5", CATALOG) == [] and ls.keyword_codes("L1", CATALOG) == []


def _teacher_class(tag, *, grade="5", lessons=None, source="google_drive", roster=True):
    from psycopg2.extras import Json
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register(tag)
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = %s, subject = 'Math' WHERE class_id = %s::uuid", grade, class_id)
    framework, stem = str(uuid4()), f"L{uuid4().hex[:6].upper()}"
    _sql("UPDATE teachers SET state_code = 'OH' WHERE teacher_id = %s::uuid", teacher["teacher_id"])
    _sql("""INSERT INTO standards_frameworks (framework_id, name, tier, priority, state_code)
            VALUES (%s::uuid, %s, 'state', 1, 'OH')""", framework, f"Lesson test {stem}")
    codes = {}
    for name, code_grade, text in (("fractions", "5", "Add and subtract fractions with unlike denominators"),
                                   ("volume", "5", "Recognize volume as an attribute of solid figures"),
                                   ("gcf", "6", "Find the greatest common factor of two whole numbers")):
        codes[name] = f"{code_grade}.{stem}.{len(codes) + 1}"
        _sql("""INSERT INTO standards (framework_id, code, description, grade_level, subject, domain)
                VALUES (%s::uuid, %s, %s, %s, 'Math', 'Fixture')""", framework, codes[name], text, code_grade)
    made = [_lesson(title, source=source, planned_date=day) for title, day in lessons]
    _sql("INSERT INTO class_pacing_maps (class_id, revision, map_data) VALUES (%s::uuid, 1, %s)", class_id, Json({
        "program": "Calendar", "edition": "Google Drive", "drive_source": {"id": str(uuid4()), "version": "1"},
        "units": [{"id": str(uuid4()), "name": "Module 6", "lessons": [
            {**lesson, "status": "pending", "periods_taught": 0} for lesson in made]}]}))
    _sql("DELETE FROM students WHERE class_id = %s::uuid", class_id)
    if roster:
        _sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 1, 'Avery Stone', true)", class_id)

    def clean():
        _sql("DELETE FROM standards WHERE framework_id = %s::uuid", framework)
        _sql("DELETE FROM standards_frameworks WHERE framework_id = %s::uuid", framework)

    return teacher, class_id, codes, {lesson["title"]: lesson["id"] for lesson in made}, clean


class _Model:
    def __init__(self, answer):
        self.answer, self.prompts, self.messages = answer, [], self

    def create(self, **kwargs):
        self.prompts.append(kwargs["messages"][0]["content"])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.answer(self.prompts[-1])))],
                               usage=None, stop_reason="end_turn")


def _answer(by_words):
    """Answer each numbered lesson by the words on its line."""
    def reply(prompt):
        out = []
        for line in prompt.split("STANDARDS:")[0].splitlines():
            number, _, words = line.strip().partition(". ")
            if number.isdigit():
                out.append({"index": int(number), "codes": next((codes for key, codes in by_words.items() if key in words), [])})
        return {"lessons": out}
    return reply


WEEK = [("Adding fractions · Unlike denominators", "2026-12-01"), ("GCF/LCM with Avery Stone", "2026-12-02"),
        ("Spiral review games", "2026-12-03"), ("Test", "2026-12-04")]


def test_one_call_matches_a_weeks_lessons_keeps_them_and_never_sends_a_name():
    teacher, class_id, codes, ids, clean = _teacher_class("lesson-match", lessons=WEEK)
    try:
        model = _Model(_answer({"Adding": [codes["fractions"], "5.MADE.UP"], "GCF": [codes["gcf"]], "Spiral": []}))
        found = ls.match_lessons(class_id, teacher["teacher_id"], [ids[WEEK[0][0]]], client=model)
        assert len(model.prompts) == 1
        prompt = model.prompts[0]
        assert "Avery" not in prompt and "Stone" not in prompt and "STUDENT_" in prompt          # decision 10
        assert "Test" in prompt and not any(line.strip().endswith(". Test") for line in prompt.splitlines())   # context, not asked
        assert codes["volume"] in prompt                                                       # the closed list
        got = {title: found["lessons"][ids[title]] for title, _ in WEEK}
        assert got[WEEK[0][0]] == {"target_standards": [codes["fractions"]], "standards_from": "lulia", "needs_standards": False}
        assert got[WEEK[1][0]]["target_standards"] == [codes["gcf"]]                           # the rest of the unit is kept too
        assert got[WEEK[2][0]] == {"target_standards": [], "standards_from": ls.NOTHING_FIT, "needs_standards": False}
        assert got[WEEK[3][0]]["target_standards"] == [codes["fractions"], codes["gcf"]] and got[WEEK[3][0]]["standards_from"] == "unit"
        assert found["standards"][codes["gcf"]]["other_grade"] is True and found["standards"][codes["fractions"]]["other_grade"] is False
        # Asked once: the next look makes no call.
        ls.match_lessons(class_id, teacher["teacher_id"], list(ids.values()), client=model)
        assert len(model.prompts) == 1
    finally:
        clean()


def test_the_model_reads_a_standards_lettered_parts():
    from tests.test_print_for_class import _sql
    teacher, class_id, codes, ids, clean = _teacher_class("lesson-parts", lessons=[("Fractions with common denominators", "2026-12-01")])
    try:
        _sql("""INSERT INTO standards (framework_id, parent_id, code, description, grade_level, subject, domain)
                SELECT framework_id, standard_id, code || '.c', 'Add and subtract mixed numbers with like denominators',
                       grade_level, subject, domain FROM standards WHERE code = %s""", codes["volume"])
        model = _Model(_answer({}))
        ls.match_lessons(class_id, teacher["teacher_id"], list(ids.values()), client=model)
        line = next(l for l in model.prompts[0].splitlines() if f"{codes['volume']}:" in l)
        assert line.endswith("Recognize volume as an attribute of solid figures Add and subtract mixed numbers with like denominators")
        assert f"{codes['volume']}.c:" not in model.prompts[0]                 # a part is read with its standard, never offered alone
    finally:
        clean()


def test_without_a_class_list_a_drive_lessons_words_never_reach_the_model():
    teacher, class_id, codes, ids, clean = _teacher_class(
        "lesson-noroster", lessons=[("Adding fractions · Unlike denominators", "2026-12-01"), ("Borrowing", "2026-12-02")], roster=False)
    try:
        model = _Model(_answer({}))
        found = ls.match_lessons(class_id, teacher["teacher_id"], list(ids.values()), client=model)
        assert model.prompts == []
        assert found["lessons"][ids["Adding fractions · Unlike denominators"]]["target_standards"] == [codes["fractions"]]
        assert found["lessons"][ids["Borrowing"]]["needs_standards"] is True       # left for the teacher, not called "none fits"
    finally:
        clean()


def test_a_model_that_fails_leaves_the_lesson_open_and_says_so():
    teacher, class_id, codes, ids, clean = _teacher_class("lesson-fail", lessons=[("Borrowing from the whole", "2026-12-01")])
    try:
        class Broken:
            messages = SimpleNamespace(create=lambda **_: (_ for _ in ()).throw(RuntimeError("down")))
        found = ls.match_lessons(class_id, teacher["teacher_id"], list(ids.values()), client=Broken())
        assert found["note"] == ls.NO_MATCH_NOTE and found["lessons"][ids["Borrowing from the whole"]]["needs_standards"] is True
    finally:
        clean()


def test_the_teachers_choice_wins_and_survives_a_match_a_drive_sync_and_a_progress_mark():
    from src.lms_agents.tools import class_pacing
    title = WEEK[0][0]
    teacher, class_id, codes, ids, clean = _teacher_class("lesson-choice", lessons=WEEK)
    try:
        tid = teacher["teacher_id"]
        model = _Model(_answer({"Adding": [codes["fractions"]]}))
        ls.match_lessons(class_id, tid, [ids[title]], client=model)
        saved = ls.save_choice(class_id, tid, ids[title], [codes["volume"], codes["gcf"]])
        assert saved["lessons"][ids[title]]["target_standards"] == [codes["volume"], codes["gcf"]]
        assert saved["lessons"][ids[title]]["standards_from"] == "teacher"
        with pytest.raises(class_pacing.PacingProblem):
            ls.save_choice(class_id, tid, ids[title], ["9.NOT.THERE"])
        with pytest.raises(class_pacing.PacingProblem):
            ls.save_choice(class_id, tid, str(uuid4()), [codes["volume"]])

        # Marking a lesson taught never writes a filled-in code into the teacher's own map.
        after = class_pacing.save_progress(class_id, tid, ids[title], {"revision": 1, "periods_taught": 1, "status": "completed"})
        assert after["units"][0]["lessons"][0]["target_standards"] == [codes["volume"], codes["gcf"]]     # still shown
        with class_pacing._cursor() as cur:
            stored = class_pacing._load_stored(cur, class_id)
        assert [lesson["target_standards"] for lesson in stored["units"][0]["lessons"]] == [[], [], [], []]
        assert not any("standards_from" in lesson for lesson in stored["units"][0]["lessons"])

        # A Drive re-sync sends every lesson with no codes: that is not the teacher taking them out.
        units = [{"id": unit["id"], "name": unit["name"], "lessons": [
            {**lesson, "source": "google_drive"} for lesson in unit["lessons"]]} for unit in stored["units"]]
        class_pacing.save_pacing(class_id, tid, {"program": "Calendar", "edition": "Google Drive", "revision": 2, "units": units,
                                                "drive_source": {"id": str(uuid4()), "version": "2"}})
        assert class_pacing.load_pacing(class_id)["units"][0]["lessons"][0]["target_standards"] == [codes["volume"], codes["gcf"]]

        # Reset goes back to what Lulia finds.
        reset = ls.save_choice(class_id, tid, ids[title], None)
        assert reset["lessons"][ids[title]]["needs_standards"] is True
    finally:
        clean()


def test_a_save_on_curriculum_keeps_filled_codes_out_and_typed_codes_in():
    from src.lms_agents.tools import class_pacing
    teacher, class_id, codes, ids, clean = _teacher_class("lesson-curriculum", lessons=WEEK)
    try:
        tid = teacher["teacher_id"]
        ls.match_lessons(class_id, tid, list(ids.values()), client=_Model(_answer({"Adding": [codes["fractions"]], "GCF": [codes["gcf"]]})))

        def draft(change=None):
            shown = class_pacing.load_pacing(class_id, tid)
            return {"program": shown["program"], "edition": shown["edition"], "revision": shown["revision"], "units": [
                {"id": unit["id"], "name": unit["name"], "lessons": [
                    {key: lesson[key] for key in ("id", "title", "objective", "periods", "target_standards", "review_standards", "hmh_url", "kind")}
                    | {"source": "google_drive"} | (change or {}).get(lesson["title"], {}) for lesson in unit["lessons"]]}
                for unit in shown["units"]]}

        # The page sends back the codes it was shown, another grade's among them: the save works and stores none of them.
        class_pacing.save_pacing(class_id, tid, draft())
        with class_pacing._cursor() as cur:
            stored = class_pacing._load_stored(cur, class_id)
        assert all(lesson["target_standards"] == [] for lesson in stored["units"][0]["lessons"])

        class_pacing.save_pacing(class_id, tid, draft({WEEK[0][0]: {"target_standards": [codes["volume"]]},
                                                       WEEK[1][0]: {"target_standards": []}}))
        lessons = class_pacing.load_pacing(class_id)["units"][0]["lessons"]
        assert lessons[0]["target_standards"] == [codes["volume"]] and "standards_from" not in lessons[0]      # the teacher typed it
        assert lessons[1]["target_standards"] == [] and lessons[1]["standards_from"] == "teacher"              # and took this out
    finally:
        clean()


def test_next_week_carries_the_standards_to_the_day_its_sheets_and_back(monkeypatch):
    from datetime import date
    from fastapi.testclient import TestClient
    from psycopg2.extras import Json
    from src.lms_agents.crews import planning_crew
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from src.lms_agents.tools import pacing_week
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _register

    teacher, class_id, codes, ids, clean = _teacher_class("lesson-week", lessons=WEEK)
    other = _register("lesson-week-other")
    client = TestClient(app, headers=_auth(teacher))
    model = _Model(_answer({"Adding": [codes["fractions"]], "GCF": [codes["gcf"]]}))
    monkeypatch.setattr(ls, "llm_api_key", lambda provider: {"openai": "key"}[provider])
    monkeypatch.setattr(ls, "get_client", lambda **_: model)
    try:
        focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id, "week_start": "2026-11-30"}).json()
        assert model.prompts == []                                  # reading the page's choices makes no model call
        open_ids = [l["id"] for l in focus["pacing"]["lessons"] if l["needs_standards"]]
        assert set(open_ids) == {ids[title] for title, _ in WEEK[:3]}
        body = {"class_id": class_id, "lesson_ids": open_ids}
        assert TestClient(app, headers=_auth(other)).post("/api/v1/next-week/lesson-standards/match", json=body).status_code == 403
        found = client.post("/api/v1/next-week/lesson-standards/match", json=body)
        assert found.status_code == 200 and found.json()["lessons"][ids[WEEK[0][0]]]["target_standards"] == [codes["fractions"]]

        seen = {}
        monkeypatch.setattr(next_week, "run_planner", lambda **kwargs: seen.update(kwargs) or {"daily_plans": []})
        days = [{"date": day, "lesson_id": ids[title]} for title, day in WEEK]
        made = client.post("/api/v1/next-week/preview", json={
            "class_id": class_id, "week_start": "2026-11-30", "pacing": {"revision": 1, "days": days}})
        assert made.status_code == 200, made.text
        refs = seen["focus"]["pacing_days"]
        assert refs["tue"]["target_standards"] == [codes["fractions"]] and refs["tue"]["standards_from"] == "lulia"
        assert refs["wed"]["borrowed_standards"] == [codes["gcf"]] and "borrowed_standards" not in refs["tue"]
        assert refs["fri"]["target_standards"] == [codes["fractions"], codes["gcf"]]
        assert {s["code"] for s in seen["focus"]["standards"]} == {codes["fractions"], codes["gcf"]}
        assert all(s["description"] for s in seen["focus"]["standards"])
        assert len(model.prompts) == 1

        # The planner's plan is held to them, and so is every sheet.
        instruction = pacing_week.pacing_model_days(refs, lambda text: text, drive_text=True)
        plan_focus = {**seen["focus"], "pacing_instruction": instruction}
        from src.lms_agents.tools.week_focus import hold_days_to_focus
        planned = hold_days_to_focus([{"day": key, "procedures": [{"phase": "Warm-up", "duration_minutes": 5, "standards_addressed": ["made-up"]}],
                                       "work_orders": [{"output_template_id": "worksheet", "config": {}}]} for key in refs], plan_focus)
        assert planned[0]["standards"] == [codes["fractions"]] and planned[0]["procedures"][0]["standards_addressed"] == [codes["fractions"]]
        orders = [m["work_order"] for m in planning_crew._build_plan_work_orders(
            str(uuid4()), {"daily_plans": planned}, class_id, teacher["teacher_id"], "Math", "5")]
        assert [o["standards_ids"] for o in orders] == [[codes["fractions"]], [codes["gcf"]], [], [codes["fractions"], codes["gcf"]]]
        assert [o["standards_origin"] for o in orders] == ["matched", "matched", "pacing", "matched"]

        # The teacher changes a day of the preview: the day, its sheet, the lesson and an earlier undo copy all follow.
        plan_id = str(uuid4())
        _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date, status, plan_data)
                VALUES (%s, %s, %s, 'week', %s, '2026-11-30', 'suggested', %s)""", plan_id, class_id, teacher["teacher_id"],
             Json(list(refs)), Json({"daily_plans": planned, "focus": plan_focus, "revision": 0, "undo": [planned]}))
        path = f"/api/v1/next-week/{plan_id}/days/tue/standards"
        assert client.put(path, json={"codes": ["9.NOT.THERE"]}).status_code == 422
        changed = client.put(path, json={"codes": [codes["volume"]]})
        assert changed.status_code == 200, changed.text
        body = changed.json()
        tue = next(d for d in body["daily_plans"] if d["day"] == "tue")
        assert tue["standards"] == [codes["volume"]] and tue["work_orders"][0]["standards_ids"] == [codes["volume"]]
        assert tue["pacing_lesson"]["standards_from"] == "teacher" and body["revision"] == 1
        assert codes["volume"] in {s["code"] for s in body["focus"]["standards"]}
        assert body["lesson_standards"]["lessons"][ids[WEEK[0][0]]]["target_standards"] == [codes["volume"]]
        undone = client.post(f"/api/v1/next-week/{plan_id}/undo").json()
        assert next(d for d in undone["daily_plans"] if d["day"] == "tue")["standards"] == [codes["volume"]]
        assert client.put(f"/api/v1/next-week/{plan_id}/days/mon/standards", json={"codes": []}).status_code == 409   # no lesson that day
        assert TestClient(app, headers=_auth(other)).put(path, json={"codes": []}).status_code == 403
    finally:
        clean()
    assert date(2026, 11, 30).weekday() == 0

def test_a_week_started_on_wednesday_asks_for_no_standards_before_it(monkeypatch):
    """Phase 138: Tuesday's lesson is sent so Wednesday counts its days right, but only the days planned are matched."""
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_scan_batches import _auth

    teacher, class_id, codes, ids, clean = _teacher_class("lesson-midweek", lessons=WEEK)
    client = TestClient(app, headers=_auth(teacher))
    matched, seen = [], {}
    monkeypatch.setattr(ls, "match_lessons", lambda _class, _teacher, lesson_ids, **_: matched.extend(lesson_ids) or {"lessons": {}})
    monkeypatch.setattr(next_week, "run_planner", lambda **kwargs: seen.update(kwargs) or {"daily_plans": []})
    try:
        days = [{"date": day, "lesson_id": ids[title]} for title, day in WEEK]
        made = client.post("/api/v1/next-week/preview", json={
            "class_id": class_id, "week_start": "2026-11-30", "replace_from": "2026-12-02", "pacing": {"revision": 1, "days": days}})
        assert made.status_code == 200, made.text
        assert seen["selected_days"] == ["wed", "thu", "fri"]
        assert ids[WEEK[1][0]] in matched and ids[WEEK[0][0]] not in matched
    finally:
        clean()
