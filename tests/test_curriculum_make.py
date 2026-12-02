"""Making anything from a standard or an HMH lesson, at the class's level and grade (Phase 132)."""
import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import create_orchestrator as orch, create_slides, grade_line, pedagogy_director as pd, sheet_level
from src.lms_agents.tools import textbook_shelf, textbook_standards as ts, trust
from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401 - world is a fixture
from tests.test_curriculum_saves import _client
from tests.test_curriculum_tabs import _room, lists  # noqa: F401 - lists is a fixture
from tests.test_textbook_match import _row

SIX = [("6.LS.1", "Cells are the fundamental unit of life.", "6"), ("6.LS.3", "Cells carry on specific functions that sustain life.", "6"),
       ("6.PS.3", "There are two categories of energy: kinetic and potential.", "6")]
SEVEN = [("7.ESS.1", "The hydrologic cycle illustrates the changing states of water.", "7"),
         ("7.PS.3", "Energy can be transformed or transferred but is never lost.", "7")]
EIGHT = [("8.LS.2", "Every organism alive today comes from a long line of ancestors.", "8")]


class _Model:
    """A stand-in: `answer` takes the prompt and gives the reply, and every prompt is kept."""

    def __init__(self, answer):
        self.prompts, self.answer = [], answer
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        prompt = kw["messages"][0]["content"]
        self.prompts.append(prompt)
        reply = self.answer(prompt)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reply))], stop_reason="end_turn", usage=None)


# --- The level --------------------------------------------------------------------------------------------------------
def test_a_level_changes_how_hard_and_never_how_many():
    for level in sheet_level.LEVELS:
        for count in range(0, 31):
            got = sheet_level.split(level, count)
            assert sum(got.values()) == count and min(got.values()) >= 0, (level, count, got)
    assert sheet_level.split("easier", 10) == {"easy": 6, "medium": 4, "hard": 0}
    assert sheet_level.split("on_grade", 10) == {"easy": 3, "medium": 4, "hard": 3}          # what every sheet had before
    assert sheet_level.split("challenge", 10)["hard"] == 5 and sheet_level.split("nonsense", 10) == sheet_level.split("on_grade", 10)
    assert sheet_level.of_prefs({"level": "easier"}) == "easier"
    assert [sheet_level.of_prefs(p) for p in (None, {}, {"level": "hardest"}, "x")] == ["on_grade"] * 4


