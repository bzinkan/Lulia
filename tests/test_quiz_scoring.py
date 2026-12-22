"""Assessment scoring contracts. Synthetic answers only. No database, network or model."""
from copy import deepcopy

import pytest

from src.lms_agents.crews.grading_crew import _grade_responses
from src.lms_agents.tools import answer_matcher, quiz_key
from src.lms_agents.tools.answer_rules import grading_key, score_answer
from src.lms_agents.tools.google_exports import form_plan


def row_for(stem, answer, *, points=1, alternatives=None, **fields):
    question = {"question_number": 1, "question_text": stem, "answer": answer, **fields}
    key = {"question_number": 1, "correct_answer": answer, "points": points,
           "acceptable_alternatives": alternatives or [], "scoring_notes": "Scoring notes."}
    return {"output_template_id": "quiz_test", "content_json": {"title": "Quiz", "questions": [question]},
            "answer_key": {"answer_key": [key], "total_points": points}}


def mark(row, text):
    key, = grading_key(row)
    return score_answer(key["question"], key, text)


@pytest.mark.parametrize("stem,right,wrong", [
    ("Write the chemical symbol for cobalt.", "Co", "CO"),
    ("Write the contraction of it is.", "it's", "its"),
    ("Correct the capitalization.", "Canada", "canada"),
    ("End with a question mark.", "Ready?", "Ready."),
    ("Write the missing punctuation.", "?", "!"),
])
def test_sensitive_marks_survive_cleaning(stem, right, wrong):
    row = row_for(stem, right, alternatives=[wrong])
    assert mark(row, right)["share"] == 1
    result = mark(row, wrong)
    assert result["share"] == 0 and result["needs_review"]
    assert form_plan(row)["manual"] == 1


@pytest.mark.parametrize("choices", [
    ["4", "−4", "−9"], ["(−3, 4)", "(−3, −4)", "(3, 4)"],
    ["x − 4", "x + 4", "x + 3"], ["8 + 3v ≥ 32", "8 + 3v ≤ 32", "8v + 3 ≤ 32"],
    ["4 + 6", "4 × 6", "4 − 6"], ["May", "may", "MAY"],
])
@pytest.mark.parametrize("inline", [False, True])
def test_forms_keeps_distinct_printed_choices(choices, inline):
    prompt = "Which is correct?"
    if inline:
        prompt += "".join(f"\n{letter}. {option}" for letter, option in zip("ABC", choices))
    row = row_for(prompt, choices[1], question_type="multiple_choice", **(
        {} if inline else {"visual": {"type": "picture_choice", "words": True, "options": choices}}))
    exported = form_plan(row)["items"][-1]["questionItem"]["question"]
    assert exported["choiceQuestion"]["options"] == [{"value": option} for option in choices]
    assert exported["grading"]["correctAnswers"]["answers"] == [{"value": choices[1]}]
    assert [mark(row, opt)["share"] for opt in choices] == [0, 1, 0]


def test_grade_one_quiz_keeps_assessment_type_and_separates_scoring_criteria():
    from src.lms_agents.crews.assignment_crew import render_python_view

    row = row_for("Write the names correctly.", "Ava and Sam", question_type="open_response",
                  points=2, criteria=["Capital A", "Capital S"])
    row["content_json"]["title"] = "Names and dates"
    order = {"grade_level": "1", "subject": "ELA", "assessment_plan": {"purpose": "quiz"}}
    for teacher in (False, True):
        page = render_python_view("quiz_test", row["content_json"], row["answer_key"], "retro_earth", teacher, order)
        assert "Quiz" in page
        assert ("Capital A • 1 pt" in page) == teacher


def test_ambiguous_letter_choice_waits_for_a_teacher():
    from src.lms_agents.tools.assessment_quality import assess
    from src.lms_agents.tools.assessment_plan import make_plan

    row = row_for("Which note?", "C", question_type="multiple_choice",
                  visual={"type": "picture_choice", "words": True, "options": ["C", "D", "F"]})
    plan = make_plan({"topic": "Tonic", "question_count": 1, "assessment_plan": {"purpose": "quiz"}})
    report = assess(row["content_json"], plan, row["answer_key"])
    assert any("another choice's letter" in issue for issue in report["issues"])
    assert mark(row, "C")["needs_review"] and mark(row, "C")["decided_by"] == "none"
    assert mark(row, "A")["share"] == 1
    assert mark(row, "F")["share"] == 0


