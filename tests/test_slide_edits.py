"""Typing straight onto the student slides in Lulia's preview (Phase 186): each word a teacher may change is marked
with where it is stored, a save changes only those words as a new version, and the slides' lesson and pictures stay
as they were, with no model call."""
import re
import uuid
from copy import deepcopy

import pytest

from src.lms_agents.tools import sheet_editor, student_slide_lesson
from src.lms_agents.tools.sheet_editor import EditProblem, apply_edit, editor_view, summary
from src.lms_agents.tools.student_slides import student_slides_html, tutorial_plan

LESSON = {
    "slides": [
        {"kind": "idea", "title": "Plot a point", "lines": ["Start at the origin.", "Move across, then up or down."],
         "pictures": []},
        {"kind": "idea", "title": "Signs tell the quadrant",
         "lines": ["In this picture, the point is up and left.", "Negative x means left."], "pictures": []},
    ],
    "tutorial": ["Plot a point", "Start at the origin.", "Move across, then up or down.", "Signs tell the quadrant",
                 "In this picture, the point is up and left.", "Negative x means left."],
    "examples": {"1": ["Try (3, -1).", "Right 3, down 1: Quadrant IV."],
                 "2": ["From (1, 0) to (1, 4) is 4 units."]},
}
CONTENT = {
    "title": "Graphing in four quadrants",
    "instructions": "Answer each question. Type in the box.",
    "word_bank": ["origin", "quadrant", "axis"],
    "questions": [
        {"question_number": 1, "question_text": "In which quadrant is the point (-4, 2)?", "answer": "Quadrant II"},
        {"question_number": 2, "question_text": "What is the distance from (2, -3) to (2, 5)?", "answer": "8 units"},
    ],
    student_slide_lesson.FIELD: LESSON,
    "tutorial_pictures": {"a map of a park": {"key": "art/park.jpg", "w": 4, "h": 3}},
}
KEY = {"answer_key": [{"question_number": 1, "correct_answer": "Quadrant II", "points": 1},
                      {"question_number": 2, "correct_answer": "8 units", "points": 1}], "total_points": 2}


def test_missing_art_uses_projectable_source_data_with_no_missing_picture_directions():
    import io
    from pptx import Presentation
    from src.lms_agents.tools.student_slides import build_student_slides_bytes

    row = _row()
    order = row["work_order"]
    order.update(subject="Science", package_mode="unit", lesson_collection={
        "record": [["Day", "Sightings"], ["Mon", 0], ["Tue", 5]], "caption": "Same spot, ten minutes."})
    content = row["content_json"]
    content[student_slide_lesson.FIELD] = {"slides": [dict(
        kind="idea", title="Compare", pictures=["a hypothetical scene"],
        lines=["On the left, notice the two markers. Compare the counts.", "Notice the finger."])]}
    texts = {}
    html, _ = student_slides_html(row, texts=texts)
    binary, _ = build_student_slides_bytes(row, pictures=False)
    prs = Presentation(io.BytesIO(binary))
    native = " ".join(getattr(shape, "text", "") for slide in prs.slides for shape in slide.shapes)
    for rendered in [html, native]:
        assert "Read one row" in rendered and "Sightings" in rendered and "Same spot, ten minutes." in rendered
        assert "Compare the counts." in rendered and "markers" not in rendered and "finger" not in rendered
    assert "0" in [getattr(shape, "text", "") for shape in prs.slides[1].shapes]
    assert "Sightings" not in texts.values()
    order["student_support"] = "questions_only"
    assert not tutorial_plan(content, order)
    order["student_support"] = "reading"
    assert not tutorial_plan(content, order)


