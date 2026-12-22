"""Keep an approved data source and a blank answer chart distinct in unit revisions."""
from copy import deepcopy

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assessment_flow, lesson_tables
from src.lms_agents.tools.template_renderer import render_quiz_test


RECORD = [["Park", "Length in meters", "Width in meters"], ["Elm", 7, 3], ["Birch", 5, 4], ["Oak", 6, 3]]
ORDER = dict(package_mode="unit", output_template_id="quiz_test", lesson_collection={"record": RECORD})
REFERENCE = dict(type="data_table", headers=RECORD[0], rows=RECORD[1:], repeat_with_questions=[1, True, 8, 1])


def test_shared_table_on_quiz_reaches_both_print_and_checker():
    content = dict(title="Compare the parks", shared_visual=deepcopy(REFERENCE),
                   questions=[dict(question_number=1, question_type="short_answer", points=1,
                                   question_text="Use the Elm row to label the grid.", answer="7 m by 3 m",
                                   visual=dict(type="rectangle_grid", name="Elm", columns=7, rows=3, unit="m"))])
    lesson_tables.quiz_reference(ORDER, content)
    assert "shared_visual" not in content
    view = crew.printed_view(content, {}, "quiz_test")
    assert view["reference_table_on_page"] == dict(headers=RECORD[0], rows=RECORD[1:], repeat_with_questions=[1])
    page = render_quiz_test(content, {})
    assert page.count('class="visual-table"') == 2 and "Birch" in page and "7 m by 3 m" not in page
    revised = {"questions": content["questions"]}
    lesson_tables.quiz_reference(ORDER, revised, content)
    assert revised["reference_visual"] == content["reference_visual"]


@pytest.mark.parametrize("change", [dict(teacher_only=True), dict(rows=RECORD[2:]),
                                    dict(headers=["Park", "Length", "Width"]), dict(rows=[["Elm", 3, 7]]),
                                    dict(type="image"), dict(rows="invalid")])
def test_never_promote_hidden_invented_or_partial_tables(change):
    content = {"shared_visual": {**REFERENCE, **change}}
    lesson_tables.quiz_reference(ORDER, content)
    assert "reference_visual" not in content


def chart_case():
    headers = ["Park", "Perimeter", "Area"]
    existing = {"type": "data_table", "headers": headers, "rows": [["Oak", "", ""]]}
    old = {"questions": [dict(question_number=1, question_text="Complete two rows.", visual=REFERENCE),
                         dict(question_number=2, question_text="Find the area.", answer="18", visual=existing)]}
    proposal = deepcopy(old)
    proposal["questions"][0]["question_text"] = "Use the first two rows of the chart for Elm and Birch."
    proposed_chart = proposal["questions"][1]
    proposed_chart.update(question_text="REWRITE", answer="300", points=100)
    proposed_chart["visual"]["rows"] = [[label, "", ""] for label, *_ in RECORD[1:]]
    blockers = [dict(kind="cannot_answer", question=1, severity="blocking", fix="Print all the blank chart rows.")]
    return dict(ORDER, output_template_id="worksheet"), old, proposal, blockers


def test_repair_may_expand_only_the_blank_response_rows_on_another_item():
    order, old, proposal, blockers = chart_case()
    prior = deepcopy(old)
    repaired = lesson_tables.repair_response_chart(order, old, proposal, {1}, blockers)
    result = crew.carry_through(repaired, proposal, {1})
    question = result["questions"][1]
    assert old == prior
    assert question["answer"] == "18" and question["question_text"] == "Find the area." and "points" not in question
    assert question["visual"]["rows"] == [["Elm", "", ""], ["Birch", "", ""], ["Oak", "", ""]]
    assert result["questions"][0]["visual"] == REFERENCE


@pytest.mark.parametrize("change", [
    {"rows": [["Elm", "20", ""], ["Birch", "", ""], ["Oak", "", ""]]},
    {"headers": ["Park", "Area", "Perimeter"]},
    {"rows": [["Oak", "", ""], ["Elm", "", ""], ["Oak", "", ""]]},
    {"teacher_only": True},
])
def test_reject_unrelated_edits_to_chart(change):
    order, old, proposal, blockers = chart_case()
    assert lesson_tables.repair_response_chart(order, old, proposal, {1}, []) is old
    proposal["questions"][1]["visual"].update(change)
    assert lesson_tables.repair_response_chart(order, old, proposal, {1}, blockers) is old


def test_untimed_quiz_reserves_scheduled_work_time():
    day = dict(package_request={"mode": "unit"}, package_schedule=1,
               procedures=[dict(phase="Independent application: untimed quiz", duration_minutes=19)])
    assert assessment_flow._quiz_block(day) == 19
    assert assessment_flow._quiz_block(dict(day, package_schedule=None)) is None
    assert assessment_flow._quiz_block(dict(day, procedures=day["procedures"] * 2)) is None
