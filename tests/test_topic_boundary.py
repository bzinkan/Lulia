"""The teacher's Topic is the boundary of the sheet (2026-11-10).

Two fresh sheets strayed from what was asked: "beginning sounds" came back with
ending and middle sounds, "adding within 20" with 34 + 5. The cause was one step
up from the writer: the Pedagogy Brief was written without the Topic, with the
app's matched standards called authoritative, so it asked for each standard's
whole content and the writer and the judge both followed it.

These tests pin the fix at each step. No model is called: prompts are captured
and the judge's verdict is stubbed.

Run: docker compose exec api pytest tests/test_topic_boundary.py -v
"""
from __future__ import annotations

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import pedagogy_director as pd

WO = {"teacher_id": "", "subject": "Math", "grade_level": "1", "topic": "adding within 20",
      "output_template_id": "worksheet", "question_count": 8}
WIDE = [{"code": "1.OA.C.6", "description": "Add and subtract within 20."},
        {"code": "1.NBT.C.4", "description": "Add within 100, including a two-digit number and a one-digit number."}]
MATCHED = {"standards": WIDE, "standards_source": "topic_match:create"}
SELECTED = {"standards": WIDE, "standards_source": "selected"}
NONE = {"standards": [], "standards_source": "topic_match:none"}


# ---------------------------------------------------------------------------
# 1. The brief is written for the Topic
# ---------------------------------------------------------------------------
def test_brief_prompt_carries_the_topic_and_says_matched_standards_serve_it():
    matched = pd._build_user_prompt(WO, MATCHED, None, None)
    assert "- Topic (the teacher's own words): adding within 20" in matched
    assert 'THE TOPIC IS THE BOUNDARY: this sheet is about "adding within 20" and nothing wider.' in matched
    assert "STANDARDS (matched to the teacher's Topic by the app, not chosen by the teacher" in matched
    assert "these are authoritative" not in matched                    # that line made the brief ask for add within 100
    assert '"topic_scope"' in matched and '"excludes"' in matched      # the schema asks for the boundary

    selected = pd._build_user_prompt(WO, SELECTED, None, None)
    assert "ALIGNED STANDARDS (respect the three-tier hierarchy — these are authoritative):" in selected
    assert "- Topic (the teacher's own words): adding within 20" in selected

    none = pd._build_user_prompt(WO, NONE, None, None)
    assert "STANDARDS: none fits this Topic at this grade; the Topic alone decides." in none

    no_topic = pd._build_user_prompt({k: v for k, v in WO.items() if k != "topic"}, SELECTED, None, None)
    assert "The work order names no Topic" in no_topic and "THE TOPIC IS THE BOUNDARY" not in no_topic


def test_brief_system_prompt_states_the_rule_and_still_formats():
    text = pd._BRIEF_SYSTEM_TEMPLATE.format(pack_id="k2_math", subject="Math", grade_level="1", grade_band="K-2", pack_yaml="x: 1")
    assert "THE TEACHER'S TOPIC IS THE BOUNDARY OF THE SHEET" in text
    assert "`topic_scope` says what THIS sheet is about and is always the narrower of the two" in text


def test_brief_block_puts_the_topic_scope_first():
    scope = {"topic": "beginning sounds", "includes": ["the first sound of a spoken word"],
             "excludes": ["ending sounds", "middle vowel sounds"]}
    block = pd.format_brief_for_prompt({"_pack_id": "k2_ela", "content_scope": {"in_scope_domains": ["phonemic awareness"]},
                                        "topic_scope": scope})
    assert "TOPIC SCOPE (the teacher's Topic is the boundary of this sheet." in block
    assert block.index("TOPIC SCOPE (") < block.index("CONTENT SCOPE (")
    assert '"ending sounds"' in block and "inside the TOPIC SCOPE when one is given" in block
    for empty in ({}, {"topic": None, "includes": [], "excludes": []}, {"topic": "  "}):
        assert "TOPIC SCOPE (" not in pd.format_brief_for_prompt({"_pack_id": "k2_ela", "topic_scope": empty})


# ---------------------------------------------------------------------------
# 2. The writer puts the Topic over the brief
# ---------------------------------------------------------------------------
def _content_prompt(monkeypatch, work_order, curriculum_output):
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["system"] = system[-1]["text"] if isinstance(system, list) else system
        seen["user"] = user
        return '{"title": "Adding Within 20", "questions": []}'

    monkeypatch.setattr(crew, "_call_claude", _call)
    crew.run_content_agent(None, work_order, curriculum_output)
    return seen