def test_a_level_is_put_on_a_sheet_and_a_sheet_with_its_own_job_keeps_it():
    plain = {"question_count": 8, "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3}}
    assert sheet_level.apply(dict(plain), "easier")["difficulty_distribution"] == {"easy": 5, "medium": 3, "hard": 0}
    assert sheet_level.apply(dict(plain), "on_grade") == {**plain, "level": "on_grade"}       # marked, and made as it always was
    assert sheet_level.apply(dict(plain), None) == plain and sheet_level.apply(dict(plain), "nonsense") == plain
    job = {**plain, "sheet_job": "challenge"}
    assert sheet_level.apply(dict(job), "easier") == job
    for block in (sheet_level.writer_block, sheet_level.teach_block, sheet_level.judge_line):
        assert block({"level": "on_grade"}) == "" and block({}) == "" and block(None) == ""
        assert block({"level": "easier"}).startswith("\n")
    assert "never the next grade's content" in sheet_level.writer_block({"level": "challenge"})
    assert sheet_level.planner_line("on_grade") == "" and "smaller steps" in sheet_level.planner_line("easier")


# --- The line between grades ------------------------------------------------------------------------------------------
def _load(rows, fallback=False):
    def load(state, grade, subject):
        found = [{"code": c, "description": d, "grade_level": g} for c, d, g in rows if g == grade]
        return {"standards": found, "units": [{"standards": found, "topic": None}], "is_fallback": fallback, "note": None}
    return load


def test_science_is_told_where_the_grade_ends():
    line = grade_line.build(grade="6", subject="Science", state="OH", standards=[{"code": "6.LS.1", "grade_level": "6"}], load=_load(SIX + SEVEN + EIGHT))
    assert line["own"][0] == "Cells are the fundamental unit of life" and [x["grade"] for x in line["later"]] == ["7", "8"] and line["borrowed"] == []
    for block in (grade_line.writer_block(line), grade_line.judge_block(line)):
        assert "Only in grade 7: The hydrologic cycle" in block and "Grade 6 (this class) teaches: Cells" in block
    assert "above_grade and blocking" in grade_line.judge_block(line) and "unless the TOPIC itself names it" in grade_line.writer_block(line)
    # Math and language arts are split by grade in their packs, and a class of two grades has no one line.
    assert grade_line.build(grade="6", subject="Mathematics", state="OH", standards=[], load=_load(SIX + SEVEN)) is None
    assert grade_line.build(grade="6-8", subject="Science", state="OH", standards=[], load=_load(SIX + SEVEN)) is None
    assert grade_line.build(grade="10", subject="Science", state="OH", standards=[], load=_load(SIX)) is None
    assert grade_line.build(grade="6", subject="Science", state="OH", standards=[], load=_load(SIX + SEVEN, fallback=True)) is None
    assert grade_line.writer_block(None) == grade_line.judge_block(None) == ""


def test_a_topic_of_a_later_grade_is_introduced_and_not_fenced_off():
    line = grade_line.build(grade="6", subject="Science", state="OH", standards=[{"code": "7.ESS.1", "grade_level": "7"}], load=_load(SIX + SEVEN))
    assert line["borrowed"] == [{"code": "7.ESS.1", "grade": "7"}]
    assert line["later"] == [{"grade": "7", "items": ["Energy can be transformed or transferred but is never lost"]}]     # never the topic itself
    assert "THE TOPIC IS A LATER GRADE'S: 7.ESS.1 (grade 7), and this class is grade 6" in grade_line.writer_block(line)
    assert "being on it is not a defect" in grade_line.judge_block(line)
    math = grade_line.build(grade="5", subject="Math", state="OH", standards=[{"code": "6.NS.4", "grade_level": "6"}], load=_load([]))
    assert math["borrowed"] and not math["later"]
    earlier = grade_line.build(grade="5", subject="Math", state="OH", standards=[{"code": "4.NF.3", "grade_level": "4"}], load=_load([]))
    banded = grade_line.build(grade="5", subject="Math", state="OH", standards=[{"code": "5.X", "grade_level": "3-5"}], load=_load([]))
    assert earlier is None and banded is None

    def broken(*_):
        raise RuntimeError("no database")
    assert grade_line.safe_build(grade="6", subject="Science", state="OH", standards=[], load=broken) is None


def test_the_brief_the_writer_and_the_checker_all_read_it(monkeypatch):
    line = grade_line.build(grade="6", subject="Science", state="OH", standards=[], load=_load(SIX + SEVEN))
    order = {"teacher_id": "", "subject": "Science", "grade_level": "6", "topic": "cells", "output_template_id": "worksheet", "question_count": 8,
             "level": "easier"}
    curriculum = {"standards": [], "standards_source": "topic_match:create", "grade_line": line}
    brief = pd._build_user_prompt(order, curriculum, None, None)
    assert "Only in grade 7" in brief and "LEVEL: EASIER" in brief
    plain = pd._build_user_prompt({k: v for k, v in order.items() if k != "level"}, {**curriculum, "grade_line": None}, None, None)
    assert "Only in grade" not in plain and "LEVEL: " not in plain

    seen = []

    def call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen.append(user)
        return '{"title": "Cells", "questions": [], "defects": []}'
    monkeypatch.setattr(crew, "_call_claude", call)
    content = crew.run_content_agent(None, dict(order), curriculum)
    crew.run_qa_agent(None, dict(order), curriculum, content, {"answer_key": []})
    writer, judge = seen[0], seen[-1]
    assert "Only in grade 7" in writer and "THIS CLASS'S LEVEL: EASIER" in writer
    assert "above_grade and blocking" in judge and "the teacher asked for easier work" in judge


# --- Which standards an HMH lesson teaches ------------------------------------------------------------------------------
def _candidate(row, page=None):
    return {"key": f"{row['unit_number']}.{row['lesson_number']}", "row": row, "page": page, "unit_number": row["unit_number"],
            "lesson_number": row["lesson_number"], "unit_label": row["unit_label"], "unit_name": row["unit_name"],
            "lesson_label": row["lesson_label"], "title": row["title"]}


LISTED = [{"code": c, "description": d, "grade": g, "domain": "", "own": g == "6"} for c, d, g in SIX + SEVEN + EIGHT]


def test_the_teacher_comes_first_then_hmh_then_lulia():
    ref = "A" * 32
    hmh = _candidate(_row(1, 1, "Cells", ref=ref, target_standards=["6.LS.1"], review_standards=["7.ESS.1"]))
    other = _candidate(_row(1, 2, "Water", ref="B" * 32, review_standards=["7.ESS.1"]))
    none = _candidate(_row(1, 3, "Engineering", ref="C" * 32))
    fits = lambda c, kept: ts.lesson_codes(c, kept, LISTED, "6")     # noqa: E731
    lulia = {ref: {"codes": [{"code": "8.LS.2", "grade": "8"}], "source": "lulia"}}
    standards, source, place = fits(hmh, lulia)
    assert ([s["code"] for s in standards], source, place) == (["6.LS.1"], "hmh", "own") and standards[0]["description"].startswith("Cells are")
    assert fits(hmh, {ref: {"codes": [{"code": "7.PS.3", "grade": "7"}], "source": "teacher"}})[1:] == ("teacher", "other")
    standards, source, place = fits(other, {})
    assert (source, place, standards[0]["grade"], standards[0]["own"]) == ("hmh", "other", "7", False)
    assert fits(none, {})[1:] == (None, "open")
    assert fits(none, {"C" * 32: {"codes": [], "source": "lulia"}})[1:] == ("lulia", "none")
    # HMH's code of the class's own grade stays its own when Lulia's list does not hold it.
    odd = _candidate(_row(2, 1, "Odd", ref="D" * 32, target_standards=["6.XX.9"]))
    assert fits(odd, {})[2] == "own" and fits(odd, {})[0][0]["description"] is None
    # Kept by the book's number while only its pages were known, and found again once HMH's page is read.
    assert fits(none, {"1.3": {"codes": [{"code": "6.LS.3", "grade": "6"}], "source": "lulia"}})[1:] == ("lulia", "own")


def test_the_list_covers_every_grade_the_book_says_it_is_for():
    assert ts.grades_of("6", ["Into Science: Grades 6-8"]) == ["5", "6", "7", "8"]
    assert ts.grades_of("5", ["Into Math: Grade 5"]) == ["4", "5", "6"] and ts.grades_of("K", []) == ["K", "1"]
    assert ts.grades_of("6-8", []) == ["5", "6", "7", "8", "9"]


NAMES = ("Characteristics of Cells", "The Water Cycle", "Defining Engineering Problems", "Asexual and Sexual Reproduction")


def _science(tag, lists):
    """A 6th grade science class whose HMH book covers grades 6 to 8, and the state's list for those grades."""
    teacher, class_id, client, sql = _room(tag, grade="6", subject="Science", state="ZZ")
    lists("state", [(c, d, g, "Science", "Science") for c, d, g in SIX + SEVEN + EIGHT], state="ZZ")
    refs = {name: uuid4().hex.upper() for name in NAMES}
    saved = client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": {
        "kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IS_G68", "name": "HMH Into Science: Grades 6-8"},
        "lessons": [{"ref": ref, "title": name, "unit_label": "Unit 1", "unit_name": name, "label": "Lesson 1"} for name, ref in refs.items()]}})
    assert saved.status_code == 200, saved.text
    return teacher, class_id, client, sql, refs


