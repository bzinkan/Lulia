"""Chat-first Phase 4 (docs/CHAT_FIRST_PLAN.md): coverage and trust inside K-5.

Content shapes beyond math (passage, CER frame, labeled-diagram task), shelf
refine (source JSON -> content JSON, "shaped like this" for fixed copies), trust
(key check before print, report a problem, the trust line), the free-launch
cap and the Create metrics. No LLM, no network; the metrics test uses the
database when one is reachable and skips otherwise.

Run: docker compose exec api pytest tests/test_chat_first_phase4.py -v
"""
from __future__ import annotations

import copy
import json
import re
import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_events as events
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import launch_limits
from src.lms_agents.tools import slide_html_builder as shb
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import trust
from src.lms_agents.tools import visual_renderer
from src.lms_agents.tools import worksheet_library as lib

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _content, _q, _row, _rubric, stored,
    )
    from test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401 - `world` is a fixture
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase1 import (  # noqa: F401
        ASSIGNMENT_ID, TEACHER_ID, ScriptedClaude, _content, _q, _row, _rubric, stored,
    )
    from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401

PASSAGE = {
    "title": "The Lighthouse Keeper",
    "text": "Mara climbed the ninety-nine steps every evening.\n\nAt the top, she polished the great lamp until it shone.\n\nShips far at sea saw the light and turned for home.",
    "source": "Lulia original",
}
CER = {
    "question": "Why do the days get longer in summer?",
    "claim_starter": "I claim that the days get longer because",
    "evidence_starter": "My evidence is",
    "reasoning_starter": "This shows that",
    "exemplar": "Earth's tilt points our half toward the Sun, so the Sun is up longer.",
}


def _reading_content(n=6):
    c = _content(n)
    c["passage"] = copy.deepcopy(PASSAGE)
    return c


# ---------------------------------------------------------------------------
# 1. Shapes beyond math: the brief, the passage, the CER frame, the diagram task
# ---------------------------------------------------------------------------
def test_shape_brief_knows_reading_and_inquiry():
    ela = tr.shape_brief("worksheet", 8, subject="English Language Arts", grade="4", codes=["CCSS.ELA-Literacy.RL.4.1"])
    assert "READING SHAPE" in ela and "300-500 words" in ela and "names the paragraph" in ela
    assert "20-40 words" in tr.shape_brief("worksheet", 5, subject="ELA", grade="K", codes=["RI.K.2"])
    soft = tr.shape_brief("worksheet", 8, subject="English Language Arts", grade="4", codes=["L.4.1"])
    assert "READING SHAPE" not in soft and "If the standard is about reading" in soft
    assert tr.shape_brief("worksheet", 8, subject="Mathematics", grade="4", codes=["4.NF.A.2"]) == ""
    sci = tr.shape_brief("worksheet", 8, subject="Science", grade="5", codes=["5-ESS1-2"])
    assert "EVIDENCE SHAPE" in sci and "cer_frame" in sci and "data_table" in sci
    both = tr.shape_brief("homework_packet", 20, subject="Social Studies", grade="3", codes=[])
    assert "HOMEWORK PACKET SHAPE" in both and "EVIDENCE SHAPE" in both
    assert tr.shape_brief("homework_packet", 20) == tr._template_shape("homework_packet", 20)   # the refiner's positional call
    assert tr.is_reading([], "reading_comprehension") and not tr.is_reading(["4.NF.A.2"])
    assert tr.passage_words("11") == "800-1200" and tr.passage_words(None) == "300-500"


def test_passage_renders_across_the_sheet_family():
    content = _reading_content(6)
    rubric = _rubric(content)
    sheet = tr.render_template("worksheet", content)
    assert sheet.count('class="passage reading"') == 1 and sheet.count('class="pnum"') == 3
    assert "The Lighthouse Keeper" in sheet and "Lulia original" in sheet
    assert sheet.index("passage reading") < sheet.index('class="qnum"')                 # the reading comes before the questions
    assert 'class="passage reading"' in tr.render_template("quiz_test", content)
    assert 'class="passage reading"' in tr.render_template("study_guide", content)
    cards = tr.render_template("task_cards", content)
    assert cards.split('<div class="card-grid')[0].count('class="passage reading"') == 1
    packet = tr.render_template("homework_packet", _reading_content(20))
    pages = re.split(r'<div class="page sheet[^"]*">', packet)[1:]
    assert pages[0].count('class="passage reading"') == 1 and all('passage reading' not in p for p in pages[1:])
    # an exit ticket with a passage never prints two to a page
    assert tr.ticket_fits_twice(content["questions"][:3], has_passage=True) is False
    ticket = tr.render_template("exit_ticket", content)
    assert ticket.count('class="half-page ticket"') == 1 and ticket.count('class="passage reading"') == 1
    # the old reading comprehension template accepts the passage object
    rc = tr.render_template("reading_comprehension", content)
    assert "The Lighthouse Keeper" in rc and 'class="line-number"' in rc
    assert crew.render_python_view("worksheet", content, rubric, "retro_earth", True).count('class="passage reading"') == 1
    assert "passage" not in tr.render_template("worksheet", _content(3)).split("</style>")[1]   # nothing when there is none


