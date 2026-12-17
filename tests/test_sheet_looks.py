"""The look of a sheet by grade band (Phase 39): cut paper for K-2, workbook for 3-6,
field notes for 7-9 and academic for 10-12 (Phase 87).

Brian picked the looks from mockups (review_set/mockups, review_set/looks_7_12). These
tests pin what makes them looks and not themes: the grade decides, a chosen theme or
no grade keeps the classic sheet, the student's copy sheds what is for the teacher,
the younger looks' header carries the house art (the secondary ones a grade line
instead), and the same work order always renders the same bytes.

Unit tests render through the Python templates (no LLM, no DB). The last test
prints real PDFs; it skips without Chromium.

Run: docker compose exec api pytest tests/test_sheet_looks.py -v
"""
from __future__ import annotations

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import sheet_art
from src.lms_agents.tools import sheet_looks as looks
from src.lms_agents.tools import subject_themes
from src.lms_agents.tools import slide_html_builder as sb
from src.lms_agents.tools import template_renderer as tr

K = {"grade": "K", "subject": "Math", "topic": "2D shapes"}
G4 = {"grade": "4", "subject": "Mathematics", "topic": "comparing fractions"}
G6 = {"grade": "6", "subject": "Science", "topic": "cells"}
G7 = {"grade": "7", "subject": "Science", "topic": "cells"}
G8 = {"grade": "8", "subject": "Science", "topic": "speed, distance and time"}
G11 = {"grade": "11", "subject": "Chemistry", "topic": "stoichiometry"}
FAMILY = ["worksheet", "exit_ticket", "quiz_test", "task_cards", "homework_packet", "study_guide"]


def _q(n: int, text: str = "", visual: dict | None = None) -> dict:
    q = {"question_number": n, "question_text": text or f"Count the stars in group {n}.", "answer": str(n),
         "difficulty": "easy", "standard_code": "K.CC.A.1"}
    if visual:
        q["visual"] = visual
    return q


def _content(n: int = 8, **scaffolds) -> dict:
    return {"title": "Shape Fun", "instructions": "Look at each picture. Circle your answer.",
            "questions": [_q(i) for i in range(1, n + 1)], "scaffolds": scaffolds}


HELPS = {
    "worked_example": {"problem": "Which shape is round?", "steps": ["Look.", "Circle it."], "answer": "circle"},
    "vocabulary_box": [{"term": "circle", "definition": "a round shape"}],
    "graphic_organizer": {"title": "Find the Shape", "steps": ["Look at the picture.", "Say the name.", "Circle it."]},
    "self_check_prompt": "Did I look at every picture?",
}


# ---------------------------------------------------------------------------
# 1. The grade decides
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("grade,expected", [
    ("K-2", "cut_paper"), ("Grades K–2", "cut_paper"), ("Grades 3 to 5", "workbook"),
    ("6-8", "field_notes"), ("9-12", "academic"), ("K-12", None),
])
def test_catalog_ranges_get_age_appropriate_type(grade, expected):
    assert looks.look_for({"grade": grade}, "retro_earth") == expected
    assert looks.look_for({"grade": grade}, "playful_primary") is None


def test_band_and_look_selection(monkeypatch):
    assert [looks.band_of(g) for g in ("K", "kindergarten", "1", "2", "Grade 3", "5", "6", "", None)] == \
        ["k2", "k2", "k2", "k2", "g35", "g35", None, None, None]
    assert looks.look_for(K, "retro_earth") == "cut_paper" and looks.look_for(G4, None) == "workbook"
    assert looks.look_for(G7, "retro_earth") == "field_notes" and looks.look_for(G11, "retro_earth") == "academic"
    assert looks.look_for(None, "retro_earth") is None and looks.look_for({"grade": "13"}, "retro_earth") is None
    # Grade 6 wears the 3-5 workbook look (Brian, 2026-11-11); it is still in the 6-8 band for everything else.
    # 7-9 and 10-12 have looks of their own (Brian, 2026-11-26).
    assert [looks.look_band(g) for g in ("K", "2", "3", "5", "6", "Grade 6", "7", "8", "9", "9th", "Grade 10", "11", "12", "", None)] == \
        ["k2", "k2", "g35", "g35", "g35", "g35", "g79", "g79", "g79", "g79", "g1012", "g1012", "g1012", None, None]
    assert looks.look_for(G6, "retro_earth") == "workbook" and looks.look_for(G6, "playful_primary") is None
    assert looks.look_for(K, "playful_primary") is None              # a theme picked on purpose keeps the classic sheet
    monkeypatch.setenv("SHEET_LOOKS", "0")
    assert looks.look_for(K, "retro_earth") is None
    assert looks.meta_from({"grade_level": "2", "subject": "ELA", "original_prompt": "main idea"}) == \
        {"grade": "2", "subject": "ELA", "topic": "main idea"}

    class WO:                                                         # the crew also passes a model
        grade_level, subject, topic, original_prompt = "5", "Science", "food webs", "x"
    assert looks.meta_from(WO()) == {"grade": "5", "subject": "Science", "topic": "food webs"} and looks.meta_from(None) == {}


