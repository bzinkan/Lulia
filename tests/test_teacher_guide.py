"""A teacher guide for direct instruction: what it says is checked, its pictures are counted by code, and it is the
teacher's alone (Phase 119)."""
import base64
import io
import json
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import day_shape, equation_check, pack_changes, sheet_counts, teacher_guide as tg, week_materials
from src.lms_agents.tools import teacher_guide_pages as pages
from tests.test_pack_changes import Says, pack, refined  # noqa: F401 - fixtures
from tests.test_warm_up import COUNTS, WEEK

RAW = {
    "hook": "How much of our garden bed is planted?", "have_ready": ["whiteboards"],
    "steps": [
        {"name": "Plant five eighths", "minutes": 4, "say": "I plant five parts.", "write": "5/8 = 1/8 + 1/8 + 1/8 + 1/8 + 1/8", "ask": "What does the 5 tell us?",
         "listen": "It counts the planted parts.", "picture": {"type": "tiles", "rows": 1, "columns": 8, "filled": 5}},
        {"name": "Clear two eighths", "minutes": 5, "say": "I clear two of them.", "write": "5/8 − 2/8 = 3/8", "ask": "What stays the same?",
         "listen": "The 8 stays.", "picture": {"type": "tiles", "rows": 1, "columns": 8, "filled": 3, "removed": 2}},
        {"name": "Put them back", "minutes": 3, "say": "Put the two back.", "write": "3/8 + 2/8 = 5/8", "ask": "Why?", "listen": "They join.",
         "picture": {"type": "tiles", "rows": 1, "columns": 8, "filled": 3, "added": 2}}],
    "mistake": {"wrong": "4/6 + 3/6 = 7/12", "why": "They add the bottoms.", "say": "Look at 4/6.", "ask": "Can it be less?", "listen": "7/12 < 4/6.",
                "pictures": [{"type": "strips", "bars": [{"parts": 6, "filled": 4, "label": "4/6"}, {"parts": 12, "filled": 7, "label": "7/12"}]}]},
    "practice": {"who": "groups of three", "items": [
        {"problem": "4/6 + 3/6", "answer": "7/6 = 1 1/6", "note": "7/6 is correct too.", "picture": {"type": "strips", "bars": [{"parts": 6, "filled": 7}]}},
        {"problem": "7/6 − 2/6", "answer": "5/6", "note": "", "picture": None}]},
    "stuck": ["Count the parts aloud."], "ready": [{"ask": "What do you add to 5/6 to make 2?", "answer": "7/6"}],
    "words": [{"word": "Numerator", "meaning": "counts the parts"}],
    "check": {"items": [{"problem": "6/8 − 1/8", "answer": "5/8"}], "if_not": "Go back to picture 2."},
    "strips": [1, 8, 6], "art": {"scene": "a school garden", "piece": {"base": "bare soil", "object": "a lettuce plant"}},
}
DAY = {"day": "mon", "date": "2031-03-03", "title": "Garden beds", "topic": "Like denominators", "standards": ["4.NF.3"],
       "learning_objectives": ["I can add fractions."],
       "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Review."},
                      {"phase": "Direct Instruction", "duration_minutes": 20, "description": "Model a garden bed with 5/8 planted."},
                      {"phase": "Guided Practice", "duration_minutes": 30, "description": "Groups of three."}],
       "work_orders": [week_materials.order("worksheet", ["4.NF.3"], 10)]}


def _raw(**changes):
    return {**deepcopy(RAW), **changes}


def _work(**extra):
    return {"lesson": tg.lesson_of(DAY), "grade_level": "5", "subject": "Mathematics", "topic": "Like denominators", "teacher_id": str(uuid4()),
            "output_template_id": "teacher_guide", "standards_ids": ["4.NF.3"], **extra}