def test_deck_reads_the_passage_before_teaching():
    from test_chat_first_phase3b import DECK_RAW, WO
    from src.lms_agents.tools import deck_generator as dg
    content = _reading_content(6)
    deck, errors = dg.normalize_deck(copy.deepcopy(DECK_RAW), content)
    assert errors == []
    content["deck"] = deck
    kinds = [s["kind"] for s in shb.deck_slides(content, WO)]
    assert kinds[:3] == ["title", "objective", "passage"] and kinds.count("passage") == 1
    read = [s for s in shb.deck_slides(content, WO) if s["kind"] == "passage"][0]
    assert read["body"].count('class="pn"') == 3 and "The Lighthouse Keeper" in read["body"] and "Read" in read["body"]
    assert read["notes"].startswith("Read aloud") and "Lulia original" in read["notes"]
    # A long text stays usable when the class only has the deck.
    long_text = "\n\n".join(" ".join(f"word{j}" for j in range(100)) for _ in range(6))
    content["passage"] = {"title": "Long", "text": long_text}
    slides = shb.deck_slides(content, WO)
    reads = [s for s in slides if s["kind"] == "passage"]
    assert len(reads) >= 6 and f"Read 1 of {len(reads)}" in reads[0]["body"]
    assert 'class="pn">6</span>' in reads[-1]["body"] and "word99" in reads[-1]["body"]


def test_cer_frame_and_labeled_diagram_task():
    content = _content(4)
    content["scaffolds"]["cer_frame"] = copy.deepcopy(CER)
    # Not a diagram-library subject, so this is the word-bank task (a library
    # drawing such as "plant cell" is covered by tests/test_diagram_library.py).
    content["questions"][1]["visual"] = {"type": "labeled_diagram", "subject": "animal cell", "labels": ["nucleus", "cell membrane", "cytoplasm"]}
    student = tr.render_template("worksheet", content)
    key = tr.render_template("worksheet", content, answer_key=True)
    assert "Claim · Evidence · Reasoning" in student and student.count('class="cer-row"') == 3
    assert "I claim that the days get longer because" in student and "Model answer" not in student
    assert "Model answer" in key and "tilt points our half" in key and 'class="cer-row"' in key   # (apostrophes are HTML-escaped)
    assert student.index("Claim · Evidence") > student.rindex('class="qnum"')            # the frame comes after the questions
    # the student copy labels; the key shows the labels in place
    assert "Label the animal cell" in student and "Word bank" in student and student.count("cell membrane") == 1
    assert "Diagram: animal cell" in key and "1.</span> nucleus" in key and "Word bank" not in key
    top, bottom = tr._render_scaffolds(content, answer_key=False)
    assert "Worked Example" in top and "cer" in bottom
    assert "Word bank" in visual_renderer.render_visual({"type": "labeled_diagram", "subject": "x", "labels": ["a", "b"], "hide_labels": True})
    assert "Teacher: insert" in visual_renderer.render_visual({"type": "labeled_diagram", "subject": "x"})


def test_refine_keeps_the_passage_unless_asked():
    old = _reading_content(4)
    new = copy.deepcopy(old)
    new["questions"][1].update({"question_text": "Who climbed the steps?", "answer": "Mara", "difficulty": "easy"})
    new["passage"]["text"] = "A tidier text the model felt like writing."
    fixed, diff, errors = refiner.normalize_and_check(old, new, refiner.parse_intent("make 2 easier", "worksheet", 4))
    assert errors == [] and diff.changed == [2] and fixed["passage"] == PASSAGE                 # copied through
    asked, _, _ = refiner.normalize_and_check(old, new, refiner.parse_intent("rewrite the passage so it is simpler", "worksheet", 4))
    assert asked["passage"]["text"] == "A tidier text the model felt like writing."
    assert "passage" in refiner._REFINE_RULES.split("2. ")[1].split("\n")[0]