@pytest.mark.parametrize("template", FAMILY)
def test_every_sheet_family_template_wears_the_look(template):
    content = _content(20 if template == "homework_packet" else 6)
    k2 = tr.render_template(template, content, meta=K)
    g35 = tr.render_template(template, content, meta=G4)
    assert 'class="sheet-body look-cut_paper"' in k2 and "'Baloo 2'" in k2 and "'Andika'" in k2
    assert 'class="sheet-body look-workbook"' in g35 and "'Lexend'" in g35
    for html in (k2, g35):
        assert '<div class="lk-head' in html and '<div class="sheet-band' not in html
        assert "Name<i></i>" in html and "@page { size: letter; margin: 0.45in 0.5in; }" in html
        assert "<style>\n@import url('https://fonts.googleapis.com/css2?family=" in html      # its fonts open its own stylesheet
    # A subject theme turns the grade tab into a pill over the title (Phase 178); a slim head has neither.
    assert '<div class="lk-pill">4th Grade Math · ' in g35 or template in ("exit_ticket",)
    assert '<div class="lk-tab">' not in k2 and '<div class="lk-pill">' not in k2 and '<div class="lk-tab">' not in g35


def test_grade_6_sheet_wears_the_workbook_look():
    content = _content()
    g6 = tr.render_template("worksheet", content, meta=G6)
    assert 'class="sheet-body look-workbook"' in g6 and "'Lexend'" in g6
    assert '<div class="lk-pill">6th Grade Science · ' in g6 and subject_themes.THEMES["specimen"].primary in g6
    assert g6 != tr.render_template("worksheet", content)                       # no longer the classic sheet
    key = tr.render_template("worksheet", content, answer_key=True, meta=G6)
    assert "look-workbook" in key


@pytest.mark.parametrize("template", FAMILY)
def test_secondary_sheets_wear_field_notes_and_academic(template):
    content = _content(20 if template == "homework_packet" else 6)
    g8 = tr.render_template(template, content, meta=G8)
    g11 = tr.render_template(template, content, meta=G11)
    assert 'class="sheet-body look-field_notes"' in g8 and "'Space Grotesk'" in g8 and "'Inter'" in g8
    assert 'class="sheet-body look-academic"' in g11 and "'Source Serif 4'" in g11
    for html in (g8, g11):
        assert '<div class="lk-head' in html and '<div class="sheet-band' not in html and "Name<i></i>" in html
        assert "<style>\n@import url('https://fonts.googleapis.com/css2?family=" in html      # its fonts open its own stylesheet
        assert '<img class="lk-art"' not in html and "lk-tab" not in html                     # no house art for teenagers
    if template != "exit_ticket":                                                             # a ticket's head is slim
        assert '<div class="lk-eyebrow">Grade 8 · Science</div><h1>' in g8
        assert '<div class="lk-eyebrow">Grade 11 · Chemistry</div><h1>' in g11


