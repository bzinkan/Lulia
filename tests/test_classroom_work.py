"""Student slides turned in on Google Classroom: what was typed, whose it is, the draft grade, the score sent back (Phase 126)."""
from __future__ import annotations

import io
import uuid

import pytest
from fastapi.testclient import TestClient
from psycopg2.extras import Json

pytest.importorskip("pptx")

from pptx import Presentation  # noqa: E402
from pptx.util import Emu, Inches  # noqa: E402

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import classroom_work as work  # noqa: E402
from src.lms_agents.tools import google_integration_sync as sync  # noqa: E402
from src.lms_agents.tools import slide_answers as sa  # noqa: E402
from src.lms_agents.tools.google_connections import GoogleConnectionError  # noqa: E402
from src.lms_agents.tools.student_slides import build_student_slides_bytes  # noqa: E402

BASE = "/api/v1/integrations/google/classroom/work"

SCIENCE = {
    "title": "Plant cells",
    "questions": [
        {"question_number": 1, "question_text": "Which part of a plant cell makes food from sunlight?", "standard_code": "5.LS.1"},
        {"question_number": 2, "question_text": "How many cells are shown in the drawing of the leaf?", "standard_code": "5.LS.1"},
        {"question_number": 3, "question_text": "Who looked at cork through a microscope first?", "standard_code": "5.LS.1"},
    ],
}
SCIENCE_KEY = {"answer_key": [
    {"question_number": 1, "correct_answer": "chloroplast", "points": 2},
    {"question_number": 2, "correct_answer": "12", "points": 1},
    {"question_number": 3, "correct_answer": "Robert Hooke", "points": 1},
]}
MATH = {
    "title": "Adding fractions",
    "questions": [
        {"question_number": 1, "question_text": "Add 1/4 + 2/4.", "standard_code": "4.NF.3"},
        {"question_number": 2, "question_text": "What is 3/8 + 4/8?", "standard_code": "4.NF.3"},
    ],
}
MATH_KEY = {"answer_key": [{"question_number": 1, "correct_answer": "3/4", "points": 1},
                           {"question_number": 2, "correct_answer": "7/8", "points": 1}]}


def _row(content=SCIENCE, subject="Science", key=SCIENCE_KEY, *, legacy_math=None):
    return {"output_template_id": "worksheet", "content_json": content, "answer_key": key, "title": content["title"],
            "work_order": {"subject": subject, "grade_level": "5", "delivery": "student_slides"}, "version": 1,
            "legacy_math": legacy_math}


def _given(row):
    return build_student_slides_bytes(row, pictures=False, legacy_math=row.get("legacy_math"))[0]


def _slide(prs, number):
    return next(s for s in prs.slides if any(sh.has_text_frame and sh.text_frame.text.strip() == f"Question {number}" for sh in s.shapes))


def _boxes(slide):
    return [sh for sh in slide.shapes if sh.has_text_frame and sa._prompt_kind(sh.text_frame.text)]


def _copy(row, answers=None, *, steps=None, change=None, name="Ava Stone"):
    """A student's copy: the class's file with boxes typed over, then ``change(presentation)``."""
    prs = Presentation(io.BytesIO(_given(row)))
    for shape in prs.slides[0].shapes:
        if shape.has_text_frame and shape.text_frame.text == "Type your name.":
            shape.text_frame.text = name
    for number, lines in (steps or {}).items():
        boxes = [b for b in _boxes(_slide(prs, number)) if sa._prompt_kind(b.text_frame.text) == sa.STEP]
        for box, line in zip(boxes, lines):
            box.text_frame.text = line
    for number, text in (answers or {}).items():
        box = next(b for b in _boxes(_slide(prs, number)) if sa._prompt_kind(b.text_frame.text) == sa.ANSWER)
        box.text_frame.text = text
    if change:
        change(prs)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def _read(row, data):
    return sa.read_answers(data, sa.questions_for(row, _given(row)))


# ---------------------------------------------------------------------------
# Reading what was typed
# ---------------------------------------------------------------------------
def test_typed_answers_are_read_and_the_name_is_not():
    read = _read(_row(), _copy(_row(), {1: "Chloroplast", 2: " 12 ", 3: "Robert\vHooke"}))
    assert read.answers == {1: "Chloroplast", 2: "12", 3: "Robert Hooke"}
    assert read.notes == {} and read.found == 3
    assert "Ava" not in str(read)


def test_an_untouched_box_is_blank_and_says_so():
    read = _read(_row(), _copy(_row(), {1: "chloroplast"}))
    assert read.answers == {1: "chloroplast", 2: "", 3: ""}
    assert read.notes == {2: [sa.NOTHING], 3: [sa.NOTHING]}


@pytest.mark.parametrize("left, want, flagged", [
    ("Type your answer here.45", "45", False),
    ("45 Type your answer here.", "45", False),
    ("type your answer here", "", False),
    ("Type your answer 45", "45", True),
    ("The chloroplast your answer here.", "The chloroplast", True),
    ("You can find it here", "You can find it here", False),
    ("", "", False),
])
def test_the_boxs_own_words_are_not_an_answer(left, want, flagged):
    assert sa.typed(left, sa.ANSWER_PROMPT) == (want, flagged)


def test_the_steps_are_shown_and_only_the_final_answer_is_the_answer():
    row = _row(MATH, "Math", MATH_KEY, legacy_math="steps")
    read = _read(row, _copy(row, {1: "3/4"}, steps={1: ["4", "1 and 2", "1+2=3"], 2: ["8", "", ""]}))
    assert read.answers == {1: "3/4", 2: ""}
    assert read.work == {1: ["4", "1 and 2", "1+2=3"], 2: ["8"]}
    assert read.notes == {2: [sa.STEPS_ONLY]}


def test_slides_that_were_added_moved_or_copied_still_line_up():
    def shuffle(prs):
        ids = prs.slides._sldIdLst
        slides = list(ids)
        ids.remove(slides[1])                       # question 1 goes to the end
        ids.append(slides[1])
        extra = prs.slides.add_slide(prs.slide_layouts[6])
        extra.shapes.add_textbox(0, 0, Inches(3), Inches(1)).text_frame.text = "my notes about cells"
    read = _read(_row(), _copy(_row(), {1: "chloroplast", 2: "12", 3: "Hooke"}, change=shuffle))
    assert read.answers == {1: "chloroplast", 2: "12", 3: "Hooke"} and read.notes == {}


def test_a_deleted_slide_is_blank_and_flagged():
    def drop(prs):
        ids = prs.slides._sldIdLst
        ids.remove(list(ids)[2])
    read = _read(_row(), _copy(_row(), {1: "chloroplast", 2: "12", 3: "Hooke"}, change=drop))
    assert read.answers == {1: "chloroplast", 2: "", 3: "Hooke"} and read.notes == {2: [sa.NO_SLIDE]}


def test_typing_outside_the_box_is_found_and_flagged():
    def own_box(prs):
        slide = _slide(prs, 2)
        slide.shapes.add_textbox(Inches(8), Inches(3.5), Inches(2), Inches(0.6)).text_frame.text = "12 cells"
    read = _read(_row(), _copy(_row(), {1: "chloroplast", 3: "Hooke"}, change=own_box))
    assert read.answers[2] == "12 cells" and read.notes == {2: [sa.OUTSIDE]}


