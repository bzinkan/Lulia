"""A sheet the teacher shows Lulia, made again on their topic (Phase 185).

Brian: "Have teachers upload work via document, pic, or photo in "create" and "next week" and have Lulia create
similar work based off what the teacher wants. need to train the agent to do this well."

Phase 144 read a pasted picture into a few words. Here a PDF and a Word file are taken too, the reading says how the
sheet is built question by question (its parts, how each question is answered, the drawing each one uses), the
writer is held to that, and a worksheet or a quiz prints its parts and its word bank. Measured on 13 made-up teacher
sheets with scripts/similar_work/bench.py; the reader is a stand-in here, as in tests/test_chat_pictures.py.

Run: docker compose exec api pytest tests/test_similar_work.py -q
"""
from __future__ import annotations

import io
import json

import httpx
import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import chat_pictures as cp
from src.lms_agents.tools import pedagogy_director as director
from src.lms_agents.tools import template_renderer as tr
from tests.test_chat_pictures import BASE, PIC, Reader, _png, create, pictures, school  # noqa: F401
from tests.test_scan_batches import _auth

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401

PIC3, PIC4, PIC5 = ("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa4",
                    "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa5")

# A reading the way the new reader writes one: a sheet in two parts, with drawings and a word bank.
BUILT = {
    "kind": "worksheet", "topic": "Reading comprehension and vocabulary in a short story", "subject": "English Language Arts",
    "grade": None, "shows": "A reading worksheet with a short story about a lost kite, vocabulary practice, and questions",
    "shape": "A boxed story, a word bank with three blanks, then four questions with lines.",
    "directions": "Read the story, then use the word bank and answer the questions.",
    "level": "Short sentences, grade 3 words.",
    "parts": ["Part A: Words", "Part B: Questions"],
    "features": ["word_bank", "passage", "answer_lines", "a made-up feature"],
    "passage": {"about": "a child who gets a kite back with a neighbour's help", "genre": "story", "length": "5 short paragraphs"},
    "items": [
        {"part": "Part A: Words", "type": "fill_in_blank", "asks": "Use a word from the bank: how the kite went over the fence",
         "answer": "fill_blank", "visual": None},
        {"part": "Part A: Words", "type": "fill_in_blank", "asks": "Use a word from the bank: how Quillon held the ladder",
         "answer": "fill blank"},
        {"part": "Part B: Questions", "type": "multiple_choice", "asks": "What happened after the string slipped?",
         "answer": "circle", "visual": "pictures", "visual_note": "a kite in a tree"},
        {"part": "Part C: Not a part", "type": "short_answer", "asks": "Why did the child give the neighbour an apple?",
         "answer": "write_sentences", "visual": "a hologram", "visual_note": "ignored"},
    ],
    "names": False, "readable": True,
}