@pytest.mark.parametrize("caption", [
    "Rectangular playground courts. Length and width are in meters. Each cell edge represents 1 m. "
    "Each cell represents 1 m².",
    "Read the measurements in meters. Each tile is a square measuring one meter on each side. "
    "Use the first column to locate the court and the next two to read its side lengths.",
])
def test_long_legend_preserves_the_record_and_skips_missing_scene_directions(caption):
    import io
    from pptx import Presentation
    from src.lms_agents.tools.student_slides import build_student_slides_bytes

    assert 112 < len(caption) <= 180
    row = _row()
    row["work_order"].update(subject="Math", package_mode="unit", lesson_collection={
        "record": [["Court", "Length in meters", "Width in meters"], ["Maple", 6, 3], ["Pine", 9, 2]],
        "caption": caption})
    row["content_json"][student_slide_lesson.FIELD] = {"slides": [dict(
        kind="compare", title="Check both courts", pictures=["first picture", "second picture"],
        lines=["On the left, notice the tiles. Read each length.", "On the right, point to the arrows."])]}
    html, count = student_slides_html(row)
    native, slide_count = build_student_slides_bytes(row, pictures=False)
    slides = Presentation(io.BytesIO(native)).slides
    assert count == slide_count == len(slides)
    for document in (html, " ".join(s.text for slide in slides for s in slide.shapes if s.has_text_frame)):
        assert "Read one row" in document and "Maple" in document and "Pine" in document
        assert caption in document and "Read each length." in document
        assert "On the left" not in document and "On the right" not in document
    record = tutorial_plan(row["content_json"], row["work_order"])[0]
    assert record["layout"] == "record"
    _, y, _, height = record["texts"][2][0]
    assert y >= 4 and y + height <= 7


def test_projected_measurements_keep_units_without_dangling_picture_references():
    import io
    from pptx import Presentation
    from src.lms_agents.tools.student_slides import build_student_slides_bytes, drive_variant

    row = _row()
    order, content = row["work_order"], row["content_json"]
    order.update(subject="Math", package_mode="unit")
    content[student_slide_lesson.FIELD] = {"slides": [dict(
        kind="compare", title="What changes?", pictures=["flat bed", "tall bed"],
        lines=["Compare the bed on the left to the one on the right. Compare the measurements.",
               "On the right, look at the cord."])]}
    no_table = drive_variant(row)
    table = [["Plot", "Length in meters", "Width in meters"], ["Gate", 5, 3], ["Hill", 8, 2]]
    order["lesson_collection"] = {"record": deepcopy(table)}
    saved = deepcopy(row)
    assert drive_variant(row) != no_table
    texts = {}
    html, count = student_slides_html(row, texts=texts)
    native, slide_count = build_student_slides_bytes(row, pictures=False)
    slides = Presentation(io.BytesIO(native)).slides
    assert count == slide_count == len(slides)
    for rendered in [html, " ".join(shape.text for slide in slides for shape in slide.shapes
                                    if shape.has_text_frame)]:
        clean = " ".join(rendered.split())
        assert "Length in meters" in clean and "Width in meters" in clean
        assert "Compare the measurements." in clean and "on the left" not in clean and "cord." not in clean
    assert [s.text for s in slides[1].shapes if s.has_text_frame and s.text][-6:] == [
        "Gate", "5", "3", "Hill", "8", "2"]
    assert all("meters" not in text for text in texts.values())
    assert row == saved


@pytest.mark.parametrize("header,name", [("Unbreakable", "Gate"), ("One long unit name here", "Gate"),
                                         ("Length in meters", "This name cannot fit")])
def test_projected_measurements_never_truncate_a_long_cell(header, name):
    order = {"package_mode": "unit", "lesson_collection": {
        "record": [["Plot", header, "Width"], [name, 5, 3]]}}
    assert not any(s["layout"] == "record" for s in tutorial_plan(CONTENT, order))