def test_an_answer_typed_after_the_question_is_found_and_flagged():
    def after(prs):
        slide = _slide(prs, 2)
        line = next(s for s in slide.shapes if s.has_text_frame and s.text_frame.text.startswith("How many cells"))
        line.text_frame.text = line.text_frame.text + " TWELVE"
    read = _read(_row(), _copy(_row(), {1: "chloroplast"}, change=after))
    assert read.answers[2] == "TWELVE" and sa.OUTSIDE in read.notes[2]


def test_more_typing_beside_an_answer_is_flagged_not_mixed_in():
    def note(prs):
        _slide(prs, 1).shapes.add_textbox(Inches(8), Inches(3.5), Inches(2), Inches(0.6)).text_frame.text = "or mitochondria"
    read = _read(_row(), _copy(_row(), {1: "chloroplast"}, change=note))
    assert read.answers[1] == "chloroplast" and read.notes[1] == [sa.MORE_TYPING]


def test_the_box_deleted_and_typed_over():
    def replace(prs):
        slide = _slide(prs, 1)
        box = _boxes(slide)[0]
        x, y = box.left, box.top
        box._element.getparent().remove(box._element)
        slide.shapes.add_textbox(x + Inches(1), y + Inches(0.5), Inches(3), Inches(0.5)).text_frame.text = "chloroplast"
    read = _read(_row(), _copy(_row(), change=replace))
    assert read.answers[1] == "chloroplast" and read.notes[1] == [sa.OUTSIDE]


def test_a_picture_of_the_answer_is_left_for_the_teacher():
    from PIL import Image

    png = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(png, "PNG")

    def picture(prs):
        _slide(prs, 1).shapes.add_picture(io.BytesIO(png.getvalue()), Inches(1), Inches(5))
    read = _read(_row(), _copy(_row(), {2: "12"}, change=picture))
    assert read.answers[1] == "" and read.notes[1] == [sa.PICTURE_ONLY]


def test_google_may_rename_shapes_resize_the_page_and_nudge_boxes():
    def googled(prs):
        for n, slide in enumerate(prs.slides):
            for m, shape in enumerate(slide.shapes):
                shape.name = f"Google Shape;{n * 40 + m};p{n}"
                if shape.left is not None:
                    shape.left, shape.top = Emu(int(shape.left * 0.75) + 3000), Emu(int(shape.top * 0.75) - 2000)
                    shape.width, shape.height = Emu(int(shape.width * 0.75)), Emu(int(shape.height * 0.75) + 4000)
        prs.slide_width, prs.slide_height = Emu(int(prs.slide_width * 0.75)), Emu(int(prs.slide_height * 0.75))
    row = _row(MATH, "Math", MATH_KEY, legacy_math="steps")
    read = _read(row, _copy(row, {1: "3/4", 2: "7/8"}, steps={1: ["4", "1, 2", "3"]}, change=googled))
    assert read.answers == {1: "3/4", 2: "7/8"} and read.work[1] == ["4", "1, 2", "3"] and read.notes == {}


def test_grouped_shapes_are_read():
    def group(prs):
        slide = _slide(prs, 1)
        grouped = slide.shapes.add_group_shape([_s for _s in slide.shapes if _s.has_text_frame and _s.text_frame.text == "chloroplast"])
        grouped.left = grouped.left + Inches(0.1)
    read = _read(_row(), _copy(_row(), {1: "chloroplast"}, change=group))
    assert read.answers[1] == "chloroplast" and 1 not in read.notes


def test_another_file_is_never_read_as_the_slides():
    other = Presentation()
    other.slides.add_slide(other.slide_layouts[6]).shapes.add_textbox(0, 0, Inches(3), Inches(1)).text_frame.text = "My essay"
    out = io.BytesIO()
    other.save(out)
    for data in (out.getvalue(), b"not a file"):
        with pytest.raises(sa.UnreadableSlides):
            _read(_row(), data)


def test_without_the_class_file_the_same_slides_are_built_again():
    row = _row()
    data = _copy(row, {1: "chloroplast", 2: "12", 3: "Hooke"})
    for given in (None, b"gone", _given(_row(MATH, "Math", MATH_KEY, legacy_math="steps"))):
        assert sa.read_answers(data, sa.questions_for(row, given)).answers == {1: "chloroplast", 2: "12", 3: "Hooke"}


# ---------------------------------------------------------------------------
# A stand-in Google
# ---------------------------------------------------------------------------
class FakeGoogle:
    """One course, one assignment, some turned-in copies. Records what Lulia asked for."""

    def __init__(self, row, students, *, material=None, share="STUDENT_COPY", points=4, from_lulia=True):
        self.row, self.students, self.points, self.from_lulia = row, students, points, from_lulia
        self.material, self.share = material, share
        self.open = {s["file"] for s in students if s.get("file") and s.get("open", True)} | {material}
        self.patched, self.exported = [], []
        self.max_bytes = None
        self.check_current = None

    def submission(self, s):
        out = {"id": s["id"], "userId": s["user"], "state": s.get("state", "TURNED_IN"), "late": s.get("late", False)}
        if s.get("file"):
            out["assignmentSubmission"] = {"attachments": [{"driveFile": {
                "id": s["file"], "alternateLink": f"https://docs.google.com/presentation/d/{s['file']}/edit"}}]}
        for key in ("draftGrade", "assignedGrade"):
            if s.get(key) is not None:
                out[key] = s[key]
        return out

    def coursework(self):
        out = {"id": "work1", "title": "Plant cells slides", "state": "PUBLISHED", "creationTime": "2026-12-01T10:00:00Z",
               "alternateLink": "https://classroom.google.com/c/1/a/2", "associatedWithDeveloper": self.from_lulia,
               "materials": [{"driveFile": {"driveFile": {"id": self.material}, "shareMode": self.share}}]}
        if self.points:
            out["maxPoints"] = self.points
        return out

    async def pages(self, url, key, params):
        if key == "courseWork":
            return [self.coursework(), {"id": "other", "title": "Book report", "materials": []}]
        if key == "students":
            assert "profile(name(fullName))" in params["fields"]
            return [{"userId": s["user"], "profile": {"name": {"fullName": s["name"]}}} for s in self.students]
        assert key == "studentSubmissions"
        assert "title" not in params["fields"]           # a copy's title carries the student's name
        return [self.submission(s) for s in self.students]

    async def json(self, method, url, params=None, json=None):
        if method == "PATCH":
            self.patched.append((url.rsplit("/", 1)[1], params, json))
            return {}
        if url.startswith(sync.DRIVE):
            file_id = url.rsplit("/", 1)[1]
            if file_id not in self.open:
                raise sync.SyncError("not_found", "This Google item is unavailable.", 404)
            student = next((s for s in self.students if s.get("file") == file_id), {})
            return {"id": file_id, "mimeType": student.get("mime", work.SLIDES), "modifiedTime": student.get("modified", "t1")}
        if "studentSubmissions/" in url:
            return self.submission(next(s for s in self.students if s["id"] == url.rsplit("/", 1)[1]))
        return self.coursework()

    async def request(self, method, url, params=None, timeout=None):
        file_id = url.split("/files/")[1].split("/")[0]
        self.exported.append(file_id)
        student = next((s for s in self.students if s.get("file") == file_id), None)
        content = _given(self.row) if student is None else student["data"]

        class Response:
            pass
        Response.content = content
        return Response


def _sql(*args):
    from tests.test_print_for_class import _sql as run
    return run(*args)