class Model:
    """Answers each call in turn, and keeps what it was asked."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.asked.append(kw["messages"][0]["content"])
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(answer))], stop_reason="end_turn")


# ---- arithmetic
@pytest.mark.parametrize("text, expected", [
    ("5/8 − 2/8 = 3/8", [True]), ("4/6 + 3/6 = 7/12", [False]), ("4/6 + 3/6 = 7/6 = 1 1/6", [True]), ("7 × 8 = 54", [False]),
    ("(2 + 3) × 4 = 20", [True]), ("3 x 4 = 12", [True]), ("1,200 ÷ 4 = 300", [True]), ("$3.50 + $1.25 = $4.75", [True]), ("4/6 > 7/12", [True]),
    ("So 7/6 = 1 1/6, and 2 + 2 = 5.", [True, False]), ("20 - 5 - 3 = 12", [True]), ("1/2 = 0.5", [True]),
    # What code cannot read is left alone, never called false.
    ("x + 2 = 11", []), ("3x + 2 = 11", []), ("5/8 − ___ = 3/8", []), ("10 ÷ 3 = 3 R1", []), ("3^2 = 9", []), ("3² = 9", []),
    ("half of 10 = 5", []), ("4 tens + 3 ones = 43", []), ("60 = 1 hour", []), ("25% = 1/4", []), ("8:30 = 8", []), ("6 - 2 = 4 left", []),
    ("12 = 1 ten and 2 ones", []), ("5 ÷ 0 = 0", []), ("", []), (None, []),
])
def test_code_works_every_number_sentence_it_can_read(text, expected):
    assert [s["true"] for s in equation_check.number_sentences(text)] == expected


def test_a_whole_statement_is_true_false_or_not_for_code():
    assert equation_check.holds("4/6 + 3/6 = 7/6 = 1 1/6.") is True and equation_check.holds("4/6 + 3/6 = 7/12") is False
    assert equation_check.holds("Plants eat soil") is None and equation_check.holds("So 2 + 2 = 4") is None


# ---- which days, and in what place
@pytest.mark.parametrize("phase, teaches", [
    ("Direct Instruction", True), ("Teach and Model", True), ("Mini-lesson", True), ("I Do", True), ("Introduction to fractions", True),
    ("Model and Guided Practice", True), ("Warm-up", False), ("Guided Practice", False), ("Independent Practice", False), ("Exit Ticket", False),
    ("Stations", False), ("Closing", False), ("Quiz", False)])
def test_a_guide_is_for_the_part_the_teacher_teaches(phase, teaches):
    assert tg.needs_guide({"procedures": [{"phase": phase, "duration_minutes": 20}]}) is teaches


def test_the_lesson_a_guide_is_written_from():
    lesson = tg.lesson_of(DAY)
    assert (lesson["teach"], lesson["minutes"], lesson["phase"], lesson["sheets"]) == ([1], 20, "Direct Instruction", ["worksheet"])
    assert lesson["procedures"][1] == {"phase": "Direct Instruction", "minutes": 20, "description": "Model a garden bed with 5/8 planted."}
    two = tg.lesson_of({**DAY, "procedures": [*DAY["procedures"], {"phase": "Teach: subtracting", "duration_minutes": 15, "description": ""}]})
    assert (two["teach"], two["minutes"], two["phase"]) == ([1, 3], 35, "Direct Instruction and Teach: subtracting")
    none = tg.lesson_of({**DAY, "procedures": [DAY["procedures"][0], DAY["procedures"][2]]})        # asked for anyway: the longest part
    assert (none["teach"], none["minutes"]) == ([1], 30)


def test_every_teaching_day_has_a_guide_when_the_class_chose_one():
    settled = day_shape.settle_materials(deepcopy(WEEK), ["warm_up", "teacher_guide", "worksheet", "quiz_test"], COUNTS)
    kinds = [[o["output_template_id"] for o in d["work_orders"]] for d in settled]
    assert kinds[0] == ["warm_up", "teacher_guide", "worksheet", "exit_ticket"] and kinds[2] == ["warm_up", "teacher_guide", "exit_ticket"]
    assert "teacher_guide" not in kinds[3]                                                          # a test day
    guide = settled[0]["work_orders"][1]
    assert guide["question_count"] == 0 and guide["difficulty_distribution"] == {}
    alone = deepcopy(WEEK[0]) | {"procedures": [{"phase": "Independent Practice", "duration_minutes": 50, "description": ""}]}
    assert "teacher_guide" not in [o["output_template_id"] for o in day_shape.settle_materials([alone], ["teacher_guide", "worksheet"], COUNTS)[0]["work_orders"]]
    assert all("teacher_guide" not in [o["output_template_id"] for o in d["work_orders"]]
               for d in day_shape.settle_materials(deepcopy(WEEK), ["worksheet"], COUNTS))
    assert sheet_counts.count_for("teacher_guide", COUNTS) == 0 and sheet_counts.for_order({"output_template_id": "teacher_guide"}, "teacher_guide", None, "5", "Math") == 0


@pytest.mark.parametrize("message, kinds", [
    ("add a teacher guide on Monday", {"teacher_guide"}), ("make the Monday guide shorter", {"teacher_guide"}),
    ("I want a worksheet teacher guide", {"teacher_guide"}), ("add teacher notes and a worksheet", {"teacher_guide", "worksheet"}),
    ("a study guide please", set()), ("a direct instruction sheet", {"teacher_guide"})])
def test_a_message_can_ask_for_a_guide(message, kinds):
    assert week_materials.named(message) == kinds


def test_a_guide_asked_for_or_dropped_by_message_stays_that_way():
    days = day_shape.settle_materials(deepcopy(WEEK), ["worksheet"], COUNTS)
    changes = week_materials.clean_changes([{"day": "mon", "kind": "teacher_guide", "do": "add", "questions": 8}], "add an 8 question teacher guide Monday", days, set())
    assert changes == [{"day": "mon", "kind": "teacher_guide", "do": "add"}]                        # a guide has no number of questions
    asked = day_shape.settle_materials(week_materials.apply(days, changes), ["worksheet"], COUNTS)
    assert [o["output_template_id"] for o in asked[0]["work_orders"]] == ["teacher_guide", "worksheet"]
    assert week_materials.described(days, asked) == "Added a teacher guide on Monday."
    drop = week_materials.clean_changes([{"day": "mon", "kind": "teacher_guide", "do": "drop"}], "drop Monday's teacher guide", asked, {"mon"})
    gone = day_shape.settle_materials(week_materials.apply(asked, drop), ["teacher_guide", "worksheet"], COUNTS)
    assert [o["output_template_id"] for o in gone[0]["work_orders"]] == ["worksheet"]


def test_the_plan_sends_a_guide_to_its_own_job():
    plan = {"daily_plans": [{**DAY, "work_orders": [week_materials.order("teacher_guide", ["4.NF.3"], 0), *DAY["work_orders"]], "pacing_lesson": {"lesson_id": "L"}}],
            "day_shape": {"counts": COUNTS, "print_look": "ink_saver"}}
    guide, sheet = planning_crew._build_plan_work_orders(str(uuid4()), plan, str(uuid4()), str(uuid4()), "Mathematics", "5")
    assert guide["work_order"]["output_template_id"] == "teacher_guide" and guide["fresh"] is True
    assert guide["work_order"]["lesson"]["minutes"] == 20 and guide["work_order"]["question_count"] == 0 and guide["work_order"]["design_theme"] == "ink_saver"
    assert tg.event_name(guide["work_order"]) == "guide/generation.requested" and tg.event_name(sheet["work_order"]) == "assignment/generation.requested"
    assert "lesson" not in sheet["work_order"]
    assert "Direct Instruction" in day_shape.prompt_section(90, by_lesson=True, guide=True) and "TEACHER GUIDE" not in day_shape.prompt_section(90, by_lesson=True)


# ---- what code holds a guide to
def test_a_sound_guide_has_nothing_wrong():
    guide = tg.clean(RAW)
    assert tg.problems(guide) == [] and len(guide["steps"]) == 3 and guide["steps"][1]["picture"] == {
        "type": "tiles", "rows": 1, "columns": 8, "filled": 3, "removed": 2, "added": 0}


def test_complete_practice_direction_is_preserved_or_rejected_never_cut_midword():
    text = "Read the four choices aloud. Students choose one and check it independently without discussing answers."
    assert tg.clean({"practice": {"who": text}})["practice"]["who"] == text
    with pytest.raises(ValueError, match="guided practice"):
        tg.clean({"practice": {"who": "Long " * 65}})


def _with_step(**changes):
    raw = _raw()
    raw["steps"][1].update(changes)
    return tg.clean(raw)


@pytest.mark.parametrize("guide, where", [
    (_with_step(write="5/8 − 2/8 = 4/8"), "steps.2.write"),
    (_with_step(listen="Because 8 − 2 = 5."), "steps.2.listen"),
    (_with_step(picture={"type": "tiles", "columns": 8, "filled": 4, "removed": 2}), "steps.2.picture"),
    (tg.clean(_raw(mistake={**RAW["mistake"], "wrong": "4/6 + 3/6 = 7/6"})), "mistake"),
    (tg.clean(_raw(check={"items": [{"problem": "6/8 − 1/8", "answer": "5/16"}], "if_not": ""})), "check.1"),
    (tg.clean(_raw(practice={"who": "", "items": [{"problem": "4/6 + 3/6", "answer": "7/6 = 1 2/6"}]})), "practice.1"),
    (tg.clean(_raw(mistake={**RAW["mistake"], "wrong": "5/8 − 2/8 = 3/0"})), "mistake"),
    (tg.clean(_raw(practice={"who": "", "items": [{"problem": "2/8 + 4/8 = ?", "answer": "6/8 or 2/3"}]})), "practice.1"),
    (tg.clean(_raw(art={"scene": "a garden", "piece": None})), "art.piece"),
])
def test_what_is_certainly_wrong_is_found_and_taken_out(guide, where):
    found = tg.problems(guide)
    assert where in {f["where"] for f in found}
    assert where == "art.piece" or where not in {f["where"] for f in tg.problems(tg.without(guide, found))}


def test_a_guide_holds_only_what_the_page_can_print():
    guide = tg.clean({"steps": [{"name": "A", "say": "s", "minutes": "x", "picture": {"type": "hologram"}}, "junk", {"name": "", "say": "x"}],
                      "practice": "no", "strips": [1, 99, "x"], "art": {"scene": 4, "piece": {"base": "soil"}}, "mistake": {"why": "no wrong"},
                      "words": [{"word": "only"}], "extra": "dropped"})
    assert [s["picture"] for s in guide["steps"]] == [None] and guide["practice"]["items"] == [] and guide["strips"] == [1]
    assert guide["mistake"] is None and guide["words"] == [] and "extra" not in guide and guide["art"]["piece"] is None
    assert tg.clean_picture({"type": "tiles", "columns": 8, "filled": 7, "removed": 2}) is None                  # more than there are
    assert tg.clean_picture({"type": "tiles", "rows": 9, "columns": 9}) is None
    assert tg.clean_picture({"type": "number_line", "min": 0, "max": 2, "denominator": 6, "highlights": ["7/6"]})["type"] == "number_line"
    assert tg.clean_picture({"type": "picture_choice", "options": ["cat", "dog"]}) is None                       # a student answers on it
    assert tg.clean_picture({"type": "labeled_diagram", "subject": "plant cell", "labels": ["nucleus", "cell wall"]}) is not None
    assert tg.clean_picture({"type": "labeled_diagram", "subject": "plant cell", "labels": ["engine"]}) is None             # not a part it has
    assert tg.clean_picture({"type": "labeled_diagram", "subject": "a dragon", "labels": []}) is None and "plant" in tg._system().lower()
    area = {"type": "area_model", "row_parts": [20, 3], "col_parts": [10, 4]}
    shown = [pages.picture_html({**area, "products": n}, {}).count("<text") for n in (0, 2, 4)]
    assert shown == [4, 6, 8] and pages.picture_html(area, {}).count("<text") == 8                                         # only what is worked so far
    assert "blanks" not in tg.clean_picture({"type": "cycle_diagram", "nodes": ["Egg", "Larva", "Adult"], "blanks": [1]})


@pytest.mark.parametrize("minutes", [3, 7, 12, 20, 45])
def test_the_steps_take_the_minutes_the_plan_gives(minutes):
    fitted = tg.fit_minutes(tg.clean(RAW), minutes)
    assert sum(s["minutes"] for s in fitted["steps"]) == minutes and all(s["minutes"] >= 1 for s in fitted["steps"])


# ---- writing it
@pytest.fixture()
def alone(monkeypatch):
    monkeypatch.setattr(tg, "_hidden", lambda work_order: work_order)
    from src.lms_agents.tools import standards_match
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: {"4.NF.3": "Understand a fraction as a sum. " * 9})


def test_a_guide_that_is_wrong_goes_back_once_and_keeps_the_rest(alone):
    bad = _raw()
    bad["steps"][1]["write"] = "5/8 − 2/8 = 4/8"
    model = Model(bad, {"steps": RAW["steps"], "words": [{"word": "New", "meaning": "word"}]})
    guide = tg.write(_work(), client=model)
    assert guide["steps"][1]["write"] == "5/8 − 2/8 = 3/8" and guide["words"] == [{"word": "New", "meaning": "word"}]
    assert "is not true" in model.asked[1] and guide["practice"] == tg.clean(RAW)["practice"]
    assert sum(s["minutes"] for s in guide["steps"]) == 20 and guide["lesson"]["title"] == "Garden beds"
    assert guide["standards"][0]["code"] == "4.NF.3" and guide["standards"][0]["text"].endswith("…") and len(guide["standards"][0]["text"]) < 140


def test_what_stays_wrong_is_taken_out_rather_than_printed(alone):
    bad = _raw(check={"items": [{"problem": "6/8 − 1/8", "answer": "5/16"}], "if_not": "Again."})
    guide = tg.write(_work(), client=Model(bad, {"check": bad["check"]}))
    assert guide["check"]["items"] == [] and len(guide["steps"]) == 3
    with pytest.raises(tg.GuideProblem):
        tg.write(_work(), client=Model({"steps": []}, {"steps": []}))


def test_a_change_keeps_every_section_the_teacher_did_not_ask_about(alone):
    before = tg.plain(tg.clean(RAW))
    model = Model({"words": [{"word": "Sum", "meaning": "what you get when you add"}], "lesson": {"title": "Hacked"}, "check_these": ["x"]})
    guide = tg.write(_work(guide_before=before, guide_change="use the word sum"), client=model)
    assert guide["words"][0]["word"] == "Sum" and guide["lesson"]["title"] == "Garden beds" and "check_these" not in guide
    assert {k: guide[k] for k in ("hook", "mistake", "practice", "stuck", "ready", "check", "strips", "art")} == {
        k: before[k] for k in ("hook", "mistake", "practice", "stuck", "ready", "check", "strips", "art")}
    assert "use the word sum" in model.asked[0] and "word for word" in model.asked[0]
    with pytest.raises(tg.GuideProblem, match="can change"):
        tg.write(_work(guide_before=before, guide_change="what is the weather"), client=Model({}))


def test_the_checker_is_fixed_once_and_what_it_still_doubts_is_printed(alone):
    guide = tg.write(_work(), client=Model(RAW))
    wrong = {"problems": [{"kind": "false_statement", "where": "words", "what": "\"counts the parts\" is loose", "right": "the top number", "fix": "say top number"},
                          {"kind": "taste", "where": "steps", "what": "dull"}]}
    model = Model(wrong, {"words": [{"word": "Numerator", "meaning": "the top number"}]}, {"problems": []})
    fixed = tg.check(_work(), guide, client=model)
    assert fixed["words"][0]["meaning"] == "the top number" and fixed["check_these"] == [] and fixed["checked"] is True
    assert "dull" not in model.asked[1] and fixed["lesson"] == guide["lesson"] and fixed["standards"] == guide["standards"]
    doubted = tg.check(_work(), guide, client=Model(wrong, {}, wrong, {"verdicts": [{"n": 1, "untrue": True}]}))
    assert doubted["check_these"] == ["\"counts the parts\" is loose. Should be: the top number"]
    html = pages.render_guide(tg.content_of(doubted, {}), _work())
    assert "Check before you teach" in html and "is loose" in html
    # A report that does not hold up when it is read again is not printed; one nobody read again is.
    assert tg.check(_work(), guide, client=Model(wrong, {}, wrong, {"verdicts": [{"n": 1, "untrue": False}]}))["check_these"] == []
    assert tg.check(_work(), guide, client=Model(wrong, {}, wrong, RuntimeError("down")))["check_these"] == doubted["check_these"]
    assert tg.check(_work(), guide, client=Model({"problems": []}))["checked"] is True
    # No verdict is never the same as nothing wrong: a refused or cut-off reply once passed every guide.
    for silence in ([RuntimeError("down")], [None, None], [{}, {"problems": "none"}]):
        assert tg.check(_work(), guide, client=Model(*silence))["checked"] is False
    assert tg.check(_work(), guide, client=Model(None, {"problems": []}))["checked"] is True               # asked for once more


def test_a_report_the_checker_takes_back_is_not_one(alone):
    guide = tg.clean(RAW)
    said = [{"kind": "wrong_answer", "where": "steps", "what": "Step 1 shows 5 of 8, so nothing is wrong there", "right": "5"},
            {"kind": "wrong_answer", "where": "check", "what": "6/8 - 1/8 is not 5/16", "right": ""},
            {"kind": "false_statement", "where": "words", "what": "a numerator is not the bottom number", "right": "the top number", "fix": "say top"}, "junk"]
    assert [f["where"] for f in tg.judge(_work(), guide, client=Model({"problems": said}))] == ["words"]


# ---- Sunburst's pictures
def _png(colour):
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 64), colour).save(out, format="PNG")
    return base64.b64encode(out.getvalue()).decode()


class Painter:
    def __init__(self, fail=""):
        self.asked, self.fail = [], fail
        self.images = SimpleNamespace(generate=self._make, edit=self._make)

    def _make(self, **kw):
        self.asked.append(kw["prompt"])
        if self.fail and self.fail in kw["prompt"]:
            raise RuntimeError("no")
        return SimpleNamespace(data=[SimpleNamespace(b64_json=_png("red"))])


@pytest.fixture()
def teacher():
    from tests.test_scan_batches import _register
    return _register("guide-art")["teacher_id"]


def test_sunburst_draws_the_scene_and_one_square_and_never_a_number(teacher):
    guide, painter = tg.clean(RAW), Painter()
    art = tg.draw(_work(teacher_id=teacher), guide, client=painter)
    assert set(art) == {"wanted", "scene", "base", "filled"} and all(art[k].startswith("/9j/") for k in ("scene", "base", "filled"))
    assert len(painter.asked) == 3 and all("No letters, text, numerals" in p and "8" not in p for p in painter.asked)
    kept, again = Painter(), tg.clean(_raw(hook="Another question?"))
    assert tg.draw(_work(teacher_id=teacher, guide_art=art), again, client=kept) == art and kept.asked == []          # the same pictures
    apples = tg.clean(_raw(art={"scene": "a school garden", "piece": {"base": "a wooden crate", "object": "an apple"}}))
    made = tg.draw(_work(teacher_id=teacher, guide_art=art), apples, client=kept)
    assert len(kept.asked) == 2 and made["scene"] == art["scene"]


def test_a_picture_that_cannot_be_made_is_left_out(teacher, monkeypatch):
    assert set(tg.draw(_work(teacher_id=teacher), tg.clean(RAW), client=Painter(fail="bare soil"))) == {"wanted", "scene"}
    monkeypatch.setenv("GUIDE_ART_DAILY_LIMIT", "2")                                         # two were just taken
    painter = Painter()
    assert set(tg.draw(_work(teacher_id=teacher), tg.clean(RAW), client=painter)) == {"wanted"} and painter.asked == []
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert set(tg.draw(_work(teacher_id=teacher), tg.clean(RAW))) == {"wanted"}


# ---- the pages
def _content(art=None, **changes):
    guide = tg.fit_minutes(tg.clean(_raw(**changes)), 20) | {"lesson": tg.lesson_of(DAY), "standards": [{"code": "4.NF.3", "text": "A sum."}], "checked": True, "check_these": []}
    return tg.content_of(guide, art or {})


def test_every_part_of_a_picture_is_placed_and_counted_by_code():
    html = pages.picture_html({"type": "tiles", "rows": 1, "columns": 8, "filled": 3, "removed": 2, "added": 0}, {}, {8})
    assert (html.count('class="cell filled"'), html.count('class="cell removed"'), html.count('class="cell empty"')) == (3, 2, 3)
    assert html.count("1 over 8") == 8 and "1 over 8" not in pages.picture_html({"type": "tiles", "rows": 1, "columns": 8, "filled": 3, "removed": 2, "added": 0}, {}, {6})
    added = pages.picture_html({"type": "tiles", "rows": 2, "columns": 3, "filled": 1, "removed": 0, "added": 4}, {}, {6})
    assert (added.count('class="cell added"'), added.count('class="cell empty"')) == (4, 1) and "1 over 6" not in added
    bars = pages.picture_html({"type": "strips", "bars": [{"parts": 6, "filled": 7, "label": ""}]}, {})
    assert bars.count('class="strip"') == 2 and bars.count('class="on"') == 7


def test_the_guide_prints_what_the_teacher_needs_and_nothing_a_student_wrote():
    html = pages.render_guide(_content(), {"grade_level": "5", "subject": "Mathematics"})
    for words in ("Garden beds", "Monday, March 3", "Direct Instruction · 20 minutes", "The mistake to expect", "Guided practice answers", "If they’re stuck",
                  "Before they work alone", "Fraction strips", "Board pictures 1 to 5", "Board picture 3", "I can add fractions.", "nothing here is graded"):
        assert words in html, words
    assert "Check before you teach" not in html and "<script" not in html
    evil = pages.render_guide(_content(hook="<script>x</script>", stuck=["<img src=x onerror=1>"]), {"grade_level": "<b>", "subject": "<i>"})
    assert "<script>" not in evil and "<img src=x" not in evil and "&lt;img" in evil and "<i>" not in evil.split("</style>")[1].replace("<i></i>", "")


def test_the_pictures_are_put_in_the_page_once_and_left_out_of_the_ink_saver():
    art = {k: tg._jpeg(base64.b64decode(_png("green")), (64, 64)) for k in ("scene", "base", "filled")}
    html = pages.render_guide(_content(art), {"grade_level": "5", "subject": "Mathematics"})
    assert html.count(art["filled"]) >= 1 and html.count("background-image:url(") == 2 and '<img class="scene"' in html
    ink = pages.render_guide(_content(art), {"grade_level": "5", "subject": "Mathematics", "design_theme": "ink_saver"})
    assert "data:image" not in ink and 'class="cell filled"' in ink and "plainart" in ink
    hostile = {**art, "scene": '/9j/" onload="x', "base": "javascript:1"}
    assert "onload" not in pages.render_guide(_content(hostile), {}) and "javascript" not in pages.board_document(_content(hostile))


def test_the_board_pictures_follow_the_steps():
    slides = pages.board_slides(_content())
    assert [s["step"] for s in slides] == [0, 1, 2, 3, -1]
    assert "Is this right?" in slides[-1]["html"] and "Say: I clear two of them." in slides[2]["notes"]
    assert pages.board_document(_content()).count('class="slide') == 5
    bare = _content(steps=[{"name": "Talk", "minutes": 3, "say": "Listen."}, {"name": "More", "minutes": 3, "say": "Again.", "write": "Plants make food."}], hook="", mistake=None)
    assert [s["step"] for s in pages.board_slides(bare)] == [2]                            # nothing to show for the first
    assert "Board picture 1" in pages.render_guide(bare, {})


# ---- the stored guide
@pytest.fixture()
def stored(pack):  # noqa: F811
    from psycopg2.extras import Json
    aid, content = str(uuid4()), _content()
    work = {**_work(), "class_id": pack.class_id, "teacher_id": pack.tid, "plan_id": pack.id}
    pack.sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, plan_id, title, output_template_id, output_format, status, assigned_date, version,
                                         work_order, created_at)
                VALUES (%s, %s, %s, %s, 'Generating', 'teacher_guide', 'html', 'generating', '2031-03-03', 1, %s, NOW())""",
             aid, pack.class_id, pack.tid, pack.id, Json(work))
    tg.store({**work, "guide_art": {"big": "x"}, "guide_change": "y"}, content["guide"], {}, aid)
    data = pack.now()[0]
    data["daily_plans"][0]["work_orders"].insert(0, week_materials.order("teacher_guide", ["5.NF.1"], 0))
    for key in ("materials", "assignments"):
        data["generation_progress"][key].insert(0, {"day": "mon", "assignment_id": aid, "template": "teacher_guide", "source": "generate", "status": "complete", "title": "g"})
    pack.sql("UPDATE lesson_plans SET plan_data = %s WHERE plan_id = %s", Json(data), pack.id)
    pack.guide = aid
    return pack


