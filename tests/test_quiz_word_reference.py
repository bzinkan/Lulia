"""The editable quiz must carry the same evidence and privacy boundaries as print."""
from copy import deepcopy
from io import BytesIO

from docx import Document

from src.lms_agents.tools import assignment_docx


def test_form_plan_preserves_student_references_while_leaving_the_diagram_slot_free():
    from src.lms_agents.tools import google_exports as ge
    row = _row()
    before = deepcopy(row)
    plan = ge.checked_form_plan(row)
    assert plan == ge.checked_form_plan(row, preview=True)
    assert row == before
    assert "Private" not in str(plan)
    assert "19 minutes" in plan["description"]
    assert plan["points"] == 3 and len(plan["asks"]) == 3
    first, second, _ = plan["asks"]
    refs = [item for item in plan["items"] if item["title"].startswith("Reference")]
    assert len(refs) == 2 and plan["items"][first - 1] == refs[1]
    assert all("Width in meters: 3" in r["description"] for r in refs)
    assert {pos for pos, _ in plan["pictures"]} == {first, second}
    alt = {pos: ge._form_image_description(v) for pos, v in plan["pictures"]}
    assert "7 columns" in alt[first] and "Park" in alt[second]
    assert ge._form_image_description({"artwork": "png", "caption": "Garden"}) == "Garden"
    original = ge.source_export_fingerprint(row)
    row["content_json"]["reference_visual"]["teacher_only"] = True
    assert original != ge.source_export_fingerprint(row)
    assert not any(i["title"].startswith("Reference") for i in ge.checked_form_plan(row)["items"])


def test_forms_refuse_a_broken_public_reference():
    import pytest
    from src.lms_agents.tools import google_exports as ge
    row = deepcopy(_row())
    row["content_json"]["reference_visual"]["rows"] = [["Park", 7]]
    with pytest.raises(assignment_docx.DocxUnavailable, match="reference table"):
        ge.checked_form_plan(row)


def test_form_study_guide_keeps_visible_text_and_catches_unsupported_example_images():
    import pytest
    from src.lms_agents.tools import google_exports as ge
    row = _row()
    row["output_template_id"] = "study_guide"
    content = row["content_json"]
    content.pop("reference_visual")
    sc = content["scaffolds"]
    sc.update(vocabulary_box="Opposite sides face each other.", worked_examples=[
        {"problem": "Trace the boundary.", "steps": ["Start at the dot."]},
        {"problem": "Private worked example", "teacher_only": True}])
    plan = ge.checked_form_plan(row)
    assert "Opposite sides" in str(plan) and "Start at the dot." in str(plan) and "Private" not in str(plan)
    sc["worked_examples"][0]["visual"] = content["questions"][0]["visual"]
    for preview in (True, False):
        with pytest.raises(assignment_docx.DocxUnavailable, match="Word or PDF"):
            ge.checked_form_plan(row, preview=preview)


def _row():
    table = dict(type="data_table", headers=["Site", "Length in meters", "Width in meters"],
                 rows=[["Park", 7, 3], ["Gate", 5, 2]])
    grid = "\n".join(["□ □ □ □ □ □ □"] * 3)
    questions = [
        dict(question_number=1, question_type="short_answer", points=1, answer=f"Park sketch:\n{grid}\n21 m²",
             question_text="Sketch the park and find its area.", explanation=f"Three rows:\n{grid}",
             visual=dict(type="rectangle_grid", name="Park", rows=3, columns=7, unit="m")),
        dict(question_number=2, question_type="short_answer", points=1, answer="10 m²",
             question_text="Find the gate area.", visual=table),
        dict(question_number=3, question_type="short_answer", points=1, answer="3",
             question_text="Write three."),
    ]
    return dict(output_template_id="quiz_test", work_order=dict(grade_level="4", subject="Math"),
                content_json=dict(title="Garden check", minutes=19, instructions="Use the measurements below.",
                                  scaffolds=dict(worked_example=dict(teacher_only=True, problem="Private practice",
                                                                     answer="Private result"),
                                                 vocabulary_box=[dict(term="Square meter"),
                                                                 dict(term="Private note", teacher_only=True)]),
                                  questions=questions, reference_visual={**table, "repeat_with_questions": [1, 2]}),
                answer_key=dict(answer_key=[dict(question_number=q["question_number"], correct_answer=q["answer"],
                                                 points=1) for q in questions], total_points=3))