@pytest.fixture
def room(monkeypatch):
    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("classroom-work")
    class_id = _new_class(teacher)
    kids = _roster(teacher, class_id, [(1, "Ava Stone"), (2, "Ben Cole"), (3, "Cy Reed")])
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider in ("classroom", "drive"))
    for provider in ("classroom", "drive"):
        _sql("""INSERT INTO google_integration_connections
                (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
                VALUES (%s,%s,'subject','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"], provider)
    course = f"course{uuid.uuid4().hex[:8]}"
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'5th Science','https://classroom.google.com/c/1')""",
         teacher["teacher_id"], class_id, course)
    work._TEMPLATES.clear()
    return {"teacher": teacher, "class_id": class_id, "kids": kids, "course": course, "monkeypatch": monkeypatch,
            "client": TestClient(app, headers=_auth(teacher)), "app": app}


def _post_slides(room, students, *, row=None, variant="classroom", **kw):
    """A sheet whose student slides were posted to the course, and the stand-in Google it is read from."""
    row = row or _row()
    aid = _sql("""INSERT INTO assignments (class_id,teacher_id,title,output_template_id,output_format,status,work_order,
                                           content_json,questions,answer_key,version)
                  VALUES (%s,%s,%s,'worksheet','html','complete',%s,%s,%s,%s,1) RETURNING assignment_id::text""",
               room["class_id"], room["teacher"]["teacher_id"], row["title"], Json(row["work_order"]), Json(row["content_json"]),
               Json(row["content_json"]["questions"]), Json(row["answer_key"]))[0][0]
    material = f"file{uuid.uuid4().hex[:12]}"
    _sql("""INSERT INTO google_exports (teacher_id,assignment_id,kind,variant,version,google_subject,google_file_id,url)
            VALUES (%s,%s,'slides',%s,1,'subject',%s,'https://docs.google.com/presentation/d/x')""",
         room["teacher"]["teacher_id"], aid, variant, material)
    google = FakeGoogle(row, students, material=material, **kw)
    needs = []

    async def api_for(_teacher, provider, **options):
        needs.append((provider, {k: v for k, v in options.items() if k != "expected_revision" and v}))
        if options.get("require_roster") and room.get("no_roster"):
            raise GoogleConnectionError("roster_required", "no")
        return google

    room["monkeypatch"].setattr(work, "api_for", api_for)
    google.needs, google.assignment_id = needs, aid
    return google


def _kid(n, name, data=None, **kw):
    return {"id": f"sub{n}", "user": f"user{n}", "name": name, "file": f"copy{n}xx", "data": data, **kw}


def _full(row=None, **over):
    return _copy(row or _row(), {1: "chloroplast", 2: "12", 3: "Robert Hooke", **over})


def _detail(room):
    r = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    return r.json()


def _grade(room, sub):
    return room["client"].post(f"{BASE}/{room['course']}/work1/papers/{sub}/grade", json={"class_id": room["class_id"]})


def _papers(room):
    return {p["id"]: p for p in _detail(room)["papers"]}


def _review(room, sid):
    return room["client"].get(f"/api/v1/submissions/{sid}/review").json()


@pytest.fixture(autouse=True)
def no_judge(monkeypatch):
    asked = []
    monkeypatch.setattr(grading_crew, "judge_answers", lambda items, **kw: asked.append((items, kw)) or {})
    return asked


# ---------------------------------------------------------------------------
# Finding the work
# ---------------------------------------------------------------------------
def test_only_assignments_made_from_our_slides_are_listed(room):
    google = _post_slides(room, [_kid(1, "Ava Stone"), _kid(2, "Ben Cole", state="CREATED"), _kid(3, "Cy Reed", state="RETURNED")])
    r = room["client"].get(BASE, params={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["drive_ready"] and data["linked"] and len(data["work"]) == 1
    item = data["work"][0]
    assert (item["coursework_id"], item["total"], item["turned_in"], item["graded"]) == ("work1", 3, 2, 0)
    assert item["assignment_id"] == google.assignment_id
    assert google.exported == []                       # nothing is opened to list it


@pytest.mark.parametrize("kw", [{"share": "VIEW"}, {"variant": "classroom-deck"}, {"variant": "student"}])
def test_a_shared_copy_or_a_teaching_deck_is_not_gradable(room, kw):
    _post_slides(room, [_kid(1, "Ava Stone")], **kw)
    assert room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"] == []


def test_slides_saved_to_drive_and_posted_by_hand_are_found(room):
    _post_slides(room, [_kid(1, "Ava Stone")], variant="chromebook-s3-a", from_lulia=False)
    assert len(room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]) == 1


def test_every_name_student_slides_are_saved_under_is_known_as_lulias(monkeypatch):
    """Grades 6-12 with a cover picture are saved as "chromebook1071-a" and source-based sheets as
    "chromebook-r…": Grade from Classroom read both as the teacher's own slides (2026-12-08)."""
    import itertools
    import re

    from src.lms_agents.tools import student_slides

    offsets = (1000, 100, 2000, student_slides.LESSON_LAYOUT_OFFSET, student_slides.TUTORIAL_LAYOUT_OFFSET,
               student_slides.ARTWORK_LAYOUT_OFFSET, student_slides.DRAWING_LAYOUT_OFFSET,
               student_slides.WRITING_LAYOUT_OFFSET, 4)
    seen = set()
    for base, chosen, art in itertools.product((1, 2), itertools.product((0, 1), repeat=len(offsets)), (False, True)):
        layout = base + sum(o for o, on in zip(offsets, chosen) if on)
        monkeypatch.setattr(student_slides, "_layout", lambda row, n=layout: n)
        monkeypatch.setattr(student_slides, "encoded_art", lambda content, *a, on=art: "/9j/x" if on else "")
        name = student_slides.drive_variant({"content_json": {}})
        seen.add(name)
        assert len(name) <= 16, name
        for saved in (name, name.replace("chromebook", "classroom", 1)):       # Save to Google Slides, a draft
            assert re.fullmatch(student_slides.DRIVE_VARIANTS, saved), saved
    assert {"chromebook1071-a", "chromebook-s1071", "chromebook-r7db"} <= seen
    for deck in ("student", "teacher", "board", "week", "classroom-deck", "classroom-deck-2-evidence-eq1"):
        assert not re.fullmatch(student_slides.DRIVE_VARIANTS, deck), deck


@pytest.mark.parametrize("variant", ["chromebook1071-a", "classroom1071-a", "chromebook-r7da", "classroom-rc62a"])
def test_grade_6_to_12_and_source_based_slides_are_lulias(room, variant):
    google = _post_slides(room, [_kid(1, "Ava Stone")], variant=variant)
    [item] = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]
    assert (item["assignment_id"], item["own"], item["setup"]) == (google.assignment_id, False, None)
    assert _detail(room)["papers"]


