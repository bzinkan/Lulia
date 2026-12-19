"""A quiz the teacher already has, read from a PDF or a Word file so it can be a Google Form (Phase 162).

The reader is a stand-in here: the test stack has no model key. What is real is everything around
it: which files are taken, the pictures cut from a page or lifted from a Word file, the reading
turned into a quiz in the shape every sheet has, the Form that quiz becomes, what Create says, and
who may see the result.

Run: docker compose exec api pytest tests/test_file_quiz.py -v
"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import file_quiz as fq
from src.lms_agents.tools import google_exports as ge
from src.lms_agents.tools.trust import trust_summary
from tests.test_chat_first_phase2 import CLASS_ID, turn, world  # noqa: F401 - world is a fixture
from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_class, _register


# ---------------------------------------------------------------------------
# Files a teacher might upload
# ---------------------------------------------------------------------------
def _png(size=(300, 200), colour="navy") -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "PNG")
    return buf.getvalue()


def _quiz_pdf(pages: int = 1, picture: bool = True) -> bytes:
    import fitz
    doc = fitz.open()
    for n in range(pages):
        page = doc.new_page(width=612, height=792)
        page.insert_text((40, 50), "Name: ______________________   Date: ________", fontsize=11)
        page.insert_text((40, 100), "Unit 3 Quiz: Fractions", fontsize=16)
        page.insert_text((40, 150), "1. Which fraction is equal to 1/2?   A. 2/4   B. 1/3   C. 3/5", fontsize=12)
        page.insert_text((40, 190), "2. Look at the picture. What fraction is shaded?", fontsize=12)
        if picture and n == 0:
            page.insert_image(fitz.Rect(200, 220, 400, 360), stream=_png())
    data = doc.tobytes()
    doc.close()
    return data


def _quiz_docx(picture: bool = True) -> bytes:
    from docx import Document
    doc = Document()
    doc.add_heading("Water Cycle Quiz", level=1)
    doc.add_paragraph("1. What is it called when water turns into vapor?")
    doc.add_paragraph("A. evaporation")
    doc.add_paragraph("B. condensation")
    if picture:
        doc.add_paragraph("2. Which step does the picture show?")
        doc.add_picture(io.BytesIO(_png()))
    doc.add_paragraph("3. Explain why puddles dry up on a sunny day.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


READING = {
    "title": "Unit 3 Quiz: Fractions", "subject": "Math", "grade": "5th", "instructions": "Show your work.", "passage": None,
    "about": "equivalent fractions",
    "questions": [
        {"text": "Which fraction is equal to 1/2?", "kind": "choice", "choices": ["A. 2/4", "B. 1/3", "C. 3/5"], "answer": "A",
         "from_key": False, "points": 2, "picture": None, "unsure": None},
        {"text": "Look at the picture. What fraction is shaded?", "kind": "short", "choices": [], "answer": "3/8",
         "alternatives": ["three eighths", "3/8"], "from_key": False, "points": 1,
         "picture": {"page": 1, "box": [0.4, 0.3, 0.6, 0.42]}, "unsure": None},
        {"text": "Select all the fractions greater than 1/2.", "kind": "choices", "choices": ["3/4", "1/4", "5/8", "2/6"],
         "answer": "3/4 ; 5/8", "from_key": False, "points": 1, "picture": None, "unsure": None},
        {"text": "Explain how you know 2/4 equals 1/2.", "kind": "open", "choices": [], "answer": "", "from_key": False,
         "points": 3, "picture": None, "unsure": None},
        {"text": "7/8 - 3/8 = ____", "kind": "short", "choices": [], "answer": "", "from_key": False, "points": 1,
         "picture": None, "unsure": None},
        {"text": "True or false: 4/4 is one whole.", "kind": "choice", "choices": ["True", "False"], "answer": "Maybe",
         "from_key": False, "points": 1, "picture": None, "unsure": None},
    ],
}
CHECK = {"results": [{"question_number": 1, "correct": True},
                     {"question_number": 3, "correct": False, "correct_answer": "3/4", "note": "5/8 is also greater."}]}


def _client(*replies):
    texts = [json.dumps(r) if isinstance(r, dict) else r for r in replies]
    return SimpleNamespace(messages=SimpleNamespace(create=Mock(side_effect=[
        SimpleNamespace(content=[SimpleNamespace(type="text", text=t)]) for t in texts])))


def _built(reading=READING, source=None, **kw):
    kept = {}

    def save(number, jpeg):
        kept[number] = jpeg
        return f"file-quizzes/{'a' * 8}-{'b' * 4}-{'c' * 4}-{'d' * 4}-{'e' * 12}/{'f' * 32}/{number}.jpg"

    built = fq.build(reading, source or fq.load([("Unit 3 Quiz.pdf", _quiz_pdf())]), save_picture=save, **kw)
    return built, kept


# ---------------------------------------------------------------------------
# 1. The file
# ---------------------------------------------------------------------------
def test_a_pdf_a_word_file_and_a_photo_are_taken_and_other_files_say_what_to_do():
    assert fq.file_kind("q.pdf", _quiz_pdf()) == "pdf"
    assert fq.file_kind("q.docx", _quiz_docx()) == "word"
    assert fq.file_kind("page.png", _png()) == "image"
    with pytest.raises(fq.FileQuizError, match="older Word file"):
        fq.file_kind("q.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100)
    from openpyxl import Workbook
    book = io.BytesIO()
    Workbook().save(book)
    for name, data in (("scores.xlsx", book.getvalue()), ("notes.txt", b"1. What is 2 + 2?")):
        with pytest.raises(fq.FileQuizError, match="PDF, a Word file"):
            fq.file_kind(name, data)
    with pytest.raises(fq.FileQuizError, match="empty"):
        fq.file_kind("q.pdf", b"")


def test_a_pdf_is_read_as_pages_with_its_own_words_and_a_long_one_is_refused():
    source = fq.load([("Unit 3 Quiz.pdf", _quiz_pdf(pages=2))])
    assert source.kind == "pages" and source.pages == 2 and source.name == "Unit 3 Quiz.pdf"
    assert "Page 1:" in source.text and "Which fraction is equal to 1/2?" in source.text
    with pytest.raises(fq.FileQuizError, match="up to 10 pages"):
        fq.load([("long.pdf", _quiz_pdf(pages=11))])
    assert fq.load([]) is None and fq.load([("empty.pdf", b"")]) is None


def test_a_word_file_keeps_its_words_and_marks_where_each_picture_sits():
    source = fq.load([("Water.docx", _quiz_docx())])
    assert source.kind == "word" and len(source.pictures) == 1
    assert "# Water Cycle Quiz" in source.text and "A. evaporation" in source.text
    assert source.text.index("Which step does the picture show?") < source.text.index("[picture 1]") < source.text.index("Explain why")
    assert "[picture" not in fq.load([("Plain.docx", _quiz_docx(picture=False))]).text
    with pytest.raises(fq.FileQuizError, match="one Word file"):
        fq.load([("a.docx", _quiz_docx()), ("b.docx", _quiz_docx())])


def test_the_reader_is_told_how_each_kind_of_file_points_at_a_picture():
    pages, word = fq.load([("q.pdf", _quiz_pdf())]), fq.load([("q.docx", _quiz_docx())])
    assert '"page": 1, "box"' in fq.prompt(pages, None) and "[picture N]" not in fq.prompt(pages, None)
    assert "[picture N]" in fq.prompt(word, None)
    assert "answer key, given last" in fq.prompt(pages, pages) and "answer key, given last" not in fq.prompt(pages, None)
    for text in (fq.prompt(pages, None), fq.prompt(word, None)):
        assert "Copy what is printed" in text and "select all that apply" in text and "matching" in text
        # A matching exercise is handed over whole, under its own number (Phase 201).
        assert "stays ONE question" in text and "Never make its items questions of their own" in text
        assert "Only when the file gives every item a question number of its own" in text      # the paper's numbers decide
        assert '"match"' in text and '[{"text": "", "answer": ""}]' in text and '"items": [], "answer"' in text


# ---------------------------------------------------------------------------
# 2. Pictures
# ---------------------------------------------------------------------------
def test_a_picture_is_cut_whole_even_when_the_readers_box_is_short():
    from PIL import Image
    pdf = _quiz_pdf()                                   # the picture sits at x 200-400, y 220-360 of 612 x 792
    short = [0.40, 0.30, 0.60, 0.42]                    # covers its middle only
    cut = Image.open(io.BytesIO(fq.cut_picture(pdf, 1, short)))
    assert cut.width / cut.height == pytest.approx((200 + 15) / (140 + 15), rel=0.08)     # the whole picture and a margin
    navy = sum(1 for p in cut.resize((40, 30)).getdata() if p[2] > 90 and p[0] < 60)
    assert navy > 0.7 * 40 * 30                         # and it is the picture, not the text beside it
    assert fq.cut_picture(pdf, 1, [0.1, 0.5, 0.5, 0.7]) is not None        # nothing there: the guess alone is cut
    assert fq.picture_box({"page": 1, "box": [0.4, 0.3, 0.6, 0.42]}, 1) == (1, [0.4, 0.3, 0.6, 0.42])
    for bad in (None, 3, {"page": 2, "box": [0.4, 0.3, 0.6, 0.42]}, {"page": 1, "box": [0.4, 0.3, 0.401, 0.42]}):
        assert fq.picture_box(bad, 1) is None


def test_only_a_picture_from_a_teachers_file_is_ever_drawn(monkeypatch):
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.visual_renderer import VISUAL_HANDLERS, render_visual
    monkeypatch.setattr(storage, "get_to_fileobj", lambda *a, **k: pytest.fail("no other file is ever read"))
    for key in ("own-sheets/t/x.pdf", "file-quizzes/../own-sheets/x.jpg", "", None, "file-quizzes/t/b/1.jpg"):
        assert fq.picture_uri(key) is None
    assert "file_picture" in VISUAL_HANDLERS
    assert "missing" in render_visual({"type": "file_picture", "key": "own-sheets/t/x.pdf"})
    monkeypatch.setattr(fq, "picture_uri", lambda key: "data:image/jpeg;base64,AAAA")
    drawn = render_visual({"type": "file_picture", "key": "k", "alt": 'The picture for "question" 2'})
    assert "<img" in drawn and "data:image/jpeg;base64,AAAA" in drawn and "&quot;question&quot;" in drawn


# ---------------------------------------------------------------------------
# 3. From the reading to a quiz
# ---------------------------------------------------------------------------
def test_choices_lose_their_letters_only_when_every_one_has_its_own():
    assert fq.clean_choices(["A. 2/4", "B. 1/3", "C. 3/5"]) == ["2/4", "1/3", "3/5"]
    assert fq.clean_choices(["(a) red", "(b) blue"]) == ["red", "blue"]
    assert fq.clean_choices(["A. m. is morning", "noon"]) == ["A. m. is morning", "noon"]
    assert fq.clean_choices(["B. first", "A. second"]) == ["B. first", "A. second"]
    assert fq.clean_choices(["True", "true", " False "]) == ["True", "False"]
    assert fq.clean_choices(None) == []


def test_the_reading_becomes_a_quiz_in_the_shape_every_sheet_has():
    built, kept = _built()
    qs = built["content"]["questions"]
    assert [q["question_number"] for q in qs] == [1, 2, 3, 4, 5, 6]
    assert [q["question_type"] for q in qs] == ["multiple_choice", "short_answer", "multi_select", "open_response",
                                                "short_answer", "multiple_choice"]
    assert qs[0]["options"] == ["2/4", "1/3", "3/5"] and qs[0]["answer"] == "2/4"          # "A" is the first choice
    assert qs[2]["answer"] == "3/4 ; 5/8" and qs[3]["answer"] == fq.OPEN_ANSWER
    assert all(q["difficulty"] == "medium" and q["standard_code"] is None for q in qs)
    assert built["content"]["title"] == "Unit 3 Quiz: Fractions" and built["content"]["instructions"] == "Show your work."
    assert built["grade"] == "5" and built["subject"] == "Math"
    key = {i["question_number"]: i for i in built["rubric"]["answer_key"]}
    assert key[1]["points"] == 2 and key[2]["acceptable_alternatives"] == ["three eighths"]
    assert key[4]["scoring_notes"] == fq.OPEN_NOTE and built["rubric"]["total_points"] == 9
    # What the teacher is asked to look at, and why.
    assert set(built["notes"]) == {5, 6}
    assert "No answer" in built["notes"][5] and "not one of the choices" in built["notes"][6]
    assert built["worked_out"] == [1, 2, 3, 5, 6] and built["key_from"] == "lulia"          # an open answer is the teacher's to mark


def test_a_picture_goes_with_its_question_and_one_that_is_lost_is_said():
    built, kept = _built()
    visual = built["content"]["questions"][1]["visual"]
    assert visual["type"] == "file_picture" and visual["key"].endswith("/2.jpg") and built["pictures"] == 1
    assert kept[2][:2] == b"\xff\xd8"                                                         # a JPEG
    assert fq.picture_keys(built["content"]) == {visual["key"]}
    lost = {**READING, "questions": [{**READING["questions"][1], "picture": {"page": 4, "box": [0.1, 0.1, 0.5, 0.5]}}]}
    built, kept = _built(lost)
    assert "visual" not in built["content"]["questions"][0] and not kept
    assert "picture from your file" in built["notes"][1]
    # A Word file's picture is the one its number names.
    word = {**READING, "questions": [{**READING["questions"][1], "picture": 1}]}
    built, kept = _built(word, fq.load([("Water.docx", _quiz_docx())]))
    assert built["content"]["questions"][0]["visual"]["type"] == "file_picture" and 1 in kept


def test_words_from_a_file_are_kept_as_plain_text_and_a_word_table_stays_a_table():
    odd = {**READING, "title": "Quiz <script>alert(1)</script>", "questions": [
        {"text": "Is 3 <5?  <img src=x onerror=alert(1)> [picture 1]", "kind": "choice", "choices": ["<a href=x>yes</a>", "no"],
         "answer": "<a href=x>yes</a>", "picture": None,
         "table": {"headers": ["Day", "Rain (cm)"], "rows": [["Mon", "1.2"], ["Tue"], "not a row", []]}}]}
    built, _ = _built(odd, fq.load([("Water.docx", _quiz_docx())]))
    q = built["content"]["questions"][0]
    for text in (built["content"]["title"], q["question_text"], *q["options"], q["answer"]):
        assert "<script" not in text and "<img" not in text and "<a " not in text      # nothing in them is read as a tag
    assert "Is 3 <5?" in q["question_text"] and "[picture" not in q["question_text"]      # a "<" before a number is only a "<"
    assert q["visual"] == {"type": "data_table", "headers": ["Day", "Rain (cm)"], "rows": [["Mon", "1.2"], ["Tue", ""]]}
    assert fq.table_visual({"headers": ["only one"], "rows": [["x"]]}) is None and fq.table_visual("Day | Rain") is None
    word = fq.prompt(fq.load([("Water.docx", _quiz_docx())]), None)
    assert '"table": null' in word and '"table"' not in fq.prompt(fq.load([("q.pdf", _quiz_pdf())]), None)


def test_whose_answers_they_are_is_kept():
    from_key = {**READING, "questions": [{**q, "from_key": True, "answer": q["answer"] or "5/8"} for q in READING["questions"][:3]]}
    assert _built(from_key)[0]["key_from"] == "file" and _built(from_key)[0]["worked_out"] == []
    mixed = {**READING, "questions": [{**READING["questions"][0], "from_key": True}, READING["questions"][2]]}
    assert _built(mixed)[0]["key_from"] == "both"
    assert _built({**READING, "questions": []})[0]["content"]["questions"] == []
    passage = {**READING, "passage": {"title": "The Pond", "text": "Frogs live near water.\n\n" + "They eat insects. " * 6}}
    assert _built(passage)[0]["content"]["passage"]["title"] == "The Pond"
    assert "passage" not in _built({**READING, "passage": {"title": "x", "text": "too short"}})[0]["content"]


def test_only_answers_lulia_worked_out_from_words_get_a_second_look():
    built, _ = _built()
    client = _client(CHECK)
    doubts = fq.second_look(built, client=client)
    sent = client.messages.create.call_args.kwargs["messages"][0]["content"]
    sent = sent if isinstance(sent, str) else json.dumps(sent)
    assert "Which fraction is equal to 1/2?" in sent and "Choices: 2/4 | 1/3 | 3/5" in sent
    assert "What fraction is shaded" not in sent              # it needs its picture, which this check cannot see
    assert "Explain how you know" not in sent                 # an open answer is the teacher's to mark
    assert list(doubts) == [3] and "5/8 is also greater" in doubts[3] and "3/4" in doubts[3]


# ---------------------------------------------------------------------------
# 3b. A matching exercise stays one question, as the file numbers it (Phase 201)
#
# Brian, 2026-12-12: "the pdf has 8 questions, the Google Forms Lulia made has 14". Each item of his quiz's three
# matching exercises had been made a question of its own. The exercise below is made up, in the shape of his.
# ---------------------------------------------------------------------------
ROCK_CHOICES = ["heat and pressure", "melting and cooling", "pressing and sticking"]
ROCKS = {"text": "Match each type of rock with the process that forms it.", "kind": "match",
         "choices": ["A) heat and pressure", "B) melting and cooling", "C) pressing and sticking"],
         "items": [{"text": "_____ igneous", "answer": "melting and cooling"}, {"text": "_____ sedimentary", "answer": "C"},
                   {"text": "_____ metamorphic", "answer": "heat and pressure"}],
         "answer": "", "from_key": True, "points": 1, "picture": None, "unsure": None}
ROCK_KEY = "a. melting and cooling; b. pressing and sticking; c. heat and pressure"


def _matching(*questions, source=None):
    return _built({**READING, "questions": list(questions)}, source)


def test_a_matching_exercise_is_one_question_with_its_items_in_its_drawing():
    from src.lms_agents.crews import assignment_crew as crew
    built, _ = _matching(READING["questions"][0], ROCKS)
    assert len(built["content"]["questions"]) == 2                  # never a question for each rock
    q = built["content"]["questions"][1]
    assert (q["question_number"], q["question_type"]) == (2, "matching")
    assert q["question_text"] == "Match each type of rock with the process that forms it."
    assert q["visual"] == {"type": "match_list", "items": ["igneous", "sedimentary", "metamorphic"], "choices": ROCK_CHOICES}
    assert "options" not in q                                       # the choices are stored once, in the drawing
    assert q["answer"] == ROCK_KEY                                  # "C" is the third choice
    key = built["rubric"]["answer_key"][1]
    assert (key["correct_answer"], key["points"], key["scoring_notes"]) == (ROCK_KEY, 3, fq.MATCH_NOTE)
    assert built["rubric"]["total_points"] == 5 and 2 not in built["notes"] and 2 not in built["worked_out"]
    stored = json.loads(json.dumps(q))
    crew.fold_unprinted_options(built["content"])                   # as `create` stores it: nothing is written twice
    assert built["content"]["questions"][1] == stored


def test_a_reader_that_hands_a_matching_exercise_over_another_way_is_still_understood():
    apart = {**ROCKS, "items": ["a) igneous ____", "b) sedimentary ____", "c) metamorphic ____"],
             "answers": ["B", "C", "A"], "points": 6}
    built, _ = _matching(apart)
    q = built["content"]["questions"][0]
    assert q["visual"]["items"] == ["igneous", "sedimentary", "metamorphic"] and q["answer"] == ROCK_KEY
    assert built["rubric"]["answer_key"][0]["points"] == 6          # two points a part, as printed
    assert _matching({**ROCKS, "points": 2})[0]["rubric"]["answer_key"][0]["points"] == 3     # a whole point a part
    # An item's own number or letter is dropped, with the blank after it: the page and the Form letter the parts.
    for own in (["1. ____ igneous", "2. ____ sedimentary", "3. ____ metamorphic"], ["a) ____ igneous", "b) ____ sedimentary", "c) ____ metamorphic"]):
        assert _matching({**apart, "items": own})[0]["content"]["questions"][0]["visual"]["items"] == ["igneous", "sedimentary", "metamorphic"]
    kept = ["1.5 cm of rain", "2.5 cm of rain"]                # numbers that are the item's own words stay
    assert _matching({**apart, "items": kept, "answers": ["A", "B"]})[0]["content"]["questions"][0]["visual"]["items"] == kept
    # One item is a question with choices, and nothing to choose from or to match is an answer to write.
    one = _matching({**ROCKS, "items": ROCKS["items"][:1]})[0]["content"]["questions"][0]
    assert one["question_type"] == "multiple_choice" and one["question_text"].endswith("that forms it. igneous")
    assert one["options"] == ROCK_CHOICES and one["answer"] == "melting and cooling" and "visual" not in one
    bare = _matching({**ROCKS, "choices": []})[0]["content"]["questions"][0]
    assert bare["question_type"] == "open_response" and bare["question_text"].endswith("a. igneous b. sedimentary c. metamorphic")
    assert bare["answer"] == "a. melting and cooling; b. C; c. heat and pressure" and "visual" not in bare
    empty = _matching({**ROCKS, "items": []})[0]["content"]["questions"][0]
    assert empty["question_type"] == "open_response" and empty["answer"] == fq.OPEN_ANSWER


def test_a_part_with_no_answer_or_one_that_is_no_choice_is_said_by_its_letter():
    def given(*answers):
        items = [{"text": rock, "answer": answer} for rock, answer in zip(("igneous", "sedimentary", "metamorphic"), answers)]
        built, _ = _matching({**ROCKS, "items": items})
        return built["content"]["questions"][0]["answer"], built["notes"].get(1)

    assert given("melting and cooling", "", "") == ("a. melting and cooling; b. ?; c. ?", "No answer was found for parts b and c.")
    assert given("melting and cooling", "erosion", "A") == (
        "a. melting and cooling; b. erosion; c. heat and pressure", "The answer to part b is not one of the choices as printed.")
    assert given("B", "C", "A") == (ROCK_KEY, None)


def test_a_picture_a_matching_exercise_is_answered_from_sits_in_its_drawing():
    built, kept = _matching({**ROCKS, "picture": {"page": 1, "box": [0.4, 0.3, 0.6, 0.42]}})
    visual = built["content"]["questions"][0]["visual"]
    assert visual["type"] == "match_list" and visual["picture"]["key"].endswith("/1.jpg") and 1 in kept and built["pictures"] == 1
    assert fq.picture_keys(built["content"]) == {visual["picture"]["key"]}
    assert fq.second_look({**built, "worked_out": [1]}, client=_client(CHECK)) == {}        # it cannot see the picture
    # A question has one drawing: a table beside a matching exercise is left out, and the teacher is told.
    tabled = {**ROCKS, "table": {"headers": ["Rock", "Found"], "rows": [["granite", "mountains"]]}}
    built, _ = _matching(tabled, source=fq.load([("Water.docx", _quiz_docx())]))
    assert built["content"]["questions"][0]["visual"]["type"] == "match_list" and "table in your file" in built["notes"][1]


def test_a_matching_exercise_lulia_worked_out_gets_its_second_look_with_its_items():
    built, _ = _matching({**ROCKS, "from_key": False})
    assert built["worked_out"] == [1] and built["key_from"] == "lulia"
    client = _client({"results": [{"question_number": 1, "correct": True}]})
    assert fq.second_look(built, client=client) == {}
    sent = client.messages.create.call_args.kwargs["messages"][0]["content"]
    sent = sent if isinstance(sent, str) else json.dumps(sent)
    assert "a. igneous" in sent and "c. metamorphic" in sent
    assert "Choices: heat and pressure | melting and cooling | pressing and sticking" in sent


def test_the_page_prints_a_matching_exercise_once_with_a_blank_for_each_item():
    from src.lms_agents.tools.assignment_refiner import render_views
    from src.lms_agents.tools.template_renderer import answers_on_picture
    from src.lms_agents.tools.visual_renderer import VISUAL_HANDLERS, render_visual, supported_visual_types
    built, _ = _matching(READING["questions"][0], ROCKS)
    q = built["content"]["questions"][1]
    drawn = render_visual(q["visual"])
    assert drawn.count("match-blank") == 3 and "Choose from" in drawn
    assert all(f">{words}<" in drawn for words in ("a.", "igneous", "c.", "metamorphic", "pressing and sticking"))
    assert answers_on_picture(q)                                    # its blanks are its answer lines
    assert "nothing to match" in render_visual({"type": "match_list", "items": [], "choices": ["x", "y"]})
    assert "&lt;b&gt;x" in render_visual({"type": "match_list", "items": ["<b>x"], "choices": ["1", "2"]})
    # Only the reader of a teacher's file makes one: a writer is never offered it.
    assert "match_list" in VISUAL_HANDLERS and "match_list" not in supported_visual_types()
    work_order = {"output_template_id": "quiz_test", "grade_level": "5", "subject": "Science", "source": "teacher_file"}
    views = render_views("quiz_test", built["content"], built["rubric"], "retro_earth", work_order=work_order)
    assert views["student_html"].count('class="match-row"') == 3 and "b. pressing and sticking" not in views["student_html"]
    assert "b. pressing and sticking" in views["answer_key_html"]   # the key's own line, an answer a part


def test_a_change_by_message_keeps_a_matching_exercise_and_only_ever_the_sheets_own_picture():
    from src.lms_agents.tools import assignment_refiner as refiner
    built, _ = _matching({**ROCKS, "picture": {"page": 1, "box": [0.4, 0.3, 0.6, 0.42]}})
    old = built["content"]
    intent = refiner.parse_intent("make the title shorter", "quiz_test", 1)
    fixed, _, errors = refiner.normalize_and_check(old, json.loads(json.dumps(old)), intent)
    assert not errors and fixed["questions"][0]["visual"] == old["questions"][0]["visual"]
    other = json.loads(json.dumps(old))
    other["questions"][0]["visual"]["picture"]["key"] = old["questions"][0]["visual"]["picture"]["key"].replace("/1.jpg", "/9.jpg")
    _, _, errors = refiner.normalize_and_check(old, other, intent)
    assert any("picture from the teacher's file that this sheet does not have" in e for e in errors)


@pytest.mark.parametrize("answer, count, parts", [
    (ROCK_KEY, 3, ["melting and cooling", "pressing and sticking", "heat and pressure"]),
    ("a) igneous b) sedimentary", 2, ["igneous", "sedimentary"]),                # as a teacher may type a correction
    ("a. M; b. E; c. D", 3, ["M", "E", "D"]),
    ("a. b; b. c; c. a", 3, ["b", "c", "a"]),                                    # answers that are letters themselves
    ("a. heat, then pressure; b. cooling", 2, ["heat, then pressure", "cooling"]),
    ("a. only one", 1, ["only one"]),
    ("melting and cooling, pressing and sticking", 2, None),                     # not written a part at a time
    ("a. igneous; c. metamorphic", 3, None),                                     # a part left out names none of them
    ("", 2, None), (None, 1, None),
])
def test_a_matching_key_is_read_an_answer_a_part(answer, count, parts):
    from src.lms_agents.tools import match_list
    assert match_list.part_answers(answer, count) == parts
    if parts:
        assert match_list.part_answers(match_list.key_text(parts), count) == parts        # what is written is read back


# ---------------------------------------------------------------------------
# 4. The Google Form it becomes
# ---------------------------------------------------------------------------
def test_the_form_marks_what_a_key_can_mark_and_leaves_the_rest_to_the_teacher():
    from src.lms_agents.crews import assignment_crew as crew
    built, _ = _built()
    crew.fold_unprinted_options(built["content"])
    plan = ge.form_plan({"output_template_id": "quiz_test", "content_json": built["content"], "answer_key": built["rubric"],
                         "work_order": {"source": "teacher_file"}})
    items = {i["title"].split(".")[0]: i["questionItem"]["question"] for i in plan["items"][1:]}
    assert items["1"]["choiceQuestion"]["type"] == "RADIO"
    assert items["1"]["grading"] == {"pointValue": 2, "correctAnswers": {"answers": [{"value": "2/4"}]}}
    assert [a["value"] for a in items["2"]["grading"]["correctAnswers"]["answers"]] == ["3/8", "three eighths"]
    assert items["3"]["choiceQuestion"]["type"] == "CHECKBOX"                        # select all that apply
    assert [a["value"] for a in items["3"]["grading"]["correctAnswers"]["answers"]] == ["3/4", "5/8"]
    assert items["4"]["textQuestion"] == {"paragraph": True} and "correctAnswers" not in items["4"]["grading"]
    assert items["5"]["textQuestion"] == {"paragraph": True}                         # no answer yet: never marked wrong by it
    assert "correctAnswers" not in items["6"]["grading"]                                               # a key that names no choice
    assert (plan["graded"], plan["manual"]) == (3, 3)
    assert [position for position, _ in plan["pictures"]] == [2]                     # the picture sits above question 2
    assert all("Choose one" not in i["title"] for i in plan["items"])
    # A sheet Lulia wrote keeps the drawing of its choices, as before.
    theirs = ge.form_plan({"output_template_id": "quiz_test", "content_json": built["content"], "answer_key": built["rubric"]})
    assert [position for position, _ in theirs["pictures"]] == [1, 2, 3]     # "True or false:" already says its choices


def test_a_question_with_a_picture_and_choices_shows_its_choices_once_on_the_form():
    from src.lms_agents.crews import assignment_crew as crew
    content = {"title": "Q", "questions": [{
        "question_number": 1, "question_text": "Which part is the nucleus?", "question_type": "multiple_choice",
        "answer": "B", "options": ["A", "B", "C"], "visual": {"type": "file_picture", "key": "k"}}]}
    crew.fold_unprinted_options(content)
    assert content["questions"][0]["question_text"].endswith("Choose one: A  |  B  |  C")     # as the sheet prints it
    plan = ge.form_plan({"output_template_id": "quiz_test", "content_json": content,
                         "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "B", "points": 1}]}})
    assert plan["items"][1]["title"] == "1. Which part is the nucleus?"
    assert ge._choice_answers(["red", "blue", "green"], "A, C") == ["red", "green"]
    assert ge._choice_answers(["red", "blue", "green"], "red and purple") is None
    assert ge._choice_answers(["red", "blue"], "blue") == ["blue"]
    assert ge._choice_answers(["salt and pepper", "sugar"], "A. salt and pepper") == ["salt and pepper"]
    assert ge._choice_answers(["red", "blue", "green"], "the red one") is None


# ---------------------------------------------------------------------------
# 5. What Lulia says about it
# ---------------------------------------------------------------------------
def test_the_trust_line_says_whose_answers_they_are():
    def line(key_from, checks=()):
        return trust_summary({"from_file": {"key_from": key_from, "check_these": list(checks)}}, has_content=True, source=None)
    own = line("file")
    assert own["label"] == "From your file · answers from its key" and own["key_checked"] and not own["key_problems"]
    lulia = line("lulia", [{"question": 4, "what": "No answer was found for this question."}])
    assert lulia["label"] == "From your file · Lulia worked out the answers · 1 to check"
    assert not lulia["key_checked"] and lulia["key_problems"] == 1
    assert lulia["check_these"] == [{"slide": None, "what": "Question 4: No answer was found for this question."}]
    assert line("both")["label"] == "From your file · Lulia worked out some answers"
    # A later check of the key, or the teacher's own edit, says so instead.
    later = trust_summary({"from_file": {"key_from": "lulia"}, "key_check": {"problems": [], "at": "now"}}, has_content=True, source=None)
    assert later["label"] == "Answer key checked"


@pytest.mark.parametrize("text", [
    "I want to upload a pdf or word doc to create a google forms quiz.", "turn my word doc into a google form",
    "make a google form from a pdf", "can I upload a quiz I already have as a PDF and get a Google Form?",
    "convert this document to a Google Forms quiz", "make a Google Form quiz from my file", "google form from my docx",
])
def test_a_message_about_a_file_for_a_google_form_is_read_as_one(text):
    assert orch.file_request(text, orch.google_target_from_text(text)) == "form"


@pytest.mark.parametrize("text", [
    "I have a pdf of a quiz", "can you convert my word doc test", "use my word document of questions",
])
def test_a_quiz_in_a_file_with_no_word_on_where_it_goes_offers_both_roads(text):
    assert orch.file_request(text, orch.google_target_from_text(text)) == "either"


@pytest.mark.parametrize("text", [
    "a Google Form quiz on fractions", "make this a Google Form", "save it to Google Docs", "put it in a google doc",
    "turn this into Google Slides", "make a quiz like my pdf for a google form", "upload my worksheet",
    "can I upload my 5th grade fractions quiz?", "comparing fractions", "a quiz on file folders", "print this as a pdf",
    "upload my lesson plans", "make a worksheet on reading a document",
])
def test_other_messages_are_left_alone(text):
    assert orch.file_request(text, orch.google_target_from_text(text)) is None


def test_the_reply_says_how_many_whose_answers_and_what_to_look_at():
    made = {"questions": 12, "file_name": "Unit 3 Quiz.pdf", "key_from": "lulia", "pictures": 2,
            "check_these": [{"question": 4, "what": "x"}, {"question": 9, "what": "y"}]}
    text = orch.file_quiz_reply(made, True)
    assert text.startswith("I read 12 questions from Unit 3 Quiz.pdf and kept them as printed.")
    assert "no answer key, so I worked out the answers" in text and "2 pictures came over with their questions" in text
    assert "Look at questions 4 and 9 first" in text and text.endswith("as a quiz that marks itself.")
    one = orch.file_quiz_reply({"questions": 1, "file_name": "q.docx", "key_from": "file", "pictures": 0, "check_these": []}, False)
    assert "1 question from q.docx and kept it as printed" in one and "The answers are the ones in your file." in one
    assert "Look at" not in one and "Google is not switched on here yet" in one


# ---------------------------------------------------------------------------
# 6. Create
# ---------------------------------------------------------------------------
@pytest.fixture
def drive(monkeypatch):
    from src.lms_agents.tools import google_connections
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: True)


def test_asking_in_words_opens_the_upload_and_makes_nothing(world, drive, monkeypatch):  # noqa: F811
    monkeypatch.setattr(orch, "intent_llm", lambda *a, **k: pytest.fail("no model call is needed"))
    out = turn(message="I want to upload a pdf or word doc to create a google forms quiz.", class_id=CLASS_ID)
    msg = out["message"]
    assert msg["kind"] == "file_quiz" and msg["actions"] == [orch.FILE_QUIZ_ACTION]
    assert "as they are printed" in msg["text"] and "Google Form" in msg["text"]
    assert out["context"].get("google") == "form" and "topic" not in out["context"] and out["artifact"] is None
    assert not world["enqueued"] and not world["refined"]
    both = turn(message="I have a pdf of a quiz")["message"]                         # no class, no grade asked
    assert [a["type"] for a in both["actions"]] == ["file_quiz", "own_sheet"] and both["actions"][1]["primary"] is False
    own = turn(message="upload my worksheet")["message"]
    assert [a["type"] for a in own["actions"]] == ["own_sheet", "file_quiz"] and own["actions"][0] == orch.OWN_SHEET_ACTION


def test_an_uploaded_quiz_becomes_the_threads_quiz_with_the_form_one_press_away(world, drive, monkeypatch):  # noqa: F811
    new_id = "11111111-2222-3333-4444-555555555555"
    seen = {}

    def create(conn, **kw):
        seen.update(kw)
        world["artifacts"][new_id] = {"assignment_id": new_id, "status": "complete", "output_template_id": "quiz_test"}
        return {"assignment_id": new_id, "title": "Unit 3 Quiz: Fractions", "questions": 6, "key_from": "lulia",
                "check_these": [{"question": 5, "what": "No answer was found for this question."}], "pictures": 1,
                "file_name": "Unit 3 Quiz.pdf"}

    monkeypatch.setattr(fq, "create", create)
    out = turn(action="from_file", class_id=CLASS_ID, upload={"files": [("Unit 3 Quiz.pdf", b"%PDF-")], "key_files": []})
    msg = out["message"]
    assert msg["kind"] == "from_file" and msg["artifact_id"] == new_id and out["artifact"]["assignment_id"] == new_id
    assert msg["actions"] == [{"type": "google", "kind": "form", "assignment_id": new_id,
                               "label": orch.GOOGLE_BUTTONS["form"], "primary": True}]
    assert "I read 6 questions from Unit 3 Quiz.pdf" in msg["text"] and "Look at question 5 first" in msg["text"]
    assert out["context"]["google"] == "form" and out["context"]["artifact_id"] == new_id
    assert out["title"] == "Unit 3 Quiz" and seen["class_id"] == CLASS_ID and seen["grade"] == "4"
    thread = world["threads"][out["thread_id"]]
    assert [m["role"] for m in thread["messages"]] == ["teacher", "lulia"] and thread["messages"][0]["text"] == "Uploaded Unit 3 Quiz.pdf"
    assert thread["artifact_ids"] == [new_id] and not world["enqueued"]


def test_a_file_lulia_cannot_read_and_one_with_no_questions_are_said_plainly(world, drive, monkeypatch):  # noqa: F811
    def refuse(conn, **kw):
        raise fq.FileQuizError(fq.OLD_WORD)

    monkeypatch.setattr(fq, "create", refuse)
    out = turn(action="from_file", upload={"files": [("old.doc", b"x")]})
    assert out["message"]["kind"] == "info" and out["message"]["text"] == fq.OLD_WORD and out["artifact"] is None
    assert out["message"]["actions"][0]["type"] == "file_quiz"

    monkeypatch.setattr(fq, "create", lambda conn, **kw: {"assignment_id": None, "about": "the water cycle", "file_name": "notes.pdf"})
    out = turn(action="from_file", class_id=CLASS_ID, upload={"files": [("notes.pdf", b"x")]})
    msg = out["message"]
    assert "I found no questions to copy in notes.pdf" in msg["text"] and "about the water cycle" in msg["text"]
    assert msg["actions"][0] == {"type": "make", "template_id": "quiz_test", "label": "Write a quiz on it", "primary": True}
    assert out["context"]["topic"] == "the water cycle" and out["artifact"] is None and not world["enqueued"]


# ---------------------------------------------------------------------------
# 7. Stored, and whose it is (the database and the API)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def room():
    a, b = _register("filea"), _register("fileb")
    return {"a": a, "b": b, "class_id": _new_class(a)}


def _create(teacher, class_id, files, client, key_files=None):
    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    try:
        return fq.create(conn, teacher_id=teacher["teacher_id"], class_id=class_id, files=files, key_files=key_files,
                         grade="5", subject="Math", client=client)
    finally:
        conn.close()


def test_a_read_file_is_stored_as_a_quiz_marked_as_the_teachers_own(room):
    made = _create(room["a"], room["class_id"], [("Unit 3 Quiz.pdf", _quiz_pdf())], _client(READING, CHECK))
    assert made["questions"] == 6 and made["key_from"] == "lulia" and made["pictures"] == 1
    assert [c["question"] for c in made["check_these"]] == [3, 5, 6]                  # the second look's doubt, and the two gaps
    row = _sql("SELECT output_template_id, status, renderer, version, visibility, class_id::text, content_json, work_order, "
               "qa_report, file_paths, answer_key FROM assignments WHERE assignment_id = %s::uuid", made["assignment_id"])[0]
    template, status, renderer, version, visibility, class_id, content, work_order, qa, paths, key = row
    assert (template, status, renderer, version, class_id) == ("quiz_test", "complete", "python", 1, room["class_id"])
    assert visibility in (None, "private")
    assert work_order["source"] == "teacher_file" and work_order["file_name"] == "Unit 3 Quiz.pdf" and work_order["standards_ids"] == []
    assert qa["from_file"]["key_from"] == "lulia" and qa["from_file"]["questions"] == 6 and "score" not in qa
    assert len(content["questions"]) == 6 and len(key["answer_key"]) == 6
    html = paths["student_html"]
    assert "Which fraction is equal to 1/2?" in html and "data:image/jpeg;base64," in html      # the picture is on the page
    assert "2/4" in html and "Select all the fractions greater than 1/2." in html
    # The Form it becomes is the Form any quiz gets.
    plan = ge.form_plan({"output_template_id": template, "content_json": content, "answer_key": key, "work_order": work_order})
    assert plan["title"] == "Unit 3 Quiz: Fractions" and len(plan["items"]) == 7 and plan["graded"] == 3
    assert len(plan["pictures"]) == 1


def test_it_shows_in_create_opens_for_its_teacher_only_and_is_never_shared(room):
    made = _create(room["a"], room["class_id"], [("Water.docx", _quiz_docx())],
                   _client({**READING, "questions": READING["questions"][:1], "title": "Water Cycle Quiz"},
                           {"results": [{"question_number": 1, "correct": True}]}))
    aid = made["assignment_id"]
    mine = httpx.get(f"{API}/api/v1/assignments/{aid}", headers=_auth(room["a"]), timeout=20)
    assert mine.status_code == 200 and mine.json()["title"] == "Water Cycle Quiz"
    assert httpx.get(f"{API}/api/v1/assignments/{aid}", headers=_auth(room["b"]), timeout=20).status_code in (403, 404)
    shared = httpx.post(f"{API}/api/v1/assignments/{aid}/share", headers=_auth(room["a"]), timeout=20,
                        json={"make_public": True, "owns_rights": True})
    assert shared.status_code == 409 and "stays private" in shared.json()["error"]
    assert _sql("SELECT visibility FROM assignments WHERE assignment_id = %s::uuid", aid)[0][0] in (None, "private")


def test_a_file_with_no_questions_stores_nothing_and_a_cut_off_reading_says_so(room):
    before = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", room["a"]["teacher_id"])[0][0]
    made = _create(room["a"], None, [("notes.pdf", _quiz_pdf(picture=False))], _client({**READING, "questions": []}))
    assert made["assignment_id"] is None and made["about"] == "equivalent fractions" and made["file_name"] == "notes.pdf"
    with pytest.raises(fq.FileQuizError, match="to its end"):
        _create(room["a"], None, [("q.pdf", _quiz_pdf())], _client('{"title": "Unit 3", "questions": [{"text": "Which'))
    assert _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id = %s::uuid", room["a"]["teacher_id"])[0][0] == before


def test_the_upload_route_answers_like_a_turn_and_keeps_to_the_teachers_own_class(room):
    files = [("files", ("Unit 3 Quiz.pdf", _quiz_pdf(), "application/pdf"))]
    r = httpx.post(f"{API}/api/v1/create/turns/file", files=files, headers=_auth(room["a"]), timeout=60,
                   data={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    out = r.json()                                      # the test stack has no model key: Lulia says so in the thread
    assert out["message"]["kind"] == "info" and out["message"]["text"] in (fq.NO_READER, fq.CANNOT_READ) and out["artifact"] is None
    assert out["thread_id"] and out["class_id"] == room["class_id"]
    theirs = httpx.post(f"{API}/api/v1/create/turns/file", files=files, headers=_auth(room["b"]), timeout=30,
                        data={"class_id": room["class_id"]})
    assert theirs.status_code == 404                    # another teacher's class
    old = httpx.post(f"{API}/api/v1/create/turns/file", headers=_auth(room["a"]), timeout=30,
                     files=[("files", ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64, "application/msword"))])
    assert old.status_code == 200 and old.json()["message"]["text"] == fq.OLD_WORD
