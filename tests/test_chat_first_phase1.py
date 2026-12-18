"""Chat-first Phase 1 (docs/CHAT_FIRST_PLAN.md, Phase 1): refine = patch + re-render.

The API test uses a local PostgreSQL and Redis stack with scripted model responses.
Set LULIA_LIVE_CHAT_TESTS=1 locally with an Anthropic key to use the real model.

Run: docker compose exec api pytest tests/test_chat_first_phase1.py -v
"""
from __future__ import annotations

import copy
import json
import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES, modification_instructions

ASSIGNMENT_ID = "11111111-1111-1111-1111-111111111111"
TEACHER_ID = "22222222-2222-2222-2222-222222222222"


def _q(n, text, answer, difficulty, visual=None, code="4.NF.A.2"):
    q = {"question_number": n, "question_text": text, "answer": answer, "difficulty": difficulty,
         "standard_code": code, "explanation": f"because {answer}"}
    if visual:
        q["visual"] = visual
    return q


def _content(n=6):
    questions = [
        _q(1, "Compare 2/3 and 3/4. Which is greater?", "3/4", "easy",
           {"type": "fraction_bar", "bars": [{"numerator": 2, "denominator": 3, "label": "2/3"},
                                             {"numerator": 3, "denominator": 4, "label": "3/4"}]}),
        _q(2, "Which is closer to 1: 5/6 or 7/8?", "7/8", "medium"),
        _q(3, "Order 1/2, 3/8 and 5/8 from least to greatest.", "3/8, 1/2, 5/8", "medium"),
        _q(4, "Is 4/6 equivalent to 2/3? Explain.", "Yes", "easy", code="4.NF.A.1",
           visual={"type": "fraction_bar", "numerator": 4, "denominator": 6}),
        _q(5, "Maya ate 3/8 of a pizza and Leo ate 1/4. Who ate more?", "Maya", "hard"),
        _q(6, "Write a fraction between 1/3 and 1/2.", "5/12", "hard"),
        _q(7, "Compare 5/10 and 1/2.", "equal", "easy"),
        _q(8, "Which is greater: 2/5 or 2/7?", "2/5", "medium"),
        _q(9, "Shade 3/4 of the bar.", "3 of 4 parts shaded", "easy",
           {"type": "fraction_bar", "numerator": 3, "denominator": 4}),
        _q(10, "Is 7/8 greater than 1? Explain.", "No", "medium"),
    ][:n]
    return {
        "title": "Comparing Fractions",
        "instructions": "Use the fraction strips. Show your thinking.",
        "word_bank": ["numerator", "denominator"],
        "questions": questions,
        "scaffolds": {"worked_example": {"problem": "Compare 1/2 and 2/5", "steps": ["Same whole"], "answer": "1/2 > 2/5"}},
    }


def _rubric(content):
    items = []
    for q in content["questions"]:
        items.append({"question_number": q["question_number"], "correct_answer": q["answer"],
                      "acceptable_alternatives": [], "points": 2 if q["question_number"] == 1 else 1,
                      "scoring_notes": "show work" if q["question_number"] == 1 else ""})
    return crew._recompute_total_points({"answer_key": items, "grading_notes": "Full credit for a correct comparison."})


def _row(content=None, **over):
    content = content or _content()
    row = {
        "assignment_id": ASSIGNMENT_ID, "teacher_id": TEACHER_ID, "class_id": None, "plan_id": None,
        "work_order_id": "PG-1", "title": content["title"], "output_template_id": "worksheet",
        "output_format": "html", "design_theme": "retro_earth", "standards_ids": ["4.NF.A.2", "4.NF.A.1"],
        "answer_key": _rubric(content), "qa_report": {"score": 84, "approved": True}, "status": "complete",
        "content_json": content,
        "work_order": {"work_order_id": "PG-1", "topic": "comparing fractions", "grade_level": "4",
                       "subject": "Mathematics", "output_template_id": "worksheet", "question_count": len(content["questions"])},
        "pack_id": "g35_math", "version": 1, "class_subject": None, "class_grade": None,
    }
    row.update(over)
    return row


# ---------------------------------------------------------------------------
# Fakes: a recording connection and a scripted Claude
# ---------------------------------------------------------------------------
class _FakeCursor:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, params=None):
        self.sink.append((sql, params))

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConn:
    def __init__(self, sink):
        self.sink = sink

    def cursor(self, **_kw):
        return _FakeCursor(self.sink)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def _adapted(param):
    return getattr(param, "adapted", param)