def test_a_grade_6_photo_tutorials_look_closely_box_is_never_an_answer(monkeypatch):
    """The slides behind the 2026-12-08 report: grade 6 science, a tutorial with pictures and a box to type
    what you notice. Read as Lulia's, the questions are its two and the notice box is never read."""
    from src.lms_agents.tools import lesson_photos
    from src.lms_agents.tools.slide_artwork import FIELD
    from src.lms_agents.tools.student_slides import NOTICE_PROMPT, drive_variant
    from tests.test_lesson_photos import ART, CELLS, HAND, HEART, MUSCLE, NERVE, _made, _science_row

    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), CELLS: _made(2), MUSCLE: _made(3), NERVE: _made(4), HEART: _made(5)})
    row["content_json"][FIELD] = ART                        # a Classroom draft gives the cover a picture first
    assert drive_variant(row) == "chromebook1071-a"         # a name the old pattern missed
    given = build_student_slides_bytes(row, pictures=False)[0]
    questions = sa.questions_for(row, given)
    assert [q.number for q in questions] == [1, 2]

    def typed(prs):
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text == NOTICE_PROMPT:
                    shape.text_frame.text = "The cells are in rows like bricks."
                elif shape.has_text_frame and sa._prompt_kind(shape.text_frame.text) == sa.ANSWER:
                    number = next(q.number for q in questions if _same_slide(slide, q))
                    shape.text_frame.text = {1: "cells working together", 2: "to pull"}[number]

    def _same_slide(slide, question):
        return any(sh.has_text_frame and sh.text_frame.text.strip() == f"Question {question.number}" for sh in slide.shapes)

    prs = Presentation(io.BytesIO(given))
    typed(prs)
    out = io.BytesIO()
    prs.save(out)
    read = sa.read_answers(out.getvalue(), questions)
    assert read.answers == {1: "cells working together", 2: "to pull"}
    assert "bricks" not in str(read.notes)


def _own_setup(room, google, *, checked):
    content = {"title": "Plant cells slides", "questions": [],
               "own_slides": {"file_id": google.material, "course_id": room["course"], "coursework_id": "work1",
                              "checked": checked, "items": {}, "slides": [], "boxes": []}}
    return _sql("""INSERT INTO assignments (class_id,teacher_id,title,output_template_id,output_format,status,content_json,
                                           questions,answer_key,renderer,version)
                   VALUES (%s,%s,'Plant cells slides','own_slides','google_slides','classroom',%s,'[]','[]','own',1)
                   RETURNING assignment_id::text""",
                room["class_id"], room["teacher"]["teacher_id"], Json(content))[0][0]


def test_lulias_slides_win_over_a_setup_of_them_never_finished(room):
    """A setup started while Lulia did not know the file's name is passed over; a saved key is kept."""
    google = _post_slides(room, [_kid(1, "Ava Stone")], variant="classroom1071-a")
    _own_setup(room, google, checked=False)
    [item] = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]
    assert (item["assignment_id"], item["own"], item["setup"]) == (google.assignment_id, False, None)
    assert _detail(room)["papers"]
    r = room["client"].get(f"{BASE}/{room['course']}/work1/own", params={"class_id": room["class_id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_own", r.text


def test_a_saved_key_on_lulias_slides_stays_the_teachers(room):
    google = _post_slides(room, [_kid(1, "Ava Stone")], variant="classroom1071-a")
    own = _own_setup(room, google, checked=True)
    [item] = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]
    assert (item["assignment_id"], item["own"], item["setup"]) == (own, True, None)


def test_a_homeroom_course_shows_a_sheet_in_its_own_class_only(room):
    from tests.test_scan_batches import _new_class
    _post_slides(room, [_kid(1, "Ava Stone")])
    other = _new_class(room["teacher"])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Homeroom','https://classroom.google.com/c/1')""",
         room["teacher"]["teacher_id"], other, room["course"])
    assert room["client"].get(BASE, params={"class_id": other}).json()["work"] == []
    assert len(room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]) == 1


def test_reused_slides_in_one_google_course_keep_period_rosters_and_scores_separate(room):
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class

    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Dee Lane", _full())], points=10)
    second = _new_class(room["teacher"])
    _roster(room["teacher"], second, [(1, "Dee Lane")])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Homeroom','https://classroom.google.com/c/1')""",
         room["teacher"]["teacher_id"], second, room["course"])
    response = room["client"].post(f"/api/v1/assignments/{google.assignment_id}/use-in-class", json={"class_id": second})
    assert response.status_code == 200, response.text
    second_room = {**room, "class_id": second}
    assert set(_papers(room)) == {"sub1"}
    assert set(_papers(second_room)) == {"sub2"}
    assert _grade(second_room, "sub1").json()["detail"]["code"] == "student_not_in_class"
    _approve(room, "sub1")
    _approve(second_room, "sub2")
    sent = _send(second_room)
    assert sent.status_code == 200, sent.text
    assert [key for key, _, _ in google.patched] == ["sub2"]
    assert _send(room).json()["sent"] == 1
    assert [key for key, _, _ in google.patched] == ["sub2", "sub1"]


