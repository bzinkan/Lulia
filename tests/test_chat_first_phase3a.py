"""Chat-first Phase 3a (docs/CHAT_FIRST_PLAN.md): packets and study guides from the same JSON.

Unit tests render the sheet family and script the refine model (no LLM, no DB).
The Playwright test at the bottom prints a packet to PDF and counts its pages; it
skips where Chromium is not installed.

Run: docker compose exec api pytest tests/test_chat_first_phase3a.py -v
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import standards_match
from src.lms_agents.tools import template_renderer as tr

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _all_ok, _content, _inserted, _q, _row, _rubric, stored,
    )
except ImportError:  # pragma: no cover - package-style import
    from tests.test_chat_first_phase1 import (  # noqa: F401
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _all_ok, _content, _inserted, _q, _row, _rubric, stored,
    )

GLOSSARY = {
    "4.NF.A.2": "Compare two fractions by thinking about the size of the pieces.",
    "4.NF.A.1": "Tell when two fractions name the same amount.",
}


def _packet_content(n=20, glossary=True):
    c = _content(10)
    for i in range(11, 21):
        c["questions"].append(_q(i, f"Compare {i}/20 and 1/2.", "greater than 1/2", "medium",
                                 code="4.NF.A.1" if i % 2 else "4.NF.A.2"))
    c["questions"] = c["questions"][:n]
    c["scaffolds"]["self_check_prompt"] = "Did I compare pieces of the same whole?"
    if glossary:
        c["standards_glossary"] = dict(GLOSSARY)
    return c


def _study_content():
    c = _content(6)
    c["standards_glossary"] = dict(GLOSSARY)
    c["instructions"] = "Read each box, then try the questions under it."
    c["scaffolds"] = {
        "vocabulary_box": [
            {"term": "numerator", "definition": "the top number", "standard_code": "4.NF.A.2"},
            {"term": "equivalent", "definition": "names the same amount", "standard_code": "4.NF.A.1"},
            "benchmark",
        ],
        "worked_examples": [
            {"standard_code": "4.NF.A.2", "problem": "Compare 2/3 and 3/4", "steps": ["Same whole", "3/4 has less missing"], "answer": "3/4 > 2/3"},
            {"standard_code": "4.NF.A.1", "problem": "Is 2/4 the same as 1/2?", "steps": ["Halve both numbers"], "answer": "Yes"},
        ],
        "self_check_prompt": "Can I explain why 3/4 is bigger than 2/3?",
    }
    return c


def _pages(html: str) -> list[str]:
    """The .page.sheet blocks of a document, in order."""
    parts = re.split(r'<div class="page sheet[^"]*">', html)
    return parts[1:]


# ---------------------------------------------------------------------------
# 1. The nights plan is deterministic
# ---------------------------------------------------------------------------
def test_packet_day_plan_deals_questions_into_nights():
    assert tr.packet_day_plan(20) == [4, 4, 4, 4, 4]
    assert tr.packet_day_plan(22) == [5, 5, 4, 4, 4]
    assert tr.packet_day_plan(6) == [2, 1, 1, 1, 1]
    assert tr.packet_day_plan(3) == [1, 1, 1]
    assert tr.packet_day_plan(0) == []
    days = tr.packet_days(_packet_content()["questions"])
    assert [(d["label"], len(d["questions"]), d["review"]) for d in days] == [
        ("Monday", 4, False), ("Tuesday", 4, False), ("Wednesday", 4, False), ("Thursday", 4, False), ("Friday Review", 4, True),
    ]
    assert [q["question_number"] for q in days[4]["questions"]] == [17, 18, 19, 20]
    assert tr.day_plan_text(20) == "Monday 4, Tuesday 4, Wednesday 4, Thursday 4, Friday Review 4"
    assert tr.day_plan_text(3) == "Monday 1, Tuesday 1, Wednesday 1"


# ---------------------------------------------------------------------------
# 2. Packet: one page per night, every page carries the header
# ---------------------------------------------------------------------------
def test_packet_renders_a_cover_and_one_page_per_night():
    content = _packet_content()
    rubric = _rubric(content)
    html = crew.render_python_view("homework_packet", content, rubric, "retro_earth", answer_key=False)
    pages = _pages(html)
    assert len(pages) == 6
    cover, nights = pages[0], pages[1:]
    # the cover carries the week at a glance and everything that is not a night's questions
    assert "This Week" in cover and "One page each night, Monday through Thursday, and a Friday review" in cover
    assert all(f'class="week-day">{label}<' in cover for label in tr.DAY_LABELS)
    assert "Use the fraction strips" in cover and "Worked Example" in cover and "Word Bank" in cover
    assert "The standards, in plain words" in cover and cover.count(GLOSSARY["4.NF.A.2"]) == 1
    assert cover.count('class="code">4.NF.A.2</span>') >= 4 and "Mixed practice" in cover    # codes per night
    assert cover.count('class="qnum"') == 0 and "Check Yourself" not in cover
    for i, (page, label) in enumerate(zip(nights, tr.DAY_LABELS), start=1):
        assert "Comparing Fractions" in page and "Homework Packet" in page          # band on every page
        assert "<span>Name</span>" in page and "<span>Date</span>" in page         # name bar on every page
        assert f'class="day-name">{label}<' in page and f"night {i} of 5" in page
        assert page.count('class="qnum"') == 4 and "Worked Example" not in page
    monday, friday = nights[0], nights[-1]
    assert 'class="code">4.NF.A.2</span>' in monday and GLOSSARY["4.NF.A.2"] in monday   # plain-language standard
    assert "<svg" in monday                                                           # visuals render in the packet
    assert "Mixed practice from this week" in friday and "Parent/Guardian Signature" in friday and "Check Yourself" in friday
    assert "Parent/Guardian Signature" not in monday and "Parent/Guardian Signature" not in cover
    assert "packet-page" in html and "page-break-after: always" in html
    # the key is one document grouped by night, totals recomputed from the rubric
    key = crew.render_python_view("homework_packet", content, rubric, "retro_earth", answer_key=True)
    assert len(_pages(key)) == 1
    assert "Monday: 5 points" in key and "Friday Review: 4 points" in key and "Total: 21 points" in key
    assert key.count('class="day-head"') == 5 and "Parent/Guardian Signature" not in key


def test_small_packet_drops_empty_nights():
    content = _packet_content(3)
    html = tr.render_template("homework_packet", content)
    pages = _pages(html)
    assert len(pages) == 4                                                              # cover + 3 nights
    assert re.findall(r'class="day-name">([^<]+)<', html) == ["Monday", "Tuesday", "Wednesday"]
    assert "Friday Review" not in html and "Monday through Thursday" not in html
    assert "Parent/Guardian Signature" in pages[-1] and "night 3 of 3" in pages[-1]
    assert "3 nights" in pages[0]


# ---------------------------------------------------------------------------
# 3. Study guide: sections per standard with vocabulary and worked examples
# ---------------------------------------------------------------------------
def test_study_guide_groups_by_standard():
    content = _study_content()
    html = tr.render_template("study_guide", content)
    sections = re.split(r'<div class="study-section">', html)[1:]
    assert len(sections) == 2
    assert re.findall(r'class="day-name">([^<]+)<', html) == ["4.NF.A.2", "4.NF.A.1"]   # order of first appearance
    first, second = sections
    assert GLOSSARY["4.NF.A.2"] in first and GLOSSARY["4.NF.A.1"] in second
    assert "numerator" in first and "numerator" not in second
    assert "Compare 2/3 and 3/4" in first and "Is 2/4 the same as 1/2?" in second
    assert "Try it" in first and first.count('class="qnum"') == 5 and second.count('class="qnum"') == 1
    assert "Answer: 3/4 &gt; 2/3" in html or "Answer: 3/4 > 2/3" in html                 # worked example shows its answer
    # entries without a standard go above the sections; the self-check closes the guide
    top = html.split('<div class="study-section">')[0]
    assert "benchmark" in top and "Read each box" in top
    assert "Check Yourself" in html and html.index("Check Yourself") > html.index("Try it")
    key = tr.render_template("study_guide", content, answer_key=True)
    assert "because 3/4" in key and "answer-key-answer" in key and "<span>Name</span>" not in key


def test_study_guide_checks_and_scaffold_cleanup():
    assert refiner.study_guide_checks({"scaffolds": {}}) == [
        "a study guide needs scaffolds.vocabulary_box: 4-8 {term, definition, standard_code} entries",
        "a study guide needs scaffolds.worked_examples: one {standard_code, problem, steps, answer} per standard",
    ]
    assert refiner.study_guide_checks(_study_content()) == []
    legacy = {"scaffolds": {"vocabulary_box": [{"term": "x"}], "worked_example": {"problem": "p", "steps": ["s"]}}}
    assert refiner.study_guide_checks(legacy) == []
    messy = {"scaffolds": {
        "worked_examples": [{"problem": "p", "steps": "one step"}, "junk", {"answer": "no problem"}],
        "vocabulary_box": [{"term": "a"}, {"definition": "no term"}, "b", ""],
    }}
    refiner._normalize_study_scaffolds(messy)
    assert messy["scaffolds"]["worked_examples"] == [{"problem": "p", "steps": ["one step"]}]
    assert messy["scaffolds"]["vocabulary_box"] == [{"term": "a"}, "b"]


# ---------------------------------------------------------------------------
# 4. Exit ticket, quiz and task cards carry the sheet look
# ---------------------------------------------------------------------------
def test_exit_ticket_two_per_page_when_they_fit_max_five():
    # five questions with two visuals: one copy per page, never clipped
    content = _content(10)
    assert tr.ticket_fits_twice(content["questions"][:5]) is False
    html = tr.render_template("exit_ticket", content)
    assert html.count('class="half-page ticket"') == 1 and html.count('class="qnum"') == 5
    assert 'class="cut-line sheet-cut"' not in html and "Exit Ticket" in html and "Use the fraction strips" in html
    assert "overflow: hidden" not in html.split(".sheet .half-page")[1].split("\n")[0]    # tickets grow, never clip
    assert "Write a fraction between" not in html                                       # question 6+ trimmed
    # four short questions without visuals: two copies and a cut line
    short = dict(content, questions=[{k: v for k, v in q.items() if k != "visual"} for q in content["questions"][:4]])
    assert tr.ticket_fits_twice(short["questions"]) is True
    two = tr.render_template("exit_ticket", short)
    assert two.count('class="half-page ticket"') == 2 and two.count('class="qnum"') == 8 and 'class="cut-line sheet-cut"' in two
    assert "Use the fraction strips" not in two                                          # no room for instructions twice
    key = tr.render_template("exit_ticket", content, answer_key=True)
    assert key.count('class="half-page ticket"') == 1 and "Answer Key" in key and "3/4" in key


def test_quiz_score_box_agrees_with_the_key():
    content = _content(6)
    rubric = _rubric(content)   # question 1 is worth 2 points -> 7 total
    student = crew.render_python_view("quiz_test", content, rubric, "retro_earth", answer_key=False)
    key = crew.render_python_view("quiz_test", content, rubric, "retro_earth", answer_key=True)
    assert 'class="scorebox">Score <span class="blank"></span> / 7<' in student
    assert student.count('class="pts"') == 6 and "2 pts" in student and "1 pt<" in student
    assert "Total: 7 points" in key and "scorebox" not in key.split("</style>")[1]
    assert "answer-lines-multi" in student and "<svg" in student
    # the stored content is untouched by the point merge
    assert "points" not in content["questions"][0]


def test_task_cards_come_with_a_recording_sheet():
    content = _content(6)
    html = tr.render_template("task_cards", content)
    pages = _pages(html)
    assert len(pages) == 2 and html.count('class="card task-card"') == 6
    assert "Recording Sheet" in pages[1] and pages[1].count('class="rec-box"') == 6 and "<span>Name</span>" in pages[1]
    key = tr.render_template("task_cards", content, answer_key=True)
    assert len(_pages(key)) == 1 and "Recording Sheet" not in key and "Maya" in key


# ---------------------------------------------------------------------------
# 5. The switch prompt carries the renderer's shape; the glossary is completed
# ---------------------------------------------------------------------------
def test_shape_brief_feeds_the_switch_prompt():
    packet = tr.shape_brief("homework_packet", 20)
    assert "Monday 4, Tuesday 4, Wednesday 4, Thursday 4, Friday Review 4" in packet and "standards_glossary" in packet
    guide = tr.shape_brief("study_guide", 10)
    assert "worked_examples" in guide and "vocabulary_box" in guide and "self_check_prompt" in guide
    assert tr.shape_brief("worksheet", 10) == ""

    content = _content(6)
    row = _row(content)
    intent = refiner.parse_intent("turn this into a homework packet", "worksheet", 6)
    assert intent.target_template == "homework_packet" and intent.question_count == 20
    _, user = refiner.build_prompt(content, intent, refiner._work_order_from_row(row), constraints=refiner.pack_constraints("4", "Mathematics"))
    assert "HOMEWORK PACKET SHAPE" in user and "add 14 new ones" in user and "Friday Review 4" in user
    # a study guide switch is a Sonnet job even with no count change and no visuals
    plain = {"questions": [{k: v for k, v in q.items() if k != "visual"} for q in content["questions"]]}
    guide_intent = refiner.parse_intent("make this a study guide", "worksheet", 6)
    assert refiner.choose_model(guide_intent, plain) == refiner.ESCALATION_MODEL
    assert refiner.choose_model(refiner.parse_intent("make 2 easier", "worksheet", 6), plain) == refiner.REFINE_MODEL
    # an edit on a packet that changes the count re-states the nights plan
    packet_intent = refiner.parse_intent("add 5 more questions", "homework_packet", 20)
    assert "Monday 5, Tuesday 5, Wednesday 5, Thursday 5, Friday Review 5" in refiner._structural_block(packet_intent)
    assert "SHAPE" not in refiner._structural_block(refiner.parse_intent("make 3 easier", "homework_packet", 20))


def test_complete_glossary_prefers_model_then_original_then_table(monkeypatch):
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: {c: f"table: {c}" for c in codes})
    new = {"standards_glossary": {"A": "model wording"}}
    old = {"standards_glossary": {"A": "old wording", "B": "old B"}}
    assert refiner.complete_glossary(new, old, ["A", "B", "C", "A"]) == {"A": "model wording", "B": "old B", "C": "table: C"}
    # a failing lookup never fails the refine
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: (_ for _ in ()).throw(RuntimeError("down")))
    assert refiner.complete_glossary({}, {}, ["Z"]) == {}


def test_lookup_standard_descriptions_matches_on_the_code_key():
    assert standards_match.code_key("CCSS.Math.Content.4.NF.A.2") == "4.NF.A.2"
    assert standards_match.code_key("ccss.ela-literacy.rl.4.1") == "RL.4.1"
    assert standards_match.code_key("3.ESS3.1") == "3-ESS3-1" and standards_match.code_key(" 4.NF.A.2 ") == "4.NF.A.2"

    class Cur:
        def __init__(self):
            self.sql = None
            self.params = None

        def execute(self, sql, params):
            self.sql, self.params = sql, params

        def fetchall(self):
            return [{"code": "4.NF.A.2", "tier": "national", "description": "Compare fractions."},
                    {"code": "4.NF.A.2", "tier": "national", "description": "Conflicting edition."},
                    {"code": "4.NF.A.1", "tier": "national", "description": "Explain why fractions are equivalent."}]

    cur = Cur()
    out = standards_match.lookup_standard_descriptions(cur, ["CCSS.Math.Content.4.NF.A.2", "4.NF.A.1", "", None])
    assert sorted(cur.params[0]) == ["4.NF.A.1", "4.NF.A.2"] and "ANY(%s)" in cur.sql
    assert out == {"4.NF.A.1": "Explain why fractions are equivalent."}  # no guessing between conflicting editions
    assert standards_match.lookup_standard_descriptions(cur, []) == {}


def test_attach_standards_glossary_keeps_model_wording():
    content = {"title": "t", "questions": [], "standards_glossary": {"4.NF.A.2": "Compare fractions, plainly."}}
    curriculum = {"standards": [{"code": "4.NF.A.2", "description": "Formal text."}, {"code": "4.NF.A.1", "description": " Equivalence. "}, {"code": "", "description": "x"}]}
    crew._attach_standards_glossary(content, curriculum)
    assert content["standards_glossary"] == {"4.NF.A.2": "Compare fractions, plainly.", "4.NF.A.1": "Equivalence."}
    bare = {"title": "t", "questions": []}
    crew._attach_standards_glossary(bare, {"standards": []})
    assert "standards_glossary" not in bare
    assert crew._attach_standards_glossary("not a dict", curriculum) == "not a dict"


# ---------------------------------------------------------------------------
# 6. Refine: worksheet -> packet extends to 20, glossary completed, 5 nights stored
# ---------------------------------------------------------------------------
def test_refine_to_packet_extends_and_completes_the_glossary(stored, monkeypatch):
    content = _content(6)
    bigger = copy.deepcopy(content)
    bigger["title"] = "Comparing Fractions Homework Packet"
    for n in range(7, 21):
        bigger["questions"].append(_q(n, f"Compare {n}/20 and 1/2.", "greater than 1/2", "medium",
                                      code="4.NF.A.1" if n % 2 else "4.NF.A.2"))
    bigger["standards_glossary"] = {"4.NF.A.2": GLOSSARY["4.NF.A.2"]}      # the model wrote one of two
    fake = ScriptedClaude([bigger], [_all_ok(bigger["questions"][6:])])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: {c: "From the standards table." for c in codes})

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "turn this into a homework packet", client=object())

    assert out["applied"] and out["template"] == "homework_packet" and out["question_count"] == 20
    assert out["model"] == refiner.ESCALATION_MODEL and out["changed_questions"] == list(range(7, 21))
    assert out["summary"] == "Added 14; now a Homework Packet with 20 questions over 5 nights."
    assert "HOMEWORK PACKET SHAPE" in fake.edit_calls()[0]["user"]
    assert len(_pages(out["student_html"])) == 6 and "Parent/Guardian Signature" in out["student_html"]
    assert GLOSSARY["4.NF.A.2"] in out["student_html"] and "From the standards table." in out["student_html"]
    sql, params, stored_content, rubric, work_order = _inserted(stored)
    assert stored_content["standards_glossary"] == {"4.NF.A.2": GLOSSARY["4.NF.A.2"], "4.NF.A.1": "From the standards table."}
    assert rubric["total_points"] == 21 and len(rubric["answer_key"]) == 20            # 2 + 5 carried, 14 new at 1 point
    assert work_order["output_template_id"] == "homework_packet" and work_order["question_count"] == 20
    for i in range(6):                                                                   # originals byte for byte
        assert json.dumps(stored_content["questions"][i], sort_keys=True) == json.dumps(content["questions"][i], sort_keys=True)


def test_refine_to_study_guide_retries_until_scaffolds_arrive(stored, monkeypatch):
    content = _content(6)
    thin = copy.deepcopy(content)
    thin["title"] = "Comparing Fractions Study Guide"
    thin.pop("scaffolds")                         # first try: questions only, nothing to study from
    full = copy.deepcopy(_study_content())
    full["title"] = "Comparing Fractions Study Guide"
    full.pop("standards_glossary")
    fake = ScriptedClaude([thin, full])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    monkeypatch.setattr(standards_match, "lookup_standard_descriptions", lambda cur, codes, **scope: dict(GLOSSARY))

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "", target_template="study_guide", client=object())

    assert out["applied"] and out["template"] == "study_guide" and out["version"] == 2
    assert len(fake.edit_calls()) == 2 and fake.check_calls() == []                     # questions unchanged: no key check
    retry = fake.edit_calls()[1]["user"]
    assert "PREVIOUS ATTEMPT FAILED" in retry and "needs scaffolds.vocabulary_box" in retry and "needs scaffolds.worked_examples" in retry
    assert "STUDY GUIDE SHAPE" in fake.edit_calls()[0]["user"]
    assert out["summary"] == "Updated the sheet text; now a Study Guide with 6 questions."
    assert "Words to Know" in out["student_html"] and "Compare 2/3 and 3/4" in out["student_html"] and GLOSSARY["4.NF.A.1"] in out["student_html"]
    _, _, stored_content, _, _ = _inserted(stored)
    assert stored_content["standards_glossary"] == GLOSSARY and len(stored_content["scaffolds"]["worked_examples"]) == 2


# ---------------------------------------------------------------------------
# 7. The PDF really has one page per night (Playwright; skips without Chromium)
# ---------------------------------------------------------------------------
def test_packet_pdf_has_a_cover_and_one_page_per_night():
    pytest.importorskip("playwright")
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    content = _packet_content()
    content["scaffolds"]["vocabulary_box"] = [{"term": "numerator", "definition": "the top number"}]
    html = tr.render_template("homework_packet", content)
    try:
        pdf = html_to_pdf_bytes(html, timeout_ms=30_000)
    except Exception as exc:  # noqa: BLE001 - no browser here
        pytest.skip(f"Chromium not available: {exc}")
    try:
        import fitz
        pages = fitz.open(stream=pdf, filetype="pdf").page_count
    except ImportError:
        pages = len(re.findall(rb"/Type\s*/Page(?!s)", pdf))
    assert pages == 6                                                                   # cover + 5 nights, nothing spills