class ScriptedClaude:
    """Edit calls (system is a list of blocks) pop from `edits`; key-check calls
    (system is a string) pop from `checks`. Every call is recorded."""

    def __init__(self, edits, checks=None):
        self.edits = [e if isinstance(e, str) else json.dumps(e) for e in edits]
        self.checks = [c if isinstance(c, str) else json.dumps(c) for c in (checks or [])]
        self.calls = []

    def __call__(self, client, model, system, user, max_tokens=4096, **kw):
        kind = "edit" if isinstance(system, list) else "check"
        self.calls.append({"kind": kind, "model": model, "system": system, "user": user})
        queue = self.edits if kind == "edit" else self.checks
        if not queue:
            raise AssertionError(f"no scripted {kind} response left")
        return queue.pop(0)

    def edit_calls(self):
        return [c for c in self.calls if c["kind"] == "edit"]

    def check_calls(self):
        return [c for c in self.calls if c["kind"] == "check"]


def _all_ok(questions):
    return {"results": [{"question_number": q["question_number"], "correct": True} for q in questions]}


@pytest.fixture
def stored(monkeypatch):
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    return sink


def _inserted(sink):
    """(sql, params, content, rubric, work_order) of the single INSERT."""
    inserts = [(s, p) for s, p in sink if "INSERT INTO assignments" in s]
    assert len(inserts) == 1, f"expected one INSERT, saw {len(inserts)}"
    sql, params = inserts[0]
    adapted = [_adapted(p) for p in params]
    content = next(p for p in adapted if isinstance(p, dict) and "questions" in p and "scaffolds" in p)
    rubric = next(p for p in adapted if isinstance(p, dict) and "answer_key" in p)
    work_order = next(p for p in adapted if isinstance(p, dict) and "work_order_id" in p)
    return sql, params, content, rubric, work_order


# ---------------------------------------------------------------------------
# 1. Intent and model choice are deterministic
# ---------------------------------------------------------------------------
def test_parse_intent_reads_named_questions():
    it = refiner.parse_intent("make 2 and 5 easier", "worksheet", 6)
    assert it.named_questions == [2, 5] and it.target_template is None and it.question_count is None
    assert not it.scope_all and not it.adds_questions
    assert refiner.parse_intent("reword questions 3-5 and #1", "worksheet", 10).named_questions == [1, 3, 4, 5]
    # "grade 4" and "8 questions" are not question numbers
    it = refiner.parse_intent("make it 8 questions for grade 4", "worksheet", 10)
    assert it.question_count == 8 and it.named_questions == []


def test_parse_intent_template_switch_and_count_rules():
    it = refiner.parse_intent("turn this into an exit ticket", "worksheet", 10)
    assert it.target_template == "exit_ticket" and it.question_count == 5 and it.switches_template
    it = refiner.parse_intent("make this a homework packet", "worksheet", 10)
    assert it.target_template == "homework_packet" and it.question_count == 20 and it.adds_questions
    # no switch verb: the teacher is just naming the sheet
    assert refiner.parse_intent("add two questions to the quiz", "worksheet", 10).target_template is None
    # same template is not a switch
    assert refiner.parse_intent("make this a worksheet", "worksheet", 10).target_template is None
    it = refiner.parse_intent("", "worksheet", 10, target_template="quiz_test")
    assert it.target_template == "quiz_test" and it.question_count is None
    with pytest.raises(ValueError):
        refiner.parse_intent("x", "worksheet", 10, target_template="poster")


def test_parse_intent_counts_profiles_and_scope():
    assert refiner.parse_intent("add 3 more questions", "worksheet", 10).question_count == 13
    assert refiner.parse_intent("add 3 more questions", "worksheet", 10).adds_questions
    assert refiner.parse_intent("I need an ELL version", "worksheet", 10).profile_id == "ell_beginner"
    assert refiner.parse_intent("make an IEP version", "worksheet", 10).profile_id == "iep_reading_reduced"
    assert refiner.parse_intent("spell it out", "worksheet", 10).profile_id is None
    assert refiner.parse_intent("translate everything to Spanish", "worksheet", 10).scope_all
    assert refiner.parse_intent("x", "worksheet", 10, question_count=4).question_count == 4


def test_choose_model_escalates_for_big_edits():
    content = _content(6)
    small = refiner.parse_intent("make 2 and 5 easier", "worksheet", 6)
    assert refiner.choose_model(small, content) == refiner.REFINE_MODEL
    assert refiner.choose_model(refiner.parse_intent("add 2 more questions", "worksheet", 6), content) == refiner.ESCALATION_MODEL
    assert refiner.choose_model(refiner.parse_intent("rewrite everything about pizza", "worksheet", 6), content) == refiner.ESCALATION_MODEL
    assert refiner.choose_model(refiner.parse_intent("make it 3 questions", "worksheet", 6), content) == refiner.ESCALATION_MODEL
    assert refiner.choose_model(refiner.parse_intent("make 1, 2 and 3 easier", "worksheet", 6), content) == refiner.ESCALATION_MODEL
    no_visuals = {"questions": [{k: v for k, v in q.items() if k != "visual"} for q in content["questions"]]}
    assert refiner.choose_model(refiner.parse_intent("add 2 more questions", "worksheet", 6), no_visuals) == refiner.REFINE_MODEL