@pytest.mark.parametrize("key,typed,wrong", [
    ("e − 1", "e - 1", "e + 1"), ("Ages 18–29", "Ages 18-29", "Ages 18-39"),
])
def test_mixed_text_and_math_uses_the_same_dash_rules_on_both_sides(key, typed, wrong):
    row = row_for("Give the result.", key, question_type="short_answer")
    assert mark(row, key)["share"] == mark(row, typed)["share"] == 1
    assert mark(row, wrong)["share"] != 1


def test_listening_cue_reaches_only_teacher_copies():
    from src.lms_agents.crews.assignment_crew import render_python_view
    from src.lms_agents.tools.assignment_docx import sheet_parts

    cue = "Sing middle C then E."
    row = row_for("Did the second note go higher or lower?", "Higher", question_type="short_answer",
                  response_mode="oral", teacher_cue=cue)
    for teacher in (False, True):
        html = render_python_view("quiz_test", row["content_json"], row["answer_key"], None, teacher, {})
        assert (cue in html) == teacher
        assert (cue in str(sheet_parts(row, 'teacher' if teacher else 'student'))) == teacher
    assert cue not in str(form_plan(row))
    assert mark(row, "Higher")["needs_review"]


def test_forms_oral_short_answer_is_spoken_and_teacher_scored():
    row = row_for("Blend the sounds.", "kit", points=2, question_type="short_answer",
                  response_mode="oral", teacher_cue="Point to each letter.")
    plan = form_plan(row)
    item = plan["items"][-1]
    assert "Say your answer to your teacher." in item["description"]
    assert "does not record your voice" in item["description"]
    assert "leave the response box blank" in item["description"]
    assert "Show your work" not in item["description"] and "Point to each letter" not in str(item)
    assert (plan["manual"], plan["graded"]) == (1, 0)
    assert item["questionItem"]["question"] == {
        "required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": 2},
    }

    drawing = row_for("Draw a square.", "Four equal sides", question_type="short_answer", response_mode="draw")
    assert form_plan(drawing)["items"][-1]["description"] == (
        "Show your work to your teacher. You can leave the response box blank.")
    written = row_for("Write a word.", "hat", question_type="short_answer", response_mode="write")
    assert "description" not in form_plan(written)["items"][-1]


def test_short_oral_quiz_has_no_written_response_lines_in_print_or_word():
    from src.lms_agents.tools.assignment_docx import _question
    from src.lms_agents.tools.template_renderer import render_quiz_test

    oral = dict(question_number=1, question_type="short_answer", response_mode="oral",
                question_text="Read the word aloud. kit", answer="Listen for three sounds.", points=1)
    written = dict(oral, question_number=2, response_mode="write", question_text="Write a word.")
    student = render_quiz_test({"questions": [oral, written]}, {})
    assert student.count('class="answer-lines-multi"') == 1
    assert 'class="answer-line"' not in student and oral["answer"] not in student
    assert oral["answer"] in render_quiz_test({"questions": [oral]}, {}, True)
    assert _question(oral, {}, False, True)["write_lines"] == 0
    assert _question(written, {}, False, True)["write_lines"] == 2
    assert _question(dict(oral, response_mode="draw"), {}, False, True)["write_lines"] == 7


def test_unit_test_heading_and_multiline_prompts_on_both_copies():
    from src.lms_agents.tools.template_renderer import render_template

    row = row_for("What is printed?\nfor i in [2]:\n    print(i)", "2", question_type="short_answer")
    for title in ("Loops", "Loops Unit Test"):
        content = {**row["content_json"], "title": title, "assessment_purpose": "unit_test"}
        for teacher in (False, True):
            html = render_template("quiz_test", content, answer_key=teacher,
                                   meta={"grade": "5", "subject": "Science", "topic": "Loops"})
            assert html.split("<body", 1)[1].lower().count("unit test") == 1
            assert 'white-space:pre-wrap">What is printed?\nfor i in [2]:\n    print(i)' in html


def test_item_overrides_and_old_tolerant_grading():
    assert mark(row_for("What star?", "The Sun"), "sun.")["share"] == 1
    assert mark(row_for("Write the contraction.", "it's"), "it’s")["share"] == 1
    assert mark(row_for("Copy it.", "Na", scoring_rules={"case_sensitive": True}), "NA")["share"] == 0
    assert mark(row_for("Capitalization?", "Na", scoring_rules={"case_sensitive": False}), "na")["share"] == 1


@pytest.mark.parametrize("stem,key,read,rules", [
    ("Write 3/4 as a decimal.", "0.75", "3/4", {}),
    ("Write 4/10 in simplest form.", "2/5", "4/10", {}),
    ("Find the area. Include units.", "9 cm²", "9", {}),
    ("Convert.", "0.75", "3/4", {"required_form": "decimal"}),
    ("How long?", "12 cm", "12", {"require_units": True}),
])
def test_wrong_form_in_alternatives_cannot_buy_credit(stem, key, read, rules):
    row = row_for(stem, key, alternatives=[read], scoring_rules=rules)
    assert mark(row, read)["share"] == 0
    assert grading_key(row)[0]["acceptable_alternatives"] == []
    assert mark(row, key)["share"] == 1


