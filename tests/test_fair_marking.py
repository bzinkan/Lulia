"""The same answer gets the same mark (Phase 130).

Brian's first real stack, graded twice, gave the same kind of answer 0, half and full on the questions that
asked for an explanation or two ways, and moved 10 of 200 marks between the two runs: every copy was judged
alone, working was judged instead of the answer it came to, and a two-part question got one verdict. The
answers below are written the way his students wrote them.

Run: docker compose exec api pytest tests/test_fair_marking.py -v
"""
from __future__ import annotations

import json
import uuid

import pytest

from src.lms_agents.crews import grading_crew
from src.lms_agents.tools import answer_matcher as judge
from src.lms_agents.tools.answer_rules import answers_in, final_number, parse_number, score_answer, second_ask

EZRA = "Ezra says 3/8 + 2/8 = 5/16. Correct the sum and explain Ezra's mistake."
TWO_WAYS = "Find 10/12 - 4/12 - 3/12. Show two ways to get the answer."
GARDEN = "Priya plants 2/10 of a garden, then 4/10 more. She replants 3/10 of that area. How much stays planted?"


def _score(text, key, read, alternatives=(), confidence=None, **question):
    return score_answer({"question_text": text, **question},
                        {"correct_answer": key, "acceptable_alternatives": list(alternatives)}, read, confidence)


# ---------------------------------------------------------------------------
# 1. Working is read for the answer it comes to
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("read", [
    "2/8 + 3/8 = 5/8", "2 + 3 = 5. the denominator does not change! 5/8", "2/8 + 3/8 = 5/8 does not change",
    "2/8 + 3/8 = 5/8; 5/8", "if the bottoms are the same then don't change it. 5/8",
])
def test_the_answer_at_the_end_of_the_working_is_marked(read):
    out = _score("Find 2/8 + 3/8.", "5/8", read)
    assert (out["share"], out["decided_by"], out["needs_review"]) == (1.0, "rules", False)
    assert "final answer" in out["reason"]


def test_numerators_on_the_way_are_working_and_an_equal_answer_twice_is_one_answer():
    assert _score("Find 7/10 - 4/10.", "3/10", "7 - 4 = 3; 3/10")["share"] == 1.0
    assert _score("Find 1/6 + 2/6.", "3/6", "3/6 = 1/2", ["1/2"])["share"] == 1.0
    assert _score("Maya read 3/12 and 5/12. How much in all?", "8/12 of the book", "3/12 + 5/12 = 8/12 = 2/3",
                  ["8/12", "2/3"])["needs_review"] is False


@pytest.mark.parametrize("read", [
    "2/10 + 4/10 + 3/10 = 9/10",            # a wrong answer stays for the judge, never a silent 0 from working
    "4 + 3 = 7; 7/9",                       # two answers that disagree
    "3/12 + 5/12",                          # working that never comes to an answer
    "2/8 + 3/8 = He add",                   # an equation left open
])
def test_working_that_does_not_come_to_the_key_is_not_settled_by_rule(read):
    assert _score("Find it.", "3/10" if "10" in read else "3/9", read)["share"] is None


def test_working_for_another_question_is_not_marked_right():
    out = _score(GARDEN, "3/10", "10/12 - 4/12 - 3/12 = 3/10")         # Q10's working, copied under Q9
    assert out["share"] is None
    assert _score(GARDEN, "3/10", "2/10 + 4/10 = 6/10 - 5/10 = 3/10")["share"] == 1.0


def test_a_sign_with_nothing_after_it_is_flagged():
    out = _score(GARDEN, "3/10", "3/10 +")
    assert out["share"] == 1.0 and out["needs_review"] and "more after it" in out["reason"]


def test_a_circled_letter_is_the_answer_whatever_the_working_says():
    stem = "Circle the answer to 8/12 - 3/12: A. 5/12 B. 5/9 C. 11/12."
    assert _score(stem, "A. 5/12", "A; 8/12 - 3/12 = 5")["share"] == 1.0
    assert _score(stem, "A. 5/12", "B, 5/9")["share"] == 0.0


def test_answers_in_and_final_number():
    assert [str(n.value) for n in answers_in("3/12 + 5/12 = 8/12 = 2/3")[0]] == ["2/3"]
    assert answers_in("3/10 + 4/10")[0] == [] and answers_in("2/8 + 3/8 = He add")[1] is True
    key = parse_number("3/9")
    assert final_number("3/9; 7/9", key) is None and final_number("The missing fraction is 3/9", key).value == key.value


