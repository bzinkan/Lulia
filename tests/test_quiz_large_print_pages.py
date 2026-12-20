"""Large-print assessment directions, public examples and key totals stay with their pages."""

import pymupdf
from playwright.sync_api import sync_playwright

from src.lms_agents.tools.lesson_archive import File, _letter_pages, _pdf
from src.lms_agents.tools.lesson_downloads import Material


def _material():
    table = dict(type="data_table", headers=["Court", "Length in meters", "Width in meters"],
                 rows=[["Willow", 8, 4], ["Cedar", 7, 5], ["Maple", 6, 3], ["Pine", 9, 2]],
                 repeat_with_questions=[1])
    scaffolds = dict(
        worked_example=dict(problem="Where does the table list the court names?",
                            steps=["Read the headings.", "Find the heading for a place rather than a measurement."],
                            answer="The court names appear under Court."),
        vocabulary_box=[dict(term="heading", definition="Words at the top of a column that tell what it lists.")],
        graphic_organizer=dict(title="Space for a comparison",
                               steps=["First court: ____________________", "Second court: ____________________",
                                      "My comparison: ____________________"]),
        self_check_prompt="Does each measurement have a unit? Can someone follow your comparison?")
    question = dict(
        question_number=1, points=1, question_type="open_response", difficulty="hard",
        question_text="Compare covering Maple and Pine with walking once around each court. Use the grids to "
                      "calculate both measurements for each court, with units. Explain what matches and what "
                      "differs using the terms area and perimeter.",
        visual=dict(type="rectangle_grid", name="Maple", rows=3, columns=6, compare="Pine",
                    other_rows=2, other_columns=9, unit="m"),
        answer="Maple and Pine each cover 18 square meters. Maple's perimeter is 18 meters. Pine's perimeter "
               "is 22 meters. Covering either court takes the same area, but walking around Pine takes a "
               "longer distance because its perimeter is greater.",
        explanation="Check the student's comparison. Require separate calculations with labels for the surface "
                    "and the boundary. A correct area comparison identifies the equal areas. A correct perimeter "
                    "comparison names the longer boundary. Accept a drawing with labeled dimensions and a count "
                    "of equal rows, repeated addition, or an equivalent multiplication sentence. The starting "
                    "corner is not an edge. Check that every side is counted exactly once. Look for both "
                    "horizontal and vertical lengths. Accept any order of addition. Record partial understanding "
                    "if the response correctly compares only one measure.",
        criteria=["Check the calculations and units for both courts and the explanation of each comparison."])
    content = dict(title="Independent Quiz: Justifying Court Measurements and Comparisons",
                   instructions="Work on your own, and use units with every measurement. You may finish later without penalty.",
                   layout=dict(text_size="large", work_space="large"), scaffolds=scaffolds,
                   reference_visual=table, questions=[question])
    return Material("fri", "quiz_test", dict(
        output_template_id="quiz_test", design_theme="illustrated", content_json=content, answer_key=None,
        work_order=dict(output_template_id="quiz_test", grade_level="4", subject="Math")))


def test_large_quiz_preserves_the_cover_response_space_and_key_total():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, service_workers="block")
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            for teacher in (False, True):
                item = File("quiz.pdf", _material(), teacher)
                raw = _pdf(page, _letter_pages(item), item)
                with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                    assert len(pdf) == 2
                    cover, task = [s.get_text() for s in pdf]
                    assert "Worked Example" in cover and "My comparison" in cover and "Vocabulary" in cover
                    assert "Length in meters" in cover and "Length in meters" in task
                    assert "Compare covering" in task and ("Total: 1" in task) == teacher
                    assert ("18 square meters" in task) == teacher and ("Check Yourself" in task) != teacher
                assert page.locator(".question .question-visual svg").count() == 1
                if teacher:
                    assert page.locator(".key-answer").evaluate("e => Number(getComputedStyle(e).zoom)") == 1.2
                    assert page.locator(".answer-key-answer").evaluate("e => Number(getComputedStyle(e).zoom)") == 1
                else:
                    assert page.locator(".answer-lines-multi .line").count() == 4
                    assert page.locator(".answer-lines-multi").evaluate("e => parseFloat(getComputedStyle(e).paddingTop)") >= 230
        finally:
            browser.close()


def _grid_quiz():
    material = _material()
    content = material.row["content_json"]
    content["instructions"] += " Each cell edge represents 1 m; each cell represents 1 m²."
    content["scaffolds"] = {}
    content["reference_visual"]["repeat_with_questions"] = [1, 2, 3, 4, 5]
    prompt = content["questions"][0]
    first = dict(prompt, question_type="performance",
                 question_text="Label all four sides of Maple on the paper grid. Bracket one side and write "
                               "how many meter edges you counted there.",
                 visual=dict(type="rectangle_grid", name="Maple", rows=3, columns=6, unit="m", unmarked=True))
    content["questions"] = [first] + [dict(prompt, question_number=i) for i in range(2, 6)]
    return material


def test_grid_layout_requires_an_immediately_repeated_table_on_the_student_copy():
    def shares_table(material, teacher=False):
        return 'class="page sheet quiz-grid-start"' in _letter_pages(File("quiz.pdf", material, teacher))

    item = _grid_quiz()
    assert shares_table(item)
    assert not shares_table(item, teacher=True)
    for changes in (
        {"passage": {"title": "Court project", "text": "A group measured several nearby courts."}},
        {"scaffolds": _material().row["content_json"]["scaffolds"]},
        {"layout": {"text_size": "extra_large", "work_space": "large"}},
    ):
        material = _grid_quiz()
        material.row["content_json"].update(changes)
        assert not shares_table(material)
    item.row["content_json"]["reference_visual"]["repeat_with_questions"] = [2, 3, 4, 5]
    assert not shares_table(item)


def test_repeated_quiz_table_shares_first_page_with_grid_and_full_size_drawing_space():
    item = File("quiz.pdf", _grid_quiz(), False)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, service_workers="block")
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            raw = _pdf(page, _letter_pages(item), item)
            first = page.locator(".question").first
            assert first.locator(".answer-lines-multi").evaluate("e => parseFloat(getComputedStyle(e).paddingTop)") >= 230
            assert first.locator(".question-text").evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 22
            assert first.locator(".question-visual svg").count() == 1
            with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                assert len(pdf) == 5
                for i, sheet in enumerate(pdf):
                    text = " ".join(sheet.get_text().split())
                    assert ("Label all four" if i == 0 else "Compare covering") in text
                    assert text.count("Length in meters") == 1 and "18 square meters" not in text
                    lines = [d["rect"] for d in sheet.get_drawings() if d["rect"].width > 500 and d["rect"].height < 4]
                    assert len(lines) == (7 if i == 0 else 4)
                    assert all(b.y0 - a.y0 >= 25 for a, b in zip(lines, lines[1:]))
                assert "You may finish later without penalty." in " ".join(pdf[0].get_text().split())
        finally:
            browser.close()
