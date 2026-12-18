"""Chat-first Phase 2 (docs/CHAT_FIRST_PLAN.md, Phase 2): the Create turn orchestrator.

The API test uses local PostgreSQL and Redis with a scripted model and shelf.
Set LULIA_LIVE_CHAT_TESTS=1 locally with an Anthropic key and seeded data to use live matches.

Run: docker compose exec api pytest tests/test_chat_first_phase2.py -v
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import create_orchestrator as orch

TEACHER_ID = "22222222-2222-2222-2222-222222222222"
CLASS_ID = "33333333-3333-3333-3333-333333333333"
ARTIFACT_ID = "44444444-4444-4444-4444-444444444444"


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------
class _Cur:
    def __init__(self, sink=None, rows=None):
        self.sink = sink if sink is not None else []
        self.rows = rows or {}

    def execute(self, sql, params=None):
        self.sink.append((sql, params))
        self._last = sql

    def _match(self):
        for key, value in self.rows.items():
            if key in self._last:
                return value
        return None

    def fetchone(self):
        v = self._match()
        return v[0] if isinstance(v, list) else v

    def fetchall(self):
        v = self._match()
        return v if isinstance(v, list) else ([v] if v else [])

    @property
    def rowcount(self):
        return 1

    def close(self):
        pass


class _Conn:
    def __init__(self, sink=None, rows=None):
        self.sink = sink if sink is not None else []
        self.rows = rows or {}

    def cursor(self, **_kw):
        return _Cur(self.sink, self.rows)

    def commit(self):
        pass

    def rollback(self):
        pass


def _codes():
    return [{"code": "4.NF.A.2", "description": "Compare two fractions", "standard_id": "s1"},
            {"code": "4.NF.A.1", "description": "Equivalent fractions", "standard_id": "s2"}]


def _card(n=1):
    return {"activity_id": f"ws-{n}", "title": f"Comparing Fractions {n}", "activity_type": "worksheet_lesson",
            "standards": ["4.NF.A.2"], "whats_inside": {"question_count": 10}}


def _artifact(status="complete", **over):
    a = {"assignment_id": ARTIFACT_ID, "title": "Comparing Fractions", "status": status, "stage": None,
         "output_template_id": "worksheet", "version": 1, "question_count": 10}
    a.update(over)
    return a


@pytest.fixture
def world(monkeypatch):
    """A class-having teacher, a stubbed standards match and shelf, a scripted
    intent model, a recording generator and refiner, and in-memory threads."""
    state = {
        "saved": [], "enqueued": [], "refined": [], "used": [], "classes_saved": [],
        "threads": {}, "artifacts": {}, "intent": [], "cards": [_card(1), _card(2)], "codes": _codes(),
        "cls": {"class_id": CLASS_ID, "name": "Grade 4 Math", "grade_level": "4", "subject": "Mathematics"},
    }

    monkeypatch.setattr(orch, "load_class", lambda cur, tid, cid: state["cls"] if cid == CLASS_ID else None)
    monkeypatch.setattr(orch, "load_state_code", lambda cur, tid: "OH")
    monkeypatch.setattr(orch, "load_artifacts", lambda cur, tid, ids: {i: state["artifacts"][i] for i in ids if i in state["artifacts"]})
    monkeypatch.setattr(orch, "match_codes", lambda cur, topic, ctx, tid, limit=4: list(state["codes"]))
    monkeypatch.setattr(orch, "shelf_cards", lambda conn, tid, codes, grade, subject, limit=3: list(state["cards"]) if codes else [])

    def _load_thread(cur, tid, thread_id):
        t = state["threads"].get(thread_id)
        if not t:
            raise orch.CreateError("Thread not found")
        return {**t, "messages": list(t["messages"]), "context": dict(t["context"]), "artifact_ids": list(t["artifact_ids"])}

    def _save_thread(conn, thread):
        thread.pop("_new", None)
        state["threads"][thread["thread_id"]] = thread
        state["saved"].append(thread["thread_id"])

    monkeypatch.setattr(orch, "load_thread", _load_thread)
    monkeypatch.setattr(orch, "save_thread", _save_thread)

    def _intent(client, message, ctx, artifact):
        if state["intent"]:
            return state["intent"].pop(0)
        return {"action": "find", "topic": orch.strip_request_words(message) or message, "template_id": None,
                "question_count": None, "grade": None, "subject": None, "confidence": 0.9}

    monkeypatch.setattr(orch, "intent_llm", _intent)
    monkeypatch.setattr(orch, "_get_client", lambda: object())

    import src.lms_agents.routers.assignments as assignments_router

    async def _enqueue(payload):
        new_id = str(uuid.uuid4())
        state["enqueued"].append((new_id, payload))
        state["artifacts"][new_id] = _artifact("generating", assignment_id=new_id, stage="brief",
                                               output_template_id=payload["output_template_id"], title="Generating…")
        return new_id

    monkeypatch.setattr(assignments_router, "enqueue_generation", _enqueue)

    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, tid, aid: {"assignment_id": aid, "status": "complete", "content_json": {"questions": [1]}})
    import src.lms_agents.tools.assignment_refiner as refiner

    def _refine(source, tid, message, **kw):
        new_id = str(uuid.uuid4())
        state["refined"].append((source["assignment_id"], message, kw))
        state["artifacts"][new_id] = _artifact("complete", assignment_id=new_id, version=2, output_template_id=kw.get("target_template") or "worksheet")
        return {"applied": True, "assignment_id": new_id, "version": 2, "summary": "Changed questions 2, 5.",
                "template": kw.get("target_template") or "worksheet"}

    monkeypatch.setattr(refiner, "refine_assignment", _refine)

    def _use(conn, tid, activity_id, class_id):
        new_id = str(uuid.uuid4())
        state["used"].append((activity_id, class_id))
        state["artifacts"][new_id] = _artifact("complete", assignment_id=new_id, title="Comparing Fractions 1")
        return {"assignment_id": new_id, "title": "Comparing Fractions 1"}

    monkeypatch.setattr(orch, "use_shelf_sheet", _use)

    def _save_class(conn, tid, grade, subject):
        cid = str(uuid.uuid4())
        state["classes_saved"].append((grade, subject))
        state["cls"] = {"class_id": cid, "name": f"Grade {grade} {subject}", "grade_level": grade, "subject": subject}
        return {"class_id": cid, "name": f"Grade {grade} {subject}", "grade_level": grade, "subject": subject}

    monkeypatch.setattr(orch, "save_class", _save_class)
    return state


def turn(**kw):
    return asyncio.run(orch.run_turn(_Conn(), TEACHER_ID, client=object(), **kw))


# ---------------------------------------------------------------------------
# 1. Deterministic readers
# ---------------------------------------------------------------------------
def test_readers():
    assert orch.parse_grade_subject("4th grade math") == ("4", "Mathematics")
    assert orch.parse_grade_subject("Grade 2 ELA please") == ("2", "English Language Arts")
    assert orch.parse_grade_subject("kindergarten science") == ("K", "Science")
    assert orch.parse_grade_subject("comparing fractions") == (None, None)
    assert orch.template_from_text("an exit ticket on fractions") == "exit_ticket"
    assert orch.template_from_text("a homework packet") == "homework_packet"
    assert orch.template_from_text("fractions") is None
    assert orch.count_from_text("8 questions on area") == 8 and orch.count_from_text("area") is None
    assert orch.looks_like_edit("make 2 and 5 easier") and orch.looks_like_edit("add a word bank")
    assert orch.looks_like_edit("exit ticket version") and not orch.looks_like_edit("comparing fractions")
    assert orch.looks_like_fresh("make a fresh one") and orch.looks_like_fresh("just make it")
    assert orch.strip_request_words("make me a 4th grade worksheet on comparing fractions") == "comparing fractions"
    assert orch.school_year_label(dt.date(2026, 11, 8)) == "2026-2027"
    assert orch.school_year_label(dt.date(2027, 3, 1)) == "2026-2027"
    assert list(orch.STAGES) == ["brief", "writing", "checking", "drawing", "rendering"]


def test_standards_subject_uses_the_table_vocabulary():
    # Found by the live turn: classes say "Mathematics", standards.subject says "Math",
    # and ILIKE '%Mathematics%' matched nothing.
    from src.lms_agents.tools.standards_match import standards_subject
    assert standards_subject("Mathematics") == "Math" and standards_subject("math") == "Math"
    assert standards_subject("English Language Arts") == "ELA" and standards_subject("Reading") == "ELA"
    assert standards_subject("Social Studies") == "Social Studies" and standards_subject("History") == "Social Studies"
    assert standards_subject("Earth Science") == "Science"
    assert standards_subject("Fine Arts") == "Fine Arts" and standards_subject(None) is None


# ---------------------------------------------------------------------------
# 2. A topic is made right away; asking for ready-made sheets shows those (Phase 130)
# ---------------------------------------------------------------------------
LOOK = "ready-made sheets on comparing fractions"


def test_a_topic_is_made_right_away_with_the_ready_made_sheets_as_a_note(world):
    out = turn(message="comparing fractions", class_id=CLASS_ID)
    msg = out["message"]
    (new_id, order), = world["enqueued"]
    assert msg["kind"] == "make" and msg["artifact_id"] == new_id and order["output_template_id"] == "worksheet"
    assert msg["text"] == "Requested a worksheet on comparing fractions (4.NF.A.2, 4.NF.A.1), 10 questions."
    assert [c["activity_id"] for c in msg["cards"]] == ["ws-1", "ws-2"]
    offered = [a["template_id"] for a in msg["actions"]]
    assert offered[:2] == ["slide_deck", "student_slides"] and "exit_ticket" in offered and not any(a.get("primary") for a in msg["actions"])
    assert any(a.get("illustrate_worksheet") for a in msg["actions"])
    # a ready-made one can still be used instead, and one made by a button carries no note
    used = turn(thread_id=out["thread_id"], action="use_shelf", activity_id="ws-1")
    assert used["message"]["kind"] == "use_shelf"
    again = turn(thread_id=out["thread_id"], action="make", template_id="exit_ticket")
    assert not again["message"].get("cards") and not again["message"].get("actions")


def test_fresh_topic_and_followup_honor_saved_class_preferences(world):
    world["cls"].update(print_look="academic", level="challenge",
                        question_counts={"worksheet": 12, "exit_ticket": 3})
    topic = turn(message="comparing fractions", class_id=CLASS_ID)
    turn(thread_id=topic["thread_id"], action="make", template_id="exit_ticket")
    (_, worksheet), (_, ticket) = world["enqueued"]
    for order, count in ((worksheet, 12), (ticket, 3)):
        assert "browser_material" not in order
        assert order["question_count"] == count
        assert order["level"] == "challenge"
        assert order["difficulty_distribution"] == orch.sheet_level.split("challenge", count)
        assert order["design_theme"] == "academic"


@pytest.mark.parametrize("request_text, template, count", [
    ("make an exit ticket on comparing fractions", "exit_ticket", 3),
    ("make a worksheet on equivalent decimals", "worksheet", 12),
])
def test_typing_a_new_topic_or_format_does_not_carry_over_the_last_count(world, request_text, template, count):
    world["cls"]["question_counts"] = {"worksheet": 12, "exit_ticket": 3}
    first = turn(message="comparing fractions", class_id=CLASS_ID, question_count=8)
    turn(thread_id=first["thread_id"], message=request_text)
    (_, worksheet), (_, followup) = world["enqueued"]
    assert worksheet["question_count"] == 8
    assert followup["output_template_id"] == template
    assert followup["question_count"] == count


def test_explicit_count_overrides_class_default_and_unknown_look_falls_back(world):
    world["cls"].update(print_look="unavailable", level="easier", question_counts={"worksheet": 12})
    turn(message="comparing fractions", class_id=CLASS_ID, question_count=6)
    (_, order), = world["enqueued"]
    assert order["question_count"] == 6
    assert order["level"] == "easier"
    assert order["difficulty_distribution"] == orch.sheet_level.split("easier", 6)
    assert order["design_theme"] == "retro_earth"


def test_no_note_when_nothing_ready_made_matches(world):
    world["cards"] = []
    assert not turn(message="comparing fractions", class_id=CLASS_ID)["message"].get("cards")


@pytest.mark.parametrize("message", [
    "show me ready-made sheets on comparing fractions", "find a worksheet on comparing fractions", "premade worksheets on comparing fractions",
    "what worksheets do you have on comparing fractions?", "comparing fractions from the library", "do you have any sheets on comparing fractions",
])
def test_asking_for_ready_made_sheets_makes_nothing(world, message):
    out = turn(message=message, class_id=CLASS_ID)
    assert out["message"]["kind"] == "find" and len(out["message"]["cards"]) == 2 and world["enqueued"] == []
    assert world["threads"][out["thread_id"]]["context"]["topic"] == "comparing fractions"


@pytest.mark.parametrize("message", ["find the main idea", "look for a pattern in a table", "show equivalent fractions", "find the area of a rectangle",
                                     "fractions already in simplest form"])
def test_a_skill_with_find_or_show_in_it_is_a_topic(world, message):
    assert orch.looks_like_shelf(message) is False
    assert turn(message=message, class_id=CLASS_ID)["message"]["kind"] == "make"


def test_small_talk_and_a_message_nobody_could_read_make_nothing(world):
    tid = turn(message=LOOK, class_id=CLASS_ID)["thread_id"]
    for message in ("thanks!", "ok", "Looks great", "hello"):
        out = turn(thread_id=tid, message=message)
        assert out["message"]["kind"] == "info" and world["enqueued"] == [], message
    world["intent"].append({"action": "none", "topic": None, "confidence": 0.9})
    assert turn(thread_id=tid, message="my class loved the last one")["message"]["kind"] == "info"
    # the reader failed: it hands the message back with no confidence, so Lulia shows buttons instead of spending a sheet
    world["intent"].append({"action": "find", "topic": "asdf qwer", "confidence": 0.3})
    assert turn(thread_id=tid, message="asdf qwer")["message"]["kind"] == "find" and world["enqueued"] == []


def test_the_daily_limit_still_shows_what_is_ready_made(world, monkeypatch):
    import src.lms_agents.routers.assignments as router
    from src.lms_agents.tools.launch_limits import DailyCapReached

    async def _capped(payload):
        raise DailyCapReached(30, 30)
    monkeypatch.setattr(router, "enqueue_generation", _capped)
    msg = turn(message="comparing fractions", class_id=CLASS_ID)["message"]
    assert "free-launch limit" in msg["text"] and msg["text"].endswith("2 ready-made sheets match.") and len(msg["cards"]) == 2


def test_asking_for_ready_made_sheets_returns_codes_and_cards(world):
    out = turn(message=LOOK, class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "find" and msg["codes"][0]["code"] == "4.NF.A.2"
    assert [c["activity_id"] for c in msg["cards"]] == ["ws-1", "ws-2"]
    assert msg["actions"][0] == {"type": "make", "template_id": "worksheet", "label": "Make a fresh worksheet", "primary": True}
    assert "4.NF.A.2, 4.NF.A.1: comparing fractions." in msg["text"] and "2 ready-made sheets" in msg["text"]
    assert world["enqueued"] == []
    t = world["threads"][out["thread_id"]]
    assert t["title"] == LOOK and t["class_id"] == CLASS_ID
    assert t["context"]["grade"] == "4" and t["context"]["subject"] == "Mathematics" and t["context"]["state_code"] == "OH"
    assert t["context"]["topic"] == "comparing fractions" and [c["code"] for c in t["context"]["codes"]] == ["4.NF.A.2", "4.NF.A.1"]
    assert [m["role"] for m in t["messages"]] == ["teacher", "lulia"]
    assert out["artifact"] is None and out["class_id"] == CLASS_ID


def test_named_teacher_guide_overrides_a_worksheet_classification(world):
    world["intent"].append({"action": "find", "topic": "solving systems", "template_id": "worksheet", "confidence": 1})
    out = turn(message="Make a teacher guide on solving systems", class_id=CLASS_ID)
    assert out["message"]["kind"] == "make"
    order = world["enqueued"][0][1]
    assert order["output_template_id"] == "teacher_guide"
    assert order["class_name"] == world["cls"]["name"]


def test_format_in_the_message_is_the_format_made(world):
    out = turn(message="make me an exit ticket on comparing fractions", class_id=CLASS_ID)
    assert out["message"]["kind"] == "make" and world["enqueued"][0][1]["output_template_id"] == "exit_ticket"
    assert "exit_ticket" not in [a["template_id"] for a in out["message"]["actions"]]
    assert world["threads"][out["thread_id"]]["context"]["template_id"] == "exit_ticket"


# ---------------------------------------------------------------------------
# 3. "Make it" creates an assignment with the topic in its work order
# ---------------------------------------------------------------------------
def test_make_turn_enqueues_generation_with_topic_and_codes(world):
    first = turn(message=LOOK, class_id=CLASS_ID)
    out = turn(thread_id=first["thread_id"], action="make", template_id="exit_ticket")
    assert len(world["enqueued"]) == 1
    new_id, payload = world["enqueued"][0]
    assert payload["topic"] == "comparing fractions" and payload["teacher_id"] == TEACHER_ID
    assert payload["standards_ids"] == ["4.NF.A.2", "4.NF.A.1"] and payload["class_id"] == CLASS_ID
    assert payload["output_template_id"] == "exit_ticket" and payload["question_count"] == 4   # the template default
    assert payload["grade_level"] == "4" and payload["subject"] == "Mathematics" and payload["design_theme"] == "retro_earth"
    assert payload["work_order_id"].startswith("CREATE-") and payload["create_thread_id"] == first["thread_id"]
    msg = out["message"]
    assert msg["kind"] == "make" and msg["artifact_id"] == new_id and "exit ticket on comparing fractions" in msg["text"]
    assert out["artifact"]["assignment_id"] == new_id and out["artifact"]["status"] == "generating"
    assert out["artifact"]["stage"] == "brief"
    t = world["threads"][first["thread_id"]]
    assert t["artifact_ids"] == [new_id] and t["context"]["artifact_id"] == new_id


def test_a_request_in_so_many_words_is_made_whether_or_not_the_shelf_has_one(world):
    world["cards"] = []
    out = turn(message="make a worksheet on comparing fractions, 8 questions", class_id=CLASS_ID)
    assert out["message"]["kind"] == "make" and len(world["enqueued"]) == 1
    assert world["enqueued"][0][1]["question_count"] == 8
    world["cards"] = [_card(1)]
    out = turn(message="make a worksheet on comparing fractions", class_id=CLASS_ID)
    assert out["message"]["kind"] == "make" and len(world["enqueued"]) == 2 and len(out["message"]["cards"]) == 1


def test_typed_make_after_the_shelf_generates(world):
    first = turn(message=LOOK, class_id=CLASS_ID)
    out = turn(thread_id=first["thread_id"], message="just make a fresh one")
    assert out["message"]["kind"] == "make" and len(world["enqueued"]) == 1


# ---------------------------------------------------------------------------
# 4. An edit turn on a thread with an artifact calls refine
# ---------------------------------------------------------------------------
def test_edit_turn_calls_refine_and_appends_the_new_version(world):
    first = turn(message=LOOK, class_id=CLASS_ID)
    tid = first["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    t = world["threads"][tid]
    t["artifact_ids"].append(ARTIFACT_ID)
    t["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=tid, message="make 2 and 5 easier")
    assert world["refined"] and world["refined"][0][0] == ARTIFACT_ID and world["refined"][0][1] == "make 2 and 5 easier"
    msg = out["message"]
    assert msg["kind"] == "refine" and "Changed questions 2, 5." in msg["text"] and "v2" in msg["text"]
    assert out["artifact"]["assignment_id"] == msg["artifact_id"] and out["artifact"]["version"] == 2
    assert world["threads"][tid]["artifact_ids"][-1] == msg["artifact_id"]
    assert world["enqueued"] == []


def test_edit_turn_while_generating_waits(world):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    made = turn(thread_id=first["thread_id"], action="make")
    out = turn(thread_id=first["thread_id"], message="make it easier")
    assert out["message"]["kind"] == "info" and "Still making" in out["message"]["text"]
    assert world["refined"] == [] and made["artifact"]["status"] == "generating"


def test_refine_button_with_template_switch(world):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][first["thread_id"]]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][first["thread_id"]]["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=first["thread_id"], action="refine", message="", template_id="exit_ticket")
    assert world["refined"][0][2]["target_template"] == "exit_ticket"
    assert out["artifact"]["output_template_id"] == "exit_ticket"


# ---------------------------------------------------------------------------
# 5. Class-less first turn asks grade and subject, then offers "Save as a class"
# ---------------------------------------------------------------------------
def test_edit_applies_to_the_sheet_on_screen_not_just_the_latest(world):
    """Phase 3a walk-through: with a worksheet and its packet in one thread, the
    teacher selected the worksheet and asked for a study guide; the edit went to
    the packet. The page now sends the selected artifact_id with the turn."""
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    tid = first["thread_id"]
    packet_id = str(uuid.uuid4())
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["artifacts"][packet_id] = _artifact("complete", assignment_id=packet_id, version=2, output_template_id="homework_packet")
    t = world["threads"][tid]
    t["artifact_ids"].extend([ARTIFACT_ID, packet_id])
    t["context"]["artifact_id"] = packet_id                      # the packet is the latest
    out = turn(thread_id=tid, message="make 2 easier", artifact_id=ARTIFACT_ID)
    assert world["refined"][-1][0] == ARTIFACT_ID and out["message"]["kind"] == "refine"
    # the new version is now the thread's latest; an id from another thread (or
    # no id at all) falls back to that latest, never to the packet
    latest = world["threads"][tid]["context"]["artifact_id"]
    assert latest == out["message"]["artifact_id"] and latest not in (ARTIFACT_ID, packet_id)
    turn(thread_id=tid, message="make 3 easier", artifact_id=str(uuid.uuid4()))
    assert world["refined"][-1][0] == latest
    latest = world["threads"][tid]["context"]["artifact_id"]
    turn(thread_id=tid, message="make 4 easier")
    assert world["refined"][-1][0] == latest


def test_classless_first_turn_clarifies_then_makes_and_offers_a_class(world):
    out = turn(message="comparing fractions")
    msg = out["message"]
    assert msg["kind"] == "clarify" and msg["pending"] == "grade_subject" and "What grade and subject" in msg["text"]
    tid = out["thread_id"]
    assert world["threads"][tid]["context"]["pending_topic"] == "comparing fractions"

    out = turn(thread_id=tid, message="4th grade math")
    msg = out["message"]
    assert msg["kind"] == "make" and world["enqueued"][0][1]["standards_ids"]
    ctx = world["threads"][tid]["context"]
    assert ctx["grade"] == "4" and ctx["subject"] == "Mathematics" and "pending" not in ctx and ctx["topic"] == "comparing fractions"
    save = [a for a in msg["actions"] if a["type"] == "save_class"]
    assert save and "grade 4 Mathematics" in save[0]["label"]

    out = turn(thread_id=tid, action="save_class")
    assert world["classes_saved"] == [("4", "Mathematics")]
    assert out["message"]["kind"] == "save_class" and out["class_id"] == out["message"]["class_id"]
    assert world["threads"][tid]["class_id"] == out["class_id"]


def test_grade_in_the_first_message_skips_the_question(world):
    out = turn(message="2nd grade ELA: short vowel sounds")
    assert out["message"]["kind"] == "make"
    ctx = world["threads"][out["thread_id"]]["context"]
    assert ctx["grade"] == "2" and ctx["subject"] == "English Language Arts"


def test_haiku_clarify_is_passed_through(world):
    world["intent"].append({"action": "clarify", "topic": None, "question": "Which skill do you mean?", "confidence": 0.2})
    out = turn(message="hmm", class_id=CLASS_ID)
    assert out["message"]["kind"] == "clarify" and out["message"]["text"] == "Which skill do you mean?"


# ---------------------------------------------------------------------------
# 6. Shelf use, errors, tenant scoping
# ---------------------------------------------------------------------------
def test_use_shelf_attaches_the_sheet(world):
    first = turn(message="comparing fractions", class_id=CLASS_ID)
    out = turn(thread_id=first["thread_id"], action="use_shelf", activity_id="ws-1")
    assert world["used"] == [("ws-1", CLASS_ID)]
    assert out["message"]["kind"] == "use_shelf" and out["artifact"]["title"] == "Comparing Fractions 1"


def test_bad_inputs_raise_create_errors(world):
    with pytest.raises(orch.CreateError, match="Thread not found"):
        turn(thread_id=str(uuid.uuid4()), message="x")
    with pytest.raises(orch.CreateError, match="Class not found"):
        turn(message="x", class_id=str(uuid.uuid4()))
    with pytest.raises(orch.CreateError, match="Unknown template"):
        turn(message="x", class_id=CLASS_ID, template_id="poster")
    with pytest.raises(orch.CreateError, match="Say what"):
        turn(class_id=CLASS_ID)


def test_thread_queries_are_tenant_scoped():
    sink = []
    cur = _Cur(sink, rows={"FROM create_threads WHERE thread_id": None})
    with pytest.raises(orch.CreateError):
        orch.load_thread(cur, TEACHER_ID, str(uuid.uuid4()))
    assert "teacher_id = %s::uuid" in sink[-1][0] and sink[-1][1][1] == TEACHER_ID
    orch.list_threads(cur, TEACHER_ID)
    assert "WHERE t.teacher_id = %s::uuid" in sink[-1][0] and sink[-1][1][0] == TEACHER_ID
    orch.load_artifacts(cur, TEACHER_ID, [ARTIFACT_ID])
    assert "teacher_id = %s::uuid" in sink[-1][0] and "ANY(%s::uuid[])" in sink[-1][0]
    conn = _Conn(sink)
    thread = orch.new_thread(TEACHER_ID, None)
    thread["title"] = "t"
    orch.save_thread(conn, thread)
    assert "INSERT INTO create_threads" in sink[-1][0]
    orch.save_thread(conn, thread)
    assert "UPDATE create_threads" in sink[-1][0] and "teacher_id = %s::uuid" in sink[-1][0]


def test_set_stage_writes_and_never_raises(monkeypatch):
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _Conn(sink))
    crew.set_stage(ARTIFACT_ID, "writing")
    assert "SET stage=%s" in sink[-1][0] and sink[-1][1] == ("writing", ARTIFACT_ID)
    crew.set_stage(None, "writing")
    monkeypatch.setattr(crew, "get_connection", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    crew.set_stage(ARTIFACT_ID, "checking")   # swallowed


def test_generate_and_create_share_enqueue_generation():
    import src.lms_agents.routers.assignments as r
    assert asyncio.iscoroutinefunction(r.enqueue_generation)
    import src.lms_agents.routers.create as c
    assert [rt.path for rt in c.router.routes if rt.path.endswith("/turns")] == ["/create/turns"]


# ---------------------------------------------------------------------------
# 7. Integration: only the thread owner can list, read, continue or delete it
# ---------------------------------------------------------------------------
def test_topic_turn_round_trips_through_the_api(monkeypatch):
    from src.lms_agents.routers import assignments
    from tests.chat_ci_support import chat_teachers, live_chat_enabled

    live = live_chat_enabled()
    calls = []

    def intent_response(client, model, system, user, **kwargs):
        calls.append(user)
        return json.dumps({"action": "find", "topic": "comparing fractions", "template_id": None,
                           "question_count": None, "grade": "4", "subject": "Mathematics", "confidence": 0.9})

    async def unexpected_generation(*args, **kwargs):
        pytest.fail("A request for ready-made worksheets must not enqueue generation")

    monkeypatch.setattr(assignments, "enqueue_generation", unexpected_generation)
    if not live:
        monkeypatch.setattr(orch, "_get_client", lambda: object())
        monkeypatch.setattr(orch, "_call_claude", intent_response)
        monkeypatch.setattr(orch, "match_codes", lambda cur, topic, ctx, teacher_id: _codes())
        monkeypatch.setattr(orch, "shelf_cards", lambda conn, teacher_id, codes, grade, subject: [_card()])

    with chat_teachers(monkeypatch) as (owner, other):
        turns = "/api/v1/create/turns"
        threads = "/api/v1/create/threads"
        # Plain topics now generate a worksheet. Ask for the existing shelf explicitly.
        message = "show me ready-made sheets on 4th grade math: comparing fractions"
        response = owner.post(turns, json={"message": message})
        assert response.status_code == 200, response.text
        body = response.json()
        thread_id = body["thread_id"]
        thread = f"{threads}/{thread_id}"
        assert body["message"]["kind"] == "find", body["message"]
        assert body["context"]["grade"] == "4" and body["context"]["subject"] == "Mathematics"
        assert any("4.NF" in c["code"] for c in body["message"]["codes"])
        assert body["message"]["actions"][0]["type"] == "make"
        if not live:
            assert body["message"]["cards"] == [_card()]

        assert owner.get(threads).json()["threads"][0]["thread_id"] == thread_id
        assert other.get(threads).json()["threads"] == []
        detail = owner.get(thread).json()
        assert [m["role"] for m in detail["messages"]] == ["teacher", "lulia"]
        assert other.get(thread).status_code == 404
        assert other.post(turns, json={"thread_id": thread_id, "message": message}).status_code == 404
        assert other.delete(thread).status_code == 404
        assert other.get(threads).json()["threads"] == []
        assert owner.get(thread).json()["messages"] == detail["messages"]
        if not live:
            assert len(calls) == 1 and "comparing fractions" in calls[0]
        assert owner.delete(thread).json()["deleted"] is True
        assert owner.get(thread).status_code == 404
