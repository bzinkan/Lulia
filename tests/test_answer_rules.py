"""The grader's plain-code rules (Phase 53). No database, no model."""
from __future__ import annotations

import pytest

from src.lms_agents.crews import grading_crew
from src.lms_agents.tools import answer_matcher as judge
from src.lms_agents.tools import ocr_processor as ocr
from src.lms_agents.tools.answer_rules import (
    forms_asked, grading_key, has_key, key_is_usable, parse_number, score_answer,
)


def _score(key, read, text="", confidence=None, **item):
    return score_answer({"question_text": text, **item.pop("question", {})},
                        {"correct_answer": key, **item}, read, confidence)


# ---------------------------------------------------------------------------
# The wrong grades that started this
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("key,read,text", [
    ("1/2", "2/4", "Write 2/4 in simplest form."),
    ("3/4", "6/8", "Simplify 6/8."),
    ("2 1/2", "10/4", "Write 10/4 as a mixed number."),
    ("0.75", "3/4", "Write 3/4 as a decimal."),
    ("75%", "3/4", "Write 3/4 as a percent."),
    ("1/2", "0.5", "Write 0.5 as a fraction."),
    ("5/2", "2 1/2", "Write 2 1/2 as an improper fraction."),
])
def test_a_copied_or_wrong_form_gets_no_credit_when_the_question_asks_for_the_form(key, read, text):
    out = _score(key, read, text)
    assert out["share"] == 0.0 and out["decided_by"] == "rules" and not out["needs_review"]
    assert "asks for" in out["reason"] and read in out["reason"]


@pytest.mark.parametrize("key,read", [("0.003", "0.004"), ("0.002", "0.007"), ("0.01", "0.02"), ("3/4", "5/8"),
                                      ("12", "13"), ("-3", "3"), ("1 1/2", "1 1/4")])
def test_no_tolerance_on_numbers(key, read):
    out = _score(key, read)
    assert out["share"] == 0.0 and not out["needs_review"] and key in out["reason"]


def test_a_sentence_starting_with_the_right_letter_is_not_that_letter():
    assert _score("B", "Because it is warm")["share"] is None         # the judge decides


# ---------------------------------------------------------------------------
# Right value, different form: credit and a flag (Brian, 2026-11-22)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("key,read", [("1/2", "2/4"), ("1/2", "0.5"), ("1/2", "50%"), ("5/2", "2 1/2"),
                                      ("2 1/2", "2 2/4"), ("0.75", "3/4")])
def test_right_value_in_another_form_gets_credit_and_a_flag(key, read):
    out = _score(key, read, "What is the answer?")
    assert out["share"] == 1.0 and out["needs_review"] and "written differently" in out["reason"]


@pytest.mark.parametrize("key,read", [("1/2", "1/2"), ("0.5", "0.50"), ("5", "5.0"), ("1000", "1,000"), ("3/4", "¾"),
                                      ("2 1/2", "2½"), ("-3/4", "−3/4"), ("x = 4", "4"), ("$5.25", "5.25"),
                                      ("2 1/2", "2 and 1/2"), ("2 1/2", "2-1/2"), ("-2 1/2", "-2 1/2")])
def test_the_same_answer_written_the_same_way_is_clean(key, read):
    out = _score(key, read)
    assert out["share"] == 1.0 and not out["needs_review"]


def test_a_form_named_in_the_problem_is_not_a_request():
    assert forms_asked("Add the mixed numbers 1 1/2 and 2 1/4.") == []
    assert forms_asked("The store reduced prices by 1/4.") == []
    key = parse_number("3/4")
    assert forms_asked("Write the decimal 0.75 as a fraction.", key) == ["fraction"]
    out = _score("15/4", "3 3/4", "Add the mixed numbers 1 1/2 and 2 1/4.")
    assert out["share"] == 1.0 and out["needs_review"]


def test_a_mixed_number_written_close_together_is_flagged_not_marked_wrong():
    out = _score("1 1/2", "11/2")
    assert out["share"] == 1.0 and out["needs_review"] and "close together" in out["reason"]


def test_a_rounded_fraction_is_flagged():
    out = _score("1/3", "0.33")
    assert out["share"] == 1.0 and out["needs_review"]
    assert _score("1/3", "0.3")["share"] == 0.0          # one place is not the same number
    assert _score("0.3", "0.34")["share"] == 0.0         # two decimals are compared exactly