# ---------------------------------------------------------------------------
# 2. A question that asks for two things
# ---------------------------------------------------------------------------
def test_which_questions_ask_for_two_things():
    assert second_ask(EZRA, "5/8. Ezra added the denominators.") == "explain"
    assert second_ask(TWO_WAYS, "3/12. Way 1: ... Way 2: ...") == "ways"
    assert second_ask("Find 3/4 + 1/4. Explain your thinking.", "1") == "explain"
    assert second_ask("Why do plants need light?", "To make food by photosynthesis.") is None    # one thing: the reason
    assert second_ask("Is 3/4 bigger than 2/3? Explain.", "Yes, because 9/12 > 8/12.") == "explain"
    assert second_ask("Find 3/4 + 1/4.", "1") is None


def test_the_right_value_alone_is_half_and_flagged_with_no_model():
    for read in ("1/4", "3/12 = 1/4"):
        out = _score(TWO_WAYS, "3/12. Way 1: subtract in order. Way 2: add 4/12 and 3/12 first.", read, ["1/4"])
        assert (out["share"], out["decided_by"], out["needs_review"]) == (0.5, "rules", True)
        assert "more than one way" in out["reason"]
    wrong = _score(TWO_WAYS, "3/12. Way 1 ...", "3/10")
    assert (wrong["share"], wrong["needs_review"]) == (0.0, True)


def test_the_rest_goes_to_the_judge_with_what_code_knows():
    out = _score(EZRA, "5/8. Ezra added the denominators.", "He add the denominator when he should not.")
    assert out["share"] is None and out["asks"] == "explain" and out["value"] is False
    out = _score(EZRA, "5/8. Ezra added the denominators.", "3/8 + 2/8 = 5/8. he added the Demoniator")
    assert out["value"] is True
    tried = _score(TWO_WAYS, "3/12. Way 1 ...", "10/12 - 4/12 - 3/12 = 3/10. 10/12 - 4/12 = 6/12 - 3/12 = 3/12 = 1/4",
                   ["1/4"])
    assert tried["value"] is True                                   # the answer the child came to in the end


# ---------------------------------------------------------------------------
# 3. A class's answers are judged together
# ---------------------------------------------------------------------------
class _Client:
    def __init__(self, replies, seen):
        self.messages, self.replies, self.seen = self, replies, seen

    def create(self, **kwargs):
        sent = json.loads(kwargs["messages"][0]["content"])
        self.seen.append(sent)
        reply = self.replies(sent) if callable(self.replies) else self.replies.pop(0)
        return type("R", (), {"content": [type("B", (), {"type": "text", "text": json.dumps(reply)})()]})()


def _judge(monkeypatch, replies):
    seen: list = []
    monkeypatch.setattr(judge, "llm_api_key", lambda *a: "k")
    monkeypatch.setattr(judge, "get_client", lambda **k: _Client(replies, seen))
    return seen


def _item(key, n, answer, asks=None, value=None, label=None):
    return {"key": key, "n": n, "question": EZRA if asks else "What melts ice?", "key_answer": "5/8. He added the bottoms."
            if asks else "heat", "points": 1, "student_answer": answer, "asks": asks, "value": value, "label": label}


def test_the_same_answer_is_judged_once_and_gets_the_same_mark(monkeypatch):
    def reply(sent):
        q = sent["questions"][0]
        return {"rules": {str(q["q"]): "Names heat."},
                "results": [{"q": q["q"], "id": a["id"], "verdict": "full" if "heat" in a["answer"] else "none",
                             "reason": "r", "sure": True} for a in q["answers"]]}

    seen = _judge(monkeypatch, reply)
    items = [_item(("s1", 4), 4, "The heat."), _item(("s2", 4), 4, "the heat"), _item(("s3", 4), 4, "Cold"),
             _item(("s4", 4), 4, "the  HEAT.")]
    out = judge.judge_class(items)
    assert len(seen) == 1 and len(seen[0]["questions"][0]["answers"]) == 2
    assert [out[i["key"]]["share"] for i in items] == [1.0, 1.0, 0.0, 1.0]