def test_writer_is_told_the_topic_outranks_the_brief(monkeypatch):
    seen = _content_prompt(monkeypatch, dict(WO), MATCHED)
    assert "One thing outranks the brief: the teacher's TOPIC." in seen["system"]
    assert "Keep inside the TOPIC's own limits, read literally" in seen["user"]
    assert '"within 20" means no number above 20' in seen["user"]
    assert "The TOPIC outranks the standards" in seen["user"]           # the earlier rule still stands

    plain = _content_prompt(monkeypatch, {k: v for k, v in WO.items() if k != "topic"}, SELECTED)
    assert "outranks the brief" not in plain["system"] and "own limits" not in plain["user"]


# ---------------------------------------------------------------------------
# 3. The judge names what leaves the Topic, and a fixed rule catches a number range
# ---------------------------------------------------------------------------
def _q(n: int, text: str, answer: str) -> dict:
    return {"question_number": n, "question_text": text, "answer": answer}


INSIDE = [_q(1, "Maya has 8 stars. Jamal gives her 7 more. How many stars now?", "15"),
          _q(2, "9 + 6 = ?", "15 stars"), _q(3, "Is 7 + 8 = 16? Show how you know.", "No, 15")]
OUTSIDE = _q(8, "Nia has 3 tens and 4 ones. She adds 5 more ones. What is the sum?", "39")


def test_range_rule_reads_the_topics_own_numbers():
    found = crew._detect_topic_range_violations(WO, {"questions": INSIDE + [OUTSIDE, _q(9, "34 + 20 = ?", "54")]})
    assert found == ['Question 8: 39 is outside "within 20"', 'Question 9: 34, 54 is outside "within 20"']
    assert crew._detect_topic_range_violations(WO, {"questions": INSIDE}) == []
    quiet = [_q(1, "Add 0.5 and 0.25.", "0.75"), _q(2, "Who is 1st in line of 20?", "Maya"), _q(3, "School starts at 8:45. Add 10 minutes.", "8:55")]
    assert crew._detect_topic_range_violations(WO, {"questions": quiet}) == []      # decimals, ordinals and clock times are not sums
    assert crew._detect_topic_range_violations(dict(WO, topic="adding two-digit numbers"), {"questions": [OUTSIDE]}) == []
    assert crew._detect_topic_range_violations(dict(WO, subject="ELA"), {"questions": [OUTSIDE]}) == []
    assert crew._detect_topic_range_violations(dict(WO, topic="subtract within 100"), {"questions": [OUTSIDE]}) == []
    assert crew._detect_topic_range_violations(WO, {}) == [] and crew._detect_topic_range_violations(WO, {"questions": ["x"]}) == []


def _judge(monkeypatch, curriculum_output, content, verdict='{"approved": true, "score": 95, "checks": {}}'):
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["user"] = user
        return verdict

    monkeypatch.setattr(crew, "_call_claude", _call)
    return crew.run_qa_agent(None, dict(WO), curriculum_output, content, {}), seen["user"]


def test_judge_is_told_the_topics_limits(monkeypatch):
    _, matched = _judge(monkeypatch, MATCHED, {"questions": INSIDE})
    assert "The Topic's own limits count, read literally" in matched
    assert "leaving out a standard's other content never does" in matched
    _, none = _judge(monkeypatch, NONE, {"questions": INSIDE})
    assert "The Topic's own limits count" in none
    _, selected = _judge(monkeypatch, SELECTED, {"questions": INSIDE})
    assert "The Topic's own limits count" not in selected                # selected standards bind as before


def test_a_sheet_outside_the_range_is_sent_back_whatever_the_judge_says(monkeypatch):
    result, _ = _judge(monkeypatch, MATCHED, {"questions": INSIDE + [OUTSIDE]})
    assert result["approved"] is False and result["score"] == 50
    assert result["checks"]["topic_range"]["pass"] is False
    assert 'Outside the Topic: Question 8: 39 is outside "within 20"' in result["issues"]
    assert "stays inside the range" in result["revision_notes"] and "Question 8" in result["revision_notes"]

    clean, _ = _judge(monkeypatch, MATCHED, {"questions": INSIDE})
    assert clean["approved"] is True and clean["score"] == 95 and "topic_range" not in clean["checks"]
