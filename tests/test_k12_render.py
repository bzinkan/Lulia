"""Readability and choice of layout must be independent of classroom membership."""
from src.lms_agents.tools.content_quality_gate import score_assignment_payload
from src.lms_agents.tools import sheet_looks


def test_grade_fit_depends_on_student_reading_load_not_class_id():
    simple = {"grade_level": "K", "questions": [{"question_text": "Circle the sun."}]}
    hard = {"grade_level": "K", "questions": [{"question_text": " ".join(["investigate"] * 40)}]}
    def fit(a):
        return score_assignment_payload(a)["grade_fit_score"]
    assert fit(simple) == fit(dict(simple, class_id="1"))
    assert fit(simple) > fit(hard)
    assert fit(hard) == fit(dict(hard, class_id="2"))


def test_manual_template_overrides_grade_without_altering_work_order():
    options = {"illustrated": "cut_paper", "workbook": "workbook", "academic": "academic"}
    for key, look in options.items():
        assert key in sheet_looks.PRINT_LOOKS
        assert sheet_looks.look_for({"grade": "7"}, sheet_looks.base_theme(key)) == look
    assert sheet_looks.look_for({"grade": "7"}, sheet_looks.base_theme("ink_saver")) == "field_notes"


def test_number_line_slides_give_the_diagram_space_and_specific_nonleading_prompts():
    from src.lms_agents.tools.slide_practice import math_steps, math_prompt_width
    question = "Which two numbers are marked on the number line?"
    assert math_prompt_width(12, question, True) <= 5
    assert math_prompt_width(12, question, False) == 12
    steps = math_steps(question, grade="4")
    assert "interval" in steps[0] and "left" in steps[1] and "right" in steps[2]
    assert not any(x.isdigit() for x in " ".join(steps))
    gap = "Find the distance between the two tick marks."
    assert math_prompt_width(12, gap, True) <= 5
    assert "scale" in math_steps(gap, grade="4")[0]
    assert "left" not in math_steps("Mark the sum on a number line.", grade="5")[1]


def test_html_answer_keys_and_visual_capture_keep_the_manual_layout():
    from src.lms_agents.tools import template_renderer as renderer, visual_images
    for theme, expected in sheet_looks.MANUAL_LAYOUTS.items():
        content = {"title": "Distance", "questions": [
            {"question_number": 1, "question_text": "What is 3 plus 4?", "answer": "7"}]}
        for key in [False, True]:
            page = renderer.render_template("worksheet", content, theme=theme, answer_key=key, meta={"grade": "7"})
            assert f'class="sheet-body look-{expected}"' in page
        _, css_class, current = visual_images.sheet_css({"grade": "7"}, theme)
        assert current == expected and css_class == "sheet-body look-" + expected


def test_class_counts_and_direct_request():
    from src.lms_agents.tools.create_orchestrator import practice_count
    cls = {"question_counts": {"worksheet": 6}, "grade_level": "K"}
    assert practice_count("worksheet", None, {}, cls) == 6
    assert practice_count("worksheet", 4, {}, cls) == 4
    assert practice_count("worksheet", None, {"template_id": "exit_ticket", "question_count": 3}, cls) == 6
    assert practice_count("worksheet", None, {}, None) > 0