ANSWERS = {"Characteristics of Cells": ["6.LS.1", "9.ZZ.9"], "The Water Cycle": ["7.ESS.1"], "Defining Engineering Problems": [],
           "Asexual and Sexual Reproduction": ["8.LS.2"]}


def _answer(prompt, answers=None):
    """The stand-in reads the numbered lessons the way the model is asked to."""
    out = []
    for text in prompt.split("LESSONS:")[1].split("STANDARDS:")[0].splitlines():
        number, _, title = text.strip().partition(". ")
        codes = (answers or ANSWERS).get(title)
        if number.isdigit() and codes is not None:
            out.append({"index": int(number), "codes": codes})
    return {"lessons": out}


def test_every_lesson_is_matched_once_by_what_it_teaches(lists):      # noqa: F811
    teacher, class_id, client, sql, refs = _science("hmhfit", lists)
    before = client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()
    assert before["fit"] == {"own": 0, "other": 0, "none": 0, "open": 4} and before["can_match"] and before["class_grade"] == "6"

    model = _Model(_answer)
    got = ts.match(class_id, teacher["teacher_id"], client=model)
    assert got == {"matched": 4, "left": 0, "note": None} and len(model.prompts) == 1
    assert "[grade 8] 8.LS.2" in model.prompts[0] and "never by the class's grade" in model.prompts[0]
    assert teacher["teacher_id"] not in model.prompts[0]
    assert ts.match(class_id, teacher["teacher_id"], client=model) == {"matched": 0, "left": 0, "note": None}
    assert len(model.prompts) == 1                                                                        # asked once

    shelf = client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()
    assert shelf["fit"] == {"own": 1, "other": 2, "none": 1, "open": 0}
    by = {x["title"]: x for u in shelf["units"] for x in u["lessons"]}
    cells, water = by["Characteristics of Cells"], by["The Water Cycle"]
    assert (cells["place"], [s["code"] for s in cells["standards"]], cells["standards_from"]) == ("own", ["6.LS.1"], "lulia")   # 9.ZZ.9 is no standard
    assert cells["standards"][0]["description"] == "Cells are the fundamental unit of life." and not cells["standards"][0]["taught"]
    assert (water["place"], water["grades"]) == ("other", ["7"]) and by["Defining Engineering Problems"]["place"] == "none"

    # The state's tab counts it, and a taught mark on the standard shows on the lesson.
    listed = client.get(f"/api/v1/classes/{class_id}/intelligence/curriculum/state-standards").json()
    assert next(s for u in listed["units"] for s in u["standards"] if s["code"] == "6.LS.1")["hmh"][0]["title"] == "Characteristics of Cells"
    marked = client.put(f"/api/v1/classes/{class_id}/intelligence/curriculum/standards/taught", json={"code": "6.LS.1", "taught": True})
    assert marked.status_code == 200
    detail = client.get(f"/api/v1/textbook/classes/{class_id}/lesson", params={"key": cells["key"]}).json()
    assert detail["standards"][0]["taught"] and detail["sheet_list"] == [] and detail["class_grade"] == "6"