def test_key_correction_removes_stale_notes_and_alternatives_in_the_grade_and_form():
    original = row_for("What is 2 divided by 5?", "1/2", alternatives=["0.5"])
    row = {**original, "key_corrections": {"1": "2/5"}}
    key, = grading_key(row)
    assert not key["scoring_notes"] and not key["acceptable_alternatives"]
    assert mark(row, "0.5")["share"] == 0 and mark(row, "2/5")["share"] == 1
    question = form_plan(row)["items"][-1]["questionItem"]["question"]
    assert question["grading"]["correctAnswers"]["answers"] == [{"value": "2/5"}]
    assert grading_key(original)[0]["acceptable_alternatives"] == ["0.5"]


def test_corrected_partial_credit_question_waits_for_a_teacher_mark():
    row = row_for("Explain.", "Old answer", points=2, criteria=["Old evidence", "Old reason"])
    row["key_corrections"] = {"1": "Revised answer"}
    verdict = mark(row, "Revised answer")
    assert verdict["needs_review"] and verdict["decided_by"] == "none"
    assert form_plan(row)["manual"] == 1


def test_weighted_criteria_only_code_converts_to_points(monkeypatch):
    row = row_for("Explain your conclusion.", "A model answer", points=3, question_type="open_response",
                  criteria=["Makes a claim", {"criterion": "Supports it with data", "points": 2}])
    monkeypatch.setattr(answer_matcher, "llm_api_key", lambda: "test")

    def reply(payload, *_):
        assert payload[0]["criteria"][1]["points"] == 2
        return [{"q": 1, "id": "a", "criteria": ["no", "yes"], "sure": True, "score": 999}], {}

    monkeypatch.setattr(answer_matcher, "_ask", reply)
    result, = _grade_responses({"1": "Only the data."}, grading_key(row))
    assert result["points_earned"] == 2 and result["needs_review"]
    monkeypatch.setattr(answer_matcher, "_ask", lambda *_: ([{"q": 1, "criteria": ["yes"], "verdict": "full"}], {}))
    result, = _grade_responses({"1": "Only the data."}, grading_key(row))
    assert result["decided_by"] == "none" and result["needs_review"]


def test_form_keeps_frame_and_performance_without_ever_printing_the_model_answer():
    row = row_for("Demonstrate the process.", "teacher only", question_type="performance")
    row["content_json"]["scaffolds"] = {
        "cer_frame": {"question": "What happened?", "claim_starter": "I think", "exemplar": "teacher only"}}
    plan = form_plan(row)
    assert plan["manual"] == 1 and plan["graded"] == 0 and len(plan["asks"]) == 1
    assert "I think" in plan["items"][1]["description"] and "teacher only" not in str(plan)
    assert not plan["items"][-1]["questionItem"]["question"]["required"]
    result, = _grade_responses({"1": "teacher only"}, grading_key(row))
    assert result["needs_review"] and result["decided_by"] == "none"


def test_forms_preserve_case_sensitive_choices_and_embedded_multiple_picks():
    row = row_for("Chemical symbol for cobalt?", "Co", options=["CO", "Co"], question_type="multiple_choice")
    question = form_plan(row)["items"][-1]["questionItem"]["question"]
    assert question["grading"]["correctAnswers"]["answers"] == [{"value": "Co"}]
    assert mark(row, "A")["share"] == 0 and mark(row, "B")["share"] == 1
    row = row_for("Pick all primes.\nA. 2\nB. 3\nC. 4", "A, B", question_type="multi_select")
    question = form_plan(row)["items"][-1]["questionItem"]["question"]
    assert question["choiceQuestion"]["type"] == "CHECKBOX"
    assert question["grading"]["correctAnswers"]["answers"] == [{"value": "2"}, {"value": "3"}]
    assert mark(row, "B; A")["share"] == 1
    assert mark(row, "3; 2")["share"] == 1
    partial = mark(row, "B")
    assert partial["share"] == 0 and partial["needs_review"]
    assert mark(row, "2; unknown")["needs_review"]