def _row(content=None, **extra):
    return {"assignment_id": str(uuid.uuid4()), "teacher_id": str(uuid.uuid4()), "title": "Graphing in four quadrants",
            "output_template_id": "worksheet", "version": 1, "status": "complete",
            "content_json": deepcopy(content or CONTENT), "answer_key": deepcopy(KEY), "qa_report": {"score": 90},
            "work_order": {"grade_level": "6", "subject": "Mathematics", "delivery": "student_slides"},
            "design_theme": "retro_earth", "key_corrections": {}, **extra}


def _marked(html: str) -> dict[str, str]:
    """Each mark on the page and the words it holds now."""
    out = {}
    for key, inner in re.findall(r'data-lulia-edit="([^"]+)"[^>]*>(.*?)</(?:p|span)>', html, re.S):
        out[key] = re.sub(r"<[^>]+>", "", inner)
    return out


def _as_is(row):
    view = editor_view(row)
    return {"title": view["title"], "instructions": view["instructions"], "lulia_adds": 0,
            "questions": [{"from": q["from"], "question_text": q["question_text"], "answer": q["answer"],
                           "choices": q["choices"], "drop_drawing": False} for q in view["questions"]]}


def test_every_word_a_teacher_may_change_is_marked_with_its_stored_words():
    texts = {}
    html, count = student_slides_html(_row(), texts=texts)
    marked = _marked(html)
    assert texts == {
        "title": "Graphing in four quadrants", "instructions": "Answer each question. Type in the box.",
        "word_bank": "origin · quadrant · axis",
        "lesson:slide:0:title": "Plot a point", "lesson:slide:0:line:0": "Start at the origin.",
        "lesson:slide:0:line:1": "Move across, then up or down.",
        "lesson:slide:1:title": "Signs tell the quadrant", "lesson:slide:1:line:1": "Negative x means left.",
        "lesson:example:1:0": "Try (3, -1).", "lesson:example:1:1": "Right 3, down 1: Quadrant IV.",
        "lesson:example:2:0": "From (1, 0) to (1, 4) is 4 units.",
        "q:1": "In which quadrant is the point (-4, 2)?", "q:2": "What is the distance from (2, -3) to (2, 5)?",
    }
    assert set(marked) == set(texts)
    for key in texts:                                  # one place on the page each
        assert html.count(f'data-lulia-edit="{key}"') == 1
    assert marked["word_bank"] == "origin · quadrant · axis" and "Word bank: <span" in html
    # A question slide and its worked example open that question in the edit panel; the cover opens the title.
    assert html.count('data-lulia-part="1"') == 2 and html.count('data-lulia-part="title"') == 1
    # The fixed words of a slide are not the teacher's: its band, the name box, the last slide.
    assert "Type your name." in html and not re.search(r'data-lulia-edit="[^"]*"[^>]*>(?:Name|Question 1|You)', html)


def test_a_line_a_slide_leaves_out_keeps_the_place_of_the_lines_after_it():
    """A line that talks about a picture that was not made is not shown, so the next line is still line 1."""
    plan = tutorial_plan(CONTENT)
    assert plan[1]["lines"] == ["Negative x means left."]
    assert plan[1]["keys"] == [["lesson:slide:1:title"], ["lesson:slide:1:line:1"]]


def test_the_page_a_teacher_downloads_or_prints_carries_no_marks():
    html, count = student_slides_html(_row())
    texts = {}
    marked_html, marked_count = student_slides_html(_row(), texts=texts)
    assert "data-lulia" not in html and count == marked_count
    unmarked = re.sub(r'<span data-lulia-edit="[^"]*">(.*?)</span>', r"\1", marked_html)
    assert re.sub(r' data-lulia-(?:edit|part)="[^"]*"', "", unmarked) == html


