"""A week's figures, made once and shared by letter (Phase 175).

Brian, 2026-12-06, after looking at a hand-built Cells & Tissues week: "Yes, start item 1". A science week gets a few
lettered drawings (Figure A, Figure B), chosen once from the approved plan and painted once, and every sheet, slide and
guide of a day prints the same ones and asks about them by their letter. Covered here: what code accepts from the
model, drawing a figure and its "after" once, keeping both halves on the plan so a retry repeats nothing, the day's
work orders, the writer's and the checker's lines, the fixed rule, a change by message, and every place they print.

No model, no Sunburst, no database, no network: the painter, the judge and storage are stood in for.
Run: docker compose exec api pytest tests/test_week_figures.py -v
"""
from __future__ import annotations

import base64
import io
import json
import zipfile
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.crews import planning_crew
from src.lms_agents.tools import day_shape, sheet_looks
from src.lms_agents.tools import science_drawings as sd
from src.lms_agents.tools import week_figures as wf
from src.lms_agents.tools.template_renderer import render_template, ticket_fits_twice
from tests.test_science_drawings import Store

KEY_A = "drawings/" + "a" * 32 + ".jpg"
KEY_B = "drawings/" + "b" * 32 + ".jpg"
CHEEK = "one flat cheek cell seen face-on under a classroom microscope, with its nucleus and its thin edge"
ONION = "a row of brick-shaped onion skin cells side by side, each with a dark nucleus, seen under a microscope"
FIG_A = {"letter": "A", "caption": "Cheek cell, face-on", "show": CHEEK, "job": "look", "key": KEY_A, "w": 600, "h": 480}
FIG_B = {"letter": "B", "caption": "Onion skin cells", "show": ONION, "job": "compare", "key": KEY_B, "w": 640, "h": 400}
WEEK_DAYS = {
    "mon": {"title": "What cells look like", "topic": "cells", "objective": "", "codes": [], "sheets": ["worksheet"]},
    "tue": {"title": "Cells make tissues", "topic": "tissues", "objective": "", "codes": [], "sheets": ["warm-up"]},
    "wed": {"title": "Tissues at work", "topic": "tissues", "objective": "", "codes": [], "sheets": ["exit ticket"]},
}


def _jpeg(size=(400, 300), colour=(200, 120, 120)) -> bytes:
    im = Image.new("RGB", size, "white")
    ImageDraw.Draw(im).ellipse([40, 40, size[0] - 40, size[1] - 40], fill=colour, outline="black", width=5)
    out = io.BytesIO()
    im.save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture
def pictures(monkeypatch):
    """Storage holding the two figures' paintings."""
    store = Store(monkeypatch)
    store.files[KEY_A] = _jpeg()
    store.files[KEY_B] = _jpeg((500, 300), (120, 160, 200))
    return store


def _q(n, text, answer="the thin edge"):
    return {"question_number": n, "question_text": text, "answer": answer, "difficulty": "easy", "standard_code": "MS-LS1-2"}


def _sheet(*texts, figures=(FIG_A, FIG_B)):
    content = {"title": "Cells up close", "instructions": "Look closely at the figures.",
               "questions": [_q(i, t) for i, t in enumerate(texts, start=1)]}
    if figures:
        content["figures"] = [dict(f) for f in figures]
    return content


SCI6 = {"grade": "6", "subject": "Science"}


# ---------------------------------------------------------------------------
# 1. What code accepts from the model
# ---------------------------------------------------------------------------
def test_figures_are_lettered_by_code_and_only_drawable_ones_on_this_week_s_days_are_kept():
    raw = {"figures": [
        {"letter": "C", "show": CHEEK, "caption": "Cheek cell.", "job": "look", "days": ["Monday", "tue", "sat"]},
        {"letter": "D", "show": "a cell", "caption": "Too short", "job": "look", "days": ["mon"]},          # nothing to draw
        {"letter": "E", "show": ONION, "caption": "Onion cells", "job": "wiggle", "days": ["mon", "wed"]},  # job made plain
        {"letter": "F", "show": ONION + " again", "caption": "Third on Monday", "job": "look", "days": ["mon"]},   # Monday is full
        {"letter": "G", "show": CHEEK + ", torn", "caption": "Torn cell", "job": "after", "of": "C",
         "change": "a tear across the middle of the cell", "days": ["wed"]},
        {"letter": "H", "show": CHEEK + ", dyed", "caption": "Dyed", "job": "after", "of": "Z", "change": "a blue dye", "days": ["wed"]},
    ]}
    got = wf.settle(raw, WEEK_DAYS)
    assert [(f["letter"], f["job"], f["days"]) for f in got] == [
        ("A", "look", ["mon", "tue"]), ("B", "look", ["mon", "wed"]), ("C", "after", ["wed"])]
    assert got[0]["caption"] == "Cheek cell" and got[2]["of"] == "A"          # the model's C is our A
    assert wf.settle({"figures": "none"}, WEEK_DAYS) == [] and wf.settle(None, WEEK_DAYS) == []


