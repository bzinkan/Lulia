"""A sheet's colours and title type come from what it is about (Phase 178): six themes chosen by code from the subject,
the standard codes and the words, worn by the sheet, its deck, its PowerPoint, its student slides, its guide and its
board pictures; the grade still decides the page's shape, and K-2 keeps its cut paper."""
import copy
import io
import json
import re
import zipfile

import pytest

from src.lms_agents.tools import sheet_looks, subject_themes as st
from src.lms_agents.tools.template_renderer import render_template

# Every colour the grade looks wore before Phase 178 (the 3-6 teal, the 7-9 orange, the 10-12 navy).
OLD = re.compile(r"#(?:2F7F8C|2F6F78|12414B|6FB1BB|A9D1D6|DCEDEF|F1F8F9|D86C52|C4553F|FCEDE8|D9622B|9E3F14|EBA27F|F6D3C0|"
                 r"FCEDE4|FFF7F2|1B2A4A|111B30|5B6B8C|C9CFDB|EEF0F4)(?![0-9A-F])", re.I)
SPECIMEN, STUDIO, ATLAS = st.THEMES["specimen"], st.THEMES["studio"], st.THEMES["atlas"]
SHEET = {"title": "Cells and Tissues", "instructions": "Answer each question.", "questions": [
    {"question_number": 1, "question_text": "What is a cell?", "answer": "The smallest living part", "difficulty": "easy"},
    {"question_number": 2, "question_text": "What is a tissue?", "answer": "Cells that work together", "difficulty": "easy"}]}


def _sheet(grade="6", subject="Science", topic="cells and tissues", theme="retro_earth", key=False, **meta):
    return render_template("worksheet", copy.deepcopy(SHEET), key, theme, meta={"grade": grade, "subject": subject,
                                                                                "topic": topic, **meta})


# ---- choosing
@pytest.mark.parametrize("subject, words, codes, theme", [
    ("Mathematics", ("ratios",), (), "studio"), ("Math", ("the water cycle",), (), "studio"),
    ("ELA", ("theme",), (), "journal"), ("English Language Arts", ("cells",), (), "journal"),
    ("Social Studies", ("ancient rivers",), (), "archive"), ("History", (), (), "archive"),
    ("Science", ("anything",), ("6.LS.4",), "specimen"), ("Science", (), ("MS-ESS2-1",), "atlas"),
    ("Science", (), ("5-PS1-2",), "blueprint"), ("Science", ("forces and motion",), (), "blueprint"),
    ("Science", ("the rock cycle",), (), "atlas"), ("Science", ("energy in food chains",), (), "specimen"),
    ("Science", ("lab safety",), (), "specimen"), (None, ("volcanoes",), (), "atlas"), ("General", ("a class party",), (), "studio"),
])
def test_code_picks_the_theme_from_the_subject_then_the_codes_then_the_words(subject, words, codes, theme):
    assert st.pick(subject, *words, codes=codes).id == theme


def test_a_look_s_own_colours_are_swapped_whole_and_nothing_else():
    css = "a{color:#2F7F8C} b{color:#2f7f8cff} c{background:#12414b} d{color:#2B2622}"
    out = st.recolour(css, SPECIMEN)
    assert f"color:{SPECIMEN.primary}" in out and f"background:{SPECIMEN.dark}" in out
    assert "#2f7f8cff" in out and "#2B2622" in out              # an 8-digit colour and ink are not the look's
    assert st.recolour(css, None) == css
    with st.wearing(SPECIMEN):
        assert st.hue("2F6F78") == SPECIMEN.primary.lstrip("#") and st.hue("#C4553F") == SPECIMEN.accent.lstrip("#")
        assert st.hue("2B2622") == "2B2622"
    assert st.hue("2F6F78") == "2F6F78" and st.active() is None


# ---- sheets
def test_a_grade_3_to_6_sheet_wears_its_subject_with_a_bar_a_pill_and_its_title_type():
    html = _sheet()
    assert not OLD.findall(html)                                            # :root and fallbacks too
    assert SPECIMEN.primary in html and "Fraunces" in html
    assert 'class="lk-bar"' in html and ">6th Grade Science · Worksheet<" in html
    math = _sheet(subject="Mathematics", topic="ratios")
    assert STUDIO.primary in math and "Plus+Jakarta+Sans" in math and SPECIMEN.primary not in math
    assert ">6th Grade Math" in math