def test_two_parts_are_marked_by_code_from_two_answers(monkeypatch):
    def reply(sent):
        q = sent["questions"][0]
        assert q["asks_for"] == judge.MORE_ASKED["explain"]
        assert [a.get("value") for a in q["answers"]] == ["no", "yes", None]
        return {"results": [{"q": q["q"], "id": "a", "value": "yes", "more": "yes", "reason": "x", "sure": True},
                            {"q": q["q"], "id": "b", "value": "yes", "more": "no", "reason": "y", "sure": True},
                            {"q": q["q"], "id": "c", "value": "no", "more": "unsure", "reason": "z", "sure": True}]}

    _judge(monkeypatch, reply)
    items = [_item(("s1", 8), 8, "He added the denominator.", "explain", False),
             _item(("s2", 8), 8, "3/8 + 2/8 = 5/8", "explain", True),
             _item(("s3", 8), 8, "ezra was wrong", "explain", None)]
    out = judge.judge_class(items)
    # code's value wins over the model's; "unsure" is never counted and never sure
    assert [(out[i["key"]]["share"], out[i["key"]]["sure"]) for i in items] == [(0.5, True), (0.5, True), (0.0, False)]


def test_a_long_question_is_split_and_the_rule_carries_over(monkeypatch):
    def reply(sent):
        q = sent["questions"][0]
        return {"rules": {str(q["q"]): "Names heat."},
                "results": [{"q": q["q"], "id": a["id"], "verdict": "full", "reason": "", "sure": True} for a in q["answers"]]}

    seen = _judge(monkeypatch, reply)
    items = [_item((f"s{i}", 4), 4, f"heat number {i}") for i in range(30)]
    assert len(judge.judge_class(items)) == 30
    assert [len(c["questions"][0]["answers"]) for c in seen] == [24, 6]
    assert "rule" not in seen[0]["questions"][0] and seen[1]["questions"][0]["rule"] == "Names heat."


def test_answers_a_reply_left_out_are_asked_again(monkeypatch):
    replies = [{"results": []},                                                  # a broken reply
               {"results": [{"q": 4, "id": "a", "verdict": "full", "reason": "", "sure": True},
                            {"q": 4, "id": "b", "verdict": "none", "reason": "", "sure": True}]}]
    seen = _judge(monkeypatch, replies)
    out = judge.judge_class([_item(("s1", 4), 4, "heat"), _item(("s2", 4), 4, "ice")])
    assert len(seen) == 2 and {k: v["share"] for k, v in out.items()} == {("s1", 4): 1.0, ("s2", 4): 0.0}


def test_names_are_taken_out_and_the_teachers_marks_are_the_standard(monkeypatch):
    seen = _judge(monkeypatch, lambda sent: {"results": []})
    judge.judge_class([_item(("s1", 4), 4, "Maya says heat", label="Maya R.  (#4)")],
                      before={4: [{"answer": "Ben thinks the heat", "mark": 1.0, "label": "Ben O.  (#2)"}]})
    sent = json.dumps(seen[0]).lower()
    assert "maya" not in sent and "ben" not in sent
    assert seen[0]["questions"][0]["teacher_marked"] == [{"answer": "[name] thinks the heat", "mark": 1.0}]


def test_a_copy_alone_still_works_the_old_way(monkeypatch):
    _judge(monkeypatch, [{"results": [{"n": 2, "verdict": "full", "reason": "ok", "sure": True},
                                      {"n": 3, "verdict": "partial", "reason": "half", "sure": False}]}])
    out = judge.judge_answers([{"n": 2, "student_answer": "x"}, {"n": 3, "student_answer": "y"}])
    assert out == {2: {"share": 1.0, "reason": "ok", "sure": True}, 3: {"share": 0.5, "reason": "half", "sure": False}}


def test_a_two_part_answer_short_of_full_is_always_flagged():
    verdict = {"reason": "", "needs_review": False, "asks": "explain"}
    assert grading_crew.judged_mark({"share": 0.5, "reason": "x", "sure": True}, verdict)[2] is True
    assert grading_crew.judged_mark({"share": 0.0, "reason": "x", "sure": True}, verdict)[2] is True
    assert grading_crew.judged_mark({"share": 1.0, "reason": "x", "sure": True}, verdict)[2] is False
    assert grading_crew.judged_mark(None, verdict)[:3] == (0.0, "none", True)


