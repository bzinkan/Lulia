"""An independent quiz must have its evidence and keep solutions private, even in the PDF."""

from copy import deepcopy

import pymupdf
from playwright.sync_api import sync_playwright

from src.lms_agents.tools.lesson_archive import File, _letter_pages, _pdf
from src.lms_agents.tools.lesson_downloads import Material
from src.lms_agents.tools.template_renderer import _render_scaffolds, render_quiz_test


def _quiz():
    table = dict(type="data_table", headers=["Site", "Length", "Width"], rows=[["Park", 7, 3], ["Gate", 5, 2]])
    answer = "Sketch:\n" + "\n".join(["□ □ □ □ □ □ □"] * 3) + "\nThe park covers 21 square meters."
    return dict(title="Garden check", minutes=19, instructions="Use the measurements below.",
                reference_visual={**table, "repeat_with_questions": [1, 2]},
                scaffolds=dict(worked_example=dict(teacher_only=True, problem="Private practice", answer="Private result"),
                               vocabulary_box=[dict(term="Square meter"), dict(term="Private note", teacher_only=True)]),
                questions=[
                    dict(question_number=1, question_type="short_answer", points=1, answer=answer,
                         question_text="Sketch the park and find its area.",
                         visual=dict(type="rectangle_grid", name="Park", rows=3, columns=7, unit="m")),
                    dict(question_number=2, question_type="short_answer", points=1, answer="10 square meters",
                         question_text="Find the gate area.", visual=table)])


def test_reference_appears_with_directions_and_beside_each_prompt_only_once():
    quiz = _quiz()
    original = deepcopy(quiz)
    student = render_quiz_test(quiz, {})
    assert student.count('<table class="visual-table"') == 3
    assert student.count('<div class="quiz-visuals">') == 1
    assert "Square meter" in student and "Private" not in student and "21 square meters" not in student
    assert "Private result" in render_quiz_test(quiz, {}, True)
    assert quiz == original
    quiz["scaffolds"]["teacher_only"] = True
    assert _render_scaffolds(quiz) == ("", "")
    assert "Private note" in _render_scaffolds(quiz, True)[0]


def test_unusable_or_private_reference_is_not_added_and_time_is_not_duplicated():
    quiz = _quiz()
    quiz["instructions"] = "You have 19 minutes."
    quiz["reference_visual"]["teacher_only"] = True
    student = render_quiz_test(quiz, {})
    assert student.count("19 minutes") == 1
    assert student.count('<table class="visual-table"') == 1  # the second task's own table
    assert render_quiz_test(quiz, {}, True).count('<table class="visual-table"') == 3
    quiz["reference_visual"].update(teacher_only=False, rows=[["bad row"]])
    quiz["minutes"] = -1
    student = render_quiz_test(quiz, {})
    assert "bad row" not in student and "-1 minute" not in student


def test_download_preserves_duration_measurements_and_three_separate_rows_of_seven():
    content = _quiz()
    key = dict(answer_key=[dict(question_number=q["question_number"], correct_answer=q["answer"], points=1)
                           for q in content["questions"]], total_points=2)
    material = Material("fri", "quiz_test", dict(
        output_template_id="quiz_test", content_json=content, answer_key=key, design_theme="retro_earth",
        work_order=dict(subject="Mathematics", grade_level="4", output_template_id="quiz_test")))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, service_workers="block")
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            for teacher in (False, True):
                item = File("quiz.pdf", material, teacher)
                raw = _pdf(page, _letter_pages(item), item)
                with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                    texts = [sheet.get_text() for sheet in pdf]
                    assert "19 minutes" in texts[0] and "Length" in texts[0]
                    assert all("Length" in t for t in texts if "Sketch the park" in t or "Find the gate" in t)
                    combined = "\n".join(texts)
                    assert "Sketch the park" in combined and "Find the gate" in combined
                    assert ("Private practice" in combined) == teacher
                    assert ("21 square meters" in combined) == teacher
                    counts = [line.count("□") for line in combined.splitlines() if "□" in line]
                    assert counts == ([7, 7, 7] if teacher else [])
        finally:
            browser.close()