def test_older_grades_keep_their_shape_in_the_subject_s_colours():
    for grade, shape in (("8", "look-field_notes"), ("11", "look-academic")):
        html = _sheet(grade=grade, topic="earthquakes")
        assert shape in html and ATLAS.primary in html and not OLD.findall(html)
        assert 'class="lk-bar"' not in html                                  # the bar and pill are the workbook's


def test_k2_a_chosen_theme_and_the_ink_saver_are_left_as_they_were():
    k1 = _sheet(grade="1")
    assert "look-cut_paper" in k1 and SPECIMEN.primary not in k1 and 'class="lk-bar"' not in k1
    chosen = _sheet(theme="modern_clean")
    assert SPECIMEN.primary not in chosen and "lk-pill" not in chosen
    ink = _sheet(theme="ink_saver")
    assert ".lk-bar { display: none !important; }" in ink


def test_the_meta_carries_the_codes_that_decide_a_science_branch():
    meta = sheet_looks.meta_from({"grade_level": "6", "subject": "Science", "topic": "a lab", "standards_ids": ["6.ESS.1"]})
    assert meta["codes"] == ["6.ESS.1"]
    html = render_template("worksheet", copy.deepcopy(SHEET), False, "retro_earth", meta=meta)
    assert ATLAS.primary in html


# ---- stored rows
def test_a_stored_row_wears_the_theme_its_sheet_wears():
    guide = {"work_order": json.dumps({"grade_level": "6", "subject": "Science", "topic": "cells"}), "title": "Teacher guide"}
    assert sheet_looks.theme_of_row(guide) is SPECIMEN
    deck = {"content_json": {"title": "Ratios", "deck": {"meta": {"grade": "5", "subject": "Mathematics", "codes": []}}}}
    assert sheet_looks.theme_of_row(deck) is STUDIO
    assert sheet_looks.theme_of_row({**deck, "design_theme": "modern_clean"}) is None
    assert sheet_looks.theme_of_row({"work_order": {"grade_level": "K", "subject": "Science"}}) is None
    assert sheet_looks.theme_of_row({"work_order": {"grade_level": "7", "subject": "Science", "standards_ids": ["7.PS.2"]}}).id == "blueprint"


# ---- decks and PowerPoint
def _deck(meta):
    from tests.test_chat_first_phase3b import _deck_content
    content = _deck_content()
    content["deck"]["meta"] = meta
    return content


def test_a_deck_wears_its_subject_on_screen_and_in_every_slide_picture():
    from src.lms_agents.tools.slide_html_builder import deck_documents

    content = _deck({"grade": "6", "subject": "Science", "codes": ["6.LS.2"]})
    html = render_template("slide_deck", content, theme="retro_earth")
    assert SPECIMEN.primary in html and "Fraunces" in html and not OLD.findall(html)
    docs = deck_documents(content, {"grade_level": "6", "subject": "Science", "standards_ids": ["6.LS.2"]}, "retro_earth")
    assert docs and all(SPECIMEN.primary in d["html"] and not OLD.findall(d["html"]) for d in docs)
    assert "data:image/jpeg;base64," in docs[0]["html"]
    math = render_template("slide_deck", _deck({"grade": "4", "subject": "Mathematics", "codes": ["4.NF.A.2"]}), theme="retro_earth")
    assert STUDIO.primary in math and SPECIMEN.primary not in math
    k2 = render_template("slide_deck", _deck({"grade": "2", "subject": "Science", "codes": []}), theme="retro_earth")
    assert SPECIMEN.primary not in k2


def _slide_colours(data: bytes) -> set[str]:
    z = zipfile.ZipFile(io.BytesIO(data))
    return {c for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            for c in re.findall(r'srgbClr val="([0-9A-F]{6})"', z.read(n).decode("utf-8", "ignore"))}


def test_the_editable_powerpoint_wears_the_deck_s_theme():
    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes

    content = _deck({"grade": "6", "subject": "Science", "codes": ["6.LS.2"]})
    row = {"content_json": content, "output_template_id": "slide_deck", "title": "Cells", "version": 2,
           "work_order": {"grade_level": "6", "subject": "Science", "standards_ids": ["6.LS.2"]}, "design_theme": "retro_earth"}
    colours = _slide_colours(build_editable_pptx_bytes(row, pictures=False)[0])
    assert SPECIMEN.primary.lstrip("#") in colours and "2F6F78" not in colours
    assert st.active() is None                                       # the theme is worn only while the file is built