def test_editable_references_keep_question_pictures_and_hide_private_boxes():
    row = _row()
    original = deepcopy(row)
    for variant in ("student", "teacher"):
        doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, variant)))
        text = "\n".join([p.text for p in doc.paragraphs] + [cell.text for t in doc.tables for cell in t._cells])
        assert text.count("19 minutes") == 1 and "Use the measurements below." in text
        assert "Square meter" in text
        for word in ("Private practice", "Private result", "Private note", "21 m²"):
            assert (word in text) == (variant == "teacher")
        # Header and Q1 need native tables. Q2 already has the same table as a drawing.
        assert len(doc.inline_shapes) == 2
        references = [t for t in doc.tables if t.cell(0, 0).text == "Site"]
        assert len(references) == 2
        assert references[1].cell(1, 1).text == "7" and references[1].cell(2, 2).text == "2"
        assert references[1].cell(2, 2).paragraphs[0].paragraph_format.keep_with_next
        assert references[0].rows[0]._tr.xpath("./w:trPr/w:tblHeader")
        if variant == "student":
            assert doc._element.xpath(".//w:pBdr/w:between")
            picture = next(p for p in doc.paragraphs if p._p.xpath(".//w:drawing"))
            assert picture.paragraph_format.space_before.pt == 6
            before, after = doc._element.xpath(".//w:drawing")
            assert not before.xpath("ancestor::w:p/following-sibling::w:p[1]//w:between")
            assert after.xpath("ancestor::w:p/following-sibling::w:p[1]//w:between")
        if variant == "teacher":
            grids = [p for p in doc.paragraphs if "□" in p.text]
            assert len(grids) == 2
            assert all(p.paragraph_format.keep_together and p.text.count("□") == 21 for p in grids)
    assert row == original
    assert ".assessment3" in assignment_docx.docx_key("garden", row, "student")


def test_hidden_and_invalid_references_and_duplicate_duration():
    row = _row()
    content = row["content_json"]
    content["instructions"] = "You have 19 minutes."
    content["scaffolds"]["teacher_only"] = True
    content["reference_visual"]["teacher_only"] = True
    student = assignment_docx.sheet_parts(row)
    assert "Private" not in str(student) and not student["before"]
    assert student["instructions"] == content["instructions"]
    assert not student["reference_table"] and assignment_docx.sheet_parts(row, "teacher")["reference_table"]
    content["minutes"] = -1
    content["reference_visual"].update(teacher_only=False, rows=[["bad"]])
    student = assignment_docx.sheet_parts(row)
    assert not student["reference_table"] and "-1 minute" not in str(student)


def test_student_exports_bypass_caches_that_could_include_teacher_boxes():
    row = _row()
    row["output_template_id"] = "homework_packet"
    assert ".public-boxes" in assignment_docx.docx_key("a", row, "student")
    assert ".public-boxes" not in assignment_docx.docx_key("a", row, "teacher")
    assert "Private practice" not in str(assignment_docx.sheet_parts(row))
    assert "Private practice" in str(assignment_docx.sheet_parts(row, "teacher"))


