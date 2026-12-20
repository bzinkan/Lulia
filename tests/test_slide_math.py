"""Equations in exported classroom slides use the same content in PowerPoint and Google Drive."""
import io

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes, slides_export_variant
from src.lms_agents.tools.math_notation import plain_math
from src.lms_agents.tools.slide_answers import template_questions
from src.lms_agents.tools.student_slides import build_student_slides_bytes, drive_variant

QUESTION = r"Evaluate \(\frac{8}{2}\)."
ANSWER = r"Teacher key \(\sqrt{16}\)"
ROW = {
    "content_json": {"title": "Expressions", "questions": [
        {"question_number": 1, "question_text": QUESTION, "answer": ANSWER},
    ]},
    "work_order": {"grade_level": "10", "subject": "Math"},
    "output_template_id": "worksheet", "status": "complete",
}


def images(deck):
    return [s for slide in deck.slides for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]


def test_typed_student_math_stays_readable_and_gradeable():
    raw, _ = build_student_slides_bytes(ROW)
    slides = Presentation(io.BytesIO(raw))
    cover, equation = images(slides)
    assert cover.image.blob.startswith(b"\xff\xd8")
    assert cover.image.size[0] == cover.image.size[1]
    assert cover._element.nvPicPr.cNvPr.get("descr") == ""
    assert cover._element.xpath(".//*[local-name()='decorative' and @val='1']")
    assert equation.image.blob.startswith(b"\x89PNG")
    assert equation._element.nvPicPr.cNvPr.get("descr") == plain_math(QUESTION)
    [question] = template_questions(raw, [1])
    assert question.prompt == plain_math(QUESTION)
    assert question.answer.boxes and question.steps
    assert b"Teacher key" not in slides.slides[1]._element.xml.encode()
    assert drive_variant(ROW) != drive_variant({**ROW, "content_json": {"questions": []}})
    illustrated = {**ROW, "content_json": {**ROW["content_json"], "slide_artwork": "/9j/AAAA"}}
    assert len(drive_variant(illustrated)) <= 16


def test_editable_teacher_deck_has_key_pictures_and_readable_speaker_notes(monkeypatch):
    row = {**ROW, "output_template_id": "slide_deck", "content_json": {**ROW["content_json"], "deck": {
        "title": "Expressions", "teach": [{"title": "Work together", "bullets": ["Read the problem.", QUESTION]}],
    }}}
    raw, _ = build_editable_pptx_bytes(row, "teacher")
    slides = Presentation(io.BytesIO(raw))
    descriptions = [shape._element.nvPicPr.cNvPr.get("descr") for shape in images(slides)]
    assert descriptions[0] == ""
    assert plain_math(QUESTION) in descriptions
    assert any(plain_math(ANSWER) in text for text in descriptions)
    assert any(plain_math(ANSWER) in slide.notes_slide.notes_text_frame.text for slide in slides.slides)
    assert any(shape.has_text_frame and shape.text.startswith("Expressions") for shape in slides.slides[0].shapes)
    assert any(shape.has_text_frame and "Read the problem." in shape.text for shape in slides.slides[1].shapes)
    assert slides_export_variant(row, "teacher") != "teacher"

    from src.lms_agents.tools import visual_images
    monkeypatch.setattr(visual_images, "draw", lambda htmls, **kw: [None] * len(htmls))
    fallback, _ = build_editable_pptx_bytes(row, "teacher")
    shapes = [s for slide in Presentation(io.BytesIO(fallback)).slides for s in slide.shapes if s.has_text_frame]
    assert any(plain_math(QUESTION) in s.text for s in shapes)
    assert all(r"\(" not in s.text for s in shapes)