def test_a_guide_is_the_teachers_and_never_a_students_sheet(stored):
    row = stored.client.get(f"/api/v1/assignments/{stored.guide}").json()
    assert row["title"] == "Teacher guide: Garden beds" and row["questions"] == [] and row["student_html"] == "" and "Garden beds" in row["answer_key_html"]
    assert not {k for k in row["work_order"] if k.startswith("guide_")} and row["work_order"]["lesson"]["minutes"] == 20
    url = f"/api/v1/assignments/{stored.guide}"
    assert stored.client.get(f"{url}/preview").status_code == 404 and stored.client.get(f"{url}/preview?version=teacher").status_code == 200
    assert stored.client.get(f"{url}/docx").status_code == 409 and stored.client.get(f"{url}/student-slides").status_code == 409
    assert stored.client.post(f"{url}/refine", json={"message": "easier"}).status_code == 409
    assert row["editor"]["can_edit"] is False
    assert stored.stranger.get(f"{url}/board").status_code == 403
    board = stored.client.get(f"{url}/board").json()
    assert (board["count"], board["width"], board["height"], len(board["notes"])) == (5, 1280, 720, 5) and "Clear two eighths" in board["html"]
    assert stored.client.get(f"/api/v1/assignments/{stored.ids[('mon', 'worksheet')]}/board").status_code == 409
    assert stored.sql("SELECT COUNT(*) FROM generation_history WHERE assignment_id = %s", stored.guide) == [(0,)]
    from src.lms_agents.tools import gradebook, lulia_watchers, sheet_codes
    assert all("teacher_guide" in kinds for kinds in (sheet_codes.UNCODED_TEMPLATES, gradebook.UNGRADED_TEMPLATES, lulia_watchers.SHEET_TEMPLATES_NOT))
    folder = stored.client.get(f"/api/v1/class-folders/{stored.class_id}/materials").json()["items"]
    assert [i["kind"] for i in folder if i["assignment_id"] == stored.guide] == ["guide"]
    assert "Teacher guide: Garden beds" in stored.calendar()["2031-03-03"]