def test_a_failed_match_keeps_nothing_and_says_so(lists):      # noqa: F811
    teacher, class_id, client, sql, refs = _science("hmhfail", lists)
    got = ts.match(class_id, teacher["teacher_id"], client=_Model(lambda p: RuntimeError("down")))
    assert got["matched"] == 0 and got["left"] == 4 and got["note"] == ts.COULD_NOT
    # One lesson left out and one answered with a code that is not in the list: those two wait.
    partly = dict(ANSWERS, **{"The Water Cycle": ["9.NOT.1"]})
    partly.pop("Asexual and Sexual Reproduction")
    got = ts.match(class_id, teacher["teacher_id"], client=_Model(lambda p: _answer(p, partly)))
    assert (got["matched"], got["left"], got["note"]) == (2, 2, None)
    assert client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()["fit"] == {"own": 1, "other": 0, "none": 1, "open": 2}


def test_the_teachers_own_choice_is_never_replaced_and_belongs_to_them(lists):      # noqa: F811
    from tests.test_scan_batches import _register
    teacher, class_id, client, sql, refs = _science("hmhpick", lists)
    ref = refs["The Water Cycle"]
    url = f"/api/v1/textbook/classes/{class_id}"
    options = client.get(f"{url}/standards/options").json()["standards"]
    assert [s["code"] for s in options if s["own"]] == [c for c, _, _ in SIX] and {s["grade"] for s in options} == {"6", "7", "8"}
    saved = client.put(f"{url}/lesson/standards", json={"key": ref, "codes": ["6.PS.3"]})
    assert saved.status_code == 200 and (saved.json()["place"], saved.json()["standards_from"]) == ("own", "teacher"), saved.text
    ts.match(class_id, teacher["teacher_id"], client=_Model(_answer))
    assert client.get(f"{url}/lesson", params={"key": ref}).json()["standards_from"] == "teacher"
    assert client.put(f"{url}/lesson/standards", json={"key": ref, "codes": ["MADE.UP.1"]}).status_code >= 400
    assert client.put(f"{url}/lesson/standards", json={"key": "nothing", "codes": []}).status_code == 404
    assert client.get(f"{url}/lesson", params={"key": "nothing"}).status_code == 404
    assert client.put(f"{url}/lesson/standards", json={"key": ref, "codes": []}).json()["place"] == "none"
    assert client.put(f"{url}/lesson/standards", json={"key": ref, "codes": None}).json()["place"] == "open"

    stranger = _client(_register("hmhpick-other"))
    for call in (lambda: stranger.get(f"{url}/lesson", params={"key": ref}), lambda: stranger.get(f"{url}/standards/options"),
                 lambda: stranger.put(f"{url}/lesson/standards", json={"key": ref, "codes": []}), lambda: stranger.post(f"{url}/standards/match")):
        assert call().status_code == 403
    assert textbook_shelf.for_create(class_id, _register("hmhpick-third")["teacher_id"], ref) is None


