"""Print regressions from the grade 9 Algebra and grade 10 science and geometry packets."""
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

from src.lms_agents.tools import assignment_docx, assignment_pptx, google_exports, sheet_looks, template_renderer


def _row(stem, **q):
    return {"title": "Practice", "output_template_id": "worksheet",
            "work_order": {"grade_level": "9", "subject": "Mathematics", "class_name": "Algebra 1"},
            "content_json": {"title": "Practice", "questions": [{"question_number": 1, "question_text": stem, **q}]}}


def test_print_and_office_preserve_equations_and_inline_choices():
    stem = "Graph the system.\ny = x^2\ny = 3x\nWhich graph fits? A. First graph  B. Second graph  C. Neither"
    row = _row(stem)
    original = deepcopy(row)
    expected = "Graph the system.\ny = x²\ny = 3x\nWhich graph fits?\nA. First graph\nB. Second graph\nC. Neither"
    html = template_renderer.render_template("worksheet", row["content_json"], meta=sheet_looks.meta_from(row["work_order"]))
    assert expected in html and "white-space: pre-line" in html
    assert "Grade 9 · Algebra 1" in html
    parts = assignment_docx.sheet_parts(row)
    assert parts["groups"][0]["questions"][0]["text"] == expected
    word = assignment_docx.build_docx_bytes(row, pictures=False)
    with ZipFile(BytesIO(word)) as archive:
        assert archive.read("word/document.xml").count(b"<w:br/>") >= 5
    practice = next(s for s in assignment_pptx.deck_outline(row["content_json"], row["work_order"]) if s["kind"] == "practice")
    assert practice["text"] == expected
    assert row == original


def test_form_preserves_equations_and_removes_only_real_structured_choices():
    options = ["red", "blue"]
    for stem in ("Identify the curve.\ny = x^2 Choose one: red  |  blue",
                 "Identify the curve.\ny = x^2? A. red  B. blue"):
        row = _row(stem, options=options, answer="blue")
        plan = google_exports.form_plan(row)
        item = plan["items"][-1]
        # A Form's title is one line (Google refuses a line break in it), so the equation is the line under it.
        assert item["title"].endswith("Identify the curve.") and item["description"].startswith("y = x²")
        assert "red" not in item["title"] + item["description"]
        question = item["questionItem"]["question"]
        assert [o["value"] for o in question["choiceQuestion"]["options"]] == options
        assert question["grading"]["correctAnswers"]["answers"] == [{"value": "blue"}]


def test_notation_leaves_phase_names_prose_and_longer_exponents_alone():
    from src.lms_agents.tools.sheet_text import notation
    assert notation("G1 phase: 6CO2 + 6H2O → C6H12O6 + 6O2.") == "G1 phase: 6CO₂ + 6H₂O → C₆H₁₂O₆ + 6O₂."
    assert notation("x^2, x^3, x^20, x^2.5") == "x², x³, x^20, x^2.5"
    assert notation("Use sine A and x^2.", 8) == "Use sine A and x²."
    assert notation("Use sine A and cosine 42°. A tangent line touches the circle.") == "Use sin A and cos 42°. A tangent line touches the circle."


def test_graphs_share_rows_but_written_solutions_get_space():
    row = _row("Graph y = x^2.", visual={"type": "coordinate_grid"})
    q = row["content_json"]["questions"][0]
    row["content_json"]["questions"] = [dict(q, question_number=i) for i in range(1, 9)] + [
        {"question_number": 9, "question_text": "Solve the system by substitution. Show your steps."},
        dict(q, question_number=10, question_text="Graph y = x^2, then explain how symmetry checks your graph.")]
    html = template_renderer.render_template("worksheet", row["content_json"], meta=sheet_looks.meta_from(row["work_order"]))
    assert html.count('<div class="q-row">') == 4
    assert html.count('class="math-work-space"') == 2
    elem = template_renderer.render_template("worksheet", row["content_json"], meta={"grade": "4", "subject": "Math"})
    assert 'class="math-work-space"' not in elem


def test_choices_after_a_system_of_equations_in_a_quiz_and_study_guide():
    cases = (
        ("quiz_test", "Which pair solves both equations? Show your check.\ny = x + 2\ny = 2x + 1\n"
         "A. (1, 3)    B. (2, 4)    C. (3, 1)"),
        ("study_guide", "Choose the solution to the system and check it in both equations.\ny = 2x\ny = x + 2\n"
         "A. (1, 2)   B. (2, 4)   C. (4, 2)"),
    )
    for template, stem in cases:
        row = _row(stem)
        expected = stem.split("\nA.")[0] + "\n" + "\n".join(part.strip() for part in stem.split("\n")[-1].split("  ") if part.strip())
        for key in (True, False):
            html = template_renderer.render_template(template, row["content_json"], answer_key=key,
                                                     meta=sheet_looks.meta_from(row["work_order"]))
            assert expected in html
    from src.lms_agents.tools.sheet_text import question_lines
    prose = "Compare their accounts.\nA. Smith and B. Jones give different dates."
    assert question_lines(prose) == prose


def test_worked_example_equations_keep_their_breaks_on_the_sheet_and_in_office():
    problem = "Use substitution to solve:\ny = 2x + 2\nx + y = 11"
    row = _row("Solve a system.")
    example = {"problem": problem, "steps": ["Substitute.", "Solve for x."]}
    row["content_json"].update(scaffolds={"worked_example": example}, deck={"worked_example": example})
    for teacher in (False, True):
        html = template_renderer.render_template("worksheet", row["content_json"], answer_key=teacher,
                                                 meta=sheet_looks.meta_from(row["work_order"]))
        assert problem in html and ".scaffold > div" in html
    from docx import Document
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, pictures=False)))
    from docx.text.paragraph import Paragraph
    assert any(Paragraph(p, doc).text == problem for p in doc.element.xpath(".//w:p"))
    from pptx import Presentation
    data, _ = assignment_pptx.build_editable_pptx_bytes({**row, "output_template_id": "slide_deck"}, pictures=False)
    deck = Presentation(BytesIO(data))
    assert any(problem.replace("\n", "\v") in shape.text for slide in deck.slides
               for shape in slide.shapes if shape.has_text_frame)
