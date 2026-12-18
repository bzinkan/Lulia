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


def test_class_counts_and_direct_request():
    from src.lms_agents.tools.create_orchestrator import practice_count
    cls = {"question_counts": {"worksheet": 6}, "grade_level": "K"}
    assert practice_count("worksheet", None, {}, cls) == 6
    assert practice_count("worksheet", 4, {}, cls) == 4
    assert practice_count("worksheet", None, {"template_id": "exit_ticket", "question_count": 3}, cls) == 6
    assert practice_count("worksheet", None, {}, None) > 0
