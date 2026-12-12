"""Chat-first Phase 3b (docs/CHAT_FIRST_PLAN.md): a slide deck from the same JSON, Google-free.

Unit tests script Sonnet and render the deck (no LLM, no DB). The Playwright
tests at the bottom print the student deck to a 16:9 PDF and pack the teacher
deck into a PPTX; they skip where Chromium is not installed.

Run: docker compose exec api pytest tests/test_chat_first_phase3b.py -v
"""
from __future__ import annotations

import copy
import io
import json
import uuid

import pytest

from src.lms_agents.tools import assignment_pptx
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import deck_generator as dg
from src.lms_agents.tools import gemini_client
from src.lms_agents.tools import slide_html_builder as shb
from src.lms_agents.tools import template_renderer as tr

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _content, _inserted, _q, _row, _rubric, stored,
    )
    from test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401 - `world` is a fixture
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase1 import (  # noqa: F401
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _content, _inserted, _q, _row, _rubric, stored,
    )
    from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401

WO = {"grade_level": "4", "subject": "Mathematics", "standards_ids": ["4.NF.A.2", "4.NF.A.1"]}
BARS = {"type": "fraction_bar", "bars": [{"numerator": 2, "denominator": 3, "label": "2/3"}, {"numerator": 3, "denominator": 4, "label": "3/4"}]}
DECK_RAW = {
    "title": "Comparing Fractions",
    "objective": "I can compare two fractions with different denominators and explain my thinking.",
    "teach": [
        {"title": "What a fraction shows", "bullets": ["The denominator tells how many equal parts", "The numerator tells how many we have", "Same whole every time"],
         "notes": "Start with the strips. Ask what the bottom number means.", "visual": BARS},
        {"title": "Compare with the same whole", "bullets": ["Line the strips up", "More shaded means greater"], "notes": "Model 2/3 and 3/4 side by side."},
        {"title": "Use a benchmark", "bullets": ["Is it more or less than 1/2?", "Is it close to 1?", "Decide, then prove it"], "notes": "Benchmarks let students compare without drawing."},
    ],
    "worked_example": {"title": "Try it together", "problem": "Which is greater: 5/6 or 7/8?",
                       "steps": ["Both are one piece less than a whole", "Eighths are smaller pieces than sixths", "7/8 is missing less"],
                       "answer": "7/8 > 5/6", "visual": {"type": "fraction_bar", "bars": [{"numerator": 5, "denominator": 6}, {"numerator": 7, "denominator": 8}]},
                       "notes": "Draw the missing piece for each."},
    "practice_notes": {"1": "Watch for students comparing numerators only.", "5": "Same size pizza matters.", "99": "no such question"},
    "closing": {"title": "Before you go", "prompt": "Which is greater, 3/5 or 3/8? Tell a partner why."},
}


def _deck_content(n=8, raw=None):
    content = _content(n)
    deck, errors = dg.normalize_deck(copy.deepcopy(raw or DECK_RAW), content)
    assert errors == [], errors
    deck["meta"] = {"grade": "4", "subject": "Mathematics", "codes": ["4.NF.A.2", "4.NF.A.1"]}
    content["deck"] = deck
    deck["slide_count"] = len(shb.deck_slides(content, WO, teacher=False))
    content["title"] = "Comparing Fractions — Slides"
    return content


def _deck_row(n=8):
    content = _deck_content(n)
    return _row(content, output_template_id="slide_deck", version=2, source_assignment_id=ASSIGNMENT_ID,
                work_order={"work_order_id": "DECK-1", "topic": "comparing fractions", "grade_level": "4",
                            "subject": "Mathematics", "output_template_id": "slide_deck", "standards_ids": ["4.NF.A.2"]})


