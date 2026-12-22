"""An opted-in unit prints only its verified inputs next to the matching grid tasks."""
from copy import deepcopy
from io import BytesIO

from docx import Document
import pytest

from src.lms_agents.tools import assignment_docx, sheet_looks, template_renderer, unit_references


def _row(kind="worksheet"):
    record = [["Garden", "Length in meters", "Width in meters"], ["Elm", 5, 3], ["Oak", 7, 6], ["Ash", 9, 2]]
    order = dict(package_mode="unit", grade_level="4", subject="Math", output_template_id=kind,
                 lesson_collection=dict(record=record, caption="Private caption"))
    questions = [
        dict(question_number=1, question_type="short_answer", points=1,
             question_text="Use the table to label Elm's grid.", answer="Private Elm result",
             visual=dict(type="rectangle_grid", name="Elm", columns=5, rows=3, unit="m")),
        dict(question_number=2, question_type="short_answer", points=1,
             question_text="Compare Oak and Ash. Explain how you know.", answer="Private comparison",
             visual=dict(type="rectangle_grid", name="Oak", columns=7, rows=6, unit="m",
                         compare="Ash", other_columns=9, other_rows=2))]
    content = dict(title="Compare garden sizes", questions=questions, instructions="Use the garden record.")
    if kind == "homework_packet":
        content.update(packet_nights=["mon", "thu"], scaffolds={"garden_record": dict(
            columns=record[0], rows=deepcopy(record[1:]), caption="Private note")})
    return dict(output_template_id=kind, work_order=order, content_json=content, design_theme="illustrated",
                answer_key={"answer_key": [dict(question_number=q["question_number"], correct_answer=q["answer"],
                                                points=1) for q in questions]})


@pytest.mark.parametrize("kind", ["worksheet", "homework_packet"])
def test_readers_need_the_explicit_opt_in_and_only_print_the_approved_cells(kind):
    row = _row(kind)
    order, content = row["work_order"], row["content_json"]
    original = deepcopy(row)
    assert not unit_references.public_table(order, content)
    assert row == original
    assert unit_references.ensure_table(order, content)
    assert content["questions"] == original["content_json"]["questions"]
    assert order == original["work_order"] and row["answer_key"] == original["answer_key"]
    assert unit_references.public_table(order, content) == order["lesson_collection"]["record"]
    assert assignment_docx.docx_key("a", row, "student") != assignment_docx.docx_key("a", original, "student")
    opted_in = deepcopy(row)
    assert unit_references.ensure_table(order, content) and opted_in == row
    if kind == "worksheet":
        content["reference_visual"]["rows"][0][1] = "5"  # safe numeric text in a model-produced row
    for variant in ("student", "teacher"):
        teacher = variant == "teacher"
        html = template_renderer.render_template(kind, content, answer_key=teacher,
                                                 theme="illustrated", meta=sheet_looks.meta_from(order))
        assert "Private caption" not in html and "Private note" not in html
        assert ("Private Elm result" in html) == teacher
        assert html.count('<table class="visual-table"') == (1 if kind == "worksheet" else 2)
        assert html.count("<td>Elm</td>") == html.count("<td>Ash</td>") == 1
        if kind == "homework_packet":
            # Every detached teacher page needs its own heading. No separate title leaf.
            assert html.count('class="night-key-title"') == (2 if teacher else 0)
            if teacher:
                assert html.count("Compare garden sizes — Answer Key") == 3  # HTML title and both nights
                assert html.index('class="keep"') < html.index('class="night-key-title"')
        if kind == "worksheet":
            assert 'class="measured-pair"' in html
        doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, variant, pictures=False)))
        labels = [[r.cells[0].text for r in t.rows[1:]] for t in doc.tables if t.cell(0, 0).text == "Garden"]
        assert labels == ([["Elm", "Oak", "Ash"]] if kind == "worksheet"
                          else [["Elm", "Oak", "Ash"], ["Elm"], ["Oak", "Ash"]])
        assert ("Private Elm result" in doc._element.xml) == teacher
        assert "Private caption" not in doc._element.xml and "Private note" not in doc._element.xml


@pytest.mark.parametrize("kind", ["worksheet", "homework_packet"])
@pytest.mark.parametrize("defect", ["hidden", "wrong_cell", "unapproved", "changed_grid", "factor", "disabled"])
def test_mismatched_or_private_sources_are_not_resurrected(kind, defect):
    row = _row(kind)
    order, content = row["work_order"], row["content_json"]
    assert unit_references.ensure_table(order, content)
    ref = content["reference_visual"] if kind == "worksheet" else content["scaffolds"]["garden_record"]
    if defect == "hidden":
        ref["teacher_only"] = True
    elif defect == "wrong_cell":
        ref["rows"][0][2] = 85
    elif defect == "unapproved":
        order["package_mode"] = "lesson"
    elif defect == "changed_grid":
        content["questions"][0]["visual"]["rows"] = 4
    elif defect == "factor":
        order["lesson_collection"]["record"][0][1] = "Area"
    elif kind == "worksheet":
        ref["repeat_with_questions"] = [True]
    else:
        ref["repeat_each_night"] = False
    original = deepcopy(row)
    assert not unit_references.ensure_table(order, content)
    assert not unit_references.public_table(order, content)
    assert row == original


def test_missing_packet_record_can_be_added_only_for_matching_nights():
    row = _row("homework_packet")
    order, content = row["work_order"], row["content_json"]
    content.pop("scaffolds")
    assert unit_references.ensure_table(order, content)
    assert content["scaffolds"]["measurement_record"]["repeat_each_night"] is True
    other = deepcopy(order["lesson_collection"]["record"])
    other[-1][-1] = 3
    order["unit_sequence"] = [order["lesson_collection"], {"record": other}]
    assert not unit_references.public_table(order, content)


def test_named_row_lookup_gets_a_second_copy_of_the_same_record():
    row = _row()
    order, content = row["work_order"], row["content_json"]
    content["questions"][1]["question_text"] = "Which entry in Ash’s row matches the short side?"
    assert unit_references.ensure_table(order, content)
    assert content["reference_visual"]["repeat_with_questions"] == [1, 2]
    content["questions"][1]["question_text"] = "Use the matching row to check the length."
    html = template_renderer.render_template("worksheet", content, theme="illustrated", meta=sheet_looks.meta_from(order))
    assert html.count('class="measured-pair"') == 2 and html.count("<td>Elm</td>") == 2
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, "student", pictures=False)))
    assert len(doc.tables) == 2 and all(t.cell(3, 0).text == "Ash" for t in doc.tables)


def test_night_glossary_excludes_hidden_and_unscheduled_words():
    row = _row("homework_packet")
    order, content = row["work_order"], row["content_json"]
    assert unit_references.ensure_table(order, content)
    content["scaffolds"]["vocabulary_box"] = dict(
        mon="An edge runs between two corners.", tue="Unscheduled", thu=dict(teacher_only=True, text="Private"))
    html = template_renderer.render_template("homework_packet", content, theme="illustrated", meta=sheet_looks.meta_from(order))
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, "student", pictures=False)))
    for text in (html, doc._element.xml):
        assert "An edge runs between two corners." in text
        assert "Unscheduled" not in text and "Private" not in text