def test_shared_google_course_only_exposes_work_to_its_explicit_reuse_period(room):
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _new_class

    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Dee Lane", _full())])
    # Real Google slide attachments also look like teacher-owned slides to the setup route.
    coursework = google.coursework
    def with_slides_url():
        row = coursework()
        row["materials"][0]["driveFile"]["driveFile"]["alternateLink"] = f"https://docs.google.com/presentation/d/{google.material}/edit"
        return row
    room["monkeypatch"].setattr(google, "coursework", with_slides_url)
    second, third = (_new_class(room["teacher"]) for _ in range(2))
    second_room = {**room, "class_id": second, "course": "secondary-course"}
    third_room = {**second_room, "class_id": third}
    for cid, name in ((second, "Dee Lane"), (third, "Ava Stone")):
        _roster(room["teacher"], cid, [(1, name)])
        _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
                VALUES (gen_random_uuid(),%s,'classroom',%s,'secondary-course','Secondary','https://classroom.google.com/c/2')""",
             room["teacher"]["teacher_id"], cid)
    response = room["client"].post(f"/api/v1/assignments/{google.assignment_id}/use-in-class", json={"class_id": second})
    assert response.status_code == 200, response.text
    assert set(_papers(second_room)) == {"sub2"}
    assert _grade(second_room, "sub1").json()["detail"]["code"] == "student_not_in_class"
    _approve(second_room, "sub2")
    second_item, = room["client"].get(BASE, params={"class_id": second}).json()["work"]
    assert (second_item["total"], second_item["turned_in"], second_item["approved"]) == (1, 1, 1)
    room["no_roster"] = True
    without_roster, = room["client"].get(BASE, params={"class_id": second}).json()["work"]
    assert without_roster["total"] is None and without_roster["turned_in"] is None
    room["no_roster"] = False
    assert room["client"].get(BASE, params={"class_id": third}).json()["work"] == []
    assert _grade(third_room, "sub2").json()["detail"]["code"] == "not_ours"
    assert _send(third_room).json()["detail"]["code"] == "not_ours"
    own = room["client"].get(f"{BASE}/secondary-course/work1/own", params={"class_id": third})
    assert own.json()["detail"]["code"] == "not_ours"


def test_another_teacher_sees_nothing(room):
    from tests.test_scan_batches import _auth, _register
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    stranger = TestClient(room["app"], headers=_auth(_register("classroom-work-b")))
    assert stranger.get(BASE, params={"class_id": room["class_id"]}).status_code == 404
    assert stranger.get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]}).status_code == 404
    r = stranger.post(f"{BASE}/{room['course']}/work1/papers/sub1/grade", json={"class_id": room["class_id"]})
    assert r.status_code == 404


def test_an_unlinked_course_and_foreign_work_are_refused(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full())])
    r = room["client"].get(f"{BASE}/elsewhere/work1", params={"class_id": room["class_id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "unlinked_course"
    google.material = "someoneelses"
    assert _grade(room, "sub1").json()["detail"]["code"] == "not_ours"


def test_class_lists_are_asked_for_before_a_name_is_read(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    room["no_roster"] = True
    r = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "classroom_roster_required"


def test_drive_must_be_the_same_google_account(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    _sql("UPDATE google_integration_connections SET google_subject='someone' WHERE teacher_id=%s AND provider='drive'",
         room["teacher"]["teacher_id"])
    assert _grade(room, "sub1").json()["detail"]["code"] == "drive_required"


def test_the_page_says_what_each_student_needs(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", open=False), _kid(3, "Cy Reed", state="NEW", file=None),
                        _kid(4, "Dee Fox", file=None)])
    papers = _papers(room)
    assert [papers[k]["status"] for k in ("sub1", "sub2", "sub3", "sub4")] == ["ready", "needs_file", "not_turned_in", "no_slides"]
    assert papers["sub2"]["file_ids"] == ["copy2xx"] and papers["sub1"]["file_ids"] == []
    assert papers["sub1"]["student_id"] == room["kids"][1] and papers["sub4"]["student_id"] is None
    assert _grade(room, "sub2").json()["detail"]["code"] == "needs_file"
    assert _grade(room, "sub3").json()["detail"]["code"] == "not_turned_in"
    assert _grade(room, "sub4").json()["detail"]["code"] == "no_slides"


def test_a_copy_not_turned_in_is_graded_too(room):
    """Brian, 2026-12-08: "sometimes students forget to turn in". A student's copy is graded whether or not they
    pressed Turn in; one with nothing typed in it is left alone, so that student stays not turned in."""
    google = _post_slides(room, [_kid(1, "Ava Stone", _full(), state="CREATED"),
                                 _kid(2, "Ben Cole", _copy(_row(), {}), state="CREATED"),
                                 _kid(3, "Cy Reed", state="NEW", file=None),
                                 _kid(4, "Dee Fox", _full(), state="RECLAIMED_BY_STUDENT", open=False)])
    [item] = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]
    assert (item["turned_in"], item["started"]) == (0, 3)
    papers = _papers(room)
    assert [(papers[k]["status"], papers[k]["turned_in"]) for k in ("sub1", "sub2", "sub3", "sub4")] == [
        ("ready", False), ("ready", False), ("not_turned_in", False), ("needs_file", False)]
    assert papers["sub4"]["file_ids"] == ["copy4xx"]

    r = _grade(room, "sub1")
    assert r.status_code == 200, r.text
    paper = r.json()["paper"]
    assert (paper["review_state"], paper["earned"], paper["possible"]) == ("ready", 4, 4)
    assert _review(room, paper["submission_id"])["student_id"] == room["kids"][1]

    # Ben opened his copy and typed nothing: no paper, and nothing read again until his copy changes.
    r = _grade(room, "sub2")
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["paper"]) == ("blank", None)
    assert _papers(room)["sub2"]["status"] == "blank"
    assert _sql("SELECT COUNT(*) FROM submissions WHERE assignment_id=%s::uuid", google.assignment_id)[0][0] == 1
    _, _, cells = _book_cells(room, google)
    assert cells[1]["state"] == "ready" and cells[2] == {"state": "missing", "auto": True}

    assert _grade(room, "sub3").json()["detail"]["code"] == "not_turned_in"

    google.students[1].update(data=_full(), modified="t2")
    assert _papers(room)["sub2"]["status"] == "ready"
    assert _grade(room, "sub2").json()["paper"]["earned"] == 4
    _, _, cells = _book_cells(room, google)
    assert cells[2]["state"] == "ready"

    # Ava turns it in as it was: nothing to grade again.
    google.students[0]["state"] = "TURNED_IN"
    assert (_papers(room)["sub1"]["status"], _papers(room)["sub1"]["turned_in"]) == ("graded", True)


def test_a_blank_copy_that_was_turned_in_is_still_graded(room):
    _post_slides(room, [_kid(1, "Ava Stone", _copy(_row(), {}))])
    paper = _grade(room, "sub1").json()["paper"]
    assert paper["review_state"] == "needs_you" and paper["earned"] == 0


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------
def test_a_turned_in_copy_becomes_a_draft_for_its_student(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    r = _grade(room, "sub1")
    assert r.status_code == 200, r.text
    paper = r.json()["paper"]
    assert (paper["review_state"], paper["earned"], paper["possible"]) == ("ready", 4, 4)
    review = _review(room, paper["submission_id"])
    assert review["student_id"] == room["kids"][1] and review["class_id"] == room["class_id"]
    assert review["submission_method"] == "classroom_slides" and review["pages"] == []
    assert review["classroom"]["url"].endswith("/copy1xx/edit") and review["classroom"]["note"] is None
    assert [g["student_response"] for g in review["grades"]] == ["chloroplast", "12", "Robert Hooke"]
    assert "ocr_responses" not in review
    assert _sql("SELECT COUNT(*) FROM student_mastery WHERE submission_id=%s::uuid", paper["submission_id"])[0][0] == 0
    assert _papers(room)["sub1"]["status"] == "graded"


def test_an_answered_copy_of_grade_6_tutorial_slides_is_graded_with_no_setup(room):
    """The 2026-12-08 report end to end: Lulia's grade 6 slides with a photo tutorial and a cover picture, posted
    through a Classroom draft, with a setup of them started and never saved. A turned-in copy is graded."""
    from src.lms_agents.tools import lesson_photos
    from src.lms_agents.tools.slide_artwork import FIELD
    from src.lms_agents.tools.student_slides import NOTICE_PROMPT, drive_variant
    from tests.test_lesson_photos import ART, CELLS, HAND, HEART, MUSCLE, NERVE, _made, _science_row

    room["monkeypatch"].setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), CELLS: _made(2), MUSCLE: _made(3), NERVE: _made(4), HEART: _made(5)})
    row["content_json"][FIELD] = ART

    def notice(prs):
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text == NOTICE_PROMPT:
                    shape.text_frame.text = "The cells are in rows like bricks."

    copy = _copy(row, {1: "A group of cells", 2: "They contract"}, change=notice)
    google = _post_slides(room, [_kid(1, "Ava Stone", copy)], row=row,
                          variant=drive_variant(row).replace("chromebook", "classroom", 1))
    _own_setup(room, google, checked=False)
    [item] = room["client"].get(BASE, params={"class_id": room["class_id"]}).json()["work"]
    assert (item["own"], item["setup"]) == (False, None)
    r = _grade(room, "sub1")
    assert r.status_code == 200, r.text
    paper = r.json()["paper"]
    assert (paper["review_state"], paper["earned"], paper["possible"]) == ("ready", 2, 2)
    review = _review(room, paper["submission_id"])
    assert review["student_id"] == room["kids"][1]
    assert [g["student_response"] for g in review["grades"]] == ["A group of cells", "They contract"]
    assert "bricks" not in str(review)


def test_a_blank_and_typing_outside_the_box_go_to_the_teacher(room):
    _post_slides(room, [_kid(1, "Ava Stone", _copy(_row(), {1: "chloroplast", 3: "Robert Hooke"}))])
    paper = _grade(room, "sub1").json()["paper"]
    assert paper["review_state"] == "needs_you"
    blank = _review(room, paper["submission_id"])["grades"][1]
    assert blank["needs_review"] and blank["reason"] == sa.NOTHING and float(blank["points_earned"]) == 0


def test_math_steps_are_shown_beside_the_answer(room):
    row = _row(MATH, "Math", MATH_KEY, legacy_math="steps")
    _post_slides(room, [_kid(1, "Ava Stone", _copy(row, {1: "3/4", 2: "7/8"}, steps={1: ["4", "1 2", "1+2"]}))], row=row)
    review = _review(room, _grade(room, "sub1").json()["paper"]["submission_id"])
    assert review["review_state"] == "ready" and review["percentage"] == 100
    assert review["grades"][0]["work"] == ["4", "1 2", "1+2"] and review["grades"][1]["work"] == []


def test_no_name_reaches_the_judge_and_a_name_in_the_key_still_matches(room, no_judge):
    key = {"answer_key": [{"question_number": 1, "correct_answer": "Ben explains it because the plant needs light.", "points": 1}]}
    content = {"title": "Reading", "questions": [{"question_number": 1, "question_text": "What does Ben say about plants?"}]}
    row = _row(content, "ELA", key)
    _post_slides(room, [_kid(1, "Ava Stone", _copy(row, {1: "Ben told Ava Stone and Zed Quill that plants need light"})),
                        _kid(2, "Zed Quill", _copy(row, {1: "Zed Quill thinks light helps the plant"}))], row=row)
    assert _grade(room, "sub1").status_code == 200 and _grade(room, "sub2").status_code == 200
    (first, _), (second, second_kw) = no_judge
    for hidden in ("Ben", "Ava", "Stone"):
        assert hidden not in str(first)
    assert first[0]["student_answer"].split()[0] == first[0]["key"].split()[0]        # the same token on both sides
    assert second_kw["student_label"] == "Zed Quill"                                  # not on the list: the judge call takes it out


def test_a_student_not_on_the_list_waits_for_the_teacher_and_is_remembered(room):
    google = _post_slides(room, [_kid(1, "Avery S.", _full())])
    first = _grade(room, "sub1").json()
    assert first["student_id"] is None and first["paper"]["review_state"] == "needs_you"
    sid = first["paper"]["submission_id"]
    assert "Say whose paper this is." in _review(room, sid)["blockers"]
    r = room["client"].put(f"/api/v1/submissions/{sid}/student", json={"student_id": room["kids"][3]})
    assert r.status_code == 200, r.text
    # The next work from the same Google account goes straight to that student.
    later = _post_slides(room, [_kid(1, "Avery S.", _full())])
    assert later is not google
    assert _papers(room)["sub1"]["student_id"] == room["kids"][3]


def _add(room, sid, client=None):
    return (client or room["client"]).post(f"/api/v1/submissions/{sid}/add-student")


def _list(room):
    return _sql("SELECT class_number, display_name, active, student_id::text FROM students WHERE class_id = %s::uuid "
                "ORDER BY class_number", room["class_id"])


def test_a_classroom_name_not_on_the_list_goes_on_it_and_the_paper_is_theirs(room):
    """2026-12-09: Classroom gave the paper a name the class list does not have. On the teacher's press it goes on
    the list with the next number, nobody else moves, and the next reading pairs the student by itself."""
    _post_slides(room, [_kid(1, "Journee'  Thompson", _full())])
    sid = _grade(room, "sub1").json()["paper"]["submission_id"]
    before = _list(room)
    paper = _review(room, sid)
    assert paper["student_id"] is None and paper["student_name"] == "Journee' Thompson" and paper["classroom"]
    r = _add(room, sid)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["added"] is True and out["student_name"] == "Journee' Thompson  (#4)" and out["class_id"] == room["class_id"]
    after = _list(room)
    assert after[:3] == before                                         # nobody else moved
    assert after[3][:3] == (4, "Journee' Thompson", True) and after[3][3] == out["student_id"]
    paper = _review(room, sid)
    assert paper["student_id"] == out["student_id"] and "Say whose paper this is." not in paper["blockers"]
    assert paper["review_state"] == "ready"
    assert room["client"].post(f"/api/v1/submissions/{sid}/approve").status_code == 200
    # The list now has her name, so the next reading of the course finds her with no question.
    _post_slides(room, [_kid(1, "Journee'  Thompson", _full())])
    assert _papers(room)["sub1"]["student_id"] == out["student_id"]


def test_a_name_already_on_the_list_or_one_that_left_it_keeps_its_own_record(room):
    _post_slides(room, [_kid(1, "Dee Lane", _full()), _kid(2, "Cy Reed", _full())])
    # Cy left the list before the copies were read, and Dee was typed onto it after.
    _sql("UPDATE students SET active = false WHERE student_id = %s::uuid", room["kids"][3])
    dee, cy = (_grade(room, sub).json()["paper"]["submission_id"] for sub in ("sub1", "sub2"))
    dee_id = _sql("INSERT INTO students (class_id, class_number, display_name) VALUES (%s::uuid, 9, 'Dee Lane') "
                  "RETURNING student_id::text", room["class_id"])[0][0]
    first = _add(room, dee).json()
    assert first["added"] is False and first["student_id"] == dee_id and first["student_name"] == "Dee Lane  (#9)"
    back = _add(room, cy).json()
    assert back["added"] is True and back["student_id"] == room["kids"][3] and back["student_name"] == "Cy Reed  (#3)"
    assert len(_list(room)) == 4 and all(row[2] for row in _list(room))


def test_only_a_classroom_paper_with_a_name_and_no_student_is_added(room):
    from tests.test_scan_batches import _auth, _register

    _post_slides(room, [_kid(1, "Zed Quill", _full()), _kid(2, "Ava Stone", _full()), _kid(3, "Kim Ode", _full())])
    zed, ava, kim = (_grade(room, sub).json()["paper"]["submission_id"] for sub in ("sub1", "sub2", "sub3"))
    other = TestClient(room["app"], headers=_auth(_register("classroom-other")))
    assert _add(room, zed, other).status_code in (403, 404)               # another teacher's paper
    assert _add(room, ava).status_code == 409                             # already Ava's
    _sql("UPDATE submissions SET submission_method = 'scan' WHERE submission_id = %s::uuid", kim)
    assert _add(room, kim).json()["detail"].startswith("Only a paper from Google Classroom")
    _sql("UPDATE submissions SET submission_method = %s, student_name = NULL WHERE submission_id = %s::uuid",
         grading_crew.TYPED_METHOD, kim)
    assert _add(room, kim).status_code == 409                             # Classroom gave no name
    _sql("UPDATE submissions SET approved_at = NOW() WHERE submission_id = %s::uuid", zed)
    assert "Reopen" in _add(room, zed).json()["detail"]
    assert len(_list(room)) == 3                                          # nothing was added


def test_a_close_name_is_paired_but_checked(room):
    _post_slides(room, [_kid(1, "Ava Marie Stone", _full())])
    done = _grade(room, "sub1").json()
    assert done["student_id"] == room["kids"][1]
    assert done["paper"]["note"] == work.NOT_SURE_WHO and done["paper"]["review_state"] == "needs_you"


def test_unchanged_work_is_not_graded_twice(room, no_judge):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full())])
    first = _grade(room, "sub1").json()
    google.students[0]["modified"] = "t2"                   # Google touched the file; the student typed nothing new
    assert _papers(room)["sub1"]["status"] == "changed"
    again = _grade(room, "sub1").json()
    assert again["status"] == "unchanged" and again["paper"]["submission_id"] == first["paper"]["submission_id"]
    assert _papers(room)["sub1"]["status"] == "graded"


def test_new_work_replaces_a_draft_and_never_an_approved_paper(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _copy(_row(), {1: "nucleus", 2: "12", 3: "Robert Hooke"}))])
    first = _grade(room, "sub1").json()["paper"]["submission_id"]
    google.students[0].update(data=_full(), modified="t2")
    second = _grade(room, "sub1").json()["paper"]
    assert second["submission_id"] != first and second["earned"] == 4
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id=%s::uuid", first)[0][0] == 0
    assert room["client"].post(f"/api/v1/submissions/{second['submission_id']}/approve").status_code == 200
    google.students[0].update(data=_copy(_row(), {1: "nucleus", 2: "9", 3: "Hooke"}), modified="t3")
    third = _grade(room, "sub1").json()["paper"]
    assert third["note"] == work.KEPT_BOTH and third["review_state"] == "needs_you"
    assert _sql("SELECT approved_at IS NOT NULL FROM submissions WHERE submission_id=%s::uuid", second["submission_id"])[0][0]
    assert any("approved paper" in b for b in _review(room, third["submission_id"])["blockers"])


def test_a_hand_corrected_draft_is_kept(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _copy(_row(), {1: "nucleus", 2: "12", 3: "Robert Hooke"}))])
    first = _grade(room, "sub1").json()["paper"]["submission_id"]
    grade_id = _review(room, first)["grades"][0]["grade_id"]
    assert room["client"].patch(f"/api/v1/grades/{grade_id}", json={"points_earned": 1}).status_code == 200
    google.students[0].update(data=_full(), modified="t2")
    assert _grade(room, "sub1").json()["paper"]["note"] == work.KEPT_BOTH
    assert _sql("SELECT COUNT(*) FROM submissions WHERE submission_id=%s::uuid", first)[0][0] == 1


def test_two_windows_do_not_grade_one_copy_twice(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    _grade(room, "sub1")
    _sql("UPDATE classroom_papers SET grading_until = NOW() + interval '1 minute' WHERE course_id=%s", room["course"])
    r = _grade(room, "sub1")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "already_grading"


def test_a_failure_lets_go_of_the_copy_and_stores_nothing(room, monkeypatch):
    other = Presentation()
    other.slides.add_slide(other.slide_layouts[6])
    out = io.BytesIO()
    other.save(out)
    google = _post_slides(room, [_kid(1, "Ava Stone", out.getvalue())])
    assert _grade(room, "sub1").json()["detail"]["code"] == "not_the_slides"
    row = _sql("SELECT submission_id, grading_until FROM classroom_papers WHERE course_id=%s", room["course"])[0]
    assert row == (None, None)
    google.students[0]["data"] = _full()
    assert _grade(room, "sub1").status_code == 200


def test_a_powerpoint_a_student_uploaded_is_read_too(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full(), mime=work.PPTX)])
    assert _grade(room, "sub1").json()["paper"]["earned"] == 4


def test_a_sheet_with_no_key_calls_no_model(room, no_judge):
    row = _row(key={})
    _post_slides(room, [_kid(1, "Ava Stone", _full())], row=row)
    paper = _grade(room, "sub1").json()["paper"]
    assert paper["review_state"] == "needs_you" and no_judge == []
    assert _review(room, paper["submission_id"])["grades"][0]["student_response"] == "chloroplast"


def test_what_is_kept_holds_no_google_id_and_no_answers(room):
    _post_slides(room, [_kid(1, "Ava Stone", _full())])
    _grade(room, "sub1")
    row = _sql("SELECT row_to_json(p)::text FROM classroom_papers p WHERE course_id=%s", room["course"])[0][0]
    for private in ("user1", "Ava", "chloroplast", "Hooke"):
        assert private not in row


# ---------------------------------------------------------------------------
# Scores back to Classroom
# ---------------------------------------------------------------------------
def _send(room):
    return room["client"].post(f"{BASE}/{room['course']}/work1/scores", json={"class_id": room["class_id"]})


def _approve(room, sub):
    sid = _grade(room, sub).json()["paper"]["submission_id"]
    r = room["client"].post(f"/api/v1/submissions/{sid}/approve")
    assert r.status_code == 200, r.text
    return sid


def test_only_approved_scores_go_back_and_as_drafts(room):
    half = _copy(_row(), {1: "chloroplast", 2: "9", 3: "9"})
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", half)], points=10)
    assert _send(room).json()["detail"]["code"] == "nothing_approved"
    _approve(room, "sub1")
    _grade(room, "sub2")
    r = _send(room)
    assert r.status_code == 200, r.text
    assert r.json()["sent"] == 1 and r.json()["kept"] == []
    assert google.patched == [("sub1", {"updateMask": "draftGrade"}, {"draftGrade": 10.0})]
    assert ("classroom", {"require_write": True, "require_roster": True}) in google.needs
    assert _papers(room)["sub1"]["paper"]["sent"] == 10


def test_a_grade_the_teacher_typed_in_classroom_is_left_alone(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full(), draftGrade=3), _kid(2, "Ben Cole", _full(), assignedGrade=4)])
    _approve(room, "sub1")
    _approve(room, "sub2")
    out = _send(room).json()
    assert out["sent"] == 0 and out["same"] == 1 and "already has 3" in out["kept"][0]["why"]
    assert google.patched == []


def test_a_score_lulia_sent_can_be_sent_again_after_a_change(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full())])
    sid = _approve(room, "sub1")
    assert _send(room).json()["sent"] == 1
    google.students[0]["draftGrade"] = 4
    grade_id = _review(room, sid)["grades"][0]["grade_id"]
    assert room["client"].patch(f"/api/v1/grades/{grade_id}", json={"points_earned": 1}).status_code == 200
    assert _send(room).json()["sent"] == 1 and google.patched[-1][2] == {"draftGrade": 3.0}


def test_what_the_gradebook_shows_is_what_goes_back(room):
    """Phase 149: a score typed in Lulia's gradebook goes in place of the paper's; an excused or missing paper sends
    nothing."""
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full()), _kid(3, "Cy Reed", _full())],
                          points=10)
    for sub in ("sub1", "sub2", "sub3"):
        _approve(room, sub)
    column, kids = f"s:{google.assignment_id}", room["kids"]
    for number, body in ((1, {"status": "score", "points": 2}), (2, {"status": "missing"}), (3, {"status": "excused"})):
        r = room["client"].put(f"/api/v1/gradebook/classes/{room['class_id']}/marks",
                               json={"column": column, "student_id": kids[number], **body})
        assert r.status_code == 200, r.text
    out = _send(room).json()
    assert out["sent"] == 1 and google.patched == [("sub1", {"updateMask": "draftGrade"}, {"draftGrade": 5.0})]
    assert sorted(k["why"] for k in out["kept"]) == [
        "You excused it in Lulia's gradebook, so Lulia sent nothing.",
        "You marked it missing in Lulia's gradebook, so Lulia sent nothing."]


def test_the_gradebook_links_each_students_own_copy(room):
    """Phase 149: a graded paper carries its copy's link; for a student with no paper Lulia asks Classroom."""
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="CREATED"),
                                 _kid(3, "Cy Reed", _full())])
    _grade(room, "sub1")
    _detail(room)                                            # Lulia asks Classroom who turned it in (Phase 159)
    book = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}", params={"term_id": "all"}).json()
    column = next(c for c in book["columns"] if c.get("assignment_id") == google.assignment_id)
    assert column["classroom"] is True
    cells = {s["class_number"]: s["cells"][column["key"]] for s in book["students"]}
    assert cells[1]["file_url"] == "https://docs.google.com/presentation/d/copy1xx/edit"
    assert cells[2] == {"state": "missing", "auto": True}

    def ask(number, assignment=google.assignment_id):
        return room["client"].get(f"{BASE}/student-copy", params={
            "class_id": room["class_id"], "assignment_id": assignment, "student_id": room["kids"][number]})
    r = ask(2)
    assert r.status_code == 200, r.text
    assert r.json() == {"url": "https://docs.google.com/presentation/d/copy2xx/edit", "turned_in": False,
                        "returned": False, "slides_complete": False,
                        "classroom_url": "https://classroom.google.com/c/1/a/2", "status": "found", "kind": "slides"}
    assert ask(3).json()["turned_in"] is True
    assert ask(2, str(uuid.uuid4())).status_code == 404               # a sheet never graded from Classroom