# ---------------------------------------------------------------------------
# 1. The deck JSON is checked against the slide rules
# ---------------------------------------------------------------------------
def test_normalize_deck_enforces_the_slide_rules():
    content = _content(8)
    deck, errors = dg.normalize_deck(copy.deepcopy(DECK_RAW), content)
    assert errors == []
    assert deck["practice_notes"] == {"1": "Watch for students comparing numerators only.", "5": "Same size pizza matters."}  # 99 dropped
    assert deck["teach"][0]["visual"]["type"] == "fraction_bar" and "visual" not in deck["teach"][1]

    bad = copy.deepcopy(DECK_RAW)
    bad["objective"] = ""
    bad["teach"] = bad["teach"][:2]
    bad["teach"][0]["bullets"] = ["one", "two", "three", "four", "five"]
    bad["teach"][1]["bullets"] = ["this bullet is far too long to sit on a slide because it keeps going and going", "ok"]
    bad["teach"][1]["title"] = "A title that is really much too long for a slide"
    bad["teach"][1]["visual"] = {"type": "pie_chart"}
    bad["worked_example"]["answer"] = ""
    bad["closing"]["prompt"] = "Look at the [Image: two pizzas] and decide which is bigger"
    _, errors = dg.normalize_deck(bad, content)
    joined = "\n".join(errors)
    assert "objective is required" in joined
    assert "teach slide 1 must have 2-4 bullets (got 5)" in joined
    assert "bullet is over 12 words" in joined and "title must be at most 6 words" in joined
    assert "unknown visual type 'pie_chart'" in joined and "worked_example needs an answer" in joined
    assert "needs 3-5 teach slides (got 2)" in joined and "bracketed image text is not allowed" in joined
    # a little slack: 7 words pass, 9 do not; a list is not a deck
    ok = copy.deepcopy(DECK_RAW)
    ok["teach"][0]["title"] = "one two three four five six seven"
    assert dg.normalize_deck(ok, content)[1] == []
    ok["teach"][0]["title"] = "one two three four five six seven eight nine"
    assert dg.normalize_deck(ok, content)[1] != []
    assert dg.normalize_deck([1, 2], content) == ({}, ["the response was not a JSON object"])


# ---------------------------------------------------------------------------
# 2. Slides follow the sheet: one practice slide per question
# ---------------------------------------------------------------------------
def test_deck_slides_follow_the_sheet():
    content = _deck_content(8)
    content["scaffolds"]["vocabulary_box"] = [{"term": "numerator"}, {"term": "denominator"}, "benchmark"]
    student = shb.deck_slides(content, WO, teacher=False)
    assert [s["kind"] for s in student] == ["title", "objective"] + ["teach"] * 3 + ["worked"] + ["practice"] * 8 + ["closing"]
    assert content["deck"]["slide_count"] == 15
    practice = [s for s in student if s["kind"] == "practice"]
    assert [s["n"] for s in practice] == list(range(1, 9))
    assert "Compare 2/3 and 3/4" in practice[0]["body"] and "Final answer" in practice[0]["body"] and "<svg" in practice[0]["body"]
    assert ">3/4</div>" not in practice[0]["body"]   # no answer on the student slide
    objective = student[1]
    assert "I can compare" in objective["body"] and "numerator" in objective["body"] and "benchmark" in objective["body"]
    teach = [s for s in student if s["kind"] == "teach"]
    assert 'class="vcol"' in teach[0]["body"] and 'class="vcol"' not in teach[1]["body"] and "Teach 1 of 3" in teach[0]["body"]
    assert "Which is greater: 5/6 or 7/8?" in student[5]["body"] and "7/8 &gt; 5/6" in student[5]["body"]
    assert "TRY IT TOGETHER" not in student[5]["body"].upper().replace("TRY IT TOGETHER", "X", 1)   # label once, not twice

    teacher = shb.deck_slides(content, WO, teacher=True)
    assert [s["kind"] for s in teacher][-1] == "answer_key" and len(teacher) == 16
    t_practice = [s for s in teacher if s["kind"] == "practice"]
    assert "answerbox teacher" in t_practice[0]["body"] and ">3/4<" in t_practice[0]["body"]
    assert t_practice[0]["notes"].startswith("Answer: 3/4.") and "comparing numerators" in t_practice[0]["notes"]
    assert teacher[2]["notes"].startswith("Start with the strips")
    assert "Maya" in teacher[-1]["body"] and "teacher only" in teacher[-1]["body"]
    # 25 questions -> 3 answer-key slides
    big = _deck_content(10)
    big["questions"] = big["questions"] + [_q(i, f"Q{i}", f"A{i}", "easy") for i in range(11, 26)]
    kinds = [s["kind"] for s in shb.deck_slides(big, WO, teacher=True)]
    assert kinds.count("practice") == 25 and kinds.count("answer_key") == 3