def test_pack_constraints_come_from_the_pack():
    c = refiner.pack_constraints("4", "Mathematics")
    assert c["pack_id"] == "g35_math" and c["max_sentence_words"] == 16 and c["image_required"] is False
    assert isinstance(c["banned_terms"], list) and isinstance(c["hard_bans"], list)
    assert refiner.pack_constraints("1", "math")["image_required"] is True


# ---------------------------------------------------------------------------
# 2. "make 2 and 5 easier" changes exactly two items
# ---------------------------------------------------------------------------
def test_refine_changes_only_the_named_questions(stored, monkeypatch):
    content = _content(6)
    edited = copy.deepcopy(content)
    edited["questions"][1].update({"question_text": "Which is closer to 1: 1/2 or 3/4?", "answer": "3/4", "difficulty": "easy"})
    edited["questions"][4].update({"question_text": "Maya ate 1/2 of a pizza and Leo ate 1/4. Who ate more?", "answer": "Maya", "difficulty": "easy"})
    # What Haiku did in the live run: a stray empty key and a reworded explanation
    # on questions nobody asked about. Both must be dropped on the way to storage.
    edited["questions"][0]["solution_work"] = ""
    edited["questions"][2]["explanation"] = "Order by comparing to 1/2."
    fake = ScriptedClaude([edited], [_all_ok([edited["questions"][1], edited["questions"][4]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "make 2 and 5 easier", client=object())

    assert out["applied"] is True and out["version"] == 2 and out["source_assignment_id"] == ASSIGNMENT_ID
    assert out["changed_questions"] == [2, 5] and out["removed_questions"] == []
    assert out["model"] == refiner.REFINE_MODEL and "2, 5" in out["summary"]
    assert len(fake.edit_calls()) == 1 and len(fake.check_calls()) == 1
    # the key check saw only the two changed questions
    assert "1/2 or 3/4" in fake.check_calls()[0]["user"] and "Order 1/2" not in fake.check_calls()[0]["user"]
    # prompt shape: cached static schema block + rules, request and the current JSON
    sys_blocks = fake.edit_calls()[0]["system"]
    assert sys_blocks[0]["cache_control"] == {"type": "ephemeral"} and sys_blocks[0]["text"].startswith("OUTPUT FORMAT")
    assert "pack g35_math" in sys_blocks[1]["text"] and "Sentence ceiling" in sys_blocks[1]["text"]
    assert "TEACHER'S REQUEST:\nmake 2 and 5 easier" in fake.edit_calls()[0]["user"]

    sql, params, stored_content, rubric, work_order = _inserted(stored)
    assert "version, source_assignment_id" in sql
    assert params[-2] == 2 and params[-1] == ASSIGNMENT_ID
    # untouched questions are byte-identical to the original
    for i in (0, 2, 3, 5):
        assert json.dumps(stored_content["questions"][i], sort_keys=True) == json.dumps(content["questions"][i], sort_keys=True)
    assert stored_content["questions"][1]["answer"] == "3/4" and stored_content["scaffolds"] == content["scaffolds"]
    # answer key: changed items rewritten, the rest carried (q1 keeps its 2 points), total recomputed
    by_num = {it["question_number"]: it for it in rubric["answer_key"]}
    assert by_num[2]["correct_answer"] == "3/4" and by_num[5]["correct_answer"] == "Maya"
    assert by_num[1]["points"] == 2 and by_num[1]["scoring_notes"] == "show work" and by_num[3]["correct_answer"] == "3/8, 1/2, 5/8"
    assert rubric["total_points"] == 7 and rubric["grading_notes"].startswith("Full credit")
    assert work_order["work_order_id"].startswith("REFINE-11111111-") and work_order["refine_message"] == "make 2 and 5 easier"
    assert work_order["source_assignment_id"] == ASSIGNMENT_ID and work_order["topic"] == "comparing fractions"
    assert "python" in [_adapted(p) for p in params] and "g35_math" in [_adapted(p) for p in params]
    assert "<svg" in out["student_html"] and "Answer Key" in out["answer_key_html"] and "3/4" in out["answer_key_html"]


def test_support_reduction_keeps_retained_ids_through_review_and_key(stored, monkeypatch):
    from types import SimpleNamespace
    from src.lms_agents.tools import accommodation_engine

    source = _row(_content(4))
    original = source["content_json"]
    for n, q in enumerate(original["questions"], 1):
        q.update(points=n, skill=f"skill {n}")
        source["answer_key"]["answer_key"][n - 1]["points"] = n
    source["answer_key"]["total_points"] = 10
    adapted = copy.deepcopy(original)
    adapted["questions"] = adapted["questions"][1::2]
    adapted["questions"][0].update(question_text="Which is nearer to one, 5/6 or 7/8?", points=1,
                                   standard_code="4.NF.A.1", skill="wrong")
    fake = ScriptedClaude([adapted], [_all_ok(adapted["questions"][:1])])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    monkeypatch.setattr(accommodation_engine, "get_profile", lambda *_: {
        "modifications": {"reduce_questions_pct": 50, "simplify_language": True}})
    reviewed = []

    def check(**kwargs):
        reviewed.extend(json.loads(kwargs["messages"][0]["content"])["adapted"]["questions"])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(
            {"supports_ok": True, "verified_numbers": [2, 4]}))])

    client = SimpleNamespace(messages=SimpleNamespace(create=check))
    out = refiner.refine_assignment(source, TEACHER_ID, "Apply supports", profile_id="support", client=client)
    assert out["applied"] and out["changed_questions"] == [2] and out["removed_questions"] == [1, 3]
    _, _, saved, rubric, _ = _inserted(stored)
    assert reviewed == saved["questions"]
    assert [(q["question_number"], q["skill"], q["standard_code"], q["points"]) for q in reviewed] == [
        (2, "skill 2", "4.NF.A.2", 2), (4, "skill 4", "4.NF.A.1", 4)]
    assert [(q["question_number"], q["points"]) for q in rubric["answer_key"]] == [(2, 2), (4, 4)]
    assert rubric["total_points"] == 6
    assert saved["questions"][1]["visual"] == original["questions"][3]["visual"]