def _book_cells(room, google):
    book = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}", params={"term_id": "all"}).json()
    column = next(c for c in book["columns"] if c.get("assignment_id") == google.assignment_id)
    return book, column, {s["class_number"]: s["cells"][column["key"]] for s in book["students"]}


def test_only_a_student_who_did_not_turn_it_in_is_missing(room):
    """Phase 159: Brian's gradebook marked 20 students Missing on a Classroom assignment that 17 had turned in, because
    Lulia had graded 3 copies. A student is missing there only when Classroom said they had not turned it in."""
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="CREATED"),
                                 _kid(3, "Cy Reed", _full())])
    _grade(room, "sub1")
    _, column, cells = _book_cells(room, google)
    # Before Lulia has asked Classroom who turned it in, nobody is called missing.
    assert cells[2] == {"state": "empty"} and cells[3] == {"state": "empty"}
    _detail(room)
    book, column, cells = _book_cells(room, google)
    assert cells[1]["state"] == "ready" and cells[2] == {"state": "missing", "auto": True}
    assert cells[3] == {"state": "turned_in"}
    assert column["to_grade"] == 1 and "turned_in" not in column
    assert book["summary"]["missing"] == 1
    rows = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}/missing.xlsx", params={"term_id": "all"})
    assert rows.status_code == 200
    # Ben turns it in, and Cy leaves the course: the next look at Classroom says so.
    google.students[1]["state"] = "TURNED_IN"
    del google.students[2]
    _detail(room)
    _, column, cells = _book_cells(room, google)
    assert cells[2] == {"state": "turned_in"} and cells[3] == {"state": "empty"} and column["to_grade"] == 1
    # A copy graded takes the place of "turned in".
    _grade(room, "sub2")
    _, _, cells = _book_cells(room, google)
    assert cells[2]["state"] == "ready"
    # What is kept is Lulia's own student id and a yes or no: no name, no Google id.
    kept = _sql("""SELECT column_name FROM information_schema.columns WHERE table_name = 'classroom_turn_ins'
                   ORDER BY ordinal_position""")
    assert [r[0] for r in kept] == ["assignment_id", "class_id", "student_id", "turned_in", "seen_at", "slides_ready"]


