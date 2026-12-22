"""Regression cases from the five-day native document review."""
import pytest

from src.lms_agents.tools.template_renderer import render_homework_packet, render_study_guide


def test_key_preserves_distinct_rules_and_adds_sentence_punctuation_once():
    from src.lms_agents.tools.assessment_flow import key_notes, scoring_guide

    rule = "Award half for each count."
    q = {"question_number": 1, "points": 1, "criteria": [{"points": 1, "criterion": rule}]}
    entry = {"correct_answer": "Three and four.", "acceptable_alternatives": ["Mon 3, Wed 4."],
             "scoring_notes": rule}
    assert key_notes(q, entry) == "Also accept Mon 3, Wed 4."
    assert rule in scoring_guide(q)
    entry.update(acceptable_alternatives=["3 and 4"], scoring_notes="Accept the days in either order.")
    assert key_notes(q, entry) == "Also accept 3 and 4. Accept the days in either order."


@pytest.mark.parametrize("code", ["", "M.1"])
@pytest.mark.parametrize("key", [False, True])
def test_last_study_task_travels_with_its_check(code, key):
    content = {"questions": [{"question_text": s, "standard_code": code, "answer": "Private answer"}
                             for s in ("Trace a row.", "Find the gap.")],
               "scaffolds": {"self_check_prompt": "Did you use both counts?"}}
    page = render_study_guide(content, {}, answer_key=key)
    before, last = page.rsplit('<div class="keep">', 1)
    assert "Trace a row." in before and "Find the gap." in last
    assert "Did you use both counts?" in last and page.count("Check Yourself") == 1
    assert ("Private answer" in last) == key


def test_explanation_has_writing_space_on_a_single_task_night():
    item = {"question_number": 1, "question_text": "Explain why the two watches were fair.", "answer": "Same time."}
    page = render_homework_packet({"questions": [item]}, {})
    assert page.count('<div class="line"></div>') == 5
    assert "Same time." not in page
    item["question_text"] = "Which day had more sightings?"
    assert '<div class="answer-lines-multi">' not in render_homework_packet({"questions": [item]}, {})