def test_a_planned_hmh_lesson_takes_its_match(lists):      # noqa: F811
    from src.lms_agents.tools import lesson_standards
    from src.lms_agents.tools.class_pacing import load_pacing
    from src.lms_agents.tools.class_textbook import enrich_units
    teacher, class_id, client, sql, refs = _science("hmhplan", lists)
    ts.match(class_id, teacher["teacher_id"], client=_Model(_answer))
    planned = client.put(f"/api/v1/textbook/classes/{class_id}/plan", json={"keys": [refs[n] for n in NAMES[:3]]})
    assert planned.status_code == 200, planned.text
    lessons = {x["textbook"]["title"]: x for u in load_pacing(class_id)["units"] for x in u["lessons"]}
    cells, water, design = (lessons[n] for n in NAMES[:3])
    assert (cells["target_standards"], cells["standards_from"]) == (["6.LS.1"], "lulia")
    assert (water["target_standards"], water["standards_from"]) == (["7.ESS.1"], "lulia")       # said to be another grade's, not made one of the 6th's
    assert design["target_standards"] == [] and design["standards_from"] == lesson_standards.NOTHING_FIT and not lesson_standards.needs_match(design)
    assert cells["textbook"]["key"] == refs["Characteristics of Cells"]
    # HMH's own codes stay ahead of Lulia's match, and the teacher's on the calendar ahead of both.
    row = _row(6, 1, "Sums", ref="E" * 32, target_standards=["5.NF.1"], standards_read_at="now")
    units = [{"name": "Module 6", "lessons": [{"id": "1", "title": "Lesson 1: Sums", "target_standards": [], "review_standards": []},
                                              {"id": "2", "title": "Lesson 1 again", "target_standards": ["5.OWN.1"], "review_standards": []}]}]
    enrich_units(units, [row], [], "print", {}, {"E" * 32: {"codes": [{"code": "6.NS.4", "grade": "6"}], "source": "lulia"}})
    assert units[0]["lessons"][0]["target_standards"] == ["5.NF.1"] and units[0]["lessons"][0]["standards_from"] == "textbook"
    assert units[0]["lessons"][1]["target_standards"] == ["5.OWN.1"]


# --- Making something from it on Create -----------------------------------------------------------------------------------
KEY, THREAD_ID = "R" * 32, str(uuid4())
LESSON = {"lesson": {"key": KEY, "title": "Animal Body Systems.", "i_can": "I can explain how body systems work together."},
          "codes": [{"code": "6.LS.4", "short": "6.LS.4", "description": "Living systems…", "standard_id": None}], "note": None}


@pytest.fixture
def hmh(world, monkeypatch):      # noqa: F811
    world["cls"] = {"class_id": CLASS_ID, "name": "6th Grade Science", "grade_level": "6", "subject": "Science", "level": "easier"}
    world["lesson"] = LESSON
    monkeypatch.setattr(textbook_shelf, "for_create", lambda cid, tid, key: world["lesson"] if key else None)
    return world


def _make(**kw):
    return turn(class_id=CLASS_ID, action="from_lesson", lesson_key=KEY, **kw)