def test_secondary_grade_line_names_the_course():
    def line(meta):
        html = tr.render_template("worksheet", _content(), meta=meta)
        return html.split('<div class="lk-eyebrow">', 1)[1].split("</div>", 1)[0]
    assert line({"grade": "7", "subject": "Mathematics"}) == "Grade 7 · Math"
    assert line({"grade": "10th", "subject": "English Language Arts"}) == "Grade 10 · English"
    assert line({"grade": "9", "subject": "U.S. History"}) == "Grade 9 · U.S. History"
    assert line({"grade": "12", "subject": "AP <Calculus>"}) == "Grade 12 · AP &lt;Calculus&gt;"     # escaped
    assert line({"grade": "8"}) == "Grade 8"
    assert '<div class="lk-eyebrow">' not in tr.render_template("worksheet", _content(), meta=G4)   # only the secondary looks


def test_secondary_student_copy_keeps_the_example_and_the_key_keeps_everything():
    content = _content(8, **HELPS)
    for meta in (G8, G11):
        student = tr.render_template("worksheet", content, meta=meta)
        key = tr.render_template("worksheet", content, meta=meta, answer_key=True)
        assert "Worked Example" in student and "Vocabulary" not in student and "Find the Shape" not in student
        assert all(x in key for x in ("Worked Example", "Vocabulary", "Find the Shape", "Answer Key"))


def test_print_looks_work_on_the_secondary_looks():
    content = _content()
    for meta, look in ((G8, "look-field_notes"), (G11, "look-academic")):
        colour = tr.render_template("worksheet", content, theme="full_colour", meta=meta)
        saver = tr.render_template("worksheet", content, theme="ink_saver", meta=meta)
        assert look in colour and 'id="full-colour"' in colour
        assert look in saver and 'id="ink-saver"' in saver


def test_no_grade_or_another_band_is_the_classic_sheet():
    content = _content()
    classic = tr.render_template("worksheet", content)
    assert tr.render_template("worksheet", content, meta={"grade": "", "subject": "Science"}) == classic
    assert tr.render_template("worksheet", content, theme="playful_primary", meta=G11) == tr.render_template("worksheet", content, theme="playful_primary")
    assert tr.render_template("worksheet", content, theme="playful_primary", meta=K) == tr.render_template("worksheet", content, theme="playful_primary")
    assert "look-" not in classic and '<div class="sheet-band">' in classic and "lk-head" not in classic
    assert tr.render_template("flashcards", content, meta=K) == tr.render_template("flashcards", content)   # not a sheet-family template


def test_look_does_not_leak_between_renders():
    content = _content()
    classic = tr.render_template("worksheet", content)
    tr.render_template("worksheet", content, meta=K)
    assert looks.current() is None
    assert tr.render_template("worksheet", content) == classic
    assert tr.render_template("worksheet", content, meta=K) == tr.render_template("worksheet", content, meta=dict(K))   # the same bytes


# ---------------------------------------------------------------------------
# 2. The student's copy and the teacher's
# ---------------------------------------------------------------------------
def test_k2_student_copy_keeps_only_the_task():
    content = _content(8, **HELPS)
    student = tr.render_template("worksheet", content, meta=K)
    key = tr.render_template("worksheet", content, meta=K, answer_key=True)
    for gone in ("Worked Example", "Vocabulary", "Find the Shape"):
        assert gone not in student and gone in key
    assert "Check Yourself" in student and "Did I look at every picture?" in student
    assert "Answer Key" in key and "Name<i></i>" not in key


def test_g35_student_copy_keeps_the_example():
    content = _content(8, **HELPS)
    student = tr.render_template("worksheet", content, meta=G4)
    assert "Worked Example" in student and "Vocabulary" not in student and "Find the Shape" not in student
    assert "Vocabulary" in tr.render_template("worksheet", content, meta=G4, answer_key=True)


def test_an_organizer_that_asks_questions_stays_on_the_student_copy():
    story = {"title": "Story Map", "steps": ["Who is in the story?", "What happens first?", "What is the lesson?"]}
    for meta in (K, G4):
        student = tr.render_template("worksheet", _content(6, graphic_organizer=story, vocabulary_box=HELPS["vocabulary_box"]), meta=meta)
        assert "Story Map" in student and "Who is in the story?" in student and "Vocabulary" not in student


