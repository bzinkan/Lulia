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