def test_a_guide_is_not_scored_like_a_sheet(stored):
    stored.sql("UPDATE lesson_plans SET status = 'generating' WHERE plan_id = %s", stored.id)
    week = stored.client.get(f"/api/v1/next-week/{stored.id}").json()
    guide = next(a for a in week["assignments"] if a["template"] == "teacher_guide")
    assert guide["status"] == "complete" and guide["title"] == "Teacher guide: Garden beds" and guide["quality"] is None


def test_make_a_different_one_and_change_it_are_new_versions_from_its_own_job(stored):
    out = stored.client.post(f"/api/v1/assignments/{stored.guide}/revise", json={"action": "regenerate"}).json()
    (event,) = stored.sent
    assert event.name == "guide/generation.requested" and event.data["work_order"]["source_assignment_id"] == stored.guide
    assert "guide_change" not in event.data["work_order"] and event.data["work_order"]["lesson"]["title"] == "Garden beds" and out["plan_replaced"] is True
    avoiding = tg.with_source(event.data["work_order"])
    assert "a school garden" in avoiding["guide_avoid"] and "guide_before" not in avoiding and "guide_art" not in avoiding
    stored.sent.clear()
    stored.client.post(f"/api/v1/assignments/{stored.guide}/revise", json={"action": "regenerate", "notes": "use apples"})
    changing = tg.with_source(stored.sent[0].data["work_order"])
    assert changing["guide_change"] == "use apples" and changing["guide_before"]["steps"][0]["name"] == "Plant five eighths" and "lesson" not in changing["guide_before"]
    assert stored.stranger.post(f"/api/v1/assignments/{stored.guide}/revise", json={"action": "regenerate"}).status_code == 403