def test_a_figure_whose_words_carry_a_student_s_name_is_dropped():
    hide = lambda text: text.replace("Maya", "STUDENT_1")      # noqa: E731 - the class lists' hide
    raw = {"figures": [{"show": CHEEK + " like the one Maya drew", "caption": "Cheek cell", "days": ["mon"]},
                       {"show": ONION, "caption": "Onion cells", "days": ["mon"]}]}
    assert [f["caption"] for f in wf.settle(raw, WEEK_DAYS, hide=hide)] == ["Onion cells"]


def test_the_model_is_told_the_week_and_the_limits():
    told = wf.prompt(WEEK_DAYS, "6", "Science")
    assert "- mon (Monday): What cells look like" in told and "Materials: warm-up" in told
    assert "Choose 2 to 6 figures" in told and "at most 2 figures" in told and "never ask for any" in told
    assert wf.applies("Life Science") and wf.applies("Science") and not wf.applies("Mathematics")


def test_only_days_with_a_sheet_that_prints_figures_are_offered():
    plan = {"daily_plans": [
        {"day": "Monday", "title": "Cells", "work_orders": [{"output_template_id": "worksheet"}]},
        {"day": "tue", "title": "Slides only", "work_orders": [{"output_template_id": "slide_deck"}]},
        {"day": "wed", "title": "A ticket", "standards": ["MS-LS1-1"], "work_orders": [{"output_template_id": "exit_ticket"},
                                                                                         {"output_template_id": "warm_up"}]},
    ]}
    days = wf.figure_days(plan)
    assert list(days) == ["mon", "wed"] and days["wed"]["sheets"] == ["exit ticket", "warm-up"] and days["wed"]["codes"] == ["MS-LS1-1"]


# ---------------------------------------------------------------------------
# 2. Drawn once: a figure, and an "after" painted as an edit of it
# ---------------------------------------------------------------------------
def _painting(extra=False) -> bytes:
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([300, 300, 700, 700], fill=(230, 160, 150), outline="black", width=8)
    if extra:
        d.line([300, 500, 700, 500], fill="black", width=14)
    out = io.BytesIO()
    im.save(out, format="PNG")
    return out.getvalue()


class Painter:
    def __init__(self):
        self.painted, self.edited = [], []
        self.images = SimpleNamespace(generate=self.generate, edit=self.edit)

    def generate(self, *, prompt, **_):
        self.painted.append(prompt)
        return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(_painting()).decode())])

    def edit(self, *, prompt, image, **_):
        self.edited.append(prompt)
        assert image.name.endswith(".png")
        return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(_painting(extra=True)).decode())])


class Judge:
    def __init__(self, pair=None):
        self.pair = pair or {"same": True, "shows_it": True, "has_writing": False}
        self.asked: list[str] = []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, *, model, messages, **_):
        text = messages[0]["content"][-1]["text"]
        self.asked.append("pair" if "Picture 2 should be picture 1" in text else "look")
        reply = self.pair if self.asked[-1] == "pair" else {"shows_it": True, "has_writing": False, "problem": ""}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reply))])


@pytest.fixture
def painting_store(monkeypatch):
    monkeypatch.setattr(sd, "_models", lambda: ("placer-model", "judge-model"))
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: False)
    return Store(monkeypatch)