def test_classic_sheet_still_shows_every_help():
    student = tr.render_template("worksheet", _content(8, **HELPS))
    assert all(x in student for x in ("Worked Example", "Vocabulary", "Find the Shape"))


def test_packet_cover_and_study_guide_keep_their_helps():
    packet = tr.render_template("homework_packet", _content(20, **HELPS), meta=K)
    assert "Worked Example" in packet and "Vocabulary" in packet            # the cover is for the family
    guide = tr.render_template("study_guide", _content(6, **HELPS), meta=G4)
    assert "Words to Know" in guide


# ---------------------------------------------------------------------------
# 3. Layout rules that follow the look
# ---------------------------------------------------------------------------
def test_k2_two_across_allows_three_line_stems_only():
    short = [_q(i, "Luna has some stars. Cross out each star as you count.") for i in range(1, 9)]          # 55 chars
    long = [_q(i, "Read the story about the class garden again, then tell which helper waters the plants each day.") for i in range(1, 9)]
    assert '<div class="q-row">' in tr.render_template("worksheet", {"title": "T", "questions": short}, meta=K)
    assert '<div class="q-row">' not in tr.render_template("worksheet", {"title": "T", "questions": long}, meta=K)
    assert '<div class="q-row">' not in tr.render_template("worksheet", {"title": "T", "questions": long}, meta=G4)   # past 90 either way


def test_k2_exit_ticket_prints_one_to_a_page():
    content = {"title": "Exit Ticket", "instructions": "Add.", "questions": [_q(i, "2 + 1 = ?") for i in range(1, 4)]}
    assert tr.ticket_fits_twice(content["questions"])
    assert tr.render_template("exit_ticket", content).count("half-page ticket") == 2
    assert tr.render_template("exit_ticket", content, meta=K).count("half-page ticket") == 1
    assert tr.render_template("exit_ticket", content, meta=G4).count("half-page ticket") == 2


def test_quiz_score_moves_into_the_header():
    content = _content(4)
    quiz = tr.render_template("quiz_test", content, meta=G4)
    assert '<span class="lk-score">Score<i></i>/ 4</span>' in quiz
    assert '<span class="lk-score">' not in tr.render_template("quiz_test", content, meta=G4, answer_key=True)


def test_packet_nights_get_a_compact_header_with_the_day():
    packet = tr.render_template("homework_packet", _content(20), meta=G4)
    pages = packet.split('<div class="page sheet multi packet-page')[1:]
    assert len(pages) == 6
    assert 'class="lk-head slim' not in pages[0] and '<div class="lk-kicker">This Week</div>' in pages[0]
    assert all('class="lk-head slim' in p for p in pages[1:]) and '<div class="lk-kicker">Monday</div>' in pages[1]


def test_looks_switch_on_the_drawing_hooks():
    """visual_renderer draws shapes and pictures with hooks that are off by default
    (LOOK HOOKS there); a look turns them on from its stylesheet, never by a parameter."""
    k2 = tr.render_template("worksheet", _content(), meta=K)
    g35 = tr.render_template("worksheet", _content(), meta=G4)
    classic = tr.render_template("worksheet", _content())
    assert "body.look-cut_paper .shape-face { display: inline; }" in k2
    assert all(f"body.look-cut_paper .shape-c{i} {{ --shape-fill:" in k2 for i in range(4))
    # K-2 pictures print in flat colour (Brian's choice): the look swaps the picture's two layers and adds no tile
    assert "body.look-cut_paper .pic-flat { display: inline; }" in k2 and "body.look-cut_paper .pic-ink { display: none; }" in k2
    assert "--pic-tile" not in k2.split("body.look-cut_paper .shape-face")[1].split("</style>")[0]
    studio = subject_themes.THEMES["studio"]                       # a math sheet's theme (Phase 178)
    assert f"body.look-workbook {{ --pic-tile: {studio.soft};" in g35
    assert f"body.look-workbook .shape-c1 {{ --shape-fill: {subject_themes.light(studio)}; }}" in g35
    # The drawings carry the hooks in their markup on every sheet (class="pic-flat", var(--pic-tile, ...)), so what
    # must be absent is a stylesheet rule that turns one on: a selector (".pic-flat") or a value being set ("--pic-tile:").
    assert ".pic-flat" not in g35 and ".pic-ink" not in g35                                            # 3-5 keeps the one-ink drawing
    for rule in (".shape-face {", ".shape-face{", "--shape-fill:", "--pic-tile:", ".pic-flat", ".pic-ink"):
        assert rule not in classic, rule
    # and the hooks are really there to be switched: a K-2 page with a picture and a shape on it
    drawn = dict(_content())
    drawn["questions"] = [dict(q) for q in drawn["questions"]]
    drawn["questions"][0]["visual"] = {"type": "picture_choice", "options": ["cat", "dog", "fish"]}
    drawn["questions"][1]["visual"] = {"type": "shapes", "shapes": ["circle", "square"]}
    page = tr.render_template("worksheet", drawn, meta=K)
    assert page.count('<g class="pic-flat" display="none">') == 3 and page.count('<g class="pic-ink">') == 3
    assert page.count('<g class="shape-face" display="none">') == 2 and 'class="shape-item shape-c1"' in page