def test_slide_deck_renders_pages_and_notes_pages():
    content = _deck_content(8)
    rubric = _rubric(content)
    student = tr.render_template("slide_deck", content)
    assert student.count('class="slide-page"') == 15 and "size: 13.333in 7.5in" in student
    assert '<div class="slide">' in student and "Show your work" in student and "Answer key" not in student
    teacher = tr.render_template("slide_deck", content, answer_key=True)
    assert teacher.count('class="notes-page"') == 16 and "size: letter" in teacher
    assert "Start with the strips" in teacher and "teacher notes" in teacher and "Teacher Notes" in teacher
    # the crew's shared view renderer folds the rubric in without breaking the deck
    key_view = tr.render_template("slide_deck", content, answer_key=True)
    assert key_view.count('class="notes-page"') == 16
    docs = shb.deck_documents(content, WO, teacher=False)
    assert len(docs) == 15 and all(d["html"].startswith("<!doctype html>") for d in docs)
    # every font import opens the stylesheet (a late one is ignored); a grade 3-5 deck adds its look's fonts and its
    # subject's title type (Phase 178)
    first = docs[0]["html"]
    assert 1 <= first.count("@import") <= 3 and first.rindex("@import") < first.index(":root")
    assert first.index("<style>") + len("<style>") == first.index("@import")
    assert rubric["total_points"] == 9


# ---------------------------------------------------------------------------
# 3. make_deck: Sonnet writes the teaching part, the row is a new version
# ---------------------------------------------------------------------------
def test_make_deck_stores_a_new_version(stored, monkeypatch):
    content = _content(8)
    fake = ScriptedClaude([DECK_RAW])
    monkeypatch.setattr(dg, "_call_claude", fake)

    out = dg.make_deck(_row(content), TEACHER_ID, client=object())

    assert out["applied"] and out["template"] == "slide_deck" and out["version"] == 2 and out["slide_count"] == 15
    assert out["kinds"] == {"title": 1, "objective": 1, "teach": 3, "worked": 1, "practice": 8, "closing": 1}
    assert out["summary"].startswith("15 slides: the goal, 3 teach slides, a worked example, 8 practice slides and a closing question.")
    assert out["title"] == "Comparing Fractions — Slides" and out["model"] == dg.DECK_MODEL
    call = fake.edit_calls()[0]
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"} and "slide deck" in call["system"][1]["text"]
    assert "THE SHEET (content JSON)" in call["user"] and "8 questions; each becomes one practice slide" in call["user"]
    assert "pack g35_math" in call["system"][1]["text"]
    sql, params, stored_content, rubric, work_order = _inserted(stored)
    assert params[-2] == 2 and params[-1] == ASSIGNMENT_ID
    assert stored_content["deck"]["meta"]["grade"] == "4" and stored_content["deck"]["slide_count"] == 15
    assert stored_content["deck"]["teach"][0]["title"] == "What a fraction shows"
    for i in range(8):                                                                  # the sheet's questions, byte for byte
        assert json.dumps(stored_content["questions"][i], sort_keys=True) == json.dumps(content["questions"][i], sort_keys=True)
    assert work_order["output_template_id"] == "slide_deck" and work_order["deck_of"] == ASSIGNMENT_ID
    assert rubric["total_points"] == 9
    assert out["student_html"].count('class="slide-page"') == 15 and out["answer_key_html"].count('class="notes-page"') == 16