def test_the_pack_box_changes_adds_and_takes_out_a_guide(stored):
    out = stored.say("Make Monday's teacher guide shorter", [{"do": "edit", "sheet": "S1", "ask": "shorter"}])
    (event,) = out["events"]
    assert out["reply"] == "Changing Monday's teacher guide now." and event["work_order"]["guide_change"] == "shorter"
    assert tg.event_name(event["work_order"]) == tg.EVENT and stored.kinds()[0] == ("mon", "teacher_guide") and stored.now()[1] == "generating"
    stored.sql("UPDATE assignments SET status = 'complete' WHERE assignment_id = %s", event["assignment_id"])
    stored.sql("UPDATE lesson_plans SET status = 'complete' WHERE plan_id = %s", stored.id)
    added = stored.say("Add a teacher guide on Tuesday", [{"do": "add", "day": "tue", "kind": "teacher_guide", "questions": 9}])
    assert added["reply"] == "Adding a teacher guide to Tuesday. It's being made now."
    work = added["events"][0]["work_order"]
    assert work["lesson"]["day"] == "tue" and work["question_count"] == 0 and ("tue", "teacher_guide") in stored.kinds()
    stored.sql("UPDATE assignments SET status = 'complete' WHERE assignment_id = %s", added["events"][0]["assignment_id"])
    stored.sql("UPDATE lesson_plans SET status = 'complete' WHERE plan_id = %s", stored.id)
    gone = stored.say("Drop Tuesday's teacher guide", [{"do": "remove", "sheet": "S4"}])
    assert gone["reply"] == "Took Tuesday's teacher guide out of the pack." and ("tue", "teacher_guide") not in stored.kinds()
    assert pack_changes.undo_pack(stored.id, stored.tid) and ("tue", "teacher_guide") in stored.kinds()


