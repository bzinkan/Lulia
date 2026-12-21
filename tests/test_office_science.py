"""Read the descriptions and shared plates back from the Office downloads."""
import io
import re

import pytest
from docx import Document
from pptx import Presentation

from src.lms_agents.tools import assignment_docx, assignment_pptx, diagram_library, student_slides
from src.lms_agents.tools import week_diagrams, week_figures
from tests.test_classroom_slide_layout import lesson, NOTE
from tests.test_office_descriptions import descriptions


def _pictures(row, deck):
    word = Document(io.BytesIO(assignment_docx.build_docx_bytes(row)))
    return ([pic._inline.docPr.get("descr", "") for pic in word.inline_shapes],
            descriptions(student_slides.build_student_slides_bytes(row)[0]),
            descriptions(assignment_pptx.build_editable_pptx_bytes(deck)[0]))


def test_hidden_science_labels_use_visible_cues_without_giving_the_key():
    row, deck = lesson(), lesson(True)
    for sample in (row, deck):
        sample["content_json"]["questions"] = [
            {"question_number": n, "question_text": "Label the layers.", "answer": "PRIVATE",
             "visual": {"type": kind, "subject": "layers of the Earth", "labels": ["mantle", "crust"],
                        "student_word_bank": bank, "reveal": True, "show": "PRIVATE", "alt": "PRIVATE"}}
            for n, (kind, bank) in enumerate([(" DiaGram ", False), ("science_drawing", True)], 1)]
    from src.lms_agents.tools.template_renderer import _visual_for
    from src.lms_agents.tools.visual_renderer import render_visual
    question = row["content_json"]["questions"][0]
    assert "mantle" not in render_visual(_visual_for(question, False))
    assert "mantle" in render_visual(_visual_for(question, True))
    for alts in _pictures(row, deck):
        no_bank, bank = [text for text in alts if "rings" in text]
        assert "1. Blank" in no_bank and "widely spaced dots" in no_bank and "2. Blank" in no_bank
        assert all(token not in no_bank for token in ("mantle", "crust", "Earth", "Word bank"))
        assert bank.endswith("Word bank. crust, mantle.")
        assert "PRIVATE" not in "".join(alts) and NOTE not in "".join(alts)


def test_all_registered_anchors_have_a_reviewed_cue_and_use_only_printed_bank_words():
    from src.lms_agents.tools.office_pictures import describe

    for item in diagram_library._current()[0].values():
        labels = list(item["parts"])
        drawing = {"type": "labeled_diagram", "subject": item["title"], "labels": labels,
                   "hide_labels": True, "student_word_bank": False}
        text = describe(drawing)
        assert text.count("Blank") == len(labels)
        assert all(not re.search(rf"\b{re.escape(word)}\b", text, re.I) for word in labels)
        assert "Word bank" not in text
    assert not describe({**drawing, "labels": [{"answer": "PRIVATE"}]})
    assert not describe({**drawing, "labels": ["unsupported part"]})


def test_science_picture_ignores_an_author_reveal_flag_until_the_real_key_is_rendered():
    from src.lms_agents.tools.office_pictures import describe
    from src.lms_agents.tools.visual_renderer import for_answer_key

    visual = {"type": "science_drawing", "subject": "plant cell", "labels": ["nucleus"],
              "reveal": True, "student_word_bank": False}
    assert "1. Blank." in describe(visual) and "nucleus" not in describe(visual)
    assert "1. nucleus." in describe(for_answer_key(visual))


def _shared():
    data = {"subject": "Science", "daily_plans": [
        {"day": "mon", "topic": "Observations", "work_orders": [{"output_template_id": "worksheet"}]}]}
    data["figures"] = week_diagrams.checked(data, [
        week_diagrams.DiagramChoice(diagram=name, display="ink", days=["mon"], digest=week_diagrams._art(name)["digest"])
        for name in ("plant_cell", "water_cycle")])
    row, deck = lesson(), lesson(True)
    for sample in (row, deck):
        content = sample["content_json"]
        content["figures"] = week_figures.for_day(data, "mon")
        content["questions"] = [{"question_number": 1, "question_text": "Compare Figures B and A.", "answer": "PRIVATE"}]
    return row, deck


