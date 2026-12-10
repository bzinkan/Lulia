"""The same authored expression through the normal sheet, key and Office entry points."""
from io import BytesIO
from zipfile import ZipFile

from docx import Document

from src.lms_agents.tools.assignment_docx import build_docx_bytes
from src.lms_agents.tools.math_html import typeset_document
from src.lms_agents.tools.template_renderer import render_template

FORMULA = r"\(\frac{x^2+1}{\sqrt{x-1}}\)"
KEY = r"\(\ce{SO4^2-}\)"


def _row():
    return {
        "title": "Notation", "output_template_id": "worksheet",
        "work_order": {"grade_level": "11", "subject": "Math"},
        "content_json": {"title": "Notation", "instructions": "Show your work.",
                         "questions": [{"question_number": 1, "question_text": "Simplify " + FORMULA,
                                        "answer": KEY}]},
    }


def test_paper_and_key():
    row = _row()
    student, key = [render_template("worksheet", row["content_json"], answer_key=teacher,
                                    meta={"grade": "11", "subject": "Math"}) for teacher in (False, True)]
    for paper in (student, key):
        assert "<mfrac>" in paper and "<msqrt>" in paper and "<msup>" in paper
        assert FORMULA not in paper
    assert "<msubsup>" not in student and "<msubsup>" in key
    assert row["content_json"]["questions"][0]["answer"] == KEY


def test_legacy_chemistry_and_explicit_math_can_share_a_stem():
    from src.lms_agents.tools.sheet_text import notation
    assert notation(r"G1, 2H2SO4, NH3, Fe2O3, Ca(OH)2, SO4^2- and \(x^2\)") == (
        r"G1, 2H₂SO₄, NH₃, Fe₂O₃, Ca(OH)₂, SO₄²⁻ and \(x^2\)")


def test_only_visible_html_text_is_typeset():
    title = r'<title>\(x^4\)</title>'
    drawing = r'<svg viewBox="0 0 1 1"><text>\(x^4\)</text></svg>'
    attr = r'data-example="\(x^4\)"'
    body = f'<html><head>{title}</head><body {attr}>{drawing}<p>Cost $5 &amp; tax. '
    page = typeset_document(body + r'\(x &lt; y\)</p></body></html>')
    assert title in page and drawing in page and attr in page and 'Cost $5 &amp; tax.' in page
    assert '<mo>&lt;</mo>' in page
    assert typeset_document(page) == page
    assert "<mo>&lt;</mo>" in typeset_document(r"<p>Test \(x<y\).</p>")
    assert typeset_document(r"<i>\(x</i><b>y\)</b>") == r"<i>\(x</i><b>y\)</b>"


def test_guide_board_and_slide_previews_typeset_the_same_authored_equation():
    from src.lms_agents.tools import teacher_guide_pages, slide_html_builder, student_slides
    from tests.test_teacher_guide import _content, _work, RAW
    row = _row()
    guide = _content(steps=[{**RAW["steps"][0], "write": FORMULA}, *RAW["steps"][1:]])
    assert "<mfrac>" in teacher_guide_pages.render_guide(guide, _work(grade_level="11"))
    assert any("<msqrt>" in slide["html"] for slide in teacher_guide_pages.board_slides(guide))
    row["content_json"]["deck"] = {"title": "Notation", "teach": [{"title": "Simplify", "bullets": [FORMULA]}]}
    deck = slide_html_builder.deck_slides(row["content_json"], row["work_order"])
    assert any("<mfrac>" in slide["body"] for slide in deck)
    preview, _ = student_slides.student_slides_html(row)
    assert "<mfrac>" in preview and FORMULA not in preview


def test_word_image_fallback_preserves_editable_prose_and_key():
    row = _row()
    def words(variant):
        doc = Document(BytesIO(build_docx_bytes(row, variant, pictures=False)))
        return "\n".join(p.text for p in doc.paragraphs)
    assert "Simplify " in words("student") and "√" in words("student")
    assert "SO₄²⁻" not in words("student")
    assert "SO₄²⁻" in words("teacher") and KEY not in words("teacher")


def test_word_equations_sit_on_the_text_baseline_at_each_font_size():
    from docx.shared import Pt
    from src.lms_agents.tools.math_docx import add_word_equations

    doc = Document()
    for size in (12, 24):
        run = doc.add_paragraph().add_run(r"\(\frac{x}{y}\) equals \(x\) divided by \(y\).")
        run.font.size = Pt(size)
    add_word_equations(doc)
    shifts = []
    for line in doc.paragraphs:
        pictures = [r for r in line.runs if r._r.xpath("w:drawing")]
        assert len(pictures) == 3
        shifts.append([int(r._r.xpath("w:rPr/w:position/@w:val")[0]) for r in pictures])
        assert all(not r._r.xpath("w:rPr/w:position") for r in line.runs if r.text)
    # A stacked fraction has more ink below the baseline than a single letter.
    assert shifts[0][0] < shifts[0][1] < 0
    assert all(abs(big - 2 * small) <= 1 for small, big in zip(*shifts))


def test_word_equation_pictures_let_the_line_show_through():
    # Word's PDF export draws text a little right of where it laid it out; a white picture hid
    # the ", " before "SO₄²⁻". The picture has no paper of its own.
    from PIL import Image
    from src.lms_agents.tools.math_docx import add_word_equations

    doc = Document()
    doc.add_paragraph().add_run(r"The sulfate ion, \(\ce{SO4^2-}\), has a charge.")
    add_word_equations(doc)
    blob = BytesIO()
    doc.save(blob)
    with ZipFile(blob) as archive:
        png = next(archive.read(n) for n in archive.namelist() if n.startswith("word/media/"))
    picture = Image.open(BytesIO(png))
    assert picture.mode == "RGBA" and picture.getpixel((0, 0))[3] == 0
    assert max(alpha for *_, alpha in picture.getdata()) == 255


def test_word_equations_have_images_and_linear_alternatives(monkeypatch):
    from PIL import Image
    from src.lms_agents.tools import math_docx, visual_images
    png = BytesIO()
    Image.new("RGB", (40, 20)).save(png, "PNG")
    batches = []

    def draw(htmls, **kwargs):
        batches.append(htmls)
        return [visual_images.Picture(png.getvalue(), 0.5, 0.25) for _ in htmls]
    monkeypatch.setattr(math_docx, "draw", draw)
    blob = build_docx_bytes(_row(), "teacher")
    assert len(batches) == 1 and len(batches[0]) == 2
    doc = Document(BytesIO(blob))
    assert len(doc.inline_shapes) == 2 and any("Simplify " in p.text for p in doc.paragraphs)
    with ZipFile(BytesIO(blob)) as archive:
        xml = archive.read("word/document.xml").decode()
    assert 'descr="SO₄²⁻"' in xml and KEY not in xml