def test_a_lesson_can_be_made_into_every_kind_in_one_step(hmh):
    for kind in orch.MAKE_KINDS:
        hmh["enqueued"].clear()
        got = _make(template_id=kind)
        assert got["message"]["kind"] == "make", (kind, got["message"])
        (_, made), = hmh["enqueued"]
        assert made["standards_ids"] == ["6.LS.4"] and made["standards_origin"] == "matched" and made["level"] == "easier"
        assert "Level: easier." in got["message"]["text"]
        if kind == "warm_up":       # on what comes before the lesson (Phase 140), so not that HMH lesson's sheet
            assert "textbook_lesson" not in made and made["question_count"] == 4
            assert made["topic"] == got["context"]["topic"] == "Earlier skills students need before: Animal Body Systems"
            continue
        assert made["textbook_lesson"] == {"key": KEY, "title": "Animal Body Systems."}, kind
        assert got["context"]["topic"] == "Animal Body Systems"
        assert made["topic"].startswith("Animal Body Systems. Learning objective: I can explain how body systems work together.")
        assert made["output_template_id"] == ("worksheet" if kind == "student_slides" else kind)
    assert _make()["message"]["kind"] == "make"
    assert hmh["enqueued"][-1][1]["output_template_id"] == "worksheet"                                    # a plain "make" is a worksheet
    with pytest.raises(orch.CreateError):
        turn(class_id=CLASS_ID, action="from_lesson", lesson_key="")
    with pytest.raises(orch.CreateError):
        turn(action="from_lesson", lesson_key=KEY)                                                         # no class


def test_a_teacher_guide_is_made_with_no_plan_behind_it(hmh):
    from src.lms_agents.tools import teacher_guide
    got = _make(template_id="teacher_guide")
    (_, made), = hmh["enqueued"]
    lesson = made["lesson"]
    assert lesson["title"] == "Animal Body Systems" and lesson["teach"] == [0] and lesson["standards"] == ["6.LS.4"]
    assert lesson["learning_objectives"] == ["I can explain how body systems work together."] and lesson["minutes"] == 20
    assert got["message"]["text"].startswith("Requested a teacher guide on Animal Body Systems (6.LS.4).")
    assert teacher_guide.event_name(made) == teacher_guide.EVENT
    prompt = teacher_guide._prompt({**made, "limits": sheet_level.teach_block(made)}, lesson, {}, None, "", "")
    assert "THIS CLASS'S LEVEL: EASIER" in prompt and "Direct Instruction" in prompt


def test_a_standard_makes_slides_or_a_quiz_too(hmh, monkeypatch):
    import src.lms_agents.tools.class_standards as cs
    monkeypatch.setattr(cs, "class_standard", lambda cid, code: {"code": code, "description": "Cells are the fundamental unit of life."})
    got = turn(class_id=CLASS_ID, action="from_standard", standard_code="6.LS.1", template_id="slide_deck")
    assert hmh["enqueued"][-1][1]["deck_from"] == "topic" and got["context"]["template_id"] == create_slides.TEACH
    turn(class_id=CLASS_ID, action="from_standard", standard_code="6.LS.1", template_id="quiz_test")
    assert hmh["enqueued"][-1][1]["output_template_id"] == "quiz_test" and "textbook_lesson" not in hmh["enqueued"][-1][1]
    with pytest.raises(orch.CreateError):
        turn(class_id=CLASS_ID, action="refine", template_id="teacher_guide", message="shorter")


def test_the_file_asked_for_is_kept_and_only_said_where_there_is_one(hmh, monkeypatch):
    import src.lms_agents.tools.google_connections as gc
    got = _make(template_id="worksheet", file="docx")
    assert got["context"]["file"] == "docx" and "tap Word file above it" in got["message"]["text"]
    slides = turn(class_id=CLASS_ID, thread_id=got["thread_id"], action="make", template_id="slide_deck")   # the same thread, another kind
    assert "Word" not in slides["message"]["text"]
    assert "PowerPoint" in _make(template_id="slide_deck", file="pptx")["message"]["text"]
    monkeypatch.setattr(gc, "provider_enabled", lambda provider: True)
    got = _make(template_id="quiz_test", google="form")
    assert got["context"]["google"] == "form" and "file" not in got["context"]