def test_lulias_own_reading_is_marked_but_a_passage_on_the_sheet_is_not():
    science = {**CONTENT, "word_bank": None, student_slide_lesson.FIELD: {
        "reading": {"title": "Water moves downhill", "paragraphs": ["Water carries loose soil.", "Roots hold soil."]},
        "tutorial": ["Look for the cause and its effect."]}}
    row = _row(science, work_order={"grade_level": "5", "subject": "Science", "delivery": "student_slides"})
    texts = {}
    html, _ = student_slides_html(row, texts=texts)
    assert texts["lesson:reading:title"] == "Water moves downhill"
    assert texts["lesson:reading:0"] == "Water carries loose soil." and texts["lesson:reading:1"] == "Roots hold soil."
    assert texts["lesson:tutorial:0"] == "Look for the cause and its effect."
    assert '1. <span data-lulia-edit="lesson:reading:0">Water carries loose soil.</span>' in html
    with_passage = {**science, "passage": {"title": "The creek", "text": "The creek runs fast.", "source": "Lulia"}}
    texts = {}
    student_slides_html(_row(with_passage, work_order=row["work_order"]), texts=texts)
    assert not any(key.startswith("lesson:reading") for key in texts)


def test_typed_words_go_back_where_they_came_from_and_nothing_else_changes():
    row = _row()
    edit = _as_is(row)
    edit["questions"][1]["question_text"] = "How far is (2, -3) from (2, 5)?"
    edit["slide_text"] = {"lesson:slide:0:title": "Plot any point", "lesson:slide:1:line:1": "A negative x goes left.",
                          "lesson:example:1:1": "Right 3 and down 1 is Quadrant IV.", "word_bank": "origin · quadrant"}
    edit["on_slides"] = True
    content, rubric, record = apply_edit(row, edit)
    lesson = content[student_slide_lesson.FIELD]
    assert lesson["slides"][0]["title"] == "Plot any point" and lesson["slides"][0]["lines"] == LESSON["slides"][0]["lines"]
    assert lesson["slides"][1]["lines"] == ["In this picture, the point is up and left.", "A negative x goes left."]
    assert lesson["examples"] == {"1": ["Try (3, -1).", "Right 3 and down 1 is Quadrant IV."], "2": LESSON["examples"]["2"]}
    assert lesson["tutorial"][0] == "Plot any point" and lesson["tutorial"][-1] == "A negative x goes left."
    assert content["word_bank"] == ["origin", "quadrant"]
    assert content["questions"][0] == CONTENT["questions"][0]
    assert content["questions"][1]["question_text"] == "How far is (2, -3) from (2, 5)?"
    assert content["tutorial_pictures"] == CONTENT["tutorial_pictures"]
    assert [i["correct_answer"] for i in rubric["answer_key"]] == ["Quadrant II", "8 units"]
    assert record["changed"] == [2] and record["slides"] and record["on_slides"]
    assert summary(record) == "Changed question 2; changed words on the slides."


def test_words_typed_the_same_change_nothing():
    row = _row()
    edit = {**_as_is(row), "on_slides": True,
            "slide_text": {"lesson:slide:0:title": " Plot  a point ", "word_bank": "origin · quadrant · axis"}}
    with pytest.raises(EditProblem, match="Nothing has changed"):
        apply_edit(row, edit)


def test_an_emptied_line_is_taken_out_but_a_title_or_a_slides_last_line_cannot_be():
    row = _row()
    edit = {**_as_is(row), "on_slides": True, "slide_text": {"lesson:slide:0:line:0": "  "}}
    content, _, _ = apply_edit(row, edit)
    assert content[student_slide_lesson.FIELD]["slides"][0]["lines"] == ["Move across, then up or down."]
    for typed, words in [({"lesson:slide:0:title": ""}, "title"),
                         ({"lesson:slide:0:line:0": "", "lesson:slide:0:line:1": ""}, "at least one line"),
                         ({"lesson:example:2:0": ""}, "at least one line")]:
        with pytest.raises(EditProblem, match=words):
            apply_edit(row, {**_as_is(row), "on_slides": True, "slide_text": typed})
    content, _, _ = apply_edit(row, {**_as_is(row), "slide_text": {"word_bank": " "}})
    assert "word_bank" not in content