def test_support_uses_source_number_for_matching_stems_and_reduced_choices():
    old = _content(3)
    old["questions"][0]["options"] = ["3/4", "2/3", "1/2"]
    old["questions"][2] = dict(old["questions"][0], question_number=3, skill="different skill")
    old["questions"][1]["options"] = ["5/6", "7/8", "1/2"]
    new = {"questions": [old["questions"][0], dict(old["questions"][1], options=["5/6", "7/8"])]}
    intent = refiner.parse_intent("Apply supports", "worksheet", 3, profile_id="support")
    saved, diff, errors = refiner.normalize_and_check(old, new, intent)
    assert not errors and diff.changed == [2] and diff.removed == [3]
    assert saved["questions"] == new["questions"]
    key = refiner.rebuild_rubric(_rubric(old), old, saved, diff, preserve_numbers=True)
    assert key["answer_key"][0]["points"] == 2 and key["answer_key"][0]["scoring_notes"] == "show work"


@pytest.mark.parametrize("numbers", [(1, 2), (2, 2), (None, 4)])
def test_support_reduction_rejects_renumbered_or_ambiguous_questions(numbers):
    old = _content(4)
    new = {"questions": [dict(q, question_number=n) for q, n in zip(old["questions"][1::2], numbers)]}
    intent = refiner.parse_intent("Apply supports", "worksheet", 4, profile_id="support")
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert errors and "number" in str(errors)