# ---------------------------------------------------------------------------
# 2. Shelf refine: source JSON becomes content JSON; fixed copies get a shaped fresh one
# ---------------------------------------------------------------------------
SOURCE_DOC = {
    "code": "1-ESS1-1", "codes": ["1-ESS1-1"], "title": "Sky Patterns", "grade": "1", "subject": "Science",
    "type": "lesson", "pts": 5, "intro": "Look at the sky pictures. Circle or write.",
    "items": [
        {"n": 1, "q": "Which one do we see <b>only</b> at night?", "type": "tchoice", "pts": 1, "opts": ["Sun", "Moon", "Clouds"], "ans": "Moon"},
        {"n": 2, "q": "Draw the sun in the morning sky.", "type": "drawbox", "pts": 1, "ans": None},
        {"n": 3, "q": "Match the time to the sky.", "type": "match", "pts": 2, "left": [["<svg/>", "Morning"], ["<svg/>", "Night"]], "right": [["<svg/>", "Stars"], ["<svg/>", "Sunrise"]], "ans": "Morning-Sunrise, Night-Stars", "hint": "Think about when you see each."},
        {"n": 4, "q": None, "type": "art", "art_svg": "<svg/>"},
        {"n": 5, "q": "Write one thing the Sun gives us.", "type": "write", "pts": 1, "ans": "light / heat"},
    ],
}


def _shelf_row():
    return {"activity_id": "act-1", "activity_type": "worksheet_lesson", "lesson_title": "Sky", "grade_level": "1", "subject": "Science",
            "standards": ["1-ESS1-1"], "content": {"title": "Sky Patterns", "s3": {"student_html": "k/student.html", "source_json": "k/source.json"}}}


def test_shelf_source_becomes_editable_content(monkeypatch):
    monkeypatch.setattr(lib, "get_bytes", lambda key: json.dumps(SOURCE_DOC).encode("utf-8"))
    content = lib.content_json_from_source(_shelf_row())
    assert content["title"] == "Sky Patterns" and content["instructions"] == "Look at the sky pictures. Circle or write."
    qs = content["questions"]
    assert [q["question_number"] for q in qs] == [1, 2, 3, 4]                                # the pure-art item is skipped
    assert qs[0]["question_text"] == "Which one do we see only at night?" and qs[0]["options"] == ["Sun", "Moon", "Clouds"] and qs[0]["answer"] == "Moon"
    assert qs[1]["answer"] == "(open response)" and qs[1]["question_type"] == "drawbox"
    assert qs[2]["options"] == ["Morning", "Night"] and qs[2]["match_to"] == ["Stars", "Sunrise"] and qs[2]["explanation"].startswith("Think")
    assert all(q["standard_code"] == "1-ESS1-1" and q["difficulty"] == "medium" for q in qs)
    assert content["source"] == "worksheet_library"
    assert lib.content_json_from_source({"content": {"s3": {}}}) is None
    # the converted sheet is refinable: the refiner's own checks accept every question
    _, _, errors = refiner.normalize_and_check(content, copy.deepcopy(content), refiner.parse_intent("make 1 easier", "worksheet", 4))
    assert errors == []


def test_shelf_use_stores_content_and_a_work_order(monkeypatch):
    monkeypatch.setattr(lib, "get_bytes", lambda key: json.dumps(SOURCE_DOC).encode("utf-8"))
    monkeypatch.setattr(lib, "copy_to_generated", lambda key, dest, content_type=None: f"http://minio/{dest}")
    sink = []

    class Cur:
        def execute(self, sql, params=None):
            sink.append((sql, params))

        def close(self):
            pass

    class Conn:
        def cursor(self):
            return Cur()

        def commit(self):
            pass

        def rollback(self):
            pass

    out = lib.attach_worksheet_as_assignment(Conn(), _shelf_row(), TEACHER_ID, None)
    insert = next((s, p) for s, p in sink if "INSERT INTO assignments" in s)
    assert "content_json, work_order, renderer, version" in insert[0] and "'shelf', 1" in insert[0]
    adapted = [getattr(p, "adapted", p) for p in insert[1]]
    content = next(p for p in adapted if isinstance(p, dict) and "questions" in p and "instructions" in p)
    work_order = next(p for p in adapted if isinstance(p, dict) and "work_order_id" in p)
    assert len(content["questions"]) == 4 and work_order["grade_level"] == "1" and work_order["subject"] == "Science"
    assert work_order["source"] == "worksheet_library" and work_order["standards_ids"] == ["1-ESS1-1"] and work_order["output_template_id"] == "worksheet"
    assert out["answer_key_items"] == 5 and out["credits_charged"] == 0          # the legacy key keeps every source item