# ---------------------------------------------------------------------------
# 4. House art in the header
# ---------------------------------------------------------------------------
def test_art_choice_is_topic_then_subject():
    if not sheet_art.names():
        pytest.skip("no sheet art built (python scripts/build_sheet_art.py)")
    assert sheet_art.pick("Shape Fun", "2D shapes", "Math") in ("block_tower", "math_pattern_blocks", "math_honeycomb")
    assert sheet_art.pick("Comparing Fractions", None, "Mathematics") in ("baked_cake", "math_pizza_slices")
    assert sheet_art.pick("Following Energy", "food chains and food webs", "Science") == "food_web_meadow"
    assert sheet_art.pick("How a Butterfly Grows", "life cycle of a butterfly", "Science") == "monarch_butterfly"
    assert sheet_art.pick("Time Detectives", "telling time", "Math") == "school_bell"
    assert sheet_art.pick("Prime Detectives", "prime numbers", "Math") in sheet_art.SUBJECT_ART["math"]       # no topic picture: the subject's
    assert sheet_art.pick("Untitled", "zzz", "Art") is None
    assert sheet_art.pick("Volcano Facts", "", "") == "volcano_erupting"                                 # a picture's own name
    # A row can belong to a subject: "sound" is science, so a reading sheet on beginning sounds gets no guitar.
    assert sheet_art.pick("Beginning Sounds with Mia", "beginning sounds", "English Language Arts") == "kids_reading_together"
    assert sheet_art.pick("How Sound Travels", "sound and vibration", "Science") == "guitar_strings_vibrating"
    assert sheet_art.pick("Sound", "sound", "") == "guitar_strings_vibrating"                            # subject unknown: the row applies


MATH_TOPICS = ("Adding and Subtracting Mixed Numbers", "Dividing Decimals", "Long Division", "Place Value to the Millions",
               "Rounding Whole Numbers", "Order of Operations", "Ratios and Rates", "Area and Perimeter",
               "Volume of Rectangular Prisms", "Coordinate Plane", "Integers on a Number Line", "Writing Expressions",
               "One-Step Equations", "Prime and Composite Numbers", "Measurement Conversions", "Line Plots",
               "Elapsed Time", "Subtraction with Regrouping", "Skip Counting", "Angles", "Exponents", "Word Problems")


def test_math_sheets_do_not_all_get_one_picture():
    """Phase 193: 36 of 40 common math topics had printed the same puzzled child."""
    if not sheet_art.names():
        pytest.skip("no sheet art built (python scripts/build_sheet_art.py)")
    picks = [sheet_art.pick(t, t, "Mathematics") for t in MATH_TOPICS]
    assert "kid_thinking_question" not in picks and None not in picks
    assert len(set(picks)) >= 14 and max(picks.count(p) for p in picks) <= 3
    assert sheet_art.pick("Adding and Subtracting Mixed Numbers", None, "Mathematics") in ("baked_cake", "math_pizza_slices")
    assert sheet_art.pick("Coordinate Plane", "graphing ordered pairs", "Mathematics") == "math_treasure_map"
    assert sheet_art.pick("Integers on a Number Line", None, "Mathematics") == "math_above_below_water"   # before "number line"
    assert sheet_art.pick("Multi-Digit Multiplication", None, "Mathematics") in ("math_egg_carton", "farmers_market_goods")
    assert sheet_art.pick("Multiplication Facts", "times tables", "Mathematics") in ("math_egg_carton", "farmers_market_goods")
    # The same sheet keeps its picture: student copy, key and every render after.
    assert len({sheet_art.pick("Prime and Composite Numbers", "primes", "Mathematics") for _ in range(5)}) == 1
    assert len({sheet_art.pick("Dividing Fractions", None, "Mathematics") for _ in range(5)}) == 1