def test_shared_pictures_survive_editable_deck_and_describe_the_order_on_each_copy():
    row, deck = _shared()
    word, student, teaching = _pictures(row, deck)
    assert len(word) == 1 and word[0].startswith("Figure A.") and "Figure B." in word[0]
    for group in (student, teaching):
        [text] = [s for s in group if s.startswith("Figure B.")]
        assert text.index("arrows") < text.index("Figure A.") < text.index("rounded rectangle")
        assert all(word not in text for word in ["water cycle", "plant cell", "PRIVATE", "library:", "nucleus"])
    ppt = Presentation(io.BytesIO(assignment_pptx.build_editable_pptx_bytes(deck)[0]))
    assert not any(s.has_text_frame and "Illustration" in s.text for s in ppt.slides[-1].shapes)


def test_only_affected_exports_get_new_cache_keys_and_still_match_classroom():
    row, deck = _shared()
    assert ".pictures1" in assignment_docx.docx_key("a", row, "student")
    assert "-pictures1" in assignment_pptx.slides_export_variant(deck, "student")
    assert "-pictures1" not in assignment_pptx.slides_export_variant(lesson(True), "student")
    for cover in ("", "/9j/AAAA"):
        row["content_json"]["slide_artwork"] = cover
        name = student_slides.drive_variant(row)
        assert len(name) <= 16 and re.fullmatch(student_slides.DRIVE_VARIANTS, name)
        assert student_slides._layout(row) >= 4096


def test_only_printed_captions_and_photo_credits_reach_descriptions(monkeypatch):
    from src.lms_agents.tools import science_drawings
    from tests.test_specimen_photos import CHEEK_CREDIT, PHOTO_A
    from tests.test_week_figures import FIG_B, _jpeg

    monkeypatch.setattr(science_drawings, "_read", lambda key: _jpeg())
    row, deck = _shared()
    for sample in row, deck:
        sample["content_json"]["figures"] = [
            {**PHOTO_A, "show": "PRIVATE"},
            {**FIG_B, "show": "PRIVATE", "alt": "PRIVATE", "caption": "Top view " * 14 + "PRIVATE"}]
    for group in _pictures(row, deck):
        [text] = [s for s in group if "Figure A." in s]
        assert CHEEK_CREDIT in text and "Top view" in text and "…" in text
        assert not any(word in text for word in ("PRIVATE", "drawings/", NOTE))


def test_one_missing_member_of_a_pair_blocks_only_downloads_that_need_it(monkeypatch):
    from src.lms_agents.tools import science_drawings
    from tests.test_week_figures import FIG_B

    monkeypatch.setattr(science_drawings, "_read", lambda key: b"")
    row, deck = _shared()
    for sample in row, deck:
        sample["content_json"]["figures"][1] = FIG_B
    with pytest.raises(assignment_docx.DocxUnavailable, match="Figure B"):
        assignment_docx.build_docx_bytes(row)
    with pytest.raises(student_slides.StudentSlidesUnavailable, match="Question 1. Missing Figure B"):
        student_slides.build_student_slides_bytes(row)
    with pytest.raises(assignment_pptx.PptxUnavailable, match="Missing Figure B"):
        assignment_pptx.build_editable_pptx_bytes(deck)
    for sample in row, deck:
        sample["content_json"]["questions"][0]["question_text"] = "What can you see in Figure A?"
    for group in _pictures(row, deck):
        assert any(text.startswith("Figure A.") for text in group)
        assert all("Figure B." not in text for text in group)


def test_context_art_never_exposes_the_painting_request_in_student_metadata():
    import base64
    from src.lms_agents.tools.template_renderer import render_template
    from tests.test_week_figures import _jpeg

    row, deck = lesson(), lesson(True)
    for sample in row, deck:
        sample["content_json"].update(
            worksheet_artwork=base64.b64encode(_jpeg()).decode("ascii"),
            instructional_image={"question_number": 1, "description": "PRIVATE prompt for the painter only."})
    html = render_template("worksheet", row["content_json"])
    assert 'alt="Illustration for this question"' in html and "PRIVATE" not in html
    for group in _pictures(row, deck):
        assert "Illustration for this question" in group
        assert all("PRIVATE" not in text for text in group)