def test_word_study_guide_includes_the_legacy_example_drawing_and_editable_table():
    row = _row()
    row["output_template_id"] = "study_guide"
    content = row["content_json"]
    content["questions"] = [content["questions"][-1]]
    content["questions"][0]["question_text"] = "Explain your answer."
    content["scaffolds"] = dict(
        garden_record="Garden   Length in meters   Width in meters\nGate   5   3\nPark   7   3",
        worked_example="Gate: Length in meters: 5; Width in meters: 3.\nTrace the boundary.\n"
                       "5 m\n●━┯━┯━┯━┯━┓\n┠         ┨\n┠         ┨ 3 m\n┗━┷━┷━┷━┷━┛\nTotal: 16 m.",
        vocabulary_box="Perimeter is the whole distance around the edge.",
        graphic_organizer="Trace the ______ until you reach the start.",
        worked_examples=[dict(teacher_only=True, problem="Private practice", answer="Private result")],
    )
    original = deepcopy(row)
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row)))
    text = "\n".join(cell.text for t in doc.tables for cell in t._cells)
    assert "Private" not in text and "┯" not in text
    assert "Trace the boundary." in text and "Total: 16 m." in text
    assert "Perimeter is the whole distance" in text and "Trace the ______" in text
    assert len(doc.inline_shapes) == 1 and "Gate" in doc.inline_shapes[0]._inline.docPr.get("descr")
    assert doc.tables[0].cell(0, 1).text == "Length in meters" and doc.tables[0].cell(2, 1).text == "7"
    assert len(doc._element.xpath(".//w:pBdr/w:between")) == 2
    assert next(p for p in doc.paragraphs if "Explain your answer." in p.text).paragraph_format.keep_together
    assert ".study3" in assignment_docx.docx_key("a", row, "student")
    assert row == original


def test_quiz_keeps_final_response_with_self_check():
    row = _row()
    row["content_json"]["scaffolds"] = {"self_check_prompt": "Check for units."}
    for role in ("student", "teacher"):
        doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, role, pictures=False)))
        i = next(i for i, p in enumerate(doc.paragraphs) if "Write three." in p.text)
        assert doc.paragraphs[i + 1].paragraph_format.keep_with_next
        heading, check = doc.tables[-1].cell(0, 0).paragraphs
        assert heading.paragraph_format.keep_with_next and check.text == "Check for units."


def test_word_respects_large_print_and_writing_room_and_private_guide():
    row = _row()
    old = assignment_docx.docx_key("a", row, "student")
    row["content_json"].update(layout={"text_size": "large", "work_space": "large"},
                               teacher_scoring_notes="Private scoring details")
    original = deepcopy(row)
    for variant in ("student", "teacher"):
        doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, variant, pictures=False)))
        text = "\n".join(cell.text for table in doc.tables for cell in table._cells)
        assert ("Private scoring details" in text) == (variant == "teacher")
        prompt = next(p for p in doc.paragraphs if "Write three." in p.text)
        assert prompt.runs[1].font.size.pt == 16
        spaces = [p.paragraph_format.line_spacing for p in doc.paragraphs if p._p.xpath("./w:pPr/w:pBdr")]
        if variant == "student":
            assert len(spaces) == 8 and max(v.inches for v in spaces) >= 2.4
        else:
            assert not spaces
    assert row == original and old != assignment_docx.docx_key("a", row, "student")
    row["key_corrections"] = {"3": "Different answer"}
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, "teacher", pictures=False)))
    assert "Private scoring details" not in doc._element.xml


def test_study_model_precedes_guided_notes_and_record_must_agree_with_the_unit():
    row = _row()
    row["output_template_id"] = "study_guide"
    record = [["Site", "Length in meters", "Width in meters"], ["Park", 7, 3], ["Gate", 5, 2]]
    row["work_order"].update(package_mode="unit", lesson_collection=dict(record=record))
    row["content_json"]["scaffolds"] = dict(
        site_record=dict(columns=record[0], rows=deepcopy(record[1:]), caption="Private caption"),
        worked_examples=[dict(problem="Count the sides.", steps=["Start at the dot."])],
        graphic_organizer=dict(title="Guided notes", steps=["One side is __ meters."]))
    doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, pictures=False)))
    assert [t.cell(0, 0).paragraphs[0].text for t in doc.tables] == ["Site", "How to", "Guided notes"]
    assert doc.tables[0].cell(1, 1).text == "7" and "Private caption" not in doc._element.xml
    source = row["content_json"]["scaffolds"]["site_record"]
    source["teacher_only"] = True
    assert not assignment_docx._study_record(row, False)
    source.update(teacher_only=False, rows=[["Park", 70, 3], ["Gate", 5, 2]])
    assert not assignment_docx._study_record(row, False)
