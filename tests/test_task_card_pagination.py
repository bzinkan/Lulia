"""Illustrated task cards and their key keep cutting directions with the final card."""
import fitz
import pytest

from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
from src.lms_agents.tools.template_renderer import render_template


@pytest.mark.parametrize("n,teacher", [(6, False), (5, False), (6, True)])
def test_cutting_instructions_stay_with_final_row(n, teacher):
    sizes = [(8, 4), (9, 2), (6, 3), (7, 5), (8, 4), (6, 3)]
    questions = []
    for i, (x, y) in enumerate(sizes[:n], 1):
        grid = dict(type="rectangle_grid", name=f"Site {i}", columns=x, rows=y, unit="m")
        if i > 4:
            grid.update(compare="Park", other_columns=7 if i == 5 else 9, other_rows=5 if i == 5 else 2)
        text = (f"Site {i} is {x} meters long and {y} meters wide. Each grid square covers one square meter. "
                "Write a multiplication equation for its area. Explain what each factor counts.")
        questions.append(dict(question_number=i, question_text=text, visual=grid,
                              answer=f"{x} across in each of {y} rows covers {x*y} square meters."))
    content = {"title": "Court area", "questions": questions,
               "instructions": "Find area. Use a detail from the grid to support your reasoning."}
    html = render_template("task_cards", content, teacher, meta={"grade": "4", "subject": "Math"})
    assert '<div class="keep"><div class="card-grid card-grid-6' in html
    with fitz.open(stream=html_to_pdf_bytes(html), filetype="pdf") as doc:
        pages = [" ".join(page.get_text().split()) for page in doc]
        footer = [p for p in pages if "Cut along card borders" in p]
        assert len(footer) == 1 and f"Site {n}" in footer[0]
        assert ("Recording Sheet" in pages[-1]) is (not teacher)
        assert all(any(f"Site {i}" in p for p in pages) for i in range(1, n + 1))