def test_percent_with_and_without_the_sign():
    assert _score("25%", "25", "What percent of 20 is 5?")["needs_review"]
    assert _score("25%", "25", "What percent of 20 is 5?")["share"] == 1.0
    clean = _score("25", "25%", "What percent of 20 is 5?")
    assert clean["share"] == 1.0 and not clean["needs_review"]


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------
def test_units():
    assert _score("12", "12 cm")["share"] == 1.0                                 # was scored 0
    assert not _score("12", "12 cm", "How many centimeters long is it?")["needs_review"]
    assert _score("12", "12 ft", "How many centimeters long is it?")["needs_review"]
    missing = _score("12 cm", "12", "How long is it?")
    assert missing["share"] == 1.0 and missing["needs_review"] and "unit" in missing["reason"]
    assert _score("12 cm", "12", "How long is it? Include units.")["share"] == 0.0
    assert not _score("12 cm", "12 centimeters")["needs_review"]
    assert not _score("24 cm²", "24 square centimeters")["needs_review"]
    assert _score("12 cm", "12 in")["share"] is None                             # the judge weighs it
    assert parse_number("5x") is None and parse_number("3:45") is None and parse_number("(3, 4)") is None


# ---------------------------------------------------------------------------
# Multiple choice
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("read", ["B", "b", "(B)", "B.", "B)", "B. twelve"])
def test_a_letter_counts_however_it_is_written(read):
    assert _score("B", read)["share"] == 1.0


def test_choice_by_letter_and_by_text():
    stem = "Which is largest? A) 1/2 B) 3/4 C) 1/4"
    assert _score("B", "C", stem)["share"] == 0.0
    assert _score("B", "3/4", stem)["share"] == 1.0
    assert _score("B", "1/2", stem)["share"] == 0.0
    assert _score("3/4", "B", stem)["share"] == 1.0
    assert _score("3/4", "A", stem)["share"] == 0.0
    listed = {"question": {"options": ["evaporation", "condensation"]}}
    assert _score("condensation", "B", "Which step?", **listed)["share"] == 1.0
    assert _score("condensation", "evaporation", "Which step?", **listed)["share"] == 0.0


def test_true_false_and_symbols():
    assert _score("True", "T")["share"] == 1.0
    assert _score("True", "F")["share"] == 0.0
    assert _score("No", "yes")["share"] == 0.0
    assert _score(">", "<")["share"] == 0.0


# ---------------------------------------------------------------------------
# Nothing read, an unclear read, no key
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("read", [None, "", "   ", "(blank)", "no answer"])
def test_a_blank_is_flagged_never_a_silent_zero(read):
    out = _score("7", read)
    assert out["share"] == 0.0 and out["needs_review"]


def test_a_zero_is_an_answer():
    assert _score("0", 0)["share"] == 1.0
    assert _score("5", "0")["share"] == 0.0


def test_an_unclear_read_is_flagged_whatever_the_result():
    assert _score("7", "7", confidence=0.4)["needs_review"]
    assert not _score("7", "7", confidence=0.9)["needs_review"]
    assert "not sure" in _score("7", "1", confidence=0.3)["reason"]


def test_no_key_goes_to_the_judge_flagged():
    assert not has_key("(open response)") and not has_key("Answers will vary") and has_key("7")
    out = _score("(open response)", "It evaporates")
    assert out["share"] is None and out["needs_review"]


def test_words_decide_only_when_they_are_the_same_words():
    assert _score("The Sun", "sun.")["share"] == 1.0
    assert _score("evaporation", "it evaporates")["share"] is None
    assert _score("12", "twelve", acceptable_alternatives=["twelve"])["share"] == 1.0
    assert _score("1/2", "0.50", acceptable_alternatives=["0.5"])["share"] == 1.0


# ---------------------------------------------------------------------------
# One key, whatever shape it is stored in
# ---------------------------------------------------------------------------
def test_grading_key_reads_a_generated_rubric():
    items = grading_key({
        "questions": [{"question_number": 1, "answer": "7"}, {"question_number": 2, "answer": "9"}],
        "answer_key": {"answer_key": [{"question_number": "2", "correct_answer": "11", "points": 3,
                                       "acceptable_alternatives": ["eleven"], "scoring_notes": "exact"}]},
    })
    assert [(i["question_number"], i["correct_answer"], i["points"]) for i in items] == [(1, "7", 1.0), (2, "11", 3.0)]
    assert items[1]["acceptable_alternatives"] == ["eleven"] and items[1]["scoring_notes"] == "exact"


def test_grading_key_joins_a_shelf_key_on_its_own_numbers():
    # Question 2 of the source was art only, so the stored numbers skip it.
    items = grading_key({
        "questions": [{"question_number": 1, "question_text": "a"}, {"question_number": 3, "question_text": "b"}],
        "answer_key": [{"n": 1, "answer": "one", "points": 2}, {"n": 2, "answer": "art"}, {"n": 3, "answer": ["x", "y"]}],
        "content_json": {"questions": [{"question_number": 1, "answer": "wrong"}, {"question_number": 2, "answer": "wrong"}]},
    })
    assert [(i["question_number"], i["correct_answer"], i["points"]) for i in items] == [(1, "one", 2.0), (3, "x, y", 1.0)]