def test_verified_photo_observations_in_word_and_both_slide_paths_omit_identification():
    from tests.test_specimen_photos import CHEEK_CREDIT, PHOTO_A

    row, deck = lesson(), lesson(True)
    for sample in row, deck:
        sample["content_json"].update(
            figures=[{**PHOTO_A, "caption": "First slide", "show": "PRIVATE specimen name"}],
            questions=[{"question_number": 1, "question_text": "Identify Figure A.", "answer": "PRIVATE"}])
    for group in _pictures(row, deck):
        [text] = [s for s in group if "Figure A." in s]
        assert "wrinkled outer edge" in text and "First slide" in text and CHEEK_CREDIT in text
        assert not any(s in text.lower() for s in ("cheek", "nucleus", "private", ".jpg", "specimens/"))
    assert ".photo" in assignment_docx.docx_key("a", row, "student")
    assert "-photo" in assignment_pptx.slides_export_variant(deck, "student")
    assert len(student_slides.drive_variant(row)) <= 16
    assert re.fullmatch(student_slides.DRIVE_VARIANTS, student_slides.drive_variant(row))


def test_specimen_descriptions_require_checked_photographs_and_never_name_the_specimen(monkeypatch):
    from src.lms_agents.tools import office_pictures, specimen_photos as photos

    for pid in photos.ids():
        source = photos.get(pid)
        credit = photos.credit(pid)
        visible = office_pictures.describe({"type": "specimen_photo", "specimen": pid, "alt": "PRIVATE"})
        assert credit in visible
        cue = visible.replace(credit, "")
        assert len(cue) > 24 and source["name"].casefold() not in cue.casefold()
        assert not any(s in cue for s in ["PRIVATE", ".jpg", "http", "nucleus", "chloroplast", "vein"])
    other = {**photos.get("cheek_cells"), "sha256": "0" * 64, "shows": "PRIVATE"}
    monkeypatch.setattr(photos, "get", lambda _: other)
    withheld = office_pictures.describe({"type": "specimen_photo", "specimen": "cheek_cells"})
    assert not any(s in withheld for s in ("wrinkled", "cheek", "PRIVATE"))


def test_individual_photo_in_office_files_carries_credit_without_the_species_or_prompt():
    from tests.test_specimen_photos import CHEEK_CREDIT

    row, deck = lesson(), lesson(True)
    for sample in row, deck:
        sample["content_json"]["questions"] = [{
            "question_number": 1, "question_text": "Identify the tissue.", "answer": "PRIVATE",
            "visual": {"type": "specimen_photo", "specimen": "cheek_cells", "alt": "PRIVATE"}}]
    for group in _pictures(row, deck):
        [text] = [s for s in group if CHEEK_CREDIT in s]
        assert "wrinkled outer edge" in text and "cheek" not in text.lower() and "PRIVATE" not in text


def test_tutorial_preserves_verified_photo_credit_and_uses_the_actual_image_bytes(monkeypatch):
    from src.lms_agents.tools import lesson_photos
    from tests.test_lesson_photos import ART, CELLS, HAND, _made, _science_row
    from tests.test_specimen_photos import CHEEK_CREDIT

    read = lesson_photos.art
    row = _science_row({HAND: _made(1), CELLS: {"photo": "cheek_cells"}})
    monkeypatch.setattr(lesson_photos, "art", lambda item: read(item) if lesson_photos.is_photo(item)
                        else ART if item else "")
    data, _ = student_slides.build_student_slides_bytes(row, pictures=False)
    assert any("wrinkled outer edge" in s for s in descriptions(data))
    assert "Illustration for this lesson" in descriptions(data)
    assert any(s.has_text_frame and s.text == CHEEK_CREDIT for page in Presentation(io.BytesIO(data)).slides
               for s in page.shapes)
    monkeypatch.setattr(lesson_photos, "art", lambda item: ART if item else "")
    replacement, _ = student_slides.build_student_slides_bytes(row, pictures=False)
    assert all("wrinkled outer edge" not in s for s in descriptions(replacement))