@pytest.mark.parametrize("typed", [{"lesson:slide:7:title": "x"}, {"lesson:slide:0:line:9": "x"},
                                   {"lesson:tutorial:0": "x"}, {"lesson:example:5:0": "x"}, {"lesson:reading:0": "x"},
                                   {"answer_key": "x"}, {"lesson:slide:0:pictures": "x"}])
def test_words_for_a_place_the_slides_do_not_have_are_refused(typed):
    row = _row()
    with pytest.raises(EditProblem, match="changed since you opened them"):
        apply_edit(row, {**_as_is(row), "on_slides": True, "slide_text": typed})


def test_words_too_long_for_their_slide_are_refused_and_typed_markup_stays_text():
    row = _row()
    with pytest.raises(EditProblem, match="too long for its slide"):
        apply_edit(row, {**_as_is(row), "slide_text": {"lesson:slide:0:line:0": "word " * 60}})
    content, _, _ = apply_edit(row, {**_as_is(row), "slide_text": {"lesson:slide:0:line:0": "Go <script>right</script>"}})
    assert "<script" not in content[student_slide_lesson.FIELD]["slides"][0]["lines"][0]


def test_words_on_the_slides_cannot_add_remove_or_move_questions():
    row = _row()
    edit = {**_as_is(row), "on_slides": True}
    edit["questions"].pop()
    with pytest.raises(EditProblem, match="change words only"):
        apply_edit(row, edit)


def test_a_save_from_the_slides_keeps_the_lesson_and_its_pictures_with_no_model_call(monkeypatch):
    stored = {}

    def never(*_a, **_k):
        raise AssertionError("no model call for words typed on the slides")

    def store(work_order, content, rubric, qa_report, views, **kw):
        stored.update(content=content, qa=qa_report, kw=kw)
        return "new-id"

    monkeypatch.setattr(student_slide_lesson, "write", never)
    monkeypatch.setattr(student_slide_lesson, "paint", never)
    monkeypatch.setattr(sheet_editor.crew, "_store_assignment", store)
    row = _row()
    edit = {**_as_is(row), "on_slides": True, "slide_text": {"lesson:slide:0:title": "Plot any point"}}
    edit["questions"][0]["question_text"] = "Which quadrant holds (-4, 2)?"
    out = sheet_editor.edit_sheet(row, "t", edit)
    assert out["applied"] and out["version"] == 2 and stored["kw"]["version"] == 2
    lesson = stored["content"][student_slide_lesson.FIELD]
    assert lesson["slides"][0]["title"] == "Plot any point" and lesson["examples"] == LESSON["examples"]
    assert stored["content"]["tutorial_pictures"] == CONTENT["tutorial_pictures"]
    assert stored["qa"]["edit"]["on_slides"] is True


def test_a_changed_answer_or_choice_keeps_the_slides_lesson(monkeypatch):
    """The lesson is written from the title, the reading and the questions' words, so only those rewrite it."""
    calls = []
    monkeypatch.setattr(student_slide_lesson, "write", lambda *a, **k: calls.append(1) or {"tutorial": ["New."]})
    monkeypatch.setattr(student_slide_lesson, "paint", lambda *_a, **_k: CONTENT["tutorial_pictures"])
    work_order = {"delivery": "student_slides"}
    revised = deepcopy(CONTENT)
    revised["questions"][0]["answer"] = "II"
    revised["questions"][1]["visual"] = {"type": "picture_choice", "options": ["8", "2"]}
    student_slide_lesson.refresh(CONTENT, revised, work_order)
    assert revised[student_slide_lesson.FIELD] == LESSON and calls == []
    revised["questions"][0]["question_text"] = "Name the quadrant of (-4, 2)."
    student_slide_lesson.refresh(CONTENT, revised, work_order)
    assert revised[student_slide_lesson.FIELD] == {"tutorial": ["New."]} and calls == [1]