def test_fixed_shelf_copy_offers_a_fresh_one_shaped_like_it(world, monkeypatch):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    tid = first["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, tid_, aid: {
        "assignment_id": aid, "status": "complete", "content_json": None, "file_paths": {"source": "worksheet_library"},
    })
    out = turn(thread_id=tid, message="make 2 easier")
    msg = out["message"]
    assert msg["kind"] == "info" and "fixed copy" in msg["text"] and world["refined"] == []
    assert msg["actions"][0]["type"] == "make" and msg["actions"][0]["shaped_like"] == ARTIFACT_ID
    monkeypatch.setattr(orch, "shape_reference", lambda cur, tid_, aid: {
        "assignment_id": aid, "title": "Sky Patterns",
        "questions": [{"question_number": 1, "question_type": "tchoice", "question_text": "Which one?"},
                      {"question_number": 2, "question_type": "write", "question_text": "Write one thing."}],
    })
    made = turn(thread_id=tid, action="make", template_id="worksheet", shaped_like=ARTIFACT_ID)
    assert made["message"]["kind"] == "make"
    payload = world["enqueued"][-1][1]
    assert payload["shape_reference"]["title"] == "Sky Patterns" and len(payload["shape_reference"]["questions"]) == 2
    assert payload["question_count"] == 2 and "2 questions" in made["message"]["text"]      # the reference sets the length
    block = crew._shape_reference_block(payload["shape_reference"])
    assert "SHAPE REFERENCE" in block and "Q1 [tchoice]" in block and "Never copy" in block
    assert crew._shape_reference_block(None) == "" and crew._shape_reference_block({"questions": []}) == ""
    from src.lms_agents.routers import create as create_router
    assert "shaped_like" in create_router.TurnRequest.model_fields


def test_shape_comes_from_the_sheet_html_when_there_is_no_source():
    """A fixed shelf copy stores no questions at all; the generator's HTML marks
    the stems (.qtext) and the item blocks, which is enough for a shape."""
    html = (
        '<div class="q"><span class="qnum">1</span><span class="qtext">Which one do we see <b>only</b> at night?</span>'
        '<span class="pts">1 pt</span><div class="choices"><span class="choice">Sun</span></div></div>'
        '<div class="q"><span class="qnum">2</span><span class="qtext">Draw the morning sky.</span><div class="drawbox"></div></div>'
        '<div class="q"><span class="qnum">3</span><span class="qtext">Match.</span><div class="matchwrap"></div></div>'
        '<div class="q"><span class="qnum">4</span><span class="qtext">Write one thing the Sun gives us.</span>'
        '<div class="writeline"></div></div></body>'
    )
    qs = orch.questions_from_sheet_html(None, html=html)
    assert [q["question_text"] for q in qs] == ["Which one do we see only at night?", "Draw the morning sky.", "Match.", "Write one thing the Sun gives us."]
    assert [q["question_type"] for q in qs] == ["tchoice", "drawbox", "match", "write"]
    assert orch.questions_from_sheet_html({"source": "worksheet_library"}) == []               # no file, no shape
    assert crew._renderable_template("g35_ela_reading_comp_passage", "worksheet") == "worksheet"
    assert crew._renderable_template("exit_ticket", "worksheet") == "exit_ticket"
    assert crew._renderable_template(None, "worksheet") == "worksheet"