@pytest.mark.parametrize("answer", ["true", "false", "True", "False!"])
def test_form_keeps_literal_boolean_spelling_and_points(answer):
    row = row_for("Copy the output exactly.", answer, points=2, question_type="short_answer",
                  scoring_rules={"case_sensitive": True, "punctuation_sensitive": True})
    plan = form_plan(row)
    question = plan["items"][-1]["questionItem"]["question"]
    assert question["textQuestion"] == {"paragraph": False}
    assert question["grading"] == {"pointValue": 2}
    assert plan["manual"] == 1 and plan["graded"] == 0
    assert mark(row, answer)["share"] == 1
    assert mark(row, answer.swapcase())["share"] == 0


def test_leading_decimal_point_is_not_sentence_punctuation():
    assert mark(row_for("Find half of one.", ".5"), "5")["share"] == 0
    assert mark(row_for("Find five.", "5"), ".5")["share"] == 0


@pytest.mark.parametrize("wrong", ["A. blue", "B. red", "A. Blue.", "A; B", "red and blue"])
def test_contradictory_single_choice_waits_for_a_teacher(wrong):
    row = row_for("Pick a warm color.", "red", question_type="multiple_choice",
                  options=["red", "blue", "green"])
    verdict = mark(row, wrong)
    assert verdict["decided_by"] == "none" and verdict["needs_review"]
    assert mark(row, "A. red")["share"] == 1
    assert mark(row, "A. I ruled out blue")["share"] == 1


@pytest.mark.parametrize("key", ["2, 3", "2; 3"])
def test_one_root_does_not_earn_credit_for_a_list(key):
    row = row_for("Give both roots in increasing order.", key, question_type="short_answer")
    assert mark(row, key)["share"] == 1
    assert mark(row, "2")["share"] is None and mark(row, "3")["share"] is None
    assert mark(row_for("Any one root?", "2 or 3"), "3")["share"] == 1


@pytest.mark.parametrize("key,wrong", [
    ("2 * (x + 1)", "2 * x + 1"), ("[1, 2]", "(1, 2)"), ("5", "(.5)"), ("5", "First, .5"),
])
def test_grouping_and_leading_decimals_survive_plain_text_grading(key, wrong):
    row = row_for("Give the result.", key, question_type="short_answer")
    assert mark(row, key)["share"] == 1
    assert mark(row, wrong)["share"] != 1
    assert mark(row_for("Compute.", ".5"), "First, .5")["share"] == 1


def test_single_key_is_ordered_with_a_computed_total():
    content = {"questions": [{"question_number": 2}, {"question_number": 1}]}
    rubric = {"answer_key": [{"question_number": "1", "points": 2, "correct_answer": "A"},
                             {"question_number": 2, "points": 1, "correct_answer": 0}], "total_points": 10}
    assert quiz_key.key_issues(content, rubric)
    key = quiz_key.canonical_key(content, rubric)
    assert key["total_points"] == 3 and not quiz_key.key_issues(content, key)
    assert [entry["question_number"] for entry in key["answer_key"]] == [2, 1]
    assert rubric["total_points"] == 10


@pytest.mark.parametrize("change", [
    {"question_number": 2}, {"question_number": True}, {"question_number": -1}, {"points": 0}, {"points": -1},
    {"points": 0.5}, {"points": float("inf")}, {"correct_answer": ""}, {"correct_answer": None},
])
def test_invalid_quiz_keys_are_never_guessed(change):
    row = row_for("Name one.", "A")
    row["answer_key"]["answer_key"][0].update(change)
    with pytest.raises(ValueError):
        quiz_key.canonical_key(row["content_json"], row["answer_key"])


def test_duplicates_and_missing_criteria_fail():
    row = row_for("Name one.", "A", criteria=["one", "two"])
    content, rubric = row["content_json"], row["answer_key"]
    assert quiz_key.key_issues(content, rubric)
    content["questions"][0].pop("criteria")
    assert quiz_key.key_issues(content, {"answer_key": rubric["answer_key"] * 2})
    assert quiz_key.key_issues({"questions": content["questions"] * 2}, rubric)
    assert quiz_key.key_issues(content, {})


def test_adapted_question_keeps_weight_and_uses_its_own_answer():
    original = row_for("Which?", "old", points=2, alternatives=["stale"], question_type="short_answer")
    snapshot = deepcopy(original)
    adapted = {"questions": [{"question_number": 1, "question_text": "Which one?", "answer": "new"}]}
    key = quiz_key.adapted_key(adapted, {"answer_key": grading_key(original, source=True)})
    assert key["total_points"] == 2 and adapted["questions"][0]["question_type"] == "short_answer"
    assert key["answer_key"][0]["correct_answer"] == "new"
    assert not key["answer_key"][0]["acceptable_alternatives"] and original == snapshot
    with pytest.raises(ValueError):
        quiz_key.adapted_key({"questions": [{"question_number": 1, "question_text": "Different?"}]}, key)