def test_math_pictures_are_math_only():
    """The pictures drawn for math rows never reach another subject through a shared word."""
    if not sheet_art.names():
        pytest.skip("no sheet art built (python scripts/build_sheet_art.py)")
    drawn = [n for n in sheet_art.names() if n.startswith("math_")]
    assert len(drawn) == 20
    for title in ("Properties of Water", "Sea Level Rise", "Measuring Mass", "Balanced Forces", "Probability of Traits"):
        assert not (sheet_art.pick(title, None, "Science") or "").startswith("math_")
    rows = {n for _, choices, *_ in sheet_art.TOPIC_ART for n in ((choices,) if isinstance(choices, str) else choices)}
    assert set(drawn) <= rows | set(sheet_art.SUBJECT_ART["math"])                                   # every one is used


def test_art_words_stay_in_their_subject():
    if not sheet_art.names():
        pytest.skip("no sheet art built (python scripts/build_sheet_art.py)")
    assert sheet_art.pick("Writing Expressions", None, "Mathematics") != "girl_writing_journal"
    assert sheet_art.pick("Story Problems", "story problems", "Mathematics") != "kids_reading_together"
    assert sheet_art.pick("Body Systems", None, "Science") != "solar_system_planets"                     # "system" is no picture's word
    assert sheet_art.pick("The Rock Cycle", None, "Science") == "volcano_erupting"
    assert sheet_art.pick("Rocks and Soil", None, "Science") == "canyon_rock_layers"
    assert sheet_art.pick("American Revolution", None, "Social Studies") == "colonial_village"
    assert sheet_art.pick("Ancient Egypt", None, "Social Studies") == "world_map_continents"
    assert sheet_art.pick("Letter Sounds", "letter sounds", "English Language Arts") == "kids_reading_together"


def test_header_carries_the_art_as_a_data_uri():
    if not sheet_art.names():
        pytest.skip("no sheet art built (python scripts/build_sheet_art.py)")
    k2 = tr.render_template("worksheet", _content(), meta=K)
    g35 = tr.render_template("worksheet", _content(), meta=G4)
    assert k2.count('<img class="lk-art" src="data:image/webp;base64,') == 1 and "no-art" not in k2.split("lk-head")[1][:20]
    assert sheet_art.data_uri("block_tower") != sheet_art.data_uri("block_tower", looks.SPOT)            # one ink for the workbook
    assert g35.count('<img class="lk-art"') == 1
    assert sheet_art.data_uri("no_such_picture") is None and sheet_art.img(None) == ""


def test_sheet_without_art_folder_still_renders(monkeypatch, tmp_path):
    monkeypatch.setattr(sheet_art, "ART_DIR", tmp_path)
    sheet_art.names.cache_clear()
    sheet_art.data_uri.cache_clear()
    try:
        html = tr.render_template("worksheet", _content(), meta=K)
        assert "lk-head no-art" in html and "<img" not in html
    finally:
        monkeypatch.undo()
        sheet_art.names.cache_clear()
        sheet_art.data_uri.cache_clear()


# ---------------------------------------------------------------------------
# 5. The work order reaches the renderer
# ---------------------------------------------------------------------------
def test_render_python_view_takes_the_look_from_the_work_order():
    content = _content()
    wo = {"grade_level": "1", "subject": "Mathematics", "topic": "shapes"}
    student = crew.render_python_view("worksheet", content, None, "retro_earth", answer_key=False, work_order=wo)
    assert "look-cut_paper" in student
    assert student == crew.render_python_view("worksheet", content, None, "retro_earth", answer_key=False, work_order=dict(wo))
    assert "look-" not in crew.render_python_view("worksheet", content, None, "retro_earth", answer_key=False)