# ---------------------------------------------------------------------------
# 3. Trust: the line, the check before print, the report
# ---------------------------------------------------------------------------
def test_trust_summary_cases():
    judged = trust.trust_summary({"score": 84.0, "approved": True}, has_content=True, source=None)
    assert judged["key_checked"] and judged["qa_score"] == 84 and judged["label"] == "Quality 84 · key checked by the judge"
    checked = trust.trust_summary({"score": 84, "key_check": {"checked": 6, "problems": [{"question_number": 3}], "ok": False, "at": "t"}}, has_content=True, source=None)
    assert checked["label"] == "Answer key checked · 1 to look at" and checked["key_problems"] == 1 and checked["checked_at"] == "t"
    fixed = trust.trust_summary(None, has_content=False, source="worksheet_library")
    assert fixed["label"] == "From the Worksheet Library · fixed copy" and not fixed["key_checked"] and not fixed["can_check"]
    editable = trust.trust_summary({}, has_content=True, source="worksheet_library")
    assert editable["label"] == "From the Worksheet Library" and editable["can_check"] and not editable["key_checked"]
    assert trust.trust_summary({}, has_content=True, source=None)["label"] == "Key not checked yet"
    row = {"assignment_id": ASSIGNMENT_ID, "title": "t", "status": "complete", "output_template_id": "worksheet", "version": 1,
           "questions": [1, 2], "file_paths": {"source": "worksheet_library"}, "qa_report": None, "has_content": True}
    summary = orch._artifact_summary(row)
    assert summary["editable"] is True and summary["trust"]["label"] == "From the Worksheet Library"


def test_trust_never_claims_a_partial_or_unavailable_key_check_succeeded():
    for key in (
        {"checked": 4, "ok": True, "problems": [], "note": "key check unavailable"},
        {"checked": 0, "ok": False, "problems": []},
        {"checked": 1, "ok": False, "incomplete": True, "problems": [{"question_number": 2}]},
    ):
        summary = trust.trust_summary({"score": 99, "key_check": {**key, "at": "t"}}, has_content=True, source=None)
        assert not summary["key_checked"] and summary["qa_score"] is None and summary["can_check"]
        assert "incomplete" in summary["label"] and summary["key_problems"] == len(key["problems"])


def test_check_assignment_key_stores_the_verdict(monkeypatch):
    content = _content(4)
    bad = {"results": [{"question_number": 1, "correct": True}, {"question_number": 2, "correct": False, "correct_answer": "7/8", "note": "closer to 1"},
                       {"question_number": 3, "correct": True}, {"question_number": 4, "correct": True}]}
    fake = ScriptedClaude([], [bad])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    sink = []

    class Cur:
        def execute(self, sql, params=None):
            sink.append((sql, params))

        def close(self):
            pass

    class Conn:
        def cursor(self):
            return Cur()

        def commit(self):
            pass

        def close(self):
            pass

    row = {"assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "content_json": content, "qa_report": {"source": "shelf"},
           "work_order": {"grade_level": "4", "subject": "Mathematics"}}
    verdict = trust.check_assignment_key(row, client=object(), conn=Conn())
    assert verdict["checked"] == 4 and len(verdict["problems"]) == 1 and verdict["problems"][0]["suggested_answer"] == "7/8" and verdict["at"]
    update = next((s, p) for s, p in sink if "UPDATE assignments SET qa_report" in s)
    stored_qa = getattr(update[1][0], "adapted", update[1][0])
    assert stored_qa["source"] == "shelf" and stored_qa["key_check"]["problems"][0]["question_number"] == 2
    assert "Compare 2/3 and 3/4" in fake.check_calls()[0]["user"]
    with pytest.raises(ValueError):
        trust.check_assignment_key({"assignment_id": ASSIGNMENT_ID, "content_json": {}}, client=object(), conn=Conn())