def test_another_grades_lesson_says_so_and_another_topic_lets_the_lesson_go(hmh):
    hmh["lesson"] = {**LESSON, "codes": [{"code": "7.ESS.1", "short": "7.ESS.1", "description": "The hydrologic cycle", "standard_id": None}],
                     "note": "Ohio teaches this in 7th grade, so I kept it at a 6th grade level."}
    got = _make()
    assert "Ohio teaches this in 7th grade" in got["message"]["text"] and hmh["enqueued"][-1][1]["standards_ids"] == ["7.ESS.1"]
    again = turn(class_id=CLASS_ID, thread_id=got["thread_id"], action="make", template_id="exit_ticket")
    assert hmh["enqueued"][-1][1]["textbook_lesson"]["key"] == KEY and again["context"]["lesson"]
    turn(class_id=CLASS_ID, thread_id=got["thread_id"], message="rocks and minerals")
    assert "textbook_lesson" not in hmh["enqueued"][-1][1] and "Learning objective" not in hmh["enqueued"][-1][1]["topic"]
    # Nobody matched it: its title is matched like any topic.
    hmh["lesson"] = {**LESSON, "codes": None}
    _make()
    assert hmh["enqueued"][-1][1]["standards_ids"] == ["4.NF.A.2", "4.NF.A.1"]
    # No standard covers it: it carries none, and nothing is searched for.
    hmh["lesson"] = {**LESSON, "codes": [], "note": "No Ohio standard covers this lesson, so it carries no code."}
    _make()
    assert hmh["enqueued"][-1][1]["standards_ids"] == []


def test_a_guide_on_screen_is_changed_by_message_and_never_taken_for_a_sheet(hmh, monkeypatch):
    import src.lms_agents.routers.assignments as router
    from src.lms_agents.tools import teacher_guide
    sent = []

    async def dispatch(aid, work_order):
        sent.append((aid, work_order))
    monkeypatch.setattr(router, "dispatch_generation", dispatch)
    monkeypatch.setattr(crew, "create_pending_assignment", lambda wo: "new-guide")
    monkeypatch.setattr(teacher_guide, "again", lambda source, change="": {"output_template_id": "teacher_guide", "guide_change": change})
    hmh["threads"][THREAD_ID] = {"thread_id": THREAD_ID, "title": "t", "class_id": CLASS_ID, "messages": [], "artifact_ids": [ARTIFACT_ID],
                                 "context": {"artifact_id": ARTIFACT_ID, "topic": "cells", "grade": "6", "subject": "Science", "codes": []}}
    hmh["artifacts"][ARTIFACT_ID] = _artifact(output_template_id="teacher_guide")
    got = turn(thread_id=THREAD_ID, message="make it shorter")
    assert sent == [("new-guide", {"output_template_id": "teacher_guide", "guide_change": "make it shorter"})]
    assert got["message"]["artifact_id"] == "new-guide"
    turn(thread_id=THREAD_ID, artifact_id=ARTIFACT_ID, message="make slides to teach this")
    assert hmh["enqueued"][-1][1]["deck_from"] == "topic"                                                # from the topic, not from the guide


def test_a_guides_own_check_is_what_the_page_says():
    label = trust.trust_summary({"score": 80, "guide": {"checked": True, "check_these": ["Step 2 may be wrong."]}}, has_content=True, source=None)
    assert label["label"] == "Guide checked · 1 to look at" and label["check_these"][0]["what"] == "Step 2 may be wrong."
    assert trust.trust_summary({"guide": {"checked": False}}, has_content=True, source=None)["label"].startswith("Guide not checked")
    assert orch.template_label("teacher_guide") == "Teacher guide"


def test_what_create_is_told_about_a_lesson_comes_from_the_classes_own_list(lists):      # noqa: F811
    teacher, class_id, client, sql, refs = _science("hmhcreate", lists)
    ts.match(class_id, teacher["teacher_id"], client=_Model(_answer))
    ask = lambda name: textbook_shelf.for_create(class_id, teacher["teacher_id"], refs[name])     # noqa: E731
    cells = ask("Characteristics of Cells")
    assert [c["code"] for c in cells["codes"]] == ["6.LS.1"] and cells["note"] is None and cells["lesson"]["key"] == refs["Characteristics of Cells"]
    water = ask("The Water Cycle")
    assert [c["code"] for c in water["codes"]] == ["7.ESS.1"] and "teaches this in 7th grade, so I kept it at a 6th grade level" in water["note"]
    assert ask("Defining Engineering Problems")["codes"] == []
    assert textbook_shelf.for_create(class_id, teacher["teacher_id"], "nothing") is None


