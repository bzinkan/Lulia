"""Descriptions carried by exported Office pictures, read back from actual files."""
import io

from docx import Document
from pptx import Presentation

from src.lms_agents.tools import assignment_docx, assignment_pptx, student_slides, teacher_guide_pages
from src.lms_agents.tools import visual_images
from tests.test_classroom_slide_layout import ANSWER, NOTE, lesson
from tests.test_teacher_guide import _content


def descriptions(data):
    deck = Presentation(io.BytesIO(data))
    return [node.get("descr", "") for slide in deck.slides
            for node in slide._element.xpath(".//p:pic/p:nvPicPr/p:cNvPr")]


def test_word_and_both_slide_paths_expose_the_visible_table_without_the_key():
    row = lesson(picture=True)
    doc = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    word = [pic._inline.docPr.get("descr", "") for pic in doc.inline_shapes]
    student = descriptions(student_slides.build_student_slides_bytes(row)[0])
    teaching = descriptions(assignment_pptx.build_editable_pptx_bytes(lesson(True, picture=True))[0])
    # The title slide may also carry decorative artwork.
    tables = [[alt for alt in group if "Time" in alt] for group in (word, student, teaching)]
    assert [len(group) for group in tables] == [1, 1, 2]
    for alt in word + student + teaching:
        assert NOTE not in alt and ANSWER not in alt
    for alt in tables[0] + tables[1] + tables[2]:
        assert "Time" in alt and "Length" in alt and "8 a.m." in alt and "6 m" in alt
        assert "Noon" in alt and "2 m" in alt and "2 p.m." in alt and "3 m" in alt


def test_guide_describes_the_board_without_copying_the_teacher_script():
    data, count = teacher_guide_pages.board_pptx(_content(), "Garden beds")
    alts = descriptions(data)
    assert count == len(alts) == 5
    assert "garden bed" in alts[0]
    assert "Clear two eighths" in alts[2] and "2 crossed out" in alts[2]
    assert "Is this right?" in alts[-1] and "7/12" in alts[-1]
    assert all("Listen for" not in alt and "The 8 stays" not in alt and ".png" not in alt for alt in alts)


def test_allowlist_describes_only_visible_fields_and_never_guesses_an_answer():
    describe = visual_images.drawing_description
    hidden = {"answer": "secret", "notes": "secret", "alt": "secret"}
    table = {"type": "data_table", "headers": ["Pack", "Cost"], "rows": [
        {"Cost": "$1.60", "Pack": "A", **hidden}, ["B", "$2.10"], ["C", ""], ["D", 0]], **hidden}
    alt = describe(table)
    assert "A" in alt and "$1.60" in alt and "$2.10" in alt and "blank" in alt and "0" in alt
    assert "secret" not in alt
    bar = {"type": "bar_model", "parts": [{"label": "?"}, {"label": "?", **hidden}], "total": "$1.20"}
    assert describe(bar).count("?") == 2 and "$1.20" in describe(bar)
    assert "secret" not in describe(bar) and "0.60" not in describe(bar)
    assert describe({"type": "cell", "hide_labels": True, "labels": ["secret"]}) == ""
    assert describe(None) == ""