def test_a_figure_and_its_after_are_painted_once_and_cut_from_the_same_box(painting_store):
    chosen = wf.settle({"figures": [
        {"show": CHEEK, "caption": "Cheek cell", "job": "look", "days": ["mon"]},
        {"show": CHEEK + ", torn across", "caption": "After a tear", "job": "after", "of": "A",
         "change": "a straight tear across the middle of the cell", "days": ["tue"]},
        {"show": ONION, "caption": "Onion cells", "job": "compare", "days": ["mon"]},
    ]}, WEEK_DAYS)
    painter, judge = Painter(), Judge()
    drawn, report = wf.draw(chosen, "6", None, client=judge, image_client=painter)
    assert report == {"wanted": 3, "drawn": 3} and [f["letter"] for f in drawn] == ["A", "B", "C"]
    assert len(painter.painted) == 2 and len(painter.edited) == 1 and "a straight tear" in painter.edited[0]
    assert "pair" in judge.asked
    a, b = drawn[0], drawn[1]
    assert (a["w"], a["h"]) == (b["w"], b["h"])                          # one box for both: they line up exactly
    assert all(sd._KEY.match(f["key"]) for f in drawn) and a["key"] != b["key"]

    again = Painter()
    drawn_again, _ = wf.draw(chosen, "6", None, client=Judge(), image_client=again)
    assert again.painted == again.edited == [] and [f["key"] for f in drawn_again] == [f["key"] for f in drawn]


def test_an_after_the_judge_rejects_is_left_out_and_its_figure_stays(painting_store):
    chosen = wf.settle({"figures": [
        {"show": CHEEK, "caption": "Cheek cell", "job": "look", "days": ["mon"]},
        {"show": CHEEK + ", torn", "caption": "Torn", "job": "after", "of": "A", "change": "a tear across the cell", "days": ["tue"]},
    ]}, WEEK_DAYS)
    painter = Painter()
    drawn, report = wf.draw(chosen, "6", None, client=Judge({"same": False, "shows_it": True, "has_writing": False}),
                            image_client=painter)
    assert [f["letter"] for f in drawn] == ["A"] and report["drawn"] == 1 and len(painter.edited) == 2