def test_a_change_that_cannot_be_made_leaves_the_pack_with_the_guide_it_had(stored):
    from src.lms_agents.inngest.functions.guide_generation import _give_up
    stored.client.post(f"/api/v1/assignments/{stored.guide}/revise", json={"action": "regenerate", "notes": "what is the weather"})
    event = stored.sent[0]
    assert stored.now()[0]["generation_progress"]["materials"][0]["assignment_id"] == event.data["assignment_id"]
    _give_up(event.data["work_order"], event.data["assignment_id"], "That isn't something Lulia can change on this guide.")
    assert stored.now()[0]["generation_progress"]["materials"][0]["assignment_id"] == stored.guide
    failed = stored.client.get(f"/api/v1/assignments/{event.data['assignment_id']}").json()
    assert failed["status"] == "failed" and "can change on this guide" in failed["error"]


def test_student_names_never_reach_the_writer_and_stay_on_the_teachers_page(stored, monkeypatch):
    stored.sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 3, 'Marisol Quintero', true)", stored.class_id)
    day = {**DAY, "title": "Marisol Quintero's garden", "procedures": [DAY["procedures"][0], {**DAY["procedures"][1], "description": "Ask Marisol Quintero to plant."}]}
    model = Model(RAW)
    guide = tg.write(_work(teacher_id=stored.tid, lesson=tg.lesson_of(day), topic="Beds with Marisol Quintero"), client=model)
    assert "Marisol" not in model.asked[0] and "Quintero" not in model.asked[0] and "a student" in model.asked[0]
    assert guide["lesson"]["title"] == "Marisol Quintero's garden"                        # the teacher's own page


def test_the_class_keeps_its_choice_and_google_takes_only_the_board_pictures(stored, monkeypatch):
    saved = stored.client.put("/api/v1/next-week/class-settings", json={"class_id": stored.class_id, "materials": ["worksheet", "teacher_guide"]}).json()
    assert saved["materials"] == ["worksheet", "teacher_guide"]
    from src.lms_agents.routers import next_week
    assert next_week._safe_include(["teacher_guide", "video"]) == ["teacher_guide"]
    from src.lms_agents.routers import google_exports
    monkeypatch.setattr(google_exports.connections, "require_provider", lambda name: None)
    for kind in ("doc", "form", "student_slides"):
        r = stored.client.post("/api/v1/google-exports", json={"kind": kind, "assignment_id": stored.guide})
        assert r.status_code >= 400 and "board pictures" in json.dumps(r.json())


def test_the_board_pictures_are_a_powerpoint_with_notes(stored):
    pytest.importorskip("playwright")
    from pptx import Presentation
    data, count = pages.board_pptx(_content(), "Garden beds")
    deck = Presentation(io.BytesIO(data))
    assert count == len(deck.slides) == 5
    assert "Ask: What stays the same?" in deck.slides[2].notes_slide.notes_text_frame.text
