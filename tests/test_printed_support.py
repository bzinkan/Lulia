"""Use the same student-visible references in the checker and the downloaded sheet."""
from copy import deepcopy

import pytest

from src.lms_agents.crews.assignment_crew import printed_view
from src.lms_agents.tools import printed_support as support
from src.lms_agents.tools.template_renderer import render_template


def sample():
    return {
        "minutes": 19,
        "instructions": "Use the table.",
        "reference_visual": {"type": "data_table", "headers": ["Garden", "Length"],
                             "rows": [["Linden", 7]], "repeat_with_questions": [True, 1, 1, 3]},
        "scaffolds": {"worked_example": {"problem": "Private example", "teacher_only": True},
                      "vocabulary_box": [{"term": "Private hint", "teacher_only": True},
                                         {"term": "Length", "definition": "A distance"}]},
        "questions": [{"question_number": 1, "question_text": "What is the length?", "answer": "7"}],
    }


def test_checker_gets_only_the_student_page_and_visible_reference_data():
    content = sample()
    before = deepcopy(content)
    page = printed_view(content, {}, "quiz_test")
    assert page["duration_on_page"] == "19 minutes"
    assert page["reference_table_on_page"] == {
        "headers": ["Garden", "Length"], "rows": [["Linden", 7]], "repeat_with_questions": [1]}
    assert page["boxes_on_the_page"]["vocabulary_box"] == [{"term": "Length", "definition": "A distance"}]
    assert "Private" not in str(page)
    assert content == before
    assert support.scaffolds(content["scaffolds"], True) == before["scaffolds"]
    content["reference_visual"]["teacher_only"] = True
    assert "reference_table_on_page" not in printed_view(content, {}, "quiz_test")
    assert "Linden" not in render_template("quiz_test", content)
    assert "Linden" in render_template("quiz_test", content, answer_key=True)
    assert "reference_table_on_page" not in printed_view(before, {}, "worksheet")


@pytest.mark.parametrize("template", ["study_guide", "worksheet", "quiz_test"])
def test_private_support_never_reaches_a_student_or_the_student_view_of_the_checker(template):
    content = sample()
    content["scaffolds"]["worked_examples"] = [
        {"problem": "Private steps", "steps": ["Private example"], "teacher_only": True}]
    for hidden in (False, True):
        content["scaffolds"]["teacher_only"] = hidden
        student = render_template(template, content)
        review = printed_view(content, {}, template)
        assert "Private" not in student and "Private" not in str(review)
        if hidden:
            assert "boxes_on_the_page" not in review
            assert "A distance" not in student


def test_references_and_duration_are_bounded():
    value = sample()
    value["reference_visual"]["rows"].append(["Broken"])
    assert support.quiz_table(value, False) == ([], set())
    for minutes in (-5, 0, None, True, 241, "19", 3.5):
        assert support.duration_label({"minutes": minutes}) == ""
    assert support.duration_label({"minutes": 1}) == "1 minute"
    assert support.duration_label({"minutes": 19, "instructions": "19-minute quiz"}) == ""
    assert support.duration_label({"minutes": 9, "instructions": "19 minutes"}) == "9 minutes"


def test_study_guide_prints_paragraphs_and_measured_example_instead_of_letters():
    from src.lms_agents.tools import lesson_tables

    title = "Name   Length in meters   Width in meters"
    record = [["Name", "Length in meters", "Width in meters"], ["Patch", 4, 2]]
    order = dict(package_mode="unit", output_template_id="study_guide", lesson_collection={"record": record})
    content = {"questions": [], "scaffolds": {
        "garden_record": title + "\nPatch   4   2",
        "worked_example": "Patch: Length in meters: 4; Width in meters: 2.\n"
                          "Trace the outside.\n●━━━┓\n┗━━━┛\nDouble 4 + 2 to get 12 meters.",
        "vocabulary_box": "Perimeter measures the distance around a shape.",
        "graphic_organizer": "Start at a corner. Trace the _____.",
    }}
    before = deepcopy(content)
    for teacher in (False, True):
        guide = render_template("study_guide", content, answer_key=teacher)
        assert guide.count("Perimeter measures the distance") == 1
        assert "4 columns and 2 rows" in guide and "━━━" not in guide
        assert "Trace the outside." in guide and "Start at a corner" in guide and "12 meters" in guide
    assert not lesson_tables.issue(order, content)
    assert printed_view(content, {}, "study_guide")["reference_table_on_page"]["rows"] == [["Patch", "4", "2"]]
    assert content == before
    content["scaffolds"]["garden_record"] = title + "\nPatch   4   3"
    assert lesson_tables.issue(order, content)
    assert "visual" not in support.study_scaffolds(content["scaffolds"], False)["worked_examples"][0]


def test_print_guard_catches_shattered_text_and_an_orphan_footer():
    from src.lms_agents.tools.lesson_archive import _broken_text_page

    assert _broken_text_page("\n".join("Lengthandwidth"))
    assert _broken_text_page("\nMade with Lulia Lesson Lab\n")
    assert not _broken_text_page("Match each letter.\nA\nB\nC\nD\nMade with Lulia Lesson Lab")
    assert not _broken_text_page("\n".join(str(n) for n in range(20)))