def _pdf(pages: int = 1, words: str = "Fractions practice. Quillon wrote 3/4 here.") -> bytes:
    import fitz
    doc = fitz.open()
    for n in range(pages):
        page = doc.new_page(width=612, height=792)
        page.insert_text((40, 60), f"{words} Page {n + 1}.", fontsize=12)
        page.insert_text((40, 100), "1. Shade 2/3 of the bar.   2. Compare 1/2 and 2/4.", fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def _docx() -> bytes:
    from docx import Document
    doc = Document()
    doc.add_heading("Water Cycle Review", level=1)
    doc.add_paragraph("Part A: Words to know. Quillon, write each word on the line.")
    doc.add_paragraph("1. When water turns into vapor it is called ________.")
    doc.add_picture(io.BytesIO(_png((300, 200))))
    doc.add_paragraph("2. Label the picture: where does condensation happen?")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. A PDF and a Word file are taken, kept as pages and words, never as the file
# ---------------------------------------------------------------------------
def test_what_kind_of_file_it_is_comes_from_its_bytes():
    assert cp.file_kind("shot.png", _png()) == "picture"
    assert cp.file_kind("anything", _pdf()) == "pdf"
    assert cp.file_kind("x.pdf", _docx()) == "word"                       # the name never decides
    for data, says in ((b"", "empty"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64, "older Word file"),
                       (b"PK\x03\x04 not a zip", "PDFs and Word files"), (b"just words", "PDFs and Word files")):
        with pytest.raises(cp.PictureProblem, match=says):
            cp.file_kind("f", data)


def test_a_pdf_is_kept_as_its_first_pages_and_their_words(school):
    kept = cp.save_file(school.tid, _pdf(6), "Unit 3.pdf")
    assert (kept["kind"], kept["pages"]) == ("pdf", 6)
    pid = kept["picture_id"]
    assert cp.meta(school.tid, pid) == {"kind": "pdf", "pages": 6, "images": cp.DOC_PAGES, "words": True}
    source = cp._source(school.tid, pid)
    assert len(source["images"]) == cp.DOC_PAGES and source["text"].startswith("Page 1: Fractions practice.")
    assert cp.load(school.tid, pid, thumb=True) and cp.load(school.tid, pid)             # the chat can show it
    assert cp._source(school.other_tid, pid) is None and cp.meta(school.other_tid, pid) == {"kind": "picture"}
    cp.remove(school.tid, pid)
    assert cp._source(school.tid, pid) is None and cp.load(school.tid, pid, thumb=True) is None
    assert cp.meta(school.tid, pid) == {"kind": "picture"}                               # every part went


def test_a_word_file_is_kept_as_its_words_and_pictures(school):
    kept = cp.save_file(school.tid, _docx(), "review.docx")
    assert (kept["kind"], kept["pages"]) == ("word", 0)
    source = cp._source(school.tid, kept["picture_id"])
    assert source["kind"] == "word" and len(source["images"]) == 1
    assert "When water turns into vapor" in source["text"] and "[picture 1]" in source["text"]
    assert cp.load(school.tid, kept["picture_id"], thumb=True)[:3] == b"\xff\xd8\xff"     # a drawn page for the chat
    with pytest.raises(cp.PictureProblem, match="over 20 MB"):
        cp.save_file(school.tid, _pdf() + b"0" * cp.MAX_DOC_BYTES, "huge.pdf")


def test_a_file_is_read_as_pages_and_words_with_a_students_name_taken_out(school):
    pdf = cp.save_file(school.tid, _pdf(6), "unit.pdf")["picture_id"]
    word = cp.save_file(school.tid, _docx(), "review.docx")["picture_id"]
    shot = cp.save(school.tid, _png())["picture_id"]
    reader = Reader({**BUILT, "kind": "quiz"}, BUILT, {**BUILT, "kind": "problem"})
    readings = cp.read(school.tid, [pdf, word, shot], client=reader)
    content = reader.calls[0]["messages"][0]["content"]
    texts = [block["text"] for block in content if block["type"] == "text"]
    assert texts[0] == "Attachment 1: a PDF: its first 4 of 6 pages."
    assert [block["type"] for block in content[1:5]] == ["image"] * 4
    words = next(t for t in texts if t.startswith("The same pages' own words:"))
    assert "a student wrote 3/4" in words and "Quillon" not in json.dumps(texts)            # decision 10, before the reader
    assert any(t.startswith("Attachment 2: a Word file. Its words:") for t in texts) and "[picture 1]:" in texts
    assert "Attachment 3: a picture." in texts and "There are 3 attachments" in texts[-1]
    assert "unit.pdf" not in json.dumps(texts) and "review.docx" not in json.dumps(texts)    # a file's name stays home
    assert (readings[0]["file"], readings[0]["pages_read"], readings[0]["pages"]) == ("pdf", 4, 6)
    assert readings[1]["file"] == "word" and "file" not in readings[2]
    seen = cp.together(readings)
    assert seen["template"] == "quiz_test" and seen["files"] == 2 and seen["part_read"] == (4, 6)
    assert "I read its first 4 of 6 pages." in cp.line(seen)


# ---------------------------------------------------------------------------
# 2. The reading says how the sheet is built, question by question
# ---------------------------------------------------------------------------
def test_a_reading_keeps_only_what_lulia_knows_and_no_names():
    reading = cp.clean(BUILT, hide=lambda text: text.replace("Quillon", "a student"))
    assert reading["parts"] == ["Part A: Words", "Part B: Questions"]
    assert reading["features"] == ["word_bank", "passage", "answer_lines", "sections"]         # unknown ones dropped
    assert reading["passage"]["about"].startswith("a child who gets a kite back")
    first, second, third, fourth = reading["items"]
    assert first == {"type": "fill_in_blank", "asks": "Use a word from the bank: how the kite went over the fence",
                     "part": "Part A: Words", "answer": "fill_blank"}
    assert second["answer"] == "fill_blank" and "a student held the ladder" in second["asks"]
    assert third["visual"] == "pictures" and third["visual_note"] == "a kite in a tree"
    assert "part" not in fourth and "visual" not in fourth and "visual_note" not in fourth   # not a part, not a drawing
    assert cp.clean({"shows": "A sheet"})["parts"] == [] and cp.clean({"shows": "A sheet"})["passage"] is None


@pytest.mark.parametrize("kind, template", [("worksheet", "worksheet"), ("quiz", "quiz_test"), ("exit_ticket", "exit_ticket"),
                                            ("task_cards", "task_cards"), ("passage", None), ("problem", None)])
def test_what_the_teacher_showed_is_what_gets_made(kind, template):
    assert cp.together([{**cp.clean({**BUILT, "kind": kind}), "picture_id": PIC}])["template"] == template


def test_the_writer_is_told_each_question_its_part_and_its_drawing():
    notes = cp.notes(cp.together([{**cp.clean(BUILT), "picture_id": PIC}]), "make one like this")
    text = cp.as_text(notes)
    assert 'Section "Part A: Words":' in text and 'Section "Part B: Questions":' in text
    assert "3. [multiple_choice] What happened after the string slipped? | student: circle a choice | " \
           "drawing: pictures (a kite in a tree)" in text
    assert "It has: word bank, passage, answer lines, sections" in text and "Its reading: story; 5 short paragraphs" in text
    sheet = cp.writer_block({"picture_notes": notes, "output_template_id": "worksheet"})
    for said in ("give every question a `section`", "`word_bank`", "give the new question that drawing as its `visual`",
                 "write a new `passage`", "question by question", "never copy a sentence from the picture"):
        assert said in sheet, said
    ticket = cp.writer_block({"picture_notes": notes, "output_template_id": "exit_ticket"})
    assert "`section`" not in ticket and "`word_bank`" not in ticket and "question by question" in ticket
    plain = cp.notes(cp.together([{**cp.clean({**BUILT, "parts": [], "features": [], "passage": None,
                                                "items": [{"type": "computation", "asks": "Add 2 and 3"}]}),
                                   "picture_id": PIC}]))
    block = cp.writer_block({"picture_notes": plain, "output_template_id": "worksheet"})
    assert "`section`" not in block and "`visual`" not in block and "`word_bank`" not in block


FOOD_WEB = {"type": "short_answer", "visual": "flow_chart", "visual_note": "a pond food web with six animals"}


def test_a_drawing_several_questions_share_is_drawn_once():
    """Found by the measure: one food web for four questions came back drawn on all four, three pages long."""
    reading = cp.clean({"shows": "A food web sheet", "kind": "worksheet", "items": [
        {**FOOD_WEB, "asks": "Name a producer"},
        {**FOOD_WEB, "asks": "Name a consumer"},                                         # repeated: the same one
        {"type": "short_answer", "asks": "What eats the frog?", "visual": "same as above"},
        {"type": "short_answer", "asks": "Draw an arrow", "visual": "flow_chart", "visual_note": "a forest food web"},
    ]})
    visuals = [i.get("visual") for i in reading["items"]]
    assert visuals == ["flow_chart", cp.SAME, cp.SAME, "flow_chart"]                  # a different web is its own
    assert "visual_note" not in reading["items"][1]
    lone = cp.clean({"shows": "x", "items": [{"type": "other", "asks": "First", "visual": "same_as_above"}]})
    assert "visual" not in lone["items"][0]                                            # nothing above it to share
    notes = cp.notes(cp.together([{**reading, "picture_id": PIC}]))
    assert "drawing: the same one as the question before" in cp.as_text(notes)
    block = cp.writer_block({"picture_notes": notes, "output_template_id": "worksheet"})
    assert "draw it once, as the `visual` of the first question that uses it" in block


def test_a_question_that_names_an_earlier_drawing_is_not_missing_one():
    content = {"questions": [
        {"question_number": 1, "question_text": "Look at the diagram. Name a producer.", "visual": {"type": "flow_chart"}},
        {"question_number": 2, "question_text": "Use the diagram in question 1. What eats the frog?"},
        {"question_number": 3, "question_text": "Use the diagram in question 2. What eats the fish?"},
    ]}
    missing = crew._detect_missing_visuals(content)
    assert len(missing) == 1 and missing[0].startswith("Question 3 ")                  # question 2 has no drawing


def test_a_sheet_shown_gets_only_its_own_help_boxes():
    sheet = {"kind": "worksheet", "features": ["word_bank", "graphic_organizer"]}
    assert director.shown_boxes({"picture_notes": {"pictures": [sheet]}}) == {"graphic_organizer"}
    assert director.shown_boxes({"picture_notes": {"pictures": [{"kind": "problem", "features": []}]}}) is None
    assert director.shown_boxes({}) is None
    brief = {"scaffolds_required": ["worked_example", "graphic_organizer", "cer_frame"]}
    director.fit_brief_to_sheet(brief, {"picture_notes": {"pictures": [sheet]}, "topic": "food webs"})
    assert brief["scaffolds_required"] == ["graphic_organizer"]
    notes = cp.notes(cp.together([{**cp.clean({"shows": "A sheet", "kind": "worksheet", "features": []}),
                                   "picture_id": PIC}]))
    assert "add none" in cp.writer_block({"picture_notes": notes, "output_template_id": "worksheet"})
    problem = cp.notes(cp.together([{**cp.clean({"shows": "One problem", "kind": "problem"}), "picture_id": PIC}]))
    assert "add none" not in cp.writer_block({"picture_notes": problem, "output_template_id": "worksheet"})


def test_a_vocabulary_box_on_the_teachers_sheet_prints_for_the_student():
    """Found by the measure: a roots box (bene, mal, chron) over a matching sheet was written and then kept off the
    student copy, as every grade look keeps vocabulary for the teacher (decision 34)."""
    from src.lms_agents.tools import sheet_looks

    shown = {"picture_notes": {"pictures": [{"kind": "worksheet", "features": ["vocabulary_box", "matching_columns"]}]}}
    roots = {"vocabulary_box": [{"term": "bene", "definition": "good"}]}
    content = cp.attach_shown({"questions": [], "scaffolds": roots}, shown)
    assert content["student_sees"] == ["vocabulary_box"]
    assert "student_sees" not in cp.attach_shown({"scaffolds": roots}, {})
    assert "student_sees" not in cp.attach_shown(
        {"scaffolds": roots}, {"picture_notes": {"pictures": [{"kind": "problem", "features": ["vocabulary_box"]}]}})
    token = sheet_looks.activate({"grade": "10", "subject": "English Language Arts", "topic": "roots"}, "retro_earth")
    try:
        assert sheet_looks.current()                                          # a grade look is on
        assert "vocabulary_box" in sheet_looks.student_view(content, False)["scaffolds"]
        assert "vocabulary_box" not in sheet_looks.student_view({"scaffolds": roots}, False)["scaffolds"]
    finally:
        sheet_looks.deactivate(token)
    assert cp.carry_shown(content, {"questions": []})["student_sees"] == ["vocabulary_box"]   # a refine keeps it
    assert "student_sees" not in cp.carry_shown({}, {"student_sees": ["vocabulary_box"]})     # never the model's


def test_a_sheet_shown_is_not_given_another_reading_or_evidence_shape():
    for subject in ("Science", "English Language Arts"):
        own = tr.shape_brief("worksheet", 8, subject=subject, grade="4")
        shown = tr.shape_brief("worksheet", 8, subject=subject, grade="4", shown=True)
        assert ("EVIDENCE SHAPE" in own or "passage" in own) and "EVIDENCE SHAPE" not in shown
        assert "`passage` {title, text, source}" not in shown


def test_a_reading_kept_before_this_phase_still_reads():
    old = {"kind": "worksheet", "topic": "Rounding", "subject": None, "grade": None, "shows": "A rounding sheet",
           "shape": "Ten rows.", "items": [{"type": "computation", "asks": "Round 47"}], "names": False, "readable": True}
    seen = cp.together([{**old, "picture_id": PIC}])
    assert seen["template"] == "worksheet" and "- 1. [computation] Round 47" in cp.as_text(cp.notes(seen))


# ---------------------------------------------------------------------------
# 3. A worksheet or a quiz prints its parts and its word bank
# ---------------------------------------------------------------------------
def _sheet(sections=True, **over):
    names = ["Part A: Compare", "Part A: Compare", "Part A: Compare", "Part B: Round"]
    questions = [{"question_number": n, "question_text": f"Question {n}?", "answer": str(n),
                  **({"section": names[n - 1]} if sections else {})} for n in range(1, 5)]
    return {"title": "Place value", "instructions": "Answer each one.", "questions": questions, **over}


def test_a_sheet_in_parts_prints_each_heading_once_above_its_part():
    assert tr.section_heads(_sheet()["questions"]) == [
        '<div class="q-section-head">Part A: Compare</div>', "", "", '<div class="q-section-head">Part B: Round</div>']
    for render in (tr.render_worksheet, tr.render_quiz_test):
        html = render(_sheet(word_bank=["tens", "ones", "hundreds"]), {})
        assert html.count('class="q-section-head"') == 2 and html.count('class="q-section"') == 2, render.__name__
        assert html.index("Part A: Compare") < html.index("Question 1?") < html.index("Part B: Round") < html.index("Question 4?")
        assert '<div class="word-bank-title">Word Bank</div>' in html and html.index("hundreds") < html.index("Question 1?")
    # A heading is the model's words: it is printed as text, never as markup.
    odd = _sheet()
    odd["questions"][0]["section"] = "<b>Part</b> & more"
    assert "&lt;b&gt;Part&lt;/b&gt; &amp; more" in tr.render_worksheet(odd, {})


def test_a_sheet_with_no_parts_prints_as_it_did():
    html = tr.render_worksheet(_sheet(sections=False), {})
    assert "q-section" not in html.split("</style>")[-1] and tr.section_heads(_sheet(sections=False)["questions"]) == [""] * 4
    assert "word-bank-title" not in tr.render_quiz_test(_sheet(sections=False), {}).split("</style>")[-1]


def test_the_checker_sees_the_headings_and_the_writer_may_write_them():
    view = crew._printed_source(_sheet(word_bank=["tens"]), None, "worksheet")
    assert [q.get("printed_under_heading") for q in view["questions"]] == ["Part A: Compare"] * 3 + ["Part B: Round"]
    assert view["word_bank"] == ["tens"]
    assert "printed_under_heading" not in json.dumps(crew._printed_source(_sheet(), None, "exit_ticket"))
    assert '"section": "optional' in crew._CONTENT_STATIC_RULES and '"word_bank": ["optional' in crew._CONTENT_STATIC_RULES


def test_a_sheet_shown_by_the_teacher_is_not_pulled_toward_another_sheets_shape():
    assert crew._fetch_reference_exemplars({"picture_notes": {"pictures": [{"shows": "x"}]}}, {"standards": []}) is None


# ---------------------------------------------------------------------------
# 4. The teacher's Topic is always made (found by the measure: a grade 4 timeline came back as a note)
# ---------------------------------------------------------------------------
TOPIC_4 = "Events leading to American independence"


@pytest.mark.parametrize("entry, names", [
    ("Events leading to American independence, including the American Revolution, because it is grade 5", True),
    ("American independence", True),
    ("The Constitution and early republic", False),
    ("Later United States history", False),
])
def test_a_line_that_is_the_topic_itself_is_found(entry, names):
    assert director.names_topic(entry, TOPIC_4) is names


def test_a_nearby_skill_stays_out():
    assert not director.names_topic("Adding fractions with like denominators", "adding fractions with unlike denominators")
    assert not director.names_topic("adding within 100", "adding within 20")
    assert not director.names_topic("anything", "")


def test_a_brief_never_rules_out_the_teachers_own_topic():
    brief = {
        "topic_scope": {"topic": TOPIC_4, "includes": [], "excludes": [
            "Events leading to American independence, because they are assigned to grade 5", "Later United States history"]},
        "content_scope": {"in_scope_domains": ["State history"],
                          "out_of_scope_domains": ["American independence", "Westward expansion"],
                          "grade_specific_notes": "Grade 4 is state history. The requested topic is grade 5 and cannot be "
                                                  "generated under the grade-4 scope. Use primary sources."},
    }
    director.fit_brief_to_sheet(brief, {"topic": TOPIC_4, "grade_level": "4", "subject": "Social Studies"})
    assert brief["topic_scope"]["excludes"] == ["Later United States history"]
    assert brief["content_scope"]["out_of_scope_domains"] == ["Westward expansion"]
    assert brief["content_scope"]["grade_specific_notes"] == "Grade 4 is state history. Use primary sources."
    untouched = {"topic_scope": {"excludes": ["Westward expansion"]}}
    assert director.hold_topic(untouched, None) == untouched


def test_the_brief_and_the_writer_are_told_the_topic_is_always_made():
    order = {"grade_level": "4", "subject": "Social Studies", "topic": TOPIC_4, "question_count": 5}
    prompt = director._build_user_prompt(order, {"standards": []}, None, None, None, None)
    assert "is always made: never put it, or what it names, under topic_scope.excludes" in prompt
    assert "introduces it at grade 4's level" in prompt


# ---------------------------------------------------------------------------
# 5. Create: the kind of sheet comes from the teacher's words, else from what they showed
# ---------------------------------------------------------------------------
def test_a_picture_about_vocabulary_makes_a_sheet_not_key_terms(create, pictures):
    pictures.shown[PIC3] = BUILT
    out = turn(message="Make one like this", pictures=[PIC3], class_id=CLASS_ID)
    order = create["enqueued"][0][1]
    assert order["output_template_id"] == "worksheet" and order["topic"] == BUILT["topic"]
    assert out["message"]["text"].count("Requested a worksheet") == 1


def test_a_quiz_shown_makes_a_quiz_unless_the_words_say_otherwise(create, pictures):
    pictures.shown[PIC4] = {**BUILT, "kind": "quiz"}
    pictures.shown[PIC5] = {**BUILT, "kind": "exit_ticket", "items": BUILT["items"][:3]}
    turn(message="", pictures=[PIC4], class_id=CLASS_ID)
    turn(message="make a worksheet like this", pictures=[PIC4], class_id=CLASS_ID)
    turn(message="one like this for tomorrow", pictures=[PIC5], class_id=CLASS_ID)
    made = [order["output_template_id"] for _, order in create["enqueued"]]
    assert made == ["quiz_test", "worksheet", "exit_ticket"]
    assert create["enqueued"][2][1]["picture_notes"]["pictures"][0]["parts"] == BUILT["parts"]


# ---------------------------------------------------------------------------
# 6. The route takes a file
# ---------------------------------------------------------------------------
def test_the_route_keeps_a_pdf_and_a_word_file(school):
    for name, data, mime, kind, pages in (("unit.pdf", _pdf(2), "application/pdf", "pdf", 2),
                                          ("review.docx", _docx(), "application/octet-stream", "word", 0)):
        kept = httpx.post(BASE, headers=_auth(school.owner), files={"file": (name, data, mime)}, timeout=30)
        assert kept.status_code == 200, kept.text
        body = kept.json()
        assert (body["kind"], body["pages"]) == (kind, pages)
        thumb = httpx.get(f"{BASE}/{body['picture_id']}", headers=_auth(school.owner), timeout=20)
        assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"
        assert httpx.delete(f"{BASE}/{body['picture_id']}", headers=_auth(school.owner), timeout=20).json() == {"removed": True}
        assert cp._source(school.tid, body["picture_id"]) is None
    broken = httpx.post(BASE, headers=_auth(school.owner), files={"file": ("a.pdf", b"%PDF-1.7", "application/pdf")}, timeout=20)
    assert broken.status_code == 400 and "couldn't open that PDF" in broken.json()["error"]