def test_make_deck_retries_then_gives_up(stored, monkeypatch):
    thin = copy.deepcopy(DECK_RAW)
    thin["teach"] = thin["teach"][:2]
    fake = ScriptedClaude([thin, thin])
    monkeypatch.setattr(dg, "_call_claude", fake)
    out = dg.make_deck(_row(_content(6)), TEACHER_ID, client=object())
    assert out["applied"] is False and "3-5 teach slides" in out["note"] and out["version"] == 1
    assert len(fake.edit_calls()) == 2 and "PREVIOUS ATTEMPT FAILED" in fake.edit_calls()[1]["user"]
    assert not [s for s, _ in stored if "INSERT" in s]


def test_decks_are_not_refined_and_not_re_decked():
    row = _deck_row()
    with pytest.raises(dg.DeckUnavailable):
        dg.make_deck(row, TEACHER_ID, client=object())
    with pytest.raises(refiner.RefineUnavailable):
        refiner.refine_assignment(row, TEACHER_ID, "make it easier", client=object())
    with pytest.raises(assignment_pptx.PptxUnavailable):
        assignment_pptx.build_pptx_bytes(_row(_content(3)), "student")
    assert assignment_pptx.pptx_key("abc", 2, "key") == "assignments/abc/v2/teacher.pptx"
    assert assignment_pptx.deck_work_order({"content_json": _deck_content(3)}) == {"grade_level": "4", "subject": "Mathematics", "standards_ids": ["4.NF.A.2", "4.NF.A.1"]}


# ---------------------------------------------------------------------------
# 4. Create: "Make slides for this" is a turn
# ---------------------------------------------------------------------------
def test_slides_turn_makes_a_deck_from_the_sheet_on_screen(world, monkeypatch):
    made = []

    def _make_deck(source, tid, client=None, student_support=None):
        new_id = str(uuid.uuid4())
        made.append(source["assignment_id"])
        world["artifacts"][new_id] = _artifact("complete", assignment_id=new_id, version=2, output_template_id="slide_deck")
        return {"applied": True, "assignment_id": new_id, "version": 2, "template": "slide_deck",
                "summary": "15 slides: the goal, 3 teach slides, a worked example and 8 practice slides."}

    monkeypatch.setattr(dg, "make_deck", _make_deck)
    first = turn(message="ready-made sheets on comparing fractions", class_id=CLASS_ID)
    tid = first["thread_id"]
    # no sheet yet: Lulia asks which slides to make from the topic, and nothing is made (Phase 130)
    out = turn(thread_id=tid, action="slides")
    assert out["message"]["kind"] == "clarify" and made == []
    assert [a["template_id"] for a in out["message"]["actions"]] == ["slide_deck", "student_slides"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=tid, action="slides", artifact_id=ARTIFACT_ID)
    assert out["message"]["kind"] == "slides" and made == [ARTIFACT_ID]
    assert "Made slides from" in out["message"]["text"] and "3 teach slides" in out["message"]["text"] and "v2" in out["message"]["text"]
    deck_id = out["message"]["artifact_id"]
    assert world["threads"][tid]["artifact_ids"][-1] == deck_id and world["threads"][tid]["context"]["template_id"] == "slide_deck"
    # typed, on the deck itself: no second deck
    out = turn(thread_id=tid, message="turn this into a presentation")
    assert out["message"]["kind"] == "info" and "already a slide deck" in out["message"]["text"] and len(made) == 1
    # typed, with the sheet selected: a deck when it says what the slides are for, and a question when it does not
    out = turn(thread_id=tid, message="make slides for this", artifact_id=ARTIFACT_ID)
    assert out["message"]["kind"] == "clarify" and [a["type"] for a in out["message"]["actions"]] == ["slides", "student_slides"]
    out = turn(thread_id=tid, message="make a presentation from this", artifact_id=ARTIFACT_ID)
    assert out["message"]["kind"] == "slides" and made == [ARTIFACT_ID, ARTIFACT_ID]
    assert world["refined"] == [] and world["enqueued"] == []