def test_grading_key_when_only_the_questions_hold_answers():
    items = grading_key({"questions": [{"question_number": 1, "answer": "7"}], "answer_key": {"accommodation": "ell"}})
    assert items[0]["correct_answer"] == "7" and key_is_usable(items)


def test_a_sheet_with_no_answers_has_no_usable_key():
    assert not key_is_usable(grading_key({"questions": [{"question_number": 1, "answer": "(open response)"}]}))
    assert not key_is_usable(grading_key({"questions": None, "answer_key": None}))


# ---------------------------------------------------------------------------
# The reader's answer, one question at a time
# ---------------------------------------------------------------------------
def test_one_odd_value_from_the_reader_loses_one_answer_not_the_page():
    got = ocr.parse_reading('{"responses": {"1": "7", "2": 0, "x": "skip", "3": null},'
                            ' "confidence": {"1": 0.9, "2": "oops", "3": 1}}')
    assert got["responses"] == {"1": "7", "2": "0", "3": ""}
    assert got["confidence"] == {"1": 0.9, "3": 1.0}
    assert ocr.parse_reading("no json here") is None


def test_image_detail_is_only_sent_to_openai(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert "detail" not in ocr._image_block(b"x", "claude-sonnet-5-5", "original")
    assert ocr._image_block(b"x", "openai:gpt-6.2-sol", "original")["detail"] == "original"
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert ocr._image_block(b"x", "gpt-6.1-terra", "original")["detail"] == "original"
    assert "detail" not in ocr._image_block(b"x", "anthropic:claude-sonnet-5-5", "original")


# ---------------------------------------------------------------------------
# The judge: closed verdicts, no names, nothing silently dropped
# ---------------------------------------------------------------------------
class _Reply:
    def __init__(self, text):
        self.content = [type("Block", (), {"type": "text", "text": text})()]


class _Client:
    def __init__(self, text, seen):
        self.messages = self
        self._text, self._seen = text, seen

    def create(self, **kwargs):
        self._seen.update(kwargs)
        return _Reply(self._text)


def _with_judge(monkeypatch, text):
    seen: dict = {}
    monkeypatch.setattr(judge, "llm_api_key", lambda *a: "k")
    monkeypatch.setattr(judge, "get_client", lambda **k: _Client(text, seen))
    return seen


def test_judge_keeps_only_closed_verdicts_for_asked_questions(monkeypatch):
    _with_judge(monkeypatch, '{"results": [{"n": 1, "verdict": "full", "reason": "Same idea.", "sure": true},'
                             '{"n": 2, "verdict": "9 out of 10", "reason": "x", "sure": true},'
                             '{"n": 3, "verdict": "partial", "reason": "Half.", "sure": false},'
                             '{"n": 99, "verdict": "full", "reason": "not asked", "sure": true}]}')
    out = judge.judge_answers([{"n": n, "student_answer": "x"} for n in (1, 2, 3)])
    assert set(out) == {1, 3} and out[1]["share"] == 1.0 and out[3] == {"share": 0.5, "reason": "Half.", "sure": False}


def test_the_students_name_never_reaches_the_judge(monkeypatch):
    seen = _with_judge(monkeypatch, '{"results": []}')
    judge.judge_answers([{"n": 1, "question": "q", "key": "k", "student_answer": "maya thinks it melts"}],
                        student_label="Maya R.  (#4)")
    assert "maya" not in seen["messages"][0]["content"].lower() and "[name]" in seen["messages"][0]["content"]


def test_grade_model_is_a_setting(monkeypatch):
    seen = _with_judge(monkeypatch, '{"results": []}')
    monkeypatch.setenv("ANTHROPIC_GRADE_MODEL", "gpt-6.2-sol")
    judge.judge_answers([{"n": 1, "student_answer": "x"}])
    assert seen["model"] == "gpt-6.2-sol"
    monkeypatch.delenv("ANTHROPIC_GRADE_MODEL")
    assert judge.judge_model() == "claude-haiku-5-5"


# ---------------------------------------------------------------------------
# Rules and judge together
# ---------------------------------------------------------------------------
def _key(*rows):
    return [{"question_number": n, "question": {"question_number": n, "question_text": t}, "correct_answer": a,
             "acceptable_alternatives": [], "points": p, "scoring_notes": ""} for n, t, a, p in rows]


def test_the_judge_only_sees_what_the_rules_could_not_prove(monkeypatch):
    asked = {}

    def fake_judge(items, student_label=None):
        asked["items"] = items
        return {2: {"share": 1.0, "reason": "Names the same step.", "sure": True},
                3: {"share": 0.5, "reason": "Only part.", "sure": True},
                4: {"share": 0.0, "reason": "Off the question.", "sure": False}}

    monkeypatch.setattr(grading_crew, "judge_answers", fake_judge)
    key = _key((1, "1 + 1", "2", 1), (2, "Why?", "evaporation", 2), (3, "How?", "it melts", 2),
               (4, "When?", "in spring", 1), (5, "Where?", "here", 1))
    grades = grading_crew._grade_responses(
        {"1": "2", "2": "it evaporates", "3": "melts maybe", "4": "later", "5": "over there"},
        key, {"1": 0.9, "2": 0.9, "3": 0.9, "4": 0.9, "5": 0.9})
    assert [i["n"] for i in asked["items"]] == [2, 3, 4, 5]
    by_n = {g["question_number"]: g for g in grades}
    assert (by_n[1]["decided_by"], by_n[1]["points_earned"]) == ("rules", 1.0)
    assert (by_n[2]["decided_by"], by_n[2]["points_earned"], by_n[2]["needs_review"]) == ("model", 2.0, False)
    assert (by_n[3]["points_earned"], by_n[3]["needs_review"]) == (1.0, True)          # part credit is the teacher's call
    assert (by_n[4]["points_earned"], by_n[4]["needs_review"]) == (0.0, True)          # the judge was not sure
    assert (by_n[5]["decided_by"], by_n[5]["points_earned"], by_n[5]["needs_review"]) == ("none", 0.0, True)
    assert all(g["reason"] and g["ai_points"] == g["points_earned"] for g in grades)


def test_a_read_with_no_confidence_is_not_sure(monkeypatch):
    monkeypatch.setattr(grading_crew, "judge_answers", lambda *a, **k: {})
    grades = grading_crew._grade_responses({"1": "2"}, _key((1, "1 + 1", "2", 1)), {})
    assert grades[0]["needs_review"] and grades[0]["points_earned"] == 1.0


def _grading_world(monkeypatch, reading, assignment=None):
    stored: dict = {"mastery": []}
    monkeypatch.setattr(grading_crew, "process_pages_with_vision", lambda pages, questions: reading)
    monkeypatch.setattr(grading_crew, "judge_answers", lambda *a, **k: {})
    monkeypatch.setattr(grading_crew, "_get_assignment", lambda aid: assignment or {
        "questions": [{"question_number": 1, "answer": "7", "standard_code": "1.OA.1"}], "answer_key": {}})
    monkeypatch.setattr(grading_crew, "_store_submission", lambda *a: stored.setdefault("sub", a) and "sub-1")
    monkeypatch.setattr(grading_crew, "_store_grades", lambda sid, grades: stored.setdefault("grades", grades))
    monkeypatch.setattr(grading_crew, "_update_mastery", lambda *a: stored["mastery"].append(a))
    monkeypatch.setattr(grading_crew, "_class_of", lambda *a: None)
    return stored


def test_a_failed_read_writes_no_mastery_and_goes_to_the_teacher(monkeypatch):
    stored = _grading_world(monkeypatch, {"responses": {}, "confidence": {}, "flagged": [], "failed": True})
    out = grading_crew.grade_scan_pages("a1", [b"p"], student_id="s1", student_name="Student 7")
    assert out["status"] == "needs_review" and stored["mastery"] == []
    assert stored["grades"][0]["decided_by"] == "none" and "could not read" in stored["grades"][0]["reason"]


def test_a_sheet_with_no_key_is_never_read(monkeypatch):
    def no_reader(*a, **k):
        raise AssertionError("the reader must not run without a key")

    stored = _grading_world(monkeypatch, {}, {"questions": [{"question_number": 1, "question_text": "q"}],
                                              "answer_key": None})
    monkeypatch.setattr(grading_crew, "process_pages_with_vision", no_reader)
    out = grading_crew.grade_scan_pages("a1", [b"p"], student_id="s1")
    assert out["status"] == "needs_review" and out["no_key"] and stored["mastery"] == []
    assert "no answer key" in stored["grades"][0]["reason"]


def test_a_clean_copy_records_the_models_that_graded_it(monkeypatch):
    stored = _grading_world(monkeypatch, {"responses": {"1": "7"}, "confidence": {"1": 0.9}, "flagged": []})
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MAIN_MODEL", "gpt-6.1-terra")
    monkeypatch.delenv("ANTHROPIC_OCR_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_SONNET_MODEL", "claude-sonnet-5-5")
    out = grading_crew.grade_scan_pages("a1", [b"p"], student_id="s1")
    assert out["status"] == "graded" and stored["sub"][9] == {"reader": "gpt-6.1-terra", "judge": None}
    assert len(stored["mastery"]) == 1
