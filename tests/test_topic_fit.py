"""Topic drift when the teacher's state has no standard for the topic at the grade.

Repro (2026-11-09): a class-less Ohio teacher typed "the water cycle, 5th grade
science" on the Create page. The matcher handed back four Ohio grade 5 codes that
only shared a word with the topic (a comet model made of muddy water, the sun's
heat on a cup of water, sun-Earth cycles), Create passed them to the crew as if
the teacher had picked them, and the sheet came back as "Comets, Sunlight, and
Water". Now a code must carry the topic to be offered, the matcher falls back to
the next grade and the national codes and otherwise returns none, the Create
reply says which, and the Content Agent puts the topic over the codes.

No network and no database: every SQL scope is stubbed with rows copied from
the live table. Run: docker compose exec api pytest tests/test_topic_fit.py -q
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import standards_match as sm

# The Create tests' fakes (threads, class, shelf, enqueue) and turn() helper.
from test_chat_first_phase2 import TEACHER_ID, turn, world  # noqa: F401  (world is a fixture)

REAL_MATCH_CODES = orch.match_codes
WATER_NOTE = "I found no Ohio 5th grade standard on the water cycle, so the sheet carries no standard code."


def _row(code, description, *, hits, grade="5", state="OH", tier="state", domain="Earth and Space Science"):
    return {"standard_id": f"id-{code}", "code": code, "description": description, "domain": domain,
            "grade_level": grade, "subject": "Science", "framework_name": f"{state or 'National'} Science",
            "tier": tier, "state_code": state, "hits": hits}


# Ohio, science, by (grade, national_only): what rank_topic_candidates returned live.
OHIO_WATER_CYCLE = {
    ("5", False): [
        _row("5.ESS.1.lp.a", "Build a model of a comet. (e.g., Freeze muddy water in a paper cup, use it to "
             "depict a comet and to show what happens as it nears the sun.)", hits=1),
        _row("5.ESS.1.lp.s", "Engage with structural materials that make up celestial bodies (rocky materials, "
             "ice,\nwater, gases)", hits=1),
        _row("5.ESS.2.lp.n", "Feel the heat of the sun on a sunny day. (Set a thermometer in a\ncup of water in "
             "the sun and watch the temperature rise.)", hits=1),
        _row("5.ESS.3", "Most of the cycles\nand patterns of motion\nbetween the Earth and sun\nare predictable.", hits=1),
        _row("[1]", "Cycles and Patterns in the Solar System", hits=1),
    ],
    ("4", False): [
        _row("4.ESS.1.lp.g", "Show on a diagram where to find ground water.", hits=1, grade="4"),
        _row("4.ESS.2.lp.g", "Identify that wind and moving water weather earth\nmaterials.", hits=1, grade="4"),
    ],
    ("6", False): [
        _row("6.ESS.3c", "Identify\na component of a\nrock cycle.", hits=1, grade="6"),
    ],
    # NGSS as Massachusetts carries it: "recycle" is not "cycle".
    ("5", True): [
        _row("5-LS2-1", "Develop a model to describe the movement of matter among producers, consumers, "
             "decomposers, and the air, water, and soil in the environment to ... recycle some materials back "
             "to the air and soil.", hits=2, state="MA", domain="Life Science"),
    ],
}


@pytest.fixture
def scopes(monkeypatch):
    """Stub the SQL stage with the rows above and record which scopes ran."""
    calls: list[tuple] = []
    data = {"rows": OHIO_WATER_CYCLE}

    def _rank(cur, topic, *, subject=None, grade=None, state_code=None, teacher_id=None, limit=3,
              national_only=False):
        calls.append((grade, national_only, state_code))
        return sm.match_stems(topic), [dict(r) for r in data["rows"].get((str(grade), national_only), [])]

    haiku_calls: list[tuple] = []

    def _haiku(topic, ordered, limit):
        haiku_calls.append((topic, [r["code"] for r in ordered]))
        return []   # Haiku answers "none of these teaches the topic"

    monkeypatch.setattr(sm, "rank_topic_candidates", _rank)
    monkeypatch.setattr(sm, "_haiku_pick", _haiku)
    return SimpleNamespace(calls=calls, haiku=haiku_calls, data=data)


# ---------------------------------------------------------------------------
# 1. The fit rule (pure)
# ---------------------------------------------------------------------------
def test_a_shared_word_is_not_the_topic():
    stems = sm.match_stems("the water cycle")
    assert stems == ["water", "cycle"]
    for row in OHIO_WATER_CYCLE[("5", False)]:
        assert not sm.topic_fits(row, stems), row["code"]
    assert not sm.topic_fits(OHIO_WATER_CYCLE[("5", True)][0], stems)       # recycle != cycle
    florida = _row("SC.5.E.7.1", "Create a model to explain the parts of the water cycle.", hits=2, state="FL")
    assert sm.topic_fits(florida, stems)
    cycling = _row("5-ESS2-1", "Use a model to describe the cycling of water through a watershed.", hits=1)
    assert sm.topic_fits(cycling, stems)                                       # -ing of an e-word counts
    assert not sm.topic_fits(_row("[2]", "the water cycle", hits=2), stems)   # list items never fit


def test_fit_thresholds_by_topic_length():
    one = sm.match_stems("photosynthesis")
    assert sm.topic_fits(_row("5.LS.2", "Plants make food by photosynthesis.", hits=1), one)
    three = sm.match_stems("three branches of government")
    assert sm.topic_fits(_row("SS.4.19c", "Recognize three branches of government (e.g., executive).", hits=3), three)
    assert not sm.topic_fits(_row("3.GO.12", "Governments have authority to make and enforce laws.", hits=1), three)
    # five words, two of them side by side in the text: the phrase carries it
    five = sm.match_stems("adding and subtracting fractions with like denominators")
    assert len(five) == 5
    assert sm.topic_fits(_row("4.NF.3c", "Add and subtract mixed numbers with like denominators.", hits=2), five)
    # grade and subject words say where to look, not what about
    assert sm.match_stems("the water cycle, 5th grade science") == ["water", "cycle"]


def test_notes_say_what_was_found_not_what_exists():
    fb = {"reason": "no_fit", "state_code": "OH", "grade": "5", "used": None}
    assert sm.fallback_note(fb, "the water cycle") == WATER_NOTE
    assert sm.fallback_note({**fb, "grade": "3", "used": "adjacent_grade", "used_grade": "4"}, "weather") == (
        "I found no Ohio 3rd grade standard on weather, so these are Ohio 4th grade codes.")
    assert sm.fallback_note({**fb, "grade": "2", "used": "national", "framework": "NGSS"}, "habitats") == (
        "I found no Ohio 2nd grade standard on habitats, so these are NGSS 2nd grade codes.")
    assert sm.fallback_note({"state_code": None, "grade": "K", "used": None}, "rhyming") == (
        "I found no kindergarten standard on rhyming, so the sheet carries no standard code.")
    assert sm.fallback_note(None, "anything") is None
    assert sm.adjacent_grades("5") == ["4", "6"] and sm.adjacent_grades("K") == ["1"]
    assert sm.adjacent_grades("1") == ["K", "2"] and sm.adjacent_grades("9-12") == []


# ---------------------------------------------------------------------------
# 2. The matcher: no fit anywhere -> no codes and the note
# ---------------------------------------------------------------------------
def test_no_fit_anywhere_returns_none_with_the_note(scopes):
    out = sm.match_topic(None, "the water cycle", subject="Science", grade="5", state_code="OH", limit=4)
    assert out["matches"] == [] and out["method"] == "none"
    assert out["fallback"]["used"] is None and out["fallback"]["state_code"] == "OH"
    assert sm.fallback_note(out["fallback"], "the water cycle") == WATER_NOTE
    # requested scope, Haiku on its pool, one grade down, one up, then national
    assert scopes.calls == [("5", False, "OH"), ("4", False, "OH"), ("6", False, "OH"), ("5", True, None)]
    assert scopes.haiku == [("the water cycle", ["5.ESS.1.lp.a", "5.ESS.1.lp.s", "5.ESS.2.lp.n", "5.ESS.3", "[1]"])]
    # same input, same output
    assert sm.match_topic(None, "the water cycle", subject="Science", grade="5", state_code="OH", limit=4) == out


def test_adjacent_grade_codes_come_with_the_note(scopes):
    scopes.data["rows"] = {
        ("3", False): [_row("3.GO.12", "Governments have authority to make and enforce laws.", hits=1, grade="3")],
        ("4", False): [_row("SS.4.19c", "Recognize three branches of government (e.g., executive, legislative, "
                            "judicial).", hits=3, grade="4")],
    }
    out = sm.match_topic(None, "three branches of government", subject="Social Studies", grade="3",
                         state_code="OH", limit=4)
    assert [m["code"] for m in out["matches"]] == ["SS.4.19c"] and out["method"] == "keyword"
    assert out["fallback"]["used"] == "adjacent_grade" and out["fallback"]["used_grade"] == "4"
    assert sm.fallback_note(out["fallback"], "three branches of government") == (
        "I found no Ohio 3rd grade standard on three branches of government, so these are Ohio 4th grade codes.")
    assert scopes.calls == [("3", False, "OH"), ("2", False, "OH"), ("4", False, "OH")]


def test_a_fit_in_the_requested_scope_needs_no_fallback(scopes):
    scopes.data["rows"] = {("5", False): [
        _row("SC.5.E.7.1", "Create a model to explain the parts of the water cycle.", hits=2, state="FL"),
        _row("SC.5.CO.2.1", "Identify hardware components in the computation cycle.", hits=1, state="FL"),
    ]}
    out = sm.match_topic(None, "the water cycle", subject="Science", grade="5", state_code="FL", limit=4)
    # the computation-cycle row used to ride along as the fourth keyword hit
    assert [m["code"] for m in out["matches"]] == ["SC.5.E.7.1"]
    assert out["method"] == "keyword" and out["fallback"] is None
    assert scopes.calls == [("5", False, "FL")] and scopes.haiku == []


# ---------------------------------------------------------------------------
# 3. Haiku may answer that nothing fits, and the answer is memoized
# ---------------------------------------------------------------------------
class _FakeMessages:
    def __init__(self, text):
        self.text, self.calls = text, 0

    def create(self, **kw):
        self.calls += 1
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


def test_haiku_stage_can_pick_nothing(monkeypatch):
    import src.lms_agents.tools.claude_client as cc
    monkeypatch.delenv("LLM_PROVIDER", raising=False)  # the gate is the active provider's key
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    pool = [dict(r) for r in OHIO_WATER_CYCLE[("5", False)]]

    msgs = _FakeMessages("[]")
    monkeypatch.setattr(cc, "get_client", lambda **kw: SimpleNamespace(messages=msgs))
    monkeypatch.setattr(sm, "_HAIKU_MEMO", {})
    assert sm._haiku_pick("the water cycle", pool, 4) == []
    assert sm._haiku_pick("the water cycle", pool, 4) == [] and msgs.calls == 1   # memoized

    # picks are filtered to codes in the pool that look like codes
    msgs2 = _FakeMessages('Here: ["5.ESS.3", "[1]", "NOT.IN.POOL"]')
    monkeypatch.setattr(cc, "get_client", lambda **kw: SimpleNamespace(messages=msgs2))
    assert [r["code"] for r in sm._haiku_pick("cycles of the sun", pool, 4)] == ["5.ESS.3"]

    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert sm._haiku_pick("anything else", pool, 4) == []


# ---------------------------------------------------------------------------
# 4. The Create page says it, and tells the crew the codes are matched
# ---------------------------------------------------------------------------
def test_create_repro_turn_says_no_ohio_standard_and_makes_without_codes(world, scopes, monkeypatch):
    monkeypatch.setattr(orch, "match_codes", REAL_MATCH_CODES)   # the real matcher over stubbed SQL
    world["cards"] = []
    out = turn(message="the water cycle, 5th grade science")
    msg = out["message"]
    note = "I found no Ohio 5th grade standard on water cycle, so the sheet carries no standard code."
    assert msg["kind"] == "make"
    assert msg["text"] == ("Requested a worksheet on water cycle, 10 questions. No standard attached."
                           " Students can also label the water cycle drawing online.")   # Phase 49
    ctx = world["threads"][out["thread_id"]]["context"]
    assert ctx["grade"] == "5" and ctx["subject"] == "Science" and ctx["state_code"] == "OH"
    assert ctx["topic"] == "water cycle" and ctx["codes"] == [] and ctx["codes_note"] == note
    calls_after_find = len(scopes.calls)

    made = turn(thread_id=out["thread_id"], action="make", template_id="worksheet")
    assert len(world["enqueued"]) == 2
    _, payload = world["enqueued"][0]
    assert payload["topic"] == "water cycle" and payload["standards_ids"] == []
    assert payload["standards_origin"] == "matched" and payload["standards_note"] == note
    assert "No standard attached." in made["message"]["text"]
    assert len(scopes.calls) == calls_after_find   # "none fits" stands; no second match


def test_create_note_clears_when_the_state_has_the_topic(world, scopes, monkeypatch):
    monkeypatch.setattr(orch, "match_codes", REAL_MATCH_CODES)
    scopes.data["rows"] = {("5", False): [
        _row("5.ESS.2", "Explain the parts of the water cycle.", hits=2),
    ]}
    ctx = {"grade": "5", "subject": "Science", "state_code": "OH", "codes_note": "stale"}
    codes = orch.match_codes(None, "water cycle", ctx, TEACHER_ID)
    assert [c["code"] for c in codes] == ["5.ESS.2"] and "codes_note" not in ctx


# ---------------------------------------------------------------------------
# 5. The crew: matched codes serve the topic; "none" never pulls the grade
# ---------------------------------------------------------------------------
class _CrewCur:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, params=None):
        self.sink.append(sql)

    def fetchone(self):
        return {"state_code": "OH", **self.fetchall()[0]}

    def fetchall(self):
        return [{"code": "5.ESS.1.lp.a", "description": "Build a model of a comet.", "grade_level": "5",
                 "subject": "Science", "domain": "", "framework_name": "Ohio", "tier": "state", "state_code": "OH"}]

    def close(self):
        pass


def _crew_conn(sink):
    return SimpleNamespace(cursor=lambda **kw: _CrewCur(sink), close=lambda: None)


def test_curriculum_agent_does_not_pull_grade_standards_when_none_fits(monkeypatch):
    sink: list[str] = []
    monkeypatch.setattr(crew, "get_connection", lambda: _crew_conn(sink))
    monkeypatch.setattr(crew, "match_topic", lambda *a, **k: pytest.fail("Create already matched"))
    wo = {"teacher_id": TEACHER_ID, "subject": "Science", "grade_level": "5", "topic": "water cycle",
          "standards_ids": [], "standards_origin": "matched"}
    out = crew.run_curriculum_agent(None, wo)
    assert out["standards"] == [] and out["standards_source"] == "topic_match:none"
    assert not any("LIMIT 20" in s for s in sink), sink

    # the crew's own match finding nothing is the same answer
    monkeypatch.setattr(crew, "match_topic", lambda *a, **k: {"matches": [], "method": "none", "fallback": {}})
    sink.clear()
    out = crew.run_curriculum_agent(None, {**wo, "standards_origin": None})
    assert out["standards"] == [] and out["standards_source"] == "topic_match:none"
    assert not any("LIMIT 20" in s for s in sink), sink


def test_curriculum_agent_marks_create_codes_as_matched(monkeypatch):
    sink: list[str] = []
    monkeypatch.setattr(crew, "get_connection", lambda: _crew_conn(sink))
    wo = {"teacher_id": TEACHER_ID, "subject": "Science", "grade_level": "5", "topic": "water cycle",
          "standards_ids": ["5.ESS.1.lp.a"], "standards_origin": "matched"}
    assert crew.run_curriculum_agent(None, wo)["standards_source"] == "topic_match:create"
    wo.pop("standards_origin")
    assert crew.run_curriculum_agent(None, wo)["standards_source"] == "selected"   # teacher-picked stays binding


def _content_prompt(monkeypatch, work_order, curriculum_output):
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["system"] = system[-1]["text"] if isinstance(system, list) else system
        seen["user"] = user
        return '{"title": "The Water Cycle", "questions": []}'

    monkeypatch.setattr(crew, "_call_claude", _call)
    crew.run_content_agent(None, work_order, curriculum_output)
    return seen


def test_content_agent_puts_the_topic_over_matched_codes(monkeypatch):
    wo = {"teacher_id": "", "subject": "Science", "grade_level": "5", "topic": "water cycle",
          "output_template_id": "worksheet", "question_count": 8, "standards_note": WATER_NOTE}
    none = _content_prompt(monkeypatch, dict(wo), {"standards": [], "standards_source": "topic_match:none"})
    assert "STANDARDS: none." in none["user"] and f"(Note shown to the teacher: {WATER_NOTE})" in none["user"]
    assert "The TOPIC outranks the standards" in none["user"]
    assert "leave standard_code empty" in none["user"]
    assert "must be on the teacher's TOPIC" in none["system"]
    assert "must align with the provided standards" not in none["system"]

    comet = [{"code": "5.ESS.1.lp.a", "description": "Build a model of a comet."}]
    matched = _content_prompt(monkeypatch, dict(wo, standards_note=None),
                              {"standards": comet, "standards_source": "topic_match:create"})
    assert "STANDARDS (auto-matched to the topic" in matched["user"]
    assert "The TOPIC outranks the standards" in matched["user"] and "Note shown" not in matched["user"]

    picked = _content_prompt(monkeypatch, dict(wo, standards_note=None),
                             {"standards": comet, "standards_source": "selected"})
    assert "ALIGNED STANDARDS:" in picked["user"] and "outranks" not in picked["user"]
    assert "must align with the provided standards" in picked["system"]


def test_qa_judge_does_not_ask_for_off_topic_standards(monkeypatch):
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["user"] = user
        return '{"approved": true, "score": 90, "checks": {}}'

    monkeypatch.setattr(crew, "_call_claude", _call)
    wo = {"subject": "Science", "grade_level": "5", "topic": "water cycle", "question_count": 1,
          "output_template_id": "worksheet"}
    content = {"questions": [{"question_number": 1, "question_text": "What is evaporation?"}]}
    crew.run_qa_agent(None, wo, {"standards": [], "standards_source": "topic_match:none"}, content, {})
    assert "STANDARDS: none fits this Topic" in seen["user"] and "ALIGNED STANDARDS" not in seen["user"]
    crew.run_qa_agent(None, wo, {"standards": [{"code": "X.1", "description": "d"}],
                                 "standards_source": "selected"}, content, {})
    assert "ALIGNED STANDARDS:" in seen["user"]
    assert "Does every question map to one of the provided standards?" in seen["user"]