# --- What was made for it, and a planned week -----------------------------------------------------------------------------
def test_a_lesson_lists_what_was_made_for_it(lists):      # noqa: F811
    from psycopg2.extras import Json
    teacher, class_id, client, sql, refs = _science("hmhmade", lists)
    ref, made = refs["Characteristics of Cells"], {}
    for name, template, source, status in (("sheet", "worksheet", None, "complete"), ("newer", "worksheet", "sheet", "complete"),
                                           ("slides", "slide_deck", None, "complete"), ("failed", "quiz_test", None, "failed")):
        made[name] = str(uuid4())
        sql("""INSERT INTO assignments (assignment_id, teacher_id, class_id, title, status, output_template_id, output_format, source_assignment_id, work_order)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, 'html', %s::uuid, %s)""", made[name], teacher["teacher_id"], class_id, name, status,
            template, made.get(source), Json({"textbook_lesson": {"key": ref, "title": "Cells"}}))
    detail = client.get(f"/api/v1/textbook/classes/{class_id}/lesson", params={"key": ref}).json()
    assert {s["title"] for s in detail["sheet_list"]} == {"newer", "slides"} and detail["sheets"] == 2
    shelf = client.get(f"/api/v1/textbook/classes/{class_id}/shelf").json()
    assert {x["title"]: x["sheets"] for u in shelf["units"] for x in u["lessons"]}["Characteristics of Cells"] == 2


def test_a_week_is_made_at_the_classes_level_and_names_its_hmh_lesson():
    from src.lms_agents.crews import planning_crew
    order = {"output_template_id": "worksheet", "variant": "worksheet", "question_count": 10, "config": {},
             "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3}}
    day = {"day": "mon", "date": "2026-12-07", "topic": "Cells", "objective": "I can model a cell.", "standards": ["6.LS.1"], "work_orders": [order],
           "pacing_lesson": {"textbook": {"key": KEY, "title": "Characteristics of Cells"}, "standards_from": "lulia"}}

    def build(shape):
        return planning_crew._build_plan_work_orders(str(uuid4()), {"daily_plans": [day], "day_shape": shape}, "class", "teacher",
                                                     "Science", "6")[0]["work_order"]
    easy = build({"level": "easier"})
    assert easy["level"] == "easier" and easy["difficulty_distribution"]["hard"] == 0
    assert sum(easy["difficulty_distribution"].values()) == easy["question_count"]
    assert easy["textbook_lesson"] == {"key": KEY, "title": "Characteristics of Cells"}
    before = build({})                                  # a plan built before there were levels
    assert "level" not in before and before["difficulty_distribution"] == {"easy": 3, "medium": 4, "hard": 3}
    assert "analyze how/why" in planning_crew.RIGOR_RULE and "small steps" in sheet_level.PLANNER_RIGOR["easier"]


def test_the_level_is_the_classes_and_stays_with_it():
    from src.lms_agents.routers.assignments import build_revision_work_order
    teacher, class_id, client, sql = _room("level", grade="6", subject="Science")
    put = lambda level: client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, "level": level})     # noqa: E731
    assert put("easier").json()["level"] == "easier" and put("hardest").status_code == 422
    listed = client.get("/api/v1/classes/").json()["classes"]
    assert next(c for c in listed if c["class_id"] == class_id)["template_prefs"]["level"] == "easier"
    focus = client.get("/api/v1/next-week/focus", params={"class_id": class_id}).json()
    assert focus["class_settings"]["level"] == "easier"
    assert [c["id"] for c in focus["class_settings"]["level_choices"]] == ["easier", "on_grade", "challenge"]
    source = {"assignment_id": str(uuid4()), "teacher_id": teacher["teacher_id"], "questions": [{}] * 10, "title": "Cells",
              "work_order": {"level": "easier", "topic": "Cells", "textbook_lesson": {"key": KEY}}}
    again = build_revision_work_order(source, "regenerate")
    assert again["level"] == "easier" and again["difficulty_distribution"]["hard"] == 0 and again["textbook_lesson"]["key"] == KEY


def test_create_takes_the_new_parts_of_a_turn():
    from src.lms_agents.routers.create import TURN_ACTIONS, TurnRequest
    assert "from_lesson" in TURN_ACTIONS and TurnRequest(action="from_lesson", lesson_key="x", file="docx").file == "docx"
    with pytest.raises(ValueError):
        TurnRequest(file="exe")
    assert asyncio.iscoroutinefunction(orch.run_turn)