def test_events_record_and_never_raise(monkeypatch):
    sink = []

    class Cur:
        def execute(self, sql, params=None):
            sink.append((sql, params))

        def close(self):
            pass

    class Conn:
        def cursor(self):
            return Cur()

        def commit(self):
            pass

    assert events.record("pdf", assignment_id=ASSIGNMENT_ID, teacher_id=TEACHER_ID, conn=Conn(), variant="student", skip=None) is True
    sql, params = sink[0]
    assert "INSERT INTO assignment_events" in sql and params[2] == "pdf" and getattr(params[3], "adapted", params[3]) == {"variant": "student"}
    import src.lms_agents.tools.db as db
    monkeypatch.setattr(db, "get_connection", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    assert events.record("send", assignment_id=ASSIGNMENT_ID) is False


def test_use_shelf_records_an_event(world, monkeypatch):
    seen = []
    monkeypatch.setattr(orch, "record_event", lambda kind, **kw: seen.append((kind, kw)) or True)
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    out = turn(thread_id=first["thread_id"], action="use_shelf", activity_id="act-1")
    assert out["message"]["kind"] == "use_shelf"
    assert seen and seen[0][0] == "use" and seen[0][1]["activity_id"] == "act-1" and seen[0][1]["assignment_id"] == out["message"]["artifact_id"]


# ---------------------------------------------------------------------------
# 4. The free-launch cap (decision 4)
# ---------------------------------------------------------------------------
def test_fresh_cap_rules(monkeypatch):
    monkeypatch.delenv("LULIA_BILLING_ENABLED", raising=False)
    monkeypatch.setenv("CREATE_DAILY_FRESH_CAP", "2")
    assert launch_limits.fresh_cap() == 2 and not launch_limits.billing_enabled()
    monkeypatch.setattr(launch_limits, "fresh_drafts_today", lambda tid, conn=None: 1)
    assert launch_limits.check_fresh_cap(TEACHER_ID) == 1
    monkeypatch.setattr(launch_limits, "fresh_drafts_today", lambda tid, conn=None: 2)
    with pytest.raises(launch_limits.DailyCapReached) as exc:
        launch_limits.check_fresh_cap(TEACHER_ID)
    assert exc.value.cap == 2 and exc.value.used == 2 and "free-launch limit" in str(exc.value) and "resets at midnight" in str(exc.value)
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    assert launch_limits.check_fresh_cap(TEACHER_ID) == -1
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "0")
    monkeypatch.setenv("CREATE_DAILY_FRESH_CAP", "0")
    assert launch_limits.check_fresh_cap(TEACHER_ID) == -1
    sql = launch_limits.FRESH_DRAFTS_TODAY_SQL
    assert "slide_deck" in sql and "worksheet_library" in sql and "source_assignment_id IS NULL" in sql and "'failed'" not in sql


def test_make_turn_explains_the_cap(world, monkeypatch):
    from src.lms_agents.routers import assignments as assignments_router

    async def _capped(payload):
        raise launch_limits.DailyCapReached(10, 10)

    monkeypatch.setattr(assignments_router, "enqueue_generation", _capped)
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    before = list(world["threads"][first["thread_id"]]["artifact_ids"])
    out = turn(thread_id=first["thread_id"], action="make")
    assert out["message"]["kind"] == "info" and out["message"]["cap"] == 10 and "free-launch limit" in out["message"]["text"]
    assert world["threads"][first["thread_id"]]["artifact_ids"] == before and world["enqueued"] == []


def test_subject_said_in_the_message_wins_in_a_classless_thread(world):
    """Phase 4 walk-through: a seeded math thread took "main idea and details, 4th
    grade ELA" and matched math codes. Without a class, the message decides."""
    first = turn(message="comparing fractions, 4th grade math")
    tid = first["thread_id"]
    assert world["threads"][tid]["context"]["subject"] == "Mathematics"
    out = turn(thread_id=tid, message="main idea and details, 4th grade ELA")
    ctx = world["threads"][tid]["context"]
    assert ctx["subject"] == "English Language Arts" and ctx["grade"] == "4" and out["message"]["kind"] == "make"
    # with a class, the class is the truth
    with_class = turn(message="comparing fractions", class_id=CLASS_ID)
    turn(thread_id=with_class["thread_id"], message="main idea and details, 4th grade ELA")
    assert world["threads"][with_class["thread_id"]]["context"]["subject"] == "Mathematics"


# ---------------------------------------------------------------------------
# 5. Metrics
# ---------------------------------------------------------------------------
def test_create_metrics_against_the_database():
    try:
        from src.lms_agents.tools.db import get_connection
        conn = get_connection()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"no database here: {exc}")
    try:
        from src.lms_agents.tools.create_metrics import compute_create_metrics
        out = compute_create_metrics(conn, 30)
    finally:
        conn.close()
    for key in ("teachers_active", "threads", "fresh_drafts", "fresh_drafts_create", "shelf_uses", "refines", "decks",
                "cost_total", "llm_calls", "prints", "pptx_exports", "sends", "reports", "key_checks", "key_checks_with_problems"):
        assert out[key] is not None, f"{key} failed"
    for key in ("cost_per_fresh", "cost_per_refine", "cost_per_deck", "time_to_first_print_minutes_median", "seven_day_return",
                "shelf_hit_rate", "refine_turns_per_artifact", "fresh_cap", "billing_enabled", "teachers_at_cap_today"):
        assert key in out
    assert out["days"] == 30