# ---------------------------------------------------------------------------
# 6. Slides
# ---------------------------------------------------------------------------
def test_slide_css_follows_the_deck_band():
    k2, g35, g68 = sb.slide_css("retro_earth", "k2"), sb.slide_css("retro_earth", "g35"), sb.slide_css("retro_earth", "g68")
    assert k2.startswith("@import") and "Baloo+2" in k2.split(";")[0] and "'Baloo 2'" in k2
    assert g35.startswith("@import") and "Lexend" in g35.split(";")[0] and ".slide::before" in g35
    assert "Baloo" not in g68 and "Lexend" not in g68
    assert "Lexend" not in sb.slide_css("playful_primary", "g35")                      # a chosen theme keeps its own slides
    assert "'Lexend'" in sb.slide_css("workbook", "g35")                               # the look's own theme name counts
    assert looks.slide_theme("k2", "retro_earth") == "cut_paper" and looks.slide_theme("g68", "retro_earth") == "retro_earth"
    assert looks.slide_theme("k2", "bold_bright") == "bold_bright"


def test_grade_6_deck_wears_the_workbook_look_at_its_own_sizes():
    assert sb.band_for("6") == "g68" and sb.look_band_for("6") == "g35"       # sized as 6-8, dressed as 3-5
    assert sb.look_band_for("7") == "g79" and sb.look_band_for("4") == "g35" and sb.look_band_for("K") == "k2"
    worn = sb.slide_css("retro_earth", "g68", look_band=sb.look_band_for("6"))
    assert worn.startswith("@import") and "Lexend" in worn.split(";")[0] and ".slide::before" in worn
    assert "Lexend" not in sb.slide_css("retro_earth", "g68", look_band=sb.look_band_for("7"))
    content = {"title": "Cells", "questions": [_q(1, "What does the nucleus do?")],
               "deck": {"meta": {"grade": "6", "subject": "Science"}, "objective": "I can name the parts of a cell.",
                        "teach": [{"title": "The cell", "bullets": ["Cells are the units of life."], "notes": "Say it."}]}}
    g6 = sb.deck_documents(content, {"grade_level": "6", "subject": "Science"})
    assert g6 and all("'Lexend'" in d["html"] for d in g6)
    g7 = sb.deck_documents(dict(content, deck=dict(content["deck"], meta={"grade": "7", "subject": "Science"})),
                           {"grade_level": "7", "subject": "Science"})
    assert g7 and all("'Lexend'" not in d["html"] for d in g7)
    rendered = tr.render_template("slide_deck", content)                       # the deck renderer reads the grade from deck.meta
    assert "'Lexend'" in rendered


def test_secondary_decks_wear_their_looks_at_their_own_sizes():
    assert sb.band_for("8") == "g68" and sb.look_band_for("8") == "g79"
    assert sb.band_for("11") == "g912" and sb.look_band_for("11") == "g1012"
    g79 = sb.slide_css("retro_earth", "g68", look_band="g79")
    g1012 = sb.slide_css("retro_earth", "g912", look_band="g1012")
    assert g79.startswith("@import") and "Space+Grotesk" in g79.split(";")[0] and "'Space Grotesk'" in g79
    assert g1012.startswith("@import") and "Source+Serif+4" in g1012.split(";")[0] and "'Source Serif 4'" in g1012
    assert looks.slide_theme("g79", "retro_earth") == "field_notes" and looks.slide_theme("g1012", None) == "academic"
    assert "Space Grotesk" not in sb.slide_css("playful_primary", "g68", look_band="g79")       # a chosen theme keeps its slides
    content = {"title": "Moles", "questions": [_q(1, "How many moles are in 18 g of water?")],
               "deck": {"meta": {"grade": "11", "subject": "Chemistry"}, "objective": "I can convert grams to moles.",
                        "teach": [{"title": "The mole", "bullets": ["A mole is a count."], "notes": "Say it."}]}}
    g11 = sb.deck_documents(content, {"grade_level": "11", "subject": "Chemistry"})
    assert g11 and all("'Source Serif 4'" in d["html"] for d in g11)
    g8 = sb.deck_documents(dict(content, deck=dict(content["deck"], meta={"grade": "8", "subject": "Science"})),
                           {"grade_level": "8", "subject": "Science"})
    assert g8 and all("'Space Grotesk'" in d["html"] and "'Source Serif 4'" not in d["html"] for d in g8)
    assert "'Source Serif 4'" in tr.render_template("slide_deck", content)