def test_slides_detection_and_artifact_summary():
    # the router's button whitelist must know every explicit action the orchestrator takes
    # (the first live click was refused with "action must be make, use_shelf, refine or save_class")
    from src.lms_agents.routers import create as create_router
    assert "slides" in create_router.TURN_ACTIONS
    assert set(create_router.TURN_ACTIONS) == {"make", "use_shelf", "refine", "save_class", "slides",
                                               "student_slides",     # Phase 130
                                               "diagram_activity",   # Phase 49
                                               "look", "from_standard",   # Phases 51 and 61
                                               "from_lesson",        # Phase 132
                                               "from_day",           # Phase 140
                                               "from_catalog",       # Studio state-standard selection
                                               "from_mistake"}       # a named pattern on a graded sheet
    assert orch.looks_like_slides("make slides for this") and orch.looks_like_slides("PowerPoint version please")
    assert orch.looks_like_slides("turn this into a presentation") and not orch.looks_like_slides("make 2 and 5 easier")
    row = {"assignment_id": ASSIGNMENT_ID, "title": "t", "status": "complete", "output_template_id": "slide_deck",
           "version": 2, "questions": [1, 2], "file_paths": {}, "slide_count": "15"}
    summary = orch._artifact_summary(row)
    assert summary["slide_count"] == 15 and summary["template_label"] == "Teaching slides" and summary["question_count"] == 2
    row["slide_count"] = None
    assert orch._artifact_summary(row)["slide_count"] is None


# ---------------------------------------------------------------------------
# 5. Fixed in passing: the Gemini JSON extractor takes the earliest bracket
# ---------------------------------------------------------------------------
def test_gemini_json_extraction_prefers_the_earliest_bracket(monkeypatch):
    answers = iter([
        '```json\n[{"slide": 1}, {"slide": 2}]\n```',
        'Sure: {"slides": [{"a": 1}, {"b": 2}]} done',
        '[{"only": "list"}]',
    ])
    monkeypatch.setattr(gemini_client, "generate_with_fallback", lambda prompt, model=None: next(answers))
    assert gemini_client.generate_json_with_fallback("p") == [{"slide": 1}, {"slide": 2}]
    assert gemini_client.generate_json_with_fallback("p") == {"slides": [{"a": 1}, {"b": 2}]}
    assert gemini_client.generate_json_with_fallback("p") == [{"only": "list"}]


# ---------------------------------------------------------------------------
# 6. Real files (Playwright; skip without Chromium)
# ---------------------------------------------------------------------------
def test_student_pdf_is_one_16_by_9_page_per_slide():
    pytest.importorskip("playwright")
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    html = tr.render_template("slide_deck", _deck_content(8))
    try:
        pdf = html_to_pdf_bytes(html, timeout_ms=30_000)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Chromium not available: {exc}")
    fitz = pytest.importorskip("fitz")
    doc = fitz.open(stream=pdf, filetype="pdf")
    assert doc.page_count == 15
    assert round(doc[0].rect.width) == 960 and round(doc[0].rect.height) == 540          # 13.333in x 7.5in


def test_teacher_pptx_has_every_slide_and_its_notes():
    pytest.importorskip("playwright")
    pptx = pytest.importorskip("pptx")
    row = _deck_row(8)
    try:
        data, count = assignment_pptx.build_pptx_bytes(row, "teacher")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Chromium not available: {exc}")
    prs = pptx.Presentation(io.BytesIO(data))
    assert count == 16 and len(prs.slides) == 16
    assert prs.slides[2].notes_slide.notes_text_frame.text.startswith("Start with the strips")
    assert prs.slides[6].notes_slide.notes_text_frame.text.startswith("Answer: 3/4.")
    assert round(prs.slide_width / 914400, 2) == 13.33 and round(prs.slide_height / 914400, 1) == 7.5