# ---- guides and board pictures
def test_a_guide_and_its_board_pictures_wear_the_lesson_s_theme_but_not_on_the_ink_saver():
    from src.lms_agents.tools import teacher_guide_pages as pages
    from tests.test_teacher_guide import _content

    science = {"grade_level": "6", "subject": "Science", "topic": "cells"}
    html = pages.render_guide(_content(), science)
    assert SPECIMEN.primary in html and not OLD.findall(html)
    assert "#2F7F8C" in pages.render_guide(_content(), {**science, "grade_level": "1"})          # K-2 is as it was
    assert SPECIMEN.primary not in pages.render_guide(_content(), {**science, "design_theme": "ink_saver"})
    with st.wearing(sheet_looks.theme_of_row({"work_order": science})):
        board = pages.board_document(_content())
    assert SPECIMEN.primary in board and not OLD.findall(board)
    assert "#2F7F8C" in pages.board_document(_content())


# ---- the slides tutorial
def _overlap(a, b) -> bool:
    return a[0] < b[0] + b[2] - 0.01 and b[0] < a[0] + a[2] - 0.01 and a[1] < b[1] + b[3] - 0.01 and b[1] < a[1] + a[3] - 0.01


def test_the_tutorial_takes_a_layout_for_each_kind_of_slide_and_nothing_covers_its_words(monkeypatch):
    from pptx import Presentation

    from src.lms_agents.tools import lesson_photos
    from src.lms_agents.tools.assignment_pptx import SLIDE_H, SLIDE_W
    from src.lms_agents.tools.student_slides import NOTICE_PROMPT, build_student_slides_bytes, student_slides_html, tutorial_plan
    from tests.test_lesson_photos import ART, CELLS, HAND, HEART, MUSCLE, NERVE, _made, _science_row

    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), CELLS: _made(2), MUSCLE: _made(3), NERVE: _made(4), HEART: _made(5)})
    plan = tutorial_plan(row["content_json"])
    assert [p["layout"] for p in plan] == ["split", "cards", "diptych", "observe"]
    for page in plan:
        shown = [(x, y, w, h + 0.34) for _, (x, y, w, h) in page["pictures"]]
        for box, _, _ in page["texts"]:
            assert 0 <= box[0] and box[0] + box[2] <= SLIDE_W + 0.01 and box[1] + box[3] <= SLIDE_H + 0.01
            assert not any(_overlap(box, picture) for picture in shown)
        if page["notice"]:
            assert not any(_overlap(page["notice"], picture) for picture in shown)
        for x, y, w, h in shown:                                        # inside a frame or a dark half, caption included
            assert any(px <= x and py <= y and x + w <= px + pw + 0.01 and y + h <= py + ph + 0.01
                       for px, py, pw, ph, _, _ in page["panels"])
    assert [bool(p["notice"]) for p in plan] == [False, False, False, True]
    cards = plan[1]["texts"][1:]
    assert [paragraphs[0][0] for _, paragraphs, _ in cards] == plan[1]["lines"]                # a card a line

    raw, count = build_student_slides_bytes(row, pictures=False)
    deck = Presentation(io.BytesIO(raw))
    texts = [" | ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame) for slide in deck.slides]
    assert NOTICE_PROMPT in texts[4] and NOTICE_PROMPT not in " ".join(texts[:4] + texts[5:])
    assert [sum(s.shape_type == 13 for s in slide.shapes) for slide in list(deck.slides)[1:5]] == [1, 1, 2, 1]
    html, preview = student_slides_html(row)
    assert preview == count and html.count(NOTICE_PROMPT) == 1


def test_the_tutorial_and_its_cover_wear_the_sheet_s_theme(monkeypatch):
    from src.lms_agents.tools import lesson_photos
    from src.lms_agents.tools.slide_artwork import FIELD
    from src.lms_agents.tools.student_slides import build_student_slides_bytes, student_slides_html
    from tests.test_lesson_photos import ART, CELLS, HAND, HEART, MUSCLE, NERVE, _made, _science_row

    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), CELLS: _made(2), MUSCLE: _made(3), NERVE: _made(4), HEART: _made(5)})
    row["content_json"][FIELD] = ART                                     # a cover picture: the dark hero
    colours = _slide_colours(build_student_slides_bytes(row, pictures=False)[0])
    assert {SPECIMEN.primary.lstrip("#"), SPECIMEN.dark.lstrip("#")} <= colours and "2F6F78" not in colours
    html, _ = student_slides_html(row)
    assert SPECIMEN.dark.lstrip("#") in html.upper() and not OLD.findall(html)
    young = copy.deepcopy(row)
    young["work_order"]["grade_level"] = "2"
    assert "2F6F78" in _slide_colours(build_student_slides_bytes(young, pictures=False)[0])