def test_looking_up_one_students_copy_records_whether_they_turned_it_in(room):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full()), _kid(2, "Ben Cole", _full(), state="CREATED")])
    _grade(room, "sub1")
    r = room["client"].get(f"{BASE}/student-copy", params={
        "class_id": room["class_id"], "assignment_id": google.assignment_id, "student_id": room["kids"][2]})
    assert r.status_code == 200 and r.json()["turned_in"] is False
    _, _, cells = _book_cells(room, google)
    assert cells[2] == {"state": "missing", "auto": True}


@pytest.mark.parametrize("kw, code", [({"points": None}, "no_points"), ({"from_lulia": False}, "not_from_lulia")])
def test_scores_need_points_and_an_assignment_sent_from_lulia(room, kw, code):
    google = _post_slides(room, [_kid(1, "Ava Stone", _full())], **kw)
    _approve(room, "sub1")
    assert _send(room).json()["detail"]["code"] == code
    assert google.patched == []


def test_new_student_slides_drafts_carry_the_points_of_their_key():
    assert sync._slides_points(_row()) == 4
    assert sync._slides_points({**_row(), "output_template_id": "slide_deck"}) is None
    assert sync._slides_points(_row(key={})) is None


@pytest.mark.parametrize(("mixed", "expected"), [(False, "25/24"), (True, "1 1/24")])
def test_new_fraction_fields_read_as_exact_answers_after_shapes_are_renamed(mixed, expected):
    prompt = "1. Find 2/3 + 3/8." + (" Write your answer as a mixed number." if mixed else "")
    row = _row({"title": "Adding fractions", "questions": [{"question_number": 1, "question_text": prompt}]}, "Math", MATH_KEY)
    values = {
        "math-step1": "24", "math-step2-left-numerator": "16", "math-step2-left-denominator": "24",
        "math-step2-right-numerator": "9", "math-step2-right-denominator": "24",
        "math-step3": "16 + 9", "math-step3-result-numerator": "25", "math-step3-result-denominator": "24",
        "math-answer-numerator": "1" if mixed else "25", "math-answer-denominator": "24",
    }
    if mixed:
        values["math-answer-whole"] = "1"

    def renamed(data, *, filled=False):
        prs = Presentation(io.BytesIO(data))
        for slide in prs.slides:
            for n, shape in enumerate(slide.shapes):
                if filled and shape.name in values:
                    shape.text_frame.text = values[shape.name]
                shape.name = f"Google Shape {n}"
        out = io.BytesIO()
        prs.save(out)
        return out.getvalue()

    given = _given(row)
    questions = sa.questions_for(row, renamed(given))
    assert len(questions) == 1 and questions[0].from_file
    read = sa.read_answers(renamed(given, filled=True), questions)
    assert read.answers == {1: expected}
    assert read.work == {1: ["24", "16/24 + 9/24", "16 + 9 = 25/24"]}
    assert read.notes == {}
    if not mixed:
        values["math-answer-whole"] = "1"
        double = sa.read_answers(renamed(given, filled=True), questions)
        assert double.answers == {1: ""} and double.notes == {1: [sa.TWO_FINAL_ANSWERS]}
        values.pop("math-answer-whole")
    values.pop("math-answer-denominator")
    partial = sa.read_answers(renamed(given, filled=True), questions)
    assert partial.answers == {1: ""} and partial.notes == {1: [sa.FRACTION_PARTIAL]}
    values.pop("math-answer-numerator")
    values["math-answer-whole"] = "1"
    whole_only = sa.read_answers(renamed(given, filled=True), questions)
    assert whole_only.answers == {1: "1"} and whole_only.notes == {}

@pytest.mark.parametrize("legacy", ["single", "steps"])
def test_old_math_copies_can_be_read_when_the_original_file_is_unavailable(legacy):
    row = _row(MATH, "Math", MATH_KEY, legacy_math=legacy)
    answers = sa.read_answers(_copy(row, {1: "3/4"}), sa.questions_for(row, None, legacy_math=legacy))
    assert answers.answers == {1: "3/4", 2: ""}