def test_worked_example_chip_is_escaped_once():
    content = {"title": "T", "questions": [_q(1)], "deck": {"meta": {"grade": "K", "subject": "Math"}, "objective": "I can count.",
               "worked_example": {"title": "Let's try one together", "problem": "Count 3.", "steps": ["Point.", "Count."], "answer": "3"}}}
    worked = next(s for s in sb.deck_slides(content, {"grade_level": "K", "subject": "Math"}) if s["kind"] == "worked")
    assert "Let&#x27;s try one together" in worked["body"] and "&amp;#x27;" not in worked["body"]


# ---------------------------------------------------------------------------
# 7. On paper (Playwright + PyMuPDF; skips without them)
# ---------------------------------------------------------------------------
def test_printed_looks_keep_their_margins_and_page_counts():
    pytest.importorskip("playwright")
    fitz = pytest.importorskip("fitz")
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    pictures = [_q(i, "Which shape is a circle?", {"type": "picture_choice", "options": ["circle", "square", "triangle"]}) for i in range(1, 9)]
    content = {"title": "Shape Fun", "instructions": "Look at each picture. Circle your answer.", "questions": pictures, "scaffolds": HELPS}
    for meta, most in ((K, 2), (G4, 2)):
        try:
            pdf = html_to_pdf_bytes(tr.render_template("worksheet", content, meta=meta), timeout_ms=30_000)
        except Exception as exc:  # noqa: BLE001 - no browser here
            pytest.skip(f"Chromium not available: {exc}")
        doc = fitz.open(stream=pdf, filetype="pdf")
        assert doc.page_count <= most
        for page in doc:
            blocks = [b for b in page.get_text("blocks") if str(b[4]).strip()]
            assert blocks and min(b[1] for b in blocks) / 72 >= 0.4 and (page.rect.height - max(b[3] for b in blocks)) / 72 >= 0.4
        assert "Made with Lulia Lesson Lab" in " ".join(str(b[4]) for b in doc[-1].get_text("blocks"))


def test_printed_secondary_looks_keep_their_margins_and_print_the_grade_line():
    pytest.importorskip("playwright")
    fitz = pytest.importorskip("fitz")
    from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes
    words = [_q(i, "A car travels 120 miles in 2 hours. What is its average speed, and how would the answer change "
                   "if the trip took 3 hours instead?") for i in range(1, 11)]
    content = {"title": "Speed, Distance and Time", "instructions": "Show your work for each problem.", "questions": words,
               "scaffolds": HELPS}
    for meta, line in ((G8, "GRADE 8 · SCIENCE"), (G11, "GRADE 11 · CHEMISTRY")):
        try:
            pdf = html_to_pdf_bytes(tr.render_template("worksheet", content, meta=meta), timeout_ms=30_000)
        except Exception as exc:  # noqa: BLE001 - no browser here
            pytest.skip(f"Chromium not available: {exc}")
        doc = fitz.open(stream=pdf, filetype="pdf")
        assert doc.page_count <= 3
        first = doc[0].get_text()
        squeeze = lambda s: "".join(s.upper().split())                    # noqa: E731 - letter-spaced text extracts with gaps
        assert squeeze(line) in squeeze(first) and "Name" in first and "Date" in first
        for page in doc:
            blocks = [b for b in page.get_text("blocks") if str(b[4]).strip()]
            assert blocks and min(b[1] for b in blocks) / 72 >= 0.4 and (page.rect.height - max(b[3] for b in blocks)) / 72 >= 0.4
        assert "Made with Lulia Lesson Lab" in " ".join(str(b[4]) for b in doc[-1].get_text("blocks"))