def test_refine_rejects_changes_to_questions_the_teacher_did_not_name(stored, monkeypatch):
    content = _content(6)
    sloppy = copy.deepcopy(content)
    sloppy["questions"][1]["question_text"] = "Which is closer to 1: 1/2 or 3/4?"
    sloppy["questions"][2]["question_text"] = "Order these: 3/8, 1/2, 5/8."   # not asked for
    fixed = copy.deepcopy(content)
    fixed["questions"][1]["question_text"] = "Which is closer to 1: 1/2 or 3/4?"
    fake = ScriptedClaude([sloppy, fixed], [_all_ok([fixed["questions"][1]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "reword question 2", client=object())

    assert out["applied"] is True and out["changed_questions"] == [2]
    assert len(fake.edit_calls()) == 2
    retry = fake.edit_calls()[1]
    assert retry["model"] == refiner.ESCALATION_MODEL
    assert "PREVIOUS ATTEMPT FAILED" in retry["user"] and "questions 3 changed but the request only named 2" in retry["user"]


# ---------------------------------------------------------------------------
# 3. Template switch: worksheet -> exit ticket yields 5 items
# ---------------------------------------------------------------------------
def test_template_switch_to_exit_ticket_trims_to_five(stored, monkeypatch):
    content = _content(10)
    trimmed = copy.deepcopy(content)
    trimmed["title"] = "Comparing Fractions Exit Ticket"
    trimmed["questions"] = trimmed["questions"][:5]
    fake = ScriptedClaude([trimmed])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "exit ticket version", client=object())

    assert out["applied"] and out["template"] == "exit_ticket" and out["question_count"] == 5
    assert out["changed_questions"] == [] and out["removed_questions"] == [6, 7, 8, 9, 10]
    assert fake.check_calls() == []          # nothing changed, nothing to check
    assert "TEMPLATE SWITCH" in fake.edit_calls()[0]["user"] and "exactly 5 questions" in fake.edit_calls()[0]["user"]
    assert "Exit Ticket with 5 questions" in out["summary"]
    assert "half-page" in out["student_html"]
    sql, params, stored_content, rubric, work_order = _inserted(stored)
    assert "exit_ticket" in [_adapted(p) for p in params] and work_order["output_template_id"] == "exit_ticket"
    assert [it["question_number"] for it in rubric["answer_key"]] == [1, 2, 3, 4, 5] and rubric["total_points"] == 6


def test_template_switch_to_packet_extends(stored, monkeypatch):
    content = _content(6)
    bigger = copy.deepcopy(content)
    for n in range(7, 21):
        bigger["questions"].append(_q(n, f"Compare {n}/20 and 1/2.", "less than 1/2" if n < 10 else "greater than 1/2", "medium"))
    fake = ScriptedClaude([bigger], [_all_ok(bigger["questions"][6:])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "", target_template="homework_packet", client=object())

    assert out["applied"] and out["template"] == "homework_packet" and out["question_count"] == 20
    assert out["changed_questions"] == list(range(7, 21)) and out["model"] == refiner.ESCALATION_MODEL
    assert "Friday Review" in out["student_html"] and "Parent/Guardian Signature" in out["student_html"]
    assert "add 14 new ones" in fake.edit_calls()[0]["user"]


# ---------------------------------------------------------------------------
# 4. A wrong changed answer is caught; the sheet stays as it was
# ---------------------------------------------------------------------------
def test_missing_verdict_retries_then_leaves_version_and_key_untouched(stored, monkeypatch):
    content = _content(6)
    edited = copy.deepcopy(content)
    edited["questions"][1].update({"question_text": "Which is greater, 1/2 or 3/4?", "answer": "3/4"})
    fake = ScriptedClaude([edited, edited], ["", {"results": []}])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    out = refiner.refine_assignment(_row(content), TEACHER_ID, "make question 2 easier", client=object())
    assert not out["applied"] and out["version"] == 1 and out["assignment_id"] == ASSIGNMENT_ID
    assert len(fake.check_calls()) == 2 and "key check" in out["note"]
    assert not [sql for sql, _ in stored if "INSERT" in sql]


@pytest.mark.parametrize("reply", [
    "no answer", {}, {"results": {}}, {"results": [None]},
    '{"results":[{"question_number":1,"correct":true}]',
    '{"results":[{"question_number":1,"correct":false,"correct":true}]}',
    '{"results":[],"results":[{"question_number":1,"correct":true}]}',
    {"results": [{"correct": True}]},
    {"results": [{"question_number": 1}]},
    {"results": [{"question_number": 1, "correct": "true"}]},
    {"results": [{"question_number": 1, "correct": 1}]},
    {"results": [{"question_number": 1, "correct": True}] * 2},
    {"results": [{"question_number": 1, "correct": True}, {"question_number": 1, "correct": False}]},
    {"results": [{"question_number": 1, "correct": True}, {"question_number": 9, "correct": True}]},
    *[{"results": [{"question_number": number, "correct": True}]} for number in (True, 1.0, "1", 0, -1, 2, [])],
])
def test_plain_verdict_requires_one_boolean_for_each_integer_question_id(monkeypatch, reply):
    monkeypatch.setattr(refiner, "_call_claude", ScriptedClaude([], [reply]))
    result = refiner.check_changed_answers(object(), _content(1)["questions"], "4", "Math")
    assert not result["ok"] and result["problems"] and result["checked"] == 0 and result["incomplete"]


def test_plain_verdict_reports_only_received_checks_and_sends_scoring_details(monkeypatch):
    questions = [_content(4)["questions"][i] for i in (1, 3)]
    questions[0].update(options=["A", "B", "C"], criteria=[{"points": 2, "description": "Explain"}], points=2)
    fake = ScriptedClaude([], [_all_ok(questions[1:]), _all_ok(questions[::-1])])
    monkeypatch.setattr(refiner, "_call_claude", fake)
    missing = refiner.check_changed_answers(object(), questions, "4", "Math")
    assert not missing["ok"] and missing["checked"] == 1 and missing["incomplete"]
    assert [p["question_number"] for p in missing["problems"]] == [2]
    payload, _ = json.JSONDecoder().raw_decode(fake.check_calls()[0]["user"].split("QUESTIONS:\n", 1)[1])
    for key in ("options", "criteria", "points"):
        assert payload[0][key] == questions[0][key]
    complete = refiner.check_changed_answers(object(), questions, "4", "Math")
    assert complete == {"ok": True, "checked": 2, "problems": []}
    assert refiner.check_changed_answers(object(), [], "4", "Math") == {"ok": True, "checked": 0, "problems": []}
    assert len(fake.check_calls()) == 2


def test_wrong_changed_answer_is_caught_and_nothing_is_stored(stored, monkeypatch):
    content = _content(6)
    edited = copy.deepcopy(content)
    edited["questions"][1].update({"question_text": "Which is closer to 1: 1/2 or 3/4?", "answer": "1/2"})
    bad = {"results": [{"question_number": 2, "correct": False, "correct_answer": "3/4", "note": "3/4 is 1/4 from 1; 1/2 is 1/2 away"}]}
    fake = ScriptedClaude([edited, edited], [bad, bad])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "make question 2 easier", client=object())

    assert out["applied"] is False and out["version"] == 1 and out["assignment_id"] == ASSIGNMENT_ID
    assert "unchanged" in out["note"] and "key check" in out["note"]
    assert len(fake.edit_calls()) == 2 and len(fake.check_calls()) == 2
    assert "failed the key check" in fake.edit_calls()[1]["user"] and "'3/4'" in fake.edit_calls()[1]["user"]
    assert not [s for s, _ in stored if "INSERT" in s]


def test_post_checks_catch_bad_visuals_and_bracket_text_then_retry(stored, monkeypatch):
    content = _content(6)
    bad = copy.deepcopy(content)
    bad["questions"][1].update({"question_text": "Look at the picture [Image: two pies]. Which is bigger?",
                                "visual": {"type": "pie_chart", "value": 1}})
    good = copy.deepcopy(content)
    good["questions"][1].update({"question_text": "Which pie shows more: 1/2 or 1/4?", "answer": "1/2",
                                 "visual": {"type": "fraction_circle", "circles": [{"numerator": 1, "denominator": 2}, {"numerator": 1, "denominator": 4}]}})
    fake = ScriptedClaude([bad, good], [_all_ok([good["questions"][1]])])
    monkeypatch.setattr(refiner, "_call_claude", fake)

    out = refiner.refine_assignment(_row(content), TEACHER_ID, "give question 2 a picture", client=object())

    assert out["applied"] and out["changed_questions"] == [2]
    retry = fake.edit_calls()[1]["user"]
    assert "unknown visual type 'pie_chart'" in retry and "bracketed image text is not allowed" in retry
    assert len(fake.check_calls()) == 1   # the bad attempt never reached the key check


# ---------------------------------------------------------------------------
# 5. Deterministic pieces on their own
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["tutorial", "reading", "questions_only"])
def test_editing_one_question_keeps_the_selected_introduction(mode):
    old = {**_content(4), "student_support": mode}
    if mode != "questions_only":
        old["student_intro"] = "Look for three equal groups."
    candidate = copy.deepcopy(old)
    candidate["student_intro"] = "A different explanation."
    candidate.pop("student_support")
    candidate["scaffolds"] = {"worked_example": {"problem": "An unwanted extra example."}}
    intent = refiner.parse_intent("reword question 1", "worksheet", 4)
    fixed, _, errors = refiner.normalize_and_check(old, candidate, intent, work_order={"student_support": mode})
    assert errors == []
    assert fixed["student_support"] == mode and fixed.get("student_intro") == old.get("student_intro")
    assert "worked_example" not in fixed["scaffolds"]


def test_normalize_fixes_numbering_and_enforces_count():
    old = _content(4)
    new = copy.deepcopy(old)
    new["questions"] = [new["questions"][0], new["questions"][1], new["questions"][3]]
    new["questions"][2]["question_number"] = 4
    new["questions"][1]["difficulty"] = "Medium"
    intent = refiner.parse_intent("remove question 3", "worksheet", 4)
    fixed, diff, errors = refiner.normalize_and_check(old, new, intent)
    assert errors == []
    assert [q["question_number"] for q in fixed["questions"]] == [1, 2, 3]
    assert fixed["questions"][1]["difficulty"] == "medium"
    assert diff.removed == [3] and diff.changed == [] and diff.added == [] and diff.unchanged == 3

    intent = refiner.parse_intent("make it 4 questions", "worksheet", 4)
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert any("question_count must be 4, got 3" in e for e in errors)

    _, _, errors = refiner.normalize_and_check(old, "not json", intent)
    assert errors == ["the response was not a JSON object"]
    _, _, errors = refiner.normalize_and_check(old, {"questions": []}, intent)
    assert errors and "non-empty" in errors[0]


def test_normalize_flags_missing_answers_and_implied_visuals():
    old = _content(3)
    new = copy.deepcopy(old)
    new["questions"][0]["answer"] = ""
    new["questions"][2].update({"question_text": "Look at the fraction model below. Which is greater?"})
    new["questions"][2].pop("visual", None)
    _, _, errors = refiner.normalize_and_check(old, new, refiner.parse_intent("fix 1 and 3", "worksheet", 3))
    assert any("question 1 has no answer" in e for e in errors)
    assert any("Question 3 references" in e and "has no visual" in e for e in errors)


def test_diff_matches_by_content_not_position():
    old = _content(5)["questions"]
    new = copy.deepcopy(old)
    del new[2]
    for i, q in enumerate(new):
        q["question_number"] = i + 1
    d = refiner.diff_questions(old, new)
    assert d.removed == [3] and d.changed == [] and d.added == [] and d.unchanged == 4
    new.append(_q(5, "New one", "x", "easy"))
    d = refiner.diff_questions(old, new)
    assert d.added == [5] and d.touched == [5]


def test_rebuild_rubric_carries_points_and_drops_removed():
    old = _content(4)
    rubric = _rubric(old)
    new = copy.deepcopy(old)
    del new["questions"][1]                      # remove q2
    new["questions"][0]["answer"] = "3/4 is greater"   # change q1
    for i, q in enumerate(new["questions"]):
        q["question_number"] = i + 1
    diff = refiner.diff_questions(old["questions"], new["questions"])
    assert diff.changed == [1] and diff.removed == [2]
    out = refiner.rebuild_rubric(rubric, old, new, diff)
    assert [it["question_number"] for it in out["answer_key"]] == [1, 2, 3]
    assert out["answer_key"][0]["correct_answer"] == "3/4 is greater" and out["answer_key"][0]["points"] == 2
    assert out["answer_key"][1]["correct_answer"] == "3/8, 1/2, 5/8"   # old q3, renumbered
    assert out["total_points"] == 4 and out["grading_notes"].startswith("Full credit")


def test_refine_unavailable_without_stored_content():
    with pytest.raises(refiner.RefineUnavailable, match="Regenerate"):
        refiner.refine_assignment(_row(content_json=None), TEACHER_ID, "easier", client=object())
    with pytest.raises(refiner.RefineUnavailable, match="completed"):
        refiner.refine_assignment(_row(status="generating"), TEACHER_ID, "easier", client=object())
    with pytest.raises(ValueError):
        refiner.refine_assignment(_row(), TEACHER_ID, "   ", client=object())


def test_modification_instructions_use_structured_visuals_for_refine():
    legacy = modification_instructions(DEFAULT_PROFILES["ell_beginner"], "4")
    structured = modification_instructions(DEFAULT_PROFILES["ell_beginner"], "4", structured_visuals=True)
    assert any("[DRAWING]" in line for line in legacy)
    assert not any("[DRAWING]" in line for line in structured) and any("`visual`" in line for line in structured)
    assert any("grade 2" in line for line in structured)      # 4 - 2
    assert modification_instructions({"modifications": {}}) == []
    assert any("one action" in line for line in modification_instructions(DEFAULT_PROFILES["ell_beginner"], "1"))


def test_render_python_view_folds_the_key_without_mutating_content():
    content = _content(3)
    rubric = _rubric(content)
    rubric["answer_key"][0]["correct_answer"] = "3/4 is greater"
    key = crew.render_python_view("worksheet", content, rubric, "retro_earth", answer_key=True)
    assert 'aria-label="3 over 4"' in key and "</span> is greater</span>" in key and "2 pts" in key
    assert content["questions"][0]["answer"] == "3/4" and "points" not in content["questions"][0]
    student = crew.render_python_view("worksheet", content, rubric, "retro_earth", answer_key=False)
    assert "</span> is greater</span>" not in student and 'class="qnum"' in student


def test_store_assignment_insert_carries_version_and_source(monkeypatch):
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    crew._store_assignment(
        {"teacher_id": TEACHER_ID, "work_order_id": "REFINE-x", "output_template_id": "worksheet"},
        _content(2), {"answer_key": []}, {}, {"student_html": "s", "answer_key_html": "k", "renderer": "python"},
        version=3, source_assignment_id=ASSIGNMENT_ID, pack_id="g35_math",
    )
    sql, params = sink[-1]
    assert "version, source_assignment_id" in sql and params[-2] == 3 and params[-1] == ASSIGNMENT_ID
    assert "g35_math" in [_adapted(p) for p in params]
    # defaults: version 1, no source, pack from the brief
    crew._store_assignment(
        {"teacher_id": TEACHER_ID, "work_order_id": "PG"}, _content(2), {"answer_key": []}, {},
        {"student_html": "s", "answer_key_html": "k"}, pedagogy_brief={"_pack_id": "k2_math"},
    )
    sql, params = sink[-1]
    assert params[-2] == 1 and params[-1] is None and "k2_math" in [_adapted(p) for p in params]


# ---------------------------------------------------------------------------
# 6. Integration: two authenticated teachers, one private worksheet
# ---------------------------------------------------------------------------
def test_refine_round_trips_through_the_api(monkeypatch):
    from contextlib import closing

    from src.lms_agents.tools.db import get_connection, teacher_scope
    from src.lms_agents.tools.template_renderer import render_template
    from tests.chat_ci_support import chat_teachers, live_chat_enabled

    content = _content(6)
    live = live_chat_enabled()
    if not live:
        monkeypatch.setenv("CREDITS_ENFORCED", "1")
        edited = copy.deepcopy(content)
        question = edited["questions"][1]
        question.update(question_text="Which is closer to 1: 1/2 or 3/4?", answer="3/4",
                        explanation="3/4 is only 1/4 from 1.", difficulty="easy")
        fake = ScriptedClaude([edited], [_all_ok([question])])
        monkeypatch.setattr(crew, "_get_client", lambda: object())
        monkeypatch.setattr(refiner, "_call_claude", fake)

    with chat_teachers(monkeypatch) as (owner, other):
        owner_id = owner.get("/api/v1/auth/me").json()["teacher_id"]
        if not live:
            other_id = other.get("/api/v1/auth/me").json()["teacher_id"]
            assert owner_id != other_id
            for teacher_id, balance in ((owner_id, 9), (other_id, 3)):
                with teacher_scope(teacher_id), closing(get_connection()) as conn, conn, conn.cursor() as cur:
                    cur.execute("UPDATE teachers SET credit_balance=%s WHERE teacher_id=%s", (balance, teacher_id))
                    assert cur.rowcount == 1
        with teacher_scope(owner_id):
            aid = crew._store_assignment(
                {"teacher_id": owner_id, "work_order_id": f"T-{uuid.uuid4().hex[:6]}", "topic": "comparing fractions",
                 "output_template_id": "worksheet", "standards_ids": ["4.NF.A.2"], "grade_level": "4", "subject": "Mathematics"},
                content, _rubric(content), {"score": 90, "approved": True},
                {"student_html": render_template("worksheet", content),
                 "answer_key_html": render_template("worksheet", content, answer_key=True), "renderer": "python"},
                pedagogy_brief={"_pack_id": "g35_math"},
            )
        source = f"/api/v1/assignments/{aid}"
        request = {"message": "make question 2 easier"}
        assert other.get(source).status_code == 404
        assert other.post(source + "/refine", json=request).status_code == 404
        if not live:
            assert not fake.calls
            for client in (owner, other):
                assert client.get("/api/v1/billing/transactions").json()["transactions"] == []

        response = owner.post(source + "/refine", json=request)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["applied"] is True, body
        assert body["version"] == 2 and body["source_assignment_id"] == aid and 2 in body["changed_questions"]
        revised = f"/api/v1/assignments/{body['assignment_id']}"
        assert revised != source and other.get(revised).status_code == 404
        got = owner.get(revised).json()
        assert got["teacher_id"] == owner_id and got["version"] == 2
        assert got["source_assignment_id"] == aid and got["status"] == "complete"
        assert got["content_json"]["questions"][0] == content["questions"][0]
        if not live:
            assert len(fake.edit_calls()) == len(fake.check_calls()) == 1
            assert got["content_json"]["questions"][1]["question_text"] == question["question_text"]
            assert got["answer_key"]["answer_key"][1]["correct_answer"] == question["answer"]
            charge, = owner.get("/api/v1/billing/transactions").json()["transactions"]
            assert charge["type"] == "generation_charge" and charge["amount"] == -1
            assert owner.get("/api/v1/billing/me").json()["credits_remaining"] == 8
            assert other.get("/api/v1/billing/me").json()["credits_remaining"] == 3
            assert other.get("/api/v1/billing/transactions").json()["transactions"] == []
        assert "look-workbook" in got["student_html"]
        assert got["student_html"] == crew.render_python_view(
            "worksheet", got["content_json"], got["answer_key"], got["design_theme"], False, got["work_order"],
        )
        original = owner.get(source).json()
        assert original["version"] == 1 and original["content_json"] == content