def test_freeform_slide_images_never_use_filenames_or_the_painter_prompt(monkeypatch):
    from src.lms_agents.tools import lesson_photos
    from tests.test_lesson_photos import ART, _made
    from tests.test_specimen_photos import BCC_CREDIT, _deck_with

    read = lesson_photos.art
    monkeypatch.setattr(lesson_photos, "art", lambda item: read(item) if lesson_photos.is_photo(item) else ART)
    for item in ({"photo": "blood"}, _made(1)):
        content, order = _deck_with("PRIVATE content only the painter sees", item)
        content["slide_artwork"] = ART
        row = {"title": "Investigate", "output_template_id": "slide_deck", "work_order": order, "content_json": content}
        data, _ = assignment_pptx.build_editable_pptx_bytes(row, "teacher", pictures=False)
        cover, teach = list(Presentation(io.BytesIO(data)).slides)[:2]
        assert cover._element.xpath(".//p:pic//*[local-name()='decorative' and @val='1']")
        assert cover._element.xpath(".//p:pic/p:nvPicPr/p:cNvPr/@descr") == [""]
        assert not teach._element.xpath(".//p:pic//*[local-name()='decorative']")
        assert all(not any(s in alt for s in ["PRIVATE", ".jpg", ".jpeg", ".png", "photos/", "blood"])
                   for alt in descriptions(data))
        if "photo" in item:
            assert any("round" in alt for alt in descriptions(data))
            assert any(s.has_text_frame and BCC_CREDIT in s.text for s in teach.shapes)
        else:
            assert "Illustration for this lesson" in descriptions(data)


def test_paired_specimens_use_larger_labels_and_preserve_print_and_earlier_assignments():
    from base64 import b64decode
    from PIL import Image
    from tests.test_specimen_photos import _photo_figure, CHEEK_CREDIT, BCC_CREDIT

    figures = [_photo_figure("A", "cheek_cells", "Sample A"), _photo_figure("B", "onion_skin", "Sample B")]
    screen, labels = week_figures.compose_figures(figures)
    paper, _ = week_figures.compose_figures(figures, ink=True)
    assert labels == [("A", "Sample A", CHEEK_CREDIT), ("B", "Sample B", BCC_CREDIT)]
    caption = "Look closely at the outer edge"
    _, longer = week_figures.compose_figures([{**figures[0], "caption": caption}, figures[1]])
    assert longer == [("A", caption, CHEEK_CREDIT), labels[1]]
    with Image.open(io.BytesIO(b64decode(screen))) as pair, Image.open(io.BytesIO(b64decode(paper))) as copy:
        assert pair.height > copy.height == 578
        # The rendered label must have at least 14 dark rows when displayed
        # at half the width of a 1,280-pixel classroom screen.
        preview = pair.resize((560, round(560 * pair.height / pair.width))).convert("L")
        start = round(486 * preview.height / pair.height)
        for left, right in [(0, 240), (320, 560)]:
            assert sum(preview.crop((left, y, right, y + 1)).getextrema()[0] < 110
                       for y in range(start, start + 25)) >= 14
    row = lesson()
    row["content_json"].update(figures=figures, questions=[{
        "question_number": 1, "question_text": "Compare Figures A and B.", "answer": "Private answer"}])
    pptx = student_slides.build_student_slides_bytes(row)[0]
    deck = Presentation(io.BytesIO(pptx))
    desc = [n.get("descr", "") for n in deck.slides[1]._element.xpath(
        ".//p:pic/p:nvPicPr/p:cNvPr")]
    assert len(desc) == 1 and CHEEK_CREDIT in desc[0] and BCC_CREDIT in desc[0]
    assert "Private answer" not in desc[0]
    name = next(s for s in deck.slides[0].shapes if s.has_text_frame and s.text == "Type your name.")
    assert str(name.text_frame.paragraphs[0].runs[0].font.color.rgb) == "6B625B"
    assert "justify-content:center;color:#6B625B" in student_slides.student_slides_html(row)[0]
    assert ".photo2" in student_slides.slides_key("a", row)
    assert "-photo2" in assignment_pptx.slides_export_variant(row, "student")
    variant = student_slides.drive_variant(row)
    assert variant.startswith("chromebook-p") and len(variant) == 16
    for value in (variant, variant.replace("chromebook", "classroom"), "classroom-r4032"):
        assert re.fullmatch(student_slides.DRIVE_VARIANTS, value)