# ---------------------------------------------------------------------------
# 4. A scanned stack: every copy read, then one judge pass for the class
# ---------------------------------------------------------------------------
@pytest.fixture
def stack(monkeypatch):
    from tests.test_print_for_class import _roster, _sql
    from tests.test_scan_batches import _new_class, _register
    a = _register("fair")
    cid = _new_class(a)
    kids = _roster(a, cid, [(n, None) for n in range(1, 6)])
    aid = str(uuid.uuid4())
    questions = [{"question_number": 1, "question_text": "Find 2/8 + 3/8.", "answer": "5/8"},
                 {"question_number": 2, "question_text": EZRA, "answer": "5/8. Ezra added the denominators."}]
    _sql("INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, questions, "
         "answer_key, status, version) VALUES (%s::uuid, %s::uuid, %s::uuid, 'Fractions', 'worksheet', 'print', %s, %s, "
         "'complete', 1) RETURNING 1", aid, a["teacher_id"], cid, json.dumps(questions), json.dumps({}))
    return {"aid": aid, "kids": kids, "sql": _sql}


def test_a_stack_is_judged_question_by_question_after_every_copy_is_read(stack, monkeypatch):
    answers = {1: "2/8 + 3/8 = 5/8", 2: "He add the denominator when he should not.", 3: "He add the denominator when he should not",
               4: "5/8 because you only add the tops", 5: "5/16"}
    reads = iter(answers.values())
    monkeypatch.setattr(grading_crew, "process_pages_with_vision",
                        lambda pages, q: {"responses": {"1": "5/8", "2": next(reads)}, "confidence": {"1": 0.95, "2": 0.95}})
    calls = []

    def fake(items, **kw):
        calls.append(items)
        out = {}
        for item in items:
            text = item["student_answer"]
            more = "denominator" in text or "tops" in text
            out[item["key"]] = {"share": 0.5 * (item["value"] is True or "5/8" in text) + 0.5 * more, "reason": "j", "sure": True}
        return out

    monkeypatch.setattr(grading_crew, "judge_class", fake)
    pending = []
    for n, kid in stack["kids"].items():
        result = grading_crew.grade_scan_pages(stack["aid"], [b"p"], student_id=kid, student_name=f"Student {n}",
                                               judge_later=True)
        pending += result["pending"]
        assert result["status"] == "needs_review"                     # waiting for the judge is never clean
    assert calls == []
    # the bare wrong answer was settled by rule; the other four go to one call for the whole class
    assert grading_crew.judge_stack(pending) == 4 and len(calls) == 1 and len(calls[0]) == 4
    rows = stack["sql"]("SELECT s.student_id::text, g.points_earned, g.needs_review, g.decided_by, s.status FROM grades g "
                        "JOIN submissions s ON s.submission_id = g.submission_id WHERE s.assignment_id = %s::uuid "
                        "AND g.question_number = 2", stack["aid"])
    marks = {r[0]: (float(r[1]), r[2], r[3], r[4]) for r in rows}
    kid = stack["kids"]
    assert marks[kid[2]] == marks[kid[3]] == (0.5, True, "model", "needs_review")      # the same answer, the same mark
    assert marks[kid[4]] == (1.0, False, "model", "graded")
    assert marks[kid[5]] == (0.0, True, "rules", "needs_review")


def test_judging_leaves_what_the_teacher_did_alone_and_a_failed_judge_loses_nothing(stack, monkeypatch):
    monkeypatch.setattr(grading_crew, "process_pages_with_vision",
                        lambda pages, q: {"responses": {"1": "5/8", "2": "he added the bottoms"}, "confidence": {"1": 0.95, "2": 0.95}})
    kids = list(stack["kids"].values())
    first = grading_crew.grade_scan_pages(stack["aid"], [b"p"], student_id=kids[0], judge_later=True)
    second = grading_crew.grade_scan_pages(stack["aid"], [b"p"], student_id=kids[1], judge_later=True)
    stack["sql"]("UPDATE submissions SET approved_at = NOW() WHERE submission_id = %s::uuid RETURNING 1", first["submission_id"])
    monkeypatch.setattr(grading_crew, "judge_class", lambda items, **kw: {})            # the judge could not be reached
    grading_crew.judge_stack(first["pending"] + second["pending"])
    row = stack["sql"]("SELECT decided_by, needs_review FROM grades WHERE submission_id = %s::uuid AND question_number = 2",
                       second["submission_id"])[0]
    assert row == ("none", True)
    monkeypatch.setattr(grading_crew, "judge_class",
                        lambda items, **kw: {i["key"]: {"share": 1.0, "reason": "", "sure": True} for i in items})
    grading_crew.judge_stack(first["pending"] + second["pending"])
    approved = stack["sql"]("SELECT decided_by FROM grades WHERE submission_id = %s::uuid AND question_number = 2",
                            first["submission_id"])[0][0]
    assert approved == "none"                                                         # an approved paper is not touched