def test_nothing_is_drawn_without_a_painter(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert wf.draw([{"letter": "A", "show": CHEEK, "caption": "Cheek", "job": "look"}], "6") == ([], {"wanted": 1, "drawn": 0, "why": "off"})


# ---------------------------------------------------------------------------
# 3. Kept on the plan in two halves, so a retry repeats nothing
# ---------------------------------------------------------------------------
def test_the_choice_and_the_drawings_are_each_made_once(monkeypatch):
    from src.lms_agents.tools import google_integration_sync

    @contextmanager
    def transaction():
        yield None

    plan = {"teacher_id": "t1", "data": {"daily_plans": []}, "grade": "6", "subject": "Science"}
    calls = {"choose": 0, "draw": 0}
    monkeypatch.setattr(google_integration_sync, "transaction", transaction)
    monkeypatch.setattr(wf, "_plan_row", lambda cur, plan_id: deepcopy(plan))
    monkeypatch.setattr(wf, "_store", lambda plan_id, block: plan["data"].__setitem__(wf.FIELD, deepcopy(block)))

    def choose_for(data, **_):
        calls["choose"] += 1
        return {"version": 1, "chosen": [{"letter": "A", "show": CHEEK, "caption": "Cheek", "job": "look", "days": ["mon"]}],
                "items": [], "report": {"wanted": 1}}

    def draw(chosen, grade, teacher_id, **_):
        calls["draw"] += 1
        if calls["draw"] == 1:
            raise RuntimeError("the job runner stopped mid-step")
        return [{**chosen[0], "key": KEY_A, "w": 600, "h": 480}], {"wanted": 1, "drawn": 1}

    monkeypatch.setattr(wf, "choose_for", choose_for)
    monkeypatch.setattr(wf, "draw", draw)
    assert wf.ensure_for_plan("p1") == {"figures": 0, "why": "failed"}           # never raises
    assert plan["data"][wf.FIELD]["chosen"] and not plan["data"][wf.FIELD].get("drawn")
    assert wf.ensure_for_plan("p1") == {"figures": 1}                             # draws; does not choose again
    assert calls == {"choose": 1, "draw": 2} and plan["data"][wf.FIELD]["drawn"] is True
    assert wf.ensure_for_plan("p1") == {"figures": 1, "kept": True} and calls == {"choose": 1, "draw": 2}
    assert wf.for_day(plan["data"], "Monday") == [{"letter": "A", "caption": "Cheek", "show": CHEEK, "job": "look",
                                                   "key": KEY_A, "w": 600, "h": 480}]


def test_a_week_that_is_not_science_gets_none_and_no_call():
    block = wf.choose_for({"daily_plans": [{"day": "mon", "work_orders": [{"output_template_id": "worksheet"}]}]},
                          teacher_id=None, grade="5", subject="Mathematics", client=object())
    assert block["chosen"] == [] and block["report"] == {"why": "not_science"}


# ---------------------------------------------------------------------------
# 4. A day's materials get the day's figures
# ---------------------------------------------------------------------------
def _science_week():
    def day(name, topic):
        return {"day": name, "date": "2026-12-07", "title": topic.title(), "topic": topic, "standards": ["MS-LS1-1"],
                "procedures": [{"phase": "Direct Instruction", "duration_minutes": 30, "description": "Model it."}],
                "work_orders": []}
    days = day_shape.settle_materials([day("mon", "cells"), day("tue", "tissues")], ["warm_up", "worksheet"],
                                      {"warm_up": 4, "worksheet": 8, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8})
    items = [{**FIG_A, "days": ["mon", "tue"]}, {**FIG_B, "days": ["tue"]}]
    return {"daily_plans": days, wf.FIELD: {"version": 1, "items": items, "drawn": True}}


def test_each_sheet_of_a_day_carries_that_day_s_figures_and_is_written_fresh():
    built = planning_crew._build_plan_work_orders("12345678-plan", _science_week(), "class", "teacher", "Science", "6")
    with_figures = [b for b in built if b["work_order"].get(wf.FIELD)]
    assert with_figures and all(b["fresh"] for b in with_figures)
    letters = sorted({tuple(f["letter"] for f in b["work_order"][wf.FIELD]) for b in with_figures})
    assert letters == [("A",), ("A", "B")]
    assert all(b["work_order"][wf.FIELD][0]["key"] == KEY_A for b in with_figures)
    plain = planning_crew._build_plan_work_orders("12345678-plan", {**_science_week(), wf.FIELD: None}, "class", "teacher",
                                                  "Science", "6")
    assert not any(b["work_order"].get(wf.FIELD) for b in plain)


def test_the_writer_is_told_the_figures_and_the_sheet_carries_code_s_copy():
    order = {"teacher_id": "", "subject": "Science", "grade_level": "6", "topic": "cells", "output_template_id": "worksheet",
             "question_count": 6, wf.FIELD: [FIG_A, FIG_B]}
    told = wf.writer_block(order)
    assert "FIGURES ON THIS PAGE" in told and "- Figure A (Cheek cell, face-on): one flat cheek cell" in told
    assert "at least 3 of the 6 questions use a figure" in told and "written answer" in told and "no visual of its own" in told
    assert wf.writer_block({"question_count": 6}) == ""
    content = wf.attach({"questions": [], wf.FIELD: [{"letter": "Z", "key": "made up"}]}, order)
    assert [f["letter"] for f in content[wf.FIELD]] == ["A", "B"] and "days" not in content[wf.FIELD][0]
    assert wf.attach({"questions": []}, {})== {"questions": []}


def test_a_figure_is_named_only_by_its_letter():
    assert wf.letters_in("Look at Figure A and Figure B.") == ["A", "B"]
    assert wf.letters_in("Compare Figures A and C, then figures B–D.") == ["A", "C", "B", "D"]
    assert wf.letters_in("A cell has a nucleus. Figure out the answer.") == []
    sheet = _sheet("In Figure B, how are the cells arranged?")
    assert [f["letter"] for f in wf.named(sheet, sheet["questions"][0]["question_text"])] == ["B"]


# ---------------------------------------------------------------------------
# 5. The checker sees the figures, and a fixed rule holds the letters
# ---------------------------------------------------------------------------
def _judged(monkeypatch, content):
    seen = []

    def call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen.append(user)
        return json.dumps({"defects": []})
    monkeypatch.setattr(crew, "_call_claude", call)
    order = {"teacher_id": "", "subject": "Science", "grade_level": "6", "topic": "cells", "output_template_id": "worksheet",
             "question_count": len(content["questions"])}
    result = crew.run_qa_agent(None, order, {"standards": []}, content, {"answer_key": []})
    return result, seen[-1]


def test_the_checker_reads_what_each_figure_shows(monkeypatch):
    result, judge = _judged(monkeypatch, _sheet("Look at Figure A. Trace its edge, then name the part you traced.",
                                                "In Figure B, how are the cells arranged?"))
    assert "figures_at_the_top" in judge and "the_drawing_shows" in judge and ONION in judge
    assert "needs no visual of its own" in judge
    assert result["checks"].get("figure_letters", {}).get("pass", True) is True


def test_a_question_about_a_figure_the_page_does_not_print_is_sent_back(monkeypatch):
    result, _ = _judged(monkeypatch, _sheet("In Figure C, what holds the cells together?", "In Figure A, what is round?"))
    assert result["approved"] is False and result["checks"]["figure_letters"]["pass"] is False
    assert any("names Figure C, which this page does not print (it prints A, B)" in i for i in result["issues"])


def test_a_page_whose_figures_no_question_uses_is_sent_back(monkeypatch):
    result, _ = _judged(monkeypatch, _sheet("What is a cell?", "What is a tissue?"))
    assert result["checks"]["figure_letters"]["pass"] is False and "Rewrite questions so that they use them" in result["revision_notes"]
    plain, _ = _judged(monkeypatch, _sheet("What is a cell?", figures=()))
    assert "figure_letters" not in plain["checks"]


def test_a_question_about_a_figure_needs_no_visual_of_its_own():
    looks_at = _sheet("Look at Figure A. Trace its edge, then name the part you traced.")
    assert crew._detect_missing_visuals(looks_at) == []
    assert crew._detect_missing_visuals({**looks_at, wf.FIELD: []}) != []        # with no figure printed, it is missing


# ---------------------------------------------------------------------------
# 6. A change by message keeps the figures and their letters
# ---------------------------------------------------------------------------
def test_a_model_never_sees_a_figure_s_storage_key_and_a_change_keeps_them():
    from src.lms_agents.tools.slide_artwork import text_model_content
    sheet = _sheet("In Figure A, what is round?")
    assert wf.FIELD not in text_model_content(sheet)
    told = wf.refine_block(sheet)
    assert "FIGURES ON THIS PAGE" in told and "Figure B (Onion skin cells)" in told and KEY_A not in told
    revised = wf.carry(sheet, {"questions": [], wf.FIELD: [{"letter": "Q"}]})
    assert [f["letter"] for f in revised[wf.FIELD]] == ["A", "B"]
    assert wf.FIELD not in wf.carry({}, {"questions": [], wf.FIELD: [FIG_A]})


def test_a_refine_that_names_a_missing_figure_is_tried_again_and_the_figures_are_stored(monkeypatch, pictures):
    from src.lms_agents.tools import assignment_refiner as refiner
    from tests.test_chat_first_phase1 import TEACHER_ID, ScriptedClaude, _FakeConn, _all_ok, _inserted, _row

    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    content = _sheet("In Figure A, what is round?", "In Figure B, how are the cells arranged?", "What is a tissue?")
    content["scaffolds"] = {}
    wrong, right = deepcopy(content), deepcopy(content)
    for c in (wrong, right):
        c.pop(wf.FIELD)                     # the model never sees them, and never sends them back
    wrong["questions"][2]["question_text"] = "In Figure C, which cells are torn?"
    right["questions"][2]["question_text"] = "In Figure B, what shape is each cell?"
    right["questions"][2]["answer"] = "a brick shape"
    fake = ScriptedClaude([wrong, right], [_all_ok([right["questions"][2]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    row = _row(content, standards_ids=["MS-LS1-1"], pack_id="g68_science")
    row["work_order"].update({"topic": "cells", "grade_level": "6", "subject": "Science"})
    out = refiner.refine_assignment(row, TEACHER_ID, "make question 3 about Figure B", client=object())
    assert out["applied"] is True and len(fake.edit_calls()) == 2
    assert "FIGURES ON THIS PAGE" in fake.edit_calls()[0]["user"] and KEY_A not in fake.edit_calls()[0]["user"]
    assert "names Figure C, which this page does not print" in fake.edit_calls()[1]["user"]
    _, _, stored_content, _, _ = _inserted(sink)
    assert [f["letter"] for f in stored_content[wf.FIELD]] == ["A", "B"]


# ---------------------------------------------------------------------------
# 7. Where they print
# ---------------------------------------------------------------------------
def test_a_worksheet_prints_the_figures_under_its_directions_in_grey_with_the_colour_copy_hidden(pictures):
    html = render_template("worksheet", _sheet("In Figure A, what is round?"), meta=SCI6)
    assert html.index('class="instructions"') < html.index('class="fig-plates n2"') < html.index("In Figure A, what is round?")
    assert html.count('class="fig-ink"') == 2 and html.count('class="fig-colour"') == 2
    # The colour copy is hidden by a rule that outranks the one sizing every picture (the first real page printed both).
    assert ".fig-img img{" in html and ".fig-img img.fig-colour{display:none}" in html
    assert "Figure A</span>Cheek cell, face-on" in html and wf.NOT_SAME_SCALE in html
    assert 'class="fig-plates' in render_template("worksheet", _sheet("In Figure A, what is round?"), answer_key=True, meta=SCI6)
    assert "fig-plates" not in render_template("worksheet", _sheet("What is a cell?", figures=()), meta=SCI6)
    assert ".fig-plates .fig-colour { display: block !important; }" in sheet_looks._FULL_COLOUR_CSS


def test_a_figure_and_its_after_print_with_no_scale_note(pictures):
    after = {**FIG_B, "job": "after", "of": "A", "caption": "After a tear"}
    html = render_template("worksheet", _sheet("Compare Figures A and B.", figures=(FIG_A, after)), meta=SCI6)
    assert wf.NOT_SAME_SCALE not in html and 'class="fig-plates n2"' in html


def test_a_half_page_prints_them_small_and_counts_their_room(pictures):
    five = [_q(i, "In Figure A, what is round?") for i in range(1, 6)]
    two = five[:2]
    assert ticket_fits_twice(five) and not ticket_fits_twice(five, figures=True) and ticket_fits_twice(two, figures=True)
    content = {"title": "Cells check", "questions": two, wf.FIELD: [FIG_A, FIG_B]}
    html = render_template("exit_ticket", content, meta=SCI6)
    assert html.count('class="fig-plates n2 small"') == 2 and html.count("half-page ticket") == 2
    assert wf.SAME_LETTERS not in html
    tuesday = render_template("exit_ticket", {**content, wf.FIELD: [FIG_A, {**FIG_B, "letter": "C"}]}, meta=SCI6)
    assert f"{wf.NOT_SAME_SCALE} {wf.SAME_LETTERS}" in tuesday       # A and C: the letters are the week's
    warm = render_template("warm_up", {**content, "questions": five[:4]}, meta=SCI6)
    assert warm.count('class="fig-plates n2 small"') == 1 and warm.count("half-page ticket") == 1


def test_a_quiz_prints_them_too(pictures):
    html = render_template("quiz_test", _sheet("In Figure A, what is round?"), meta=SCI6)
    assert html.index('class="instructions"') < html.index('class="fig-plates n2"')


def test_a_question_s_figures_as_one_picture_for_slides_and_forms(pictures):
    sheet = _sheet("Compare Figure A with Figure B.")
    art = wf.question_art(sheet, sheet["questions"][0]["question_text"])
    with Image.open(io.BytesIO(base64.b64decode(art))) as im:
        assert im.width > im.height
    assert wf.question_art(sheet, "What is a cell?") == ""
    from src.lms_agents.tools.slide_html_builder import _figure_col
    assert 'alt="Figure A and Figure B"' in _figure_col(sheet, "Compare Figure A with Figure B.")


def test_student_slides_show_the_figures_a_question_names(pictures):
    from src.lms_agents.tools.student_slides import student_slides_html
    row = {"assignment_id": "x", "title": "Cells", "output_template_id": "worksheet", "version": 1, "status": "complete",
           "content_json": _sheet("In Figure B, how are the cells arranged?", "What is a tissue?"),
           "work_order": {"grade_level": "6", "subject": "Science"},
           "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "side by side"},
                                         {"question_number": 2, "correct_answer": "cells together"}]}}
    html, _ = student_slides_html(row)
    assert html.count('alt="Figure B"') == 1


def test_a_google_form_question_carries_its_figures(pictures):
    from src.lms_agents.tools.google_exports import form_plan
    content = _sheet("In Figure A, what is round?", "What is a tissue?")
    row = {"assignment_id": "x", "title": "Cells", "output_template_id": "quiz_test", "status": "complete", "content_json": content,
           "work_order": {"grade_level": "6", "subject": "Science"},
           "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "the cell"},
                                         {"question_number": 2, "correct_answer": "cells together"}]}}
    plan = form_plan(row)
    pictured = [i for i, _ in plan["pictures"]]
    assert len(pictured) == 1 and plan["items"][pictured[0]]["title"].startswith("1. In Figure A")


def test_the_word_copy_prints_them_in_grey(pictures):
    from src.lms_agents.tools.assignment_docx import build_docx_bytes
    row = {"assignment_id": "x", "title": "Cells", "output_template_id": "worksheet", "status": "complete", "version": 1,
           "content_json": _sheet("In Figure A, what is round?"), "work_order": {"grade_level": "6", "subject": "Science"},
           "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "the cell"}]}}
    with zipfile.ZipFile(io.BytesIO(build_docx_bytes(row))) as docx:
        media = [n for n in docx.namelist() if n.startswith("word/media/")]
    assert len(media) == 1
    with zipfile.ZipFile(io.BytesIO(build_docx_bytes({**row, "content_json": _sheet("What?", figures=())}))) as docx:
        assert not [n for n in docx.namelist() if n.startswith("word/media/")]


def test_the_guide_shows_today_s_figures_and_the_board_shows_them_in_colour(pictures):
    from src.lms_agents.tools import teacher_guide_pages as pages
    from tests.test_teacher_guide import _content
    content = {**_content(), wf.FIELD: [FIG_A, FIG_B]}
    slides = pages.board_slides(content)
    shown = [s for s in slides if s["step"] == "figures"]
    assert len(shown) == 1 and "Today’s figures" in shown[0]["html"] and "Figure A: Cheek cell, face-on" in shown[0]["notes"]
    assert wf.SCREEN_CSS in shown[0]["html"]
    html = pages.render_guide(content, {"grade_level": "6", "subject": "Science"})
    number = 1 + [s["step"] for s in slides].index("figures")
    assert "Today’s figures" in html and f"Board picture {number}" in html and wf.SCREEN_CSS in html
    ink = pages.render_guide(content, {"grade_level": "6", "subject": "Science", "design_theme": "ink_saver"})
    assert "Today’s figures" in ink and wf.SCREEN_CSS not in ink
    assert "Today’s figures" not in pages.render_guide(_content(), {"grade_level": "5", "subject": "Mathematics"})


def test_the_guide_writer_is_told_the_figures_and_the_guide_keeps_them():
    told = wf.guide_block({wf.FIELD: [FIG_A]})
    assert "FIGURES THE CLASS SEES TODAY" in told and "Point to the edge of Figure A" in told and wf.guide_block({}) == ""


def test_a_sheet_made_on_create_for_a_planned_day_gets_that_day_s_figures():
    from datetime import date

    from src.lms_agents.tools import today_lesson

    class Cur:
        def execute(self, sql, params):
            self.params = params

        def fetchone(self):
            return {"week_start_date": date(2026, 12, 7),
                    "figures": {"version": 1, "items": [{**FIG_A, "days": ["tue"]}], "drawn": True}}

    found = {"source": "plan", "plan": {"plan_id": "p1"}}
    assert [f["letter"] for f in today_lesson.day_figures(Cur(), "t", found, date(2026, 12, 8))] == ["A"]
    assert today_lesson.day_figures(Cur(), "t", found, date(2026, 12, 7)) == []          # Monday has none
    assert today_lesson.day_figures(Cur(), "t", found, date(2026, 12, 15)) == []         # a week the plan does not hold
    assert today_lesson.day_figures(Cur(), "t", {"source": "pacing", "ref": {}}, date(2026, 12, 8)) == []
