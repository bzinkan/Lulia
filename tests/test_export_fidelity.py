"""Local-only checks on raw office packages, print output, and missing classroom images."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from src.lms_agents.tools import assignment_docx as word, assignment_pdf as pdf, assignment_pptx as slides
from src.lms_agents.tools import google_exports, storage, visual_images
from src.lms_agents.tools.visual_renderer import render_visual


def material(deck=False, visual=None):
    template = "slide_deck" if deck else "quiz_test"
    question = {"question_number": 1, "question_text": "How far apart are the two marks?", "answer": "Five units apart"}
    if visual is not None:
        question["visual"] = visual
    content = {"title": "Measuring distance", "questions": [question]}
    if deck:
        content["deck"] = {"title": content["title"], "practice_notes": {"1": "Teacher reminder to count intervals."}}
    return {"title": content["title"], "output_template_id": template, "content_json": content, "version": 2,
            "work_order": {"subject": "Math", "grade_level": "4", "output_template_id": template},
            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "Five units apart", "points": 3}]}}


def package(data):
    with ZipFile(BytesIO(data)) as book:
        return b" ".join(book.read(f) for f in book.namelist() if f.endswith(".xml"))


@pytest.mark.parametrize("variant", ["teacher", "student"])
def test_public_copies_never_carry_private_material_even_in_hidden_xml(variant):
    teacher = variant == "teacher"
    deck, count = slides.build_editable_pptx_bytes(material(deck=True), variant)
    slide_xml = package(deck)
    assert count == (3 if teacher else 2)
    assert (b"Teacher reminder" in slide_xml) is teacher
    assert (b"notesSlide" in slide_xml) is teacher
    row = material()
    row["key_corrections"] = {"1": "Corrected distance"}
    question = row["content_json"]["questions"][0]
    question["explanation"] = "Outdated solution"
    from src.lms_agents.crews.assignment_crew import render_python_view
    row["file_paths"] = {"student_html": render_python_view("quiz_test", row["content_json"], row["answer_key"],
                                                            "retro_earth", False, row["work_order"])}
    doc_xml = package(word.build_docx_bytes(row, variant))
    page = pdf.html_for(row, variant).encode()
    for raw in (doc_xml, page, slide_xml):
        assert b"How far apart" in raw
        assert (b"Corrected distance" in raw or b"Five units apart" in raw) is teacher
    for raw in (doc_xml, page):
        assert b"Outdated solution" not in raw and b"Five units apart" not in raw
        assert b"3 pt" in raw


def test_unknown_visual_never_reaches_office_or_forms_as_a_placeholder(monkeypatch):
    visual = {"type": "unknown_diagram"}
    monkeypatch.setattr(visual_images, "draw", lambda *args, **kwargs: [object()])
    with pytest.raises(word.DocxUnavailable, match="question 1"):
        word.build_docx_bytes(material(visual=visual))
    with pytest.raises(slides.PptxUnavailable, match="slide 2"):
        slides.build_editable_pptx_bytes(material(deck=True, visual=visual))
    with pytest.raises(slides.PptxUnavailable, match="slide 2"):
        slides.build_pptx_bytes(material(deck=True, visual=visual))
    monkeypatch.setattr(storage, "presigned_get", lambda *args, **kwargs: "https://example.test/probe")
    monkeypatch.setattr(storage, "put_bytes", lambda *args, **kwargs: pytest.fail("Should not upload a placeholder"))
    assert google_exports._picture_urls("test", material(), [visual]) == [None]


def test_cached_print_document_checks_graphic_markup_but_allows_ordinary_css(monkeypatch):
    monkeypatch.setattr(storage, "exists", lambda *args: True)
    monkeypatch.setattr(storage, "presigned_get", lambda *args, **kwargs: "https://example.test/preview")
    css = "<style>.visual-placeholder { color:red }</style>"
    row = {**material(), "file_paths": {"student_html": css + "<p>Ready</p>"}}
    assert pdf.ensure_pdf("test", row)["cached"]
    row["file_paths"]["student_html"] += render_visual({"type": "number_line", "min": 5, "max": 1})
    with pytest.raises(pdf.PdfUnavailable, match="drawing"):
        pdf.ensure_pdf("test", row)
    with pytest.raises(pdf.PdfUnavailable, match="drawing"):
        pdf.html_to_pdf_bytes(row["file_paths"]["student_html"])


def test_export_caches_are_invalidated_for_drawings():
    visual = {"type": "number_line", "min": 0, "max": 10}
    row = material(visual=visual)
    assert word.docx_key("test", row, "student") != word.docx_key("test", material(), "student")
    assert google_exports.source_export_fingerprint(row) != google_exports.source_export_fingerprint(material())
    assert slides.slides_export_variant(material(True, visual), "student") != slides.slides_export_variant(material(True), "student")


def test_review_uses_the_same_plan_without_disclosing_private_fields():
    row = material(visual={"type": "number_line", "min": 0, "max": 10})
    review = google_exports.destination_review(row, qti_pilot=True)
    assert review["form"] == {"graded": 1, "manual": 0, "pictures": 1, "points": 3}
    assert review["qti"]["blocked"] and "Five units apart" not in str(review)
    assert "qti" not in google_exports.destination_review(row)
    row["answer_key"]["answer_key"][0]["points"] = 2.5
    assert "whole-number" in google_exports.destination_review(row)["form"]["blocked"]
    row["answer_key"]["answer_key"][0]["points"] = 3
    row["work_order"]["assessment_plan"] = {"total_points": 4}
    assert "point total" in google_exports.destination_review(row)["form"]["blocked"]


@pytest.mark.parametrize("change", ["key", "version", "unpublished", "account", "unchanged"])
def test_classroom_will_not_reuse_a_stale_or_unpublished_form(change):
    from src.lms_agents.tools.google_integration_sync import _verify_form_link
    row = material()
    row.update(drive_subject="linked", file_paths={"responder_url": "obsolete"})
    row["form_receipt"] = {"url": "student", "subject": "linked", "version": row["version"],
                           "fingerprint": google_exports.source_export_fingerprint(row)}
    if change == "key":
        row["key_corrections"] = {"1": "New key"}
    if change == "version":
        row["version"] += 1
    if change == "unpublished":
        row["form_receipt"]["url"] = None
    if change == "account":
        row["drive_subject"] = "different"
    _verify_form_link(row)
    assert "responder_url" not in row["file_paths"]
    assert row["form_link"] == ("student" if change == "unchanged" else None)


def test_student_slide_export_refuses_a_missing_graphic(monkeypatch):
    from src.lms_agents.tools import student_slides
    monkeypatch.setattr(visual_images, "draw", lambda *args, **kwargs: [None])
    row = material(visual={"type": "number_line", "min": 0, "max": 10})
    with pytest.raises(student_slides.StudentSlidesUnavailable, match="question 1"):
        student_slides.build_student_slides_bytes(row)
    assert student_slides.drive_variant(row) != student_slides.drive_variant(material())


def test_review_and_save_use_published_questions_even_when_a_legacy_duplicate_differs(monkeypatch):
    from src.lms_agents.tools import week_figures
    row = material()
    row["questions"] = [{"question_number": 99, "question_text": "Stale", "points": 100}]
    monkeypatch.setattr(week_figures, "named", lambda content, text: [{"letter": "A"}])
    monkeypatch.setattr(google_exports, "_figure_art", lambda *args: pytest.fail("Review should not render images"))
    assert google_exports.destination_review(row)["form"]["pictures"] == 1
    monkeypatch.setattr(google_exports, "_figure_art", lambda *args: "")
    plan = google_exports.checked_form_plan(row)
    assert plan["pictures"] == [(1, {"artwork": ""})] and plan["points"] == 3
