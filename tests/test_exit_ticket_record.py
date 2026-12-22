"""Exit tickets can depend on public measurement rows or blank response columns."""
from copy import deepcopy

import pymupdf
from playwright.sync_api import sync_playwright

from src.lms_agents.tools import sheet_looks
from src.lms_agents.tools.lesson_archive import File, _letter_pages, _pdf
from src.lms_agents.tools.lesson_downloads import Material
from src.lms_agents.tools.template_renderer import render_exit_ticket


def _ticket(comparison):
    record = [["Court", "Length in meters", "Width in meters"],
              ["Willow", 8, 4], ["Cedar", 7, 5], ["Maple", 6, 3], ["Pine", 9, 2]]
    shared = dict(record=record, caption="Private caption", example="Private example")
    order = dict(output_template_id="exit_ticket", subject="Math", grade_level="4",
                 package_mode="unit", lesson_collection=shared)
    organizer = dict(columns=record[0], rows=record[1:], caption="Private note")
    prompts = ["Use Pine’s row to label opposite sides. Explain why the labels match.",
               "Trace the top of Pine. Count the edges and dots. Why are the counts different?"]
    grids = [dict(type="rectangle_grid", name="Pine", columns=9, rows=2, unit="m", edge_dots=d)
             for d in (False, True)]
    if comparison:
        organizer = dict(columns=["Court", "Perimeter in meters", "Area in square meters"],
                         rows=[[name, "", ""] for name, _, _ in record[1:]])
        prefix = ("Court: Length in meters, Width in meters\nWillow: 8, 4\nCedar: 7, 5\nMaple: 6, 3\nPine: 9, 2\n\n"
                  "Each grid cell represents 1 m². Each cell edge represents 1 m.\n")
        prompts = [prefix + "Which equal-boundary court covers more space, Cedar or Willow? Check both perimeters "
                   "and both areas in the comparison chart. Explain your choice using the term area and the rows of cells.",
                   prefix + "Which equal-area court has the longer boundary, Pine or Maple? Check both areas and both "
                   "perimeters in the comparison chart. Explain your choice using the term perimeter and the grids’ outside edges."]
        grids = [dict(type="rectangle_grid", unit="m", name=a, columns=b, rows=c,
                      compare=d, other_columns=e, other_rows=f)
                 for (a, b, c), (d, e, f) in ((record[1], record[2]), (record[3], record[4]))]
    questions = [dict(question_number=i, question_text=text, visual=grid, question_type="short_answer",
                      difficulty="medium", answer=f"Solution {i}. Show calculations and units for each court to justify the result.")
                 for i, (text, grid) in enumerate(zip(prompts, grids), 1)]
    return order, dict(title="Compare the Courts", instructions="Use the grids. Show your calculations with units.",
                       scaffolds=dict(graphic_organizer=organizer, worked_example="Private solution"), questions=questions)


def _print(order, content):
    return render_exit_ticket(content, dict(work_order_meta=sheet_looks.meta_from(order)))


def test_named_row_requires_an_explicit_reference_and_approved_dimension_record():
    order, content = _ticket(False)
    original = deepcopy((order, content))
    html = _print(order, content)
    assert html.count('<table class="visual-table"') == 1 and "<td>Pine</td>" in html
    assert "Private" not in html and "Solution" not in html and (order, content) == original
    for change in (dict(package_mode="lesson"), dict(output_template_id="warm_up"),
                   dict(lesson_collection={**order["lesson_collection"], "teacher_only": True}),
                   dict(lesson_collection=dict(record=[["Court", "Length in meters", "Answer"], ["Pine", 9, 2]]))):
        assert "ticket_record" not in sheet_looks.meta_from({**order, **change})
    for text in ("Use the court grid.", "Use Oak's row.", "Use Pine's row.\nPine: 9, 2"):
        content["questions"][0]["question_text"] = text
        assert '<table class="visual-table"' not in _print(order, content)
    content["questions"][0].update(question_text="Use Pine's row.",
                                   visual=dict(type="data_table", headers=["Court", "Length"], rows=[["Pine", 9]]))
    html = _print(order, content)
    assert html.count('<table class="visual-table"') == html.count('class="half-page ticket"')
    assert "Width in meters" not in html


def test_comparison_keeps_every_stem_if_any_given_or_blank_is_unsafe():
    order, content = _ticket(True)
    for change in (dict(teacher_only=True), dict(rows=[["Pine", "", ""]]),
                   dict(columns=["Court", "Perimeter in meters", "Private solution"])):
        trial = deepcopy(content)
        trial["scaffolds"]["graphic_organizer"].update(change)
        html = _print(order, trial)
        assert '<table class="visual-table"' not in html and "Private solution" not in html
        assert "Willow: 8, 4" in html
    trial = deepcopy(content)
    trial["scaffolds"]["graphic_organizer"]["rows"][0][1] = "24 m"
    html = _print(order, trial)
    assert "24 m" not in html and '<table class="visual-table"' not in html
    content["questions"][1]["question_text"] = content["questions"][1]["question_text"].replace("Pine: 9", "Pine: 8")
    html = _print(order, content)
    assert "Pine: 9" in html and "Pine: 8" in html and '<table class="visual-table"' not in html


def test_student_ticket_and_key_each_print_once_with_complete_table_and_both_grids():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, service_workers="block")
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            for comparison in (True, False):
                order, content = _ticket(comparison)
                row = dict(output_template_id="exit_ticket", design_theme="illustrated", work_order=order,
                           content_json=content, answer_key=None)
                material = Material("thu" if comparison else "mon", "exit_ticket", row)
                for teacher in (False, True):
                    item = File("ticket.pdf", material, teacher)
                    raw = _pdf(page, _letter_pages(item), item)
                    assert page.locator(".ticket table").count() == 1
                    assert page.locator(".ticket table td:empty").count() == (8 if comparison else 0)
                    assert page.locator(".question .question-visual svg").count() == 2
                    assert page.locator(".answer-lines-multi .line").count() == (0 if teacher else 4)
                    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                        assert len(pdf) == 1
                        text = pdf[0].get_text()
                        assert "Length in meters" in text and "Pine" in text and "Private" not in text
                        assert ("Solution 2" in text) == teacher
                        if comparison:
                            assert "Area in square meters" in text and "Perimeter in meters" in text
                            assert "Willow: 8, 4" not in text and "outside edges" in text
                            assert text.count("1 m.\nWhich") == 2
        finally:
            browser.close()
