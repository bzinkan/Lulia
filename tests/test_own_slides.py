"""A teacher's own Google Slides, graded from what students type in its boxes (Phase 143).

The deck here is made up, shaped like a real teacher's morning work: a cover with a Name box, a slide of sentences
with a box under each, a slide of "Factors of 12:" rows with a box beside each, and a slide to predict and explain.
"""
from __future__ import annotations

import io
import json
import uuid

import pytest
from fastapi.testclient import TestClient

pytest.importorskip("pptx")

from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.util import Emu, Inches  # noqa: E402

from src.lms_agents.crews import grading_crew  # noqa: E402
from src.lms_agents.tools import classroom_work as work  # noqa: E402
from src.lms_agents.tools import google_integration_sync as sync  # noqa: E402
from src.lms_agents.tools import own_slides  # noqa: E402
from src.lms_agents.tools import slide_answers as sa  # noqa: E402
from tests.test_classroom_work import BASE, FakeGoogle, no_judge, room, _kid, _sql  # noqa: E402,F401

SENTENCES = ["You kick a soccer ball across the playground.", "An apple falls off a tree.",
             "You open the refrigerator door.", "A ball rolling on the grass slows down and stops."]
ROWS = ["Factors of 12:", "Factors of 18:", "GCF:"]


def _text(slide, x, y, w, h, words):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    shape.text_frame.text = words
    return shape


def _box(slide, x, y, w, h, words=""):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0xEE, 0xF4, 0xFB)
    shape.text_frame.text = words
    return shape


def morning_work(*, placeholder="") -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    cover = prs.slides.add_slide(blank)
    _box(cover, 0.5, 0.4, 7, 3)                                   # a panel behind the title, not a box to type in
    _text(cover, 0.8, 0.6, 6, 0.8, "Morning Work · Monday 11/23")
    _text(cover, 0.8, 1.6, 6, 1.0, "Click inside each light box and type your answer.")
    _text(cover, 0.8, 5.9, 1.3, 0.6, "Name:")
    _box(cover, 2.2, 5.9, 5, 0.6)
    forces = prs.slides.add_slide(blank)
    _text(forces, 0.4, 0.3, 0.5, 0.6, "1")
    _text(forces, 1.0, 0.3, 10, 0.6, "Part A · Force Detective (5.PS.1)")
    _text(forces, 1.0, 0.9, 11, 0.6, "Type push, pull, gravity, or friction for each one.")
    for i, sentence in enumerate(SENTENCES):
        _text(forces, 1.0, 1.7 + i * 1.4, 11, 0.5, sentence)
        _box(forces, 1.0, 2.25 + i * 1.4, 11, 0.6, placeholder)
    gcf = prs.slides.add_slide(blank)
    _text(gcf, 0.4, 0.3, 0.5, 0.6, "2")
    _text(gcf, 1.0, 0.3, 10, 0.6, "Part B · Greatest Common Factor (GCF)")
    _text(gcf, 1.0, 1.1, 11, 0.6, "Find the GCF of 12 and 18.")
    for i, label in enumerate(ROWS):
        _text(gcf, 1.0, 2.3 + i * 1.2, 3, 0.6, label)
        _box(gcf, 4.2, 2.3 + i * 1.2, 8, 0.6, placeholder)
    predict = prs.slides.add_slide(blank)
    _text(predict, 0.4, 0.3, 0.5, 0.6, "3")
    _text(predict, 1.0, 0.3, 11, 1.0, "You drop a basketball and a tennis ball at the same time. Which lands first? Explain.")
    _text(predict, 1.0, 2.0, 4, 0.5, "My prediction:")
    _box(predict, 1.0, 2.6, 11, 0.7, placeholder)
    _text(predict, 1.0, 3.6, 4, 0.5, "Explain:")
    _box(predict, 1.0, 4.2, 11, 1.4, placeholder)
    done = prs.slides.add_slide(blank)
    _text(done, 1, 2, 11, 1, "All done? Check that every box has an answer, then click Turn in.")
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


GIVEN = morning_work()

# Phase 148, shaped like a real reading morning work: a story on a slide of its own (longer than the 600 characters a
# line used to keep), then questions whose number sits on a coloured badge of the same size.
STORY = " ".join(["Every morning, Maya walked past the empty lot on Elm Street, full of bricks and weeds."] * 10)


def reading_work() -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    cover = prs.slides.add_slide(blank)
    _text(cover, 0.8, 0.6, 11, 0.8, "Morning Work · Friday 11/19")
    _text(cover, 0.8, 1.6, 11, 1.5, "Click inside each light box and type your answer. Read the story first.")
    _box(cover, 0.8, 5.0, 1.3, 0.8)                                # a light box under the directions: no one answers there
    story = prs.slides.add_slide(blank)
    _text(story, 0.5, 0.3, 12, 0.6, "Read the story. You can come back to this slide anytime.")
    _text(story, 0.5, 1.0, 12, 0.6, "Maya's Garden on Elm Street")
    _text(story, 0.5, 1.8, 12, 5.2, STORY)
    question = prs.slides.add_slide(blank)
    _box(question, 0.6, 0.4, 0.9, 0.9)                             # the badge behind the question's number
    _text(question, 0.6, 0.4, 0.9, 0.9, "1")
    _text(question, 1.7, 0.4, 9, 0.9, "Reading · Details (RL.5.1)")
    _text(question, 0.6, 1.8, 12, 1.2, "Why did Maya almost quit? Use a detail from the story.")
    _text(question, 0.6, 3.3, 12, 0.45, "Answer:")
    _box(question, 0.6, 3.9, 12, 1.7)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def _layout(data=GIVEN):
    return own_slides.find_boxes(sa.read_deck(data))


def _boxes_of(prs, slide):
    return sorted((s for s in prs.slides[slide].shapes if s.shape_type == 1 and s.width < Inches(12) and s.height < Inches(2.9)),
                  key=lambda s: (s.top, s.left))


def student_copy(answers: dict[int, str], *, name="Ava Stone", change=None, data=GIVEN) -> bytes:
    """A student's copy: boxes numbered as Lulia numbers them, typed over, then ``change(presentation)``."""
    prs = Presentation(io.BytesIO(data))
    _boxes_of(prs, 0)[0].text_frame.text = name
    by_number = {}
    number = 0
    for slide in (1, 2, 3):
        for shape in _boxes_of(prs, slide):
            number += 1
            by_number[number] = shape
    for n, words in answers.items():
        by_number[n].text_frame.text = words
    if change:
        change(prs)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


FULL = {1: "push", 2: "gravity", 3: "pull", 4: "friction", 5: "1, 2, 3, 4, 6, 12", 6: "1, 2, 3, 6, 9, 18", 7: "6",
        8: "They land at the same time", 9: "Gravity pulls on both the same, so they fall together."}


# ---------------------------------------------------------------------------
# Finding the boxes
# ---------------------------------------------------------------------------
def test_every_answer_box_is_found_with_the_line_it_answers():
    layout = _layout()
    assert [b["number"] for b in layout["boxes"]] == list(range(1, 10))
    assert [b["label"] for b in layout["boxes"]] == SENTENCES + ROWS + ["My prediction:", "Explain:"]
    assert [b["slide"] for b in layout["boxes"]] == [1] * 4 + [2] * 3 + [3] * 2
    # The Name box and the panel behind the title are never answers.
    assert not any(b["slide"] == 0 for b in layout["boxes"])
    assert "Find the GCF of 12 and 18." in own_slides.question_text(layout, layout["boxes"][6])


def test_a_box_with_a_type_here_line_is_still_a_box():
    layout = _layout(morning_work(placeholder="Type here"))
    assert len(layout["boxes"]) == 9 and layout["boxes"][0]["prompt"] == "Type here"
    read = own_slides.read_copy(student_copy({1: "push"}, data=morning_work(placeholder="Type here")), layout)
    assert read.answers[1] == "push" and read.answers[2] == "" and read.notes[2] == [own_slides.NOTHING]


# ---------------------------------------------------------------------------
# Reading a copy
# ---------------------------------------------------------------------------
def test_each_box_is_read_and_the_name_never_is():
    read = own_slides.read_copy(student_copy(FULL), _layout())
    assert read.answers == FULL and read.notes == {} and read.found == 3
    assert "Ava" not in repr(read)


def test_only_graded_boxes_are_read():
    read = own_slides.read_copy(student_copy(FULL), _layout(), {7, 8})
    assert read.answers == {7: "6", 8: "They land at the same time"}


def test_an_empty_box_is_flagged():
    read = own_slides.read_copy(student_copy({1: "push"}), _layout())
    assert read.answers[2] == "" and read.notes[2] == [own_slides.NOTHING]


def test_an_answer_typed_after_its_label_goes_to_that_box():
    def after_label(prs):
        line = next(s for s in prs.slides[2].shapes if s.has_text_frame and s.text_frame.text == "GCF:")
        line.text_frame.text = "GCF: 6"
    read = own_slides.read_copy(student_copy({5: "1, 2, 3, 4, 6, 12"}, change=after_label), _layout())
    assert read.answers[7] == "6" and read.notes[7] == [own_slides.OUTSIDE]
    assert read.answers[6] == "" and read.notes[6] == [own_slides.NOTHING]


def test_a_box_of_the_students_own_goes_to_the_nearest_box():
    def own_box(prs):
        _text(prs.slides[3], 1.2, 2.7, 4, 0.4, "the same time")      # on top of the prediction box, not in it
    read = own_slides.read_copy(student_copy({9: "gravity"}, change=own_box), _layout())
    assert read.answers[8] == "the same time" and read.notes[8] == [own_slides.OUTSIDE]


def test_more_typing_beside_an_answer_is_flagged():
    def extra(prs):
        _text(prs.slides[3], 1.2, 3.0, 4, 0.3, "or maybe the basketball")
    read = own_slides.read_copy(student_copy(FULL, change=extra), _layout())
    assert read.answers[8] == FULL[8] and read.notes[8] == [own_slides.MORE_TYPING]


def test_a_picture_for_an_answer_is_left_for_the_teacher():
    from PIL import Image

    png = io.BytesIO()
    Image.new("RGB", (30, 30), "blue").save(png, "PNG")

    def picture(prs):
        prs.slides[3].shapes.add_picture(io.BytesIO(png.getvalue()), Inches(2), Inches(4.4))
    read = own_slides.read_copy(student_copy({8: "same time"}, change=picture), _layout())
    assert read.answers[9] == "" and read.notes[9] == [own_slides.PICTURE_ONLY]


def test_moved_and_deleted_slides():
    def move(prs):
        ids = prs.slides._sldIdLst
        slides = list(ids)
        ids.remove(slides[1])
        ids.append(slides[1])                    # the force slide now comes last
    read = own_slides.read_copy(student_copy(FULL, change=move), _layout())
    assert read.answers == FULL and read.notes == {}

    def drop(prs):
        ids = prs.slides._sldIdLst
        ids.remove(list(ids)[2])
    read = own_slides.read_copy(student_copy(FULL, change=drop), _layout())
    assert read.answers[5] == "" and read.notes[5] == [own_slides.NO_SLIDE] and read.answers[8] == FULL[8]


def test_google_renaming_and_resizing_shapes_changes_nothing():
    def googled(prs):
        for n, slide in enumerate(prs.slides):
            for m, shape in enumerate(slide.shapes):
                shape.name = f"Google Shape;{n * 40 + m};p{n}"
                shape.left, shape.top = Emu(int(shape.left * 0.75) + 2000), Emu(int(shape.top * 0.75) - 1500)
                shape.width, shape.height = Emu(int(shape.width * 0.75)), Emu(int(shape.height * 0.75) + 3000)
        prs.slide_width, prs.slide_height = Emu(int(prs.slide_width * 0.75)), Emu(int(prs.slide_height * 0.75))
    given = Presentation(io.BytesIO(GIVEN))
    googled(given)
    buffer = io.BytesIO()
    given.save(buffer)
    layout = _layout(buffer.getvalue())
    assert len(layout["boxes"]) == 9
    read = own_slides.read_copy(student_copy(FULL, data=buffer.getvalue()), layout)
    assert read.answers == FULL and read.notes == {}


def test_another_file_is_not_read_as_these_slides():
    other = Presentation()
    other.slides.add_slide(other.slide_layouts[6]).shapes.add_textbox(0, 0, Inches(3), Inches(1)).text_frame.text = "My story"
    out = io.BytesIO()
    other.save(out)
    with pytest.raises(sa.UnreadableSlides):
        own_slides.read_copy(out.getvalue(), _layout())


# ---------------------------------------------------------------------------
# The draft key
# ---------------------------------------------------------------------------
class FakeClient:
    def __init__(self, reply):
        self.reply, self.asked = reply, []
        self.messages = self

    def create(self, **kw):
        self.asked.append(kw)

        class Block:
            type, text = "text", self.reply

        class Response:
            content = [Block()]
        return Response()


def test_the_draft_key_hides_names_and_keeps_only_real_boxes():
    from src.lms_agents.tools.roster_privacy import Roster

    roster = Roster([{"student_id": "s1", "class_id": "c1", "class_name": "5th", "class_number": 4, "display_name": "Ava Stone"}])
    layout = _layout()
    layout["slides"][1]["lines"][2]["text"] = "Ava Stone kicks a soccer ball."
    reply = ('{"answers": [{"n": 1, "answer": "push", "kind": "exact"}, {"n": 9, "answer": "STUDENT_1_4 is right: '
             'gravity pulls both the same", "kind": "open", "alternatives": ["same time"]}, {"n": 77, "answer": "x"}]}')
    client = FakeClient(reply)
    drafted = own_slides.draft_key(layout, roster=roster, client=client)
    sent = client.asked[0]["messages"][0]["content"]
    assert "Ava" not in sent and "Stone" not in sent and "STUDENT_1_4" in sent
    assert set(drafted) == {1, 9}
    assert drafted[9]["kind"] == "open" and drafted[9]["answer"].startswith("Ava Stone is right")
    assert own_slides.draft_key(layout, client=FakeClient("not json")) == {}


def test_a_number_badge_is_not_a_box_and_a_story_is_kept_whole():
    layout = _layout(reading_work())
    assert [b["slide"] for b in layout["boxes"]] == [0, 2]
    assert layout["boxes"][1]["label"] == "Answer:"
    assert any(line["text"] == STORY for line in layout["slides"][1]["lines"]) and len(STORY) > 600


def test_the_draft_key_reads_the_story_slide_and_leaves_out_boxes_no_one_answers():
    layout = _layout(reading_work())
    client = FakeClient('{"answers": [{"n": 1, "answer": "", "not_an_answer": true}, '
                        '{"n": 2, "answer": "Her arms ached and the lot still looked messy.", "kind": "open"}]}')
    drafted = own_slides.draft_key(layout, client=client)
    sent = json.loads(client.asked[0]["messages"][0]["content"])
    story = next(s for s in sent["slides"] if s["slide"] == 2)
    assert story["boxes"] == [] and STORY in story["words"]
    first, second = own_slides._item(drafted[1]), own_slides._item(drafted[2])
    assert (first["graded"], first["answer"], first["why_off"]) == (False, "", own_slides.NOT_AN_ANSWER)
    assert second["graded"] and second["kind"] == "open" and "why_off" not in second


def test_the_key_keeps_only_graded_boxes():
    layout = _layout()
    items = {n: {"answer": "x", "points": 1, "graded": n != 5} for n in range(1, 10)}
    items[9].update(kind="open", points=2)
    questions, key = own_slides.key_columns(layout, items)
    assert [q["question_number"] for q in questions] == [1, 2, 3, 4, 6, 7, 8, 9]
    last = key["answer_key"][-1]
    assert last["points"] == 2 and last["scoring_notes"] == own_slides.OPEN_NOTES


# ---------------------------------------------------------------------------
# On Grade from Classroom, with a stand-in Google
# ---------------------------------------------------------------------------
class OwnGoogle(FakeGoogle):
    """The teacher's own slides, posted with a copy for each student. Lulia may not open the file until it is chosen."""

    def __init__(self, students, **kw):
        super().__init__(None, students, material=f"own{uuid.uuid4().hex[:10]}", from_lulia=False, **kw)
        self.open.discard(self.material)
        self.given = GIVEN

    def coursework(self):
        out = super().coursework()
        out["title"] = "Morning Work 11/23 – Forces Fun"
        out["materials"][0]["driveFile"]["driveFile"].update(
            title="[Template] Morning Work 11/23", alternateLink=f"https://docs.google.com/presentation/d/{self.material}/edit")
        return out

    async def request(self, method, url, params=None, timeout=None):
        file_id = url.split("/files/")[1].split("/")[0]
        self.exported.append(file_id)
        student = next((s for s in self.students if s.get("file") == file_id), None)

        class Response:
            content = self.given if student is None else student["data"]
        return Response


KEY = {1: "push", 2: "gravity", 3: "pull", 4: "friction", 5: "1, 2, 3, 4, 6, 12", 6: "1, 2, 3, 6, 9, 18", 7: "6",
       8: "at the same time", 9: "gravity pulls on both the same"}


def _own(room, students, monkeypatch, **kw):
    google = OwnGoogle(students, **kw)

    async def api_for(_teacher, provider, **options):
        return google

    monkeypatch.setattr(work, "api_for", api_for)
    monkeypatch.setattr(own_slides, "draft_key", lambda layout, **k: {
        n: {"answer": a, "kind": "open" if n == 9 else "exact", "alternatives": [], "unsure": None} for n, a in KEY.items()})
    return google


def _own_url(room):
    return f"{BASE}/{room['course']}/work1/own"


def _set_up(room, google, *, points=None):
    google.open.add(google.material)
    started = room["client"].post(_own_url(room), json={"class_id": room["class_id"]})
    assert started.status_code == 200, started.text
    boxes = [{**box, "points": (points or {}).get(box["number"], 1)}
             for slide in started.json()["setup"]["slides"] for box in slide["boxes"]]
    saved = room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes})
    assert saved.status_code == 200, saved.text
    return saved.json()


def _grade(room, sub):
    return room["client"].post(f"{BASE}/{room['course']}/work1/papers/{sub}/grade", json={"class_id": room["class_id"]})


def _listed(room):
    r = room["client"].get(BASE, params={"class_id": room["class_id"]})
    assert r.status_code == 200, r.text
    return r.json()["work"]


def test_the_teachers_own_slides_are_listed_and_wait_for_a_setup(room, monkeypatch):
    google = _own(room, [_kid(1, "Ava Stone", student_copy(FULL))], monkeypatch)
    [item] = _listed(room)
    assert (item["own"], item["setup"], item["assignment_id"], item["turned_in"]) == (True, "needed", None, 1)
    assert item["file_id"] == google.material
    detail = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]})
    assert detail.status_code == 409 and detail.json()["detail"]["code"] == "setup_needed"
    assert _grade(room, "sub1").json()["detail"]["code"] == "setup_needed"


def test_a_shared_file_or_a_doc_is_not_listed(room, monkeypatch):
    google = _own(room, [], monkeypatch, share="VIEW")
    assert _listed(room) == []
    google.share = "STUDENT_COPY"
    google.coursework = lambda: {**OwnGoogle.coursework(google), "materials": [{"driveFile": {"driveFile": {
        "id": google.material, "alternateLink": f"https://docs.google.com/document/d/{google.material}/edit"},
        "shareMode": "STUDENT_COPY"}}]}
    assert _listed(room) == []


def test_lulia_opens_the_slides_only_once_they_are_chosen(room, monkeypatch):
    google = _own(room, [], monkeypatch)
    setup = room["client"].get(_own_url(room), params={"class_id": room["class_id"]}).json()
    assert setup["opened"] is False and setup["setup"] is None and setup["file"]["id"] == google.material
    refused = room["client"].post(_own_url(room), json={"class_id": room["class_id"]})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "needs_file"
    assert google.exported == []
    google.open.add(google.material)
    made = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()
    assert made["opened"] and not made["setup"]["checked"] and made["setup"]["boxes"] == 9
    assert [b["label"] for s in made["setup"]["slides"] for b in s["boxes"]][-2:] == ["My prediction:", "Explain:"]
    assert made["setup"]["slides"][0]["boxes"][0]["answer"] == "push"
    # Asking again makes no second setup.
    again = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()
    assert again["setup"]["assignment_id"] == made["setup"]["assignment_id"]
    rows = _sql("SELECT status, output_template_id FROM assignments WHERE teacher_id=%s AND output_template_id='own_slides'",
                room["teacher"]["teacher_id"])
    assert rows == [("classroom", "own_slides")]
    assert (_listed(room)[0]["setup"], _listed(room)[0]["file_id"]) == ("key", None)


def test_the_slides_can_be_read_again_until_the_key_is_saved(room, monkeypatch):
    # Phase 148: a setup drafted before a fix, or before the teacher changed the slides, is read again in place.
    google = _own(room, [], monkeypatch)
    google.open.add(google.material)
    first = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()
    assert first["setup"]["boxes"] == 9
    google.given = reading_work()
    monkeypatch.setattr(own_slides, "draft_key", lambda layout, **k: {
        1: {"answer": "", "not_an_answer": True}, 2: {"answer": "Her arms ached and the lot still looked messy.", "kind": "open"}})
    again = room["client"].post(_own_url(room), json={"class_id": room["class_id"], "again": True})
    assert again.status_code == 200, again.text
    setup = again.json()["setup"]
    assert setup["boxes"] == 2 and setup["assignment_id"] == first["setup"]["assignment_id"] and not setup["checked"]
    boxes = [b for s in setup["slides"] for b in s["boxes"]]
    assert (boxes[0]["graded"], boxes[0]["why_off"]) == (False, own_slides.NOT_AN_ANSWER)
    assert boxes[1]["graded"] and boxes[1]["answer"].startswith("Her arms ached")
    rows = _sql("SELECT COUNT(*) FROM assignments WHERE teacher_id=%s AND output_template_id='own_slides'",
                room["teacher"]["teacher_id"])
    assert rows == [(1,)]
    saved = room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes})
    assert saved.status_code == 200, saved.text
    refused = room["client"].post(_own_url(room), json={"class_id": room["class_id"], "again": True})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "key_saved"


def test_the_chooser_is_asked_only_for_files_lulia_cannot_open(room, monkeypatch):
    # Phase 147: Google's chooser lists only files Lulia cannot open yet, so the page asks which it can already.
    google = _own(room, [], monkeypatch)
    chosen_before = "chosenBefore1119"
    google.open.add(chosen_before)
    asked = room["client"].post(f"{BASE}/opened", json={"file_ids": [google.material, chosen_before, chosen_before]})
    assert asked.status_code == 200, asked.text
    assert asked.json() == {"opened": [chosen_before]}
    google.open.add(google.material)
    both = room["client"].post(f"{BASE}/opened", json={"file_ids": [google.material, chosen_before]}).json()
    assert both["opened"] == [google.material, chosen_before]
    assert google.exported == []
    assert room["client"].post(f"{BASE}/opened", json={"file_ids": ["../files"]}).status_code == 422
    assert room["client"].post(f"{BASE}/opened", json={"file_ids": []}).status_code == 422


def test_the_key_must_answer_every_graded_box(room, monkeypatch):
    google = _own(room, [], monkeypatch)
    google.open.add(google.material)
    started = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()
    boxes = [{**b, "answer": "" if b["number"] == 3 else b["answer"]} for s in started["setup"]["slides"] for b in s["boxes"]]
    r = room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes})
    assert r.status_code == 422 and "box 3" in r.json()["detail"]["message"]
    boxes[2]["graded"] = False
    assert room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes}).status_code == 200
    assert _listed(room)[0]["setup"] is None


def test_a_set_up_copy_is_graded_box_by_box(room, monkeypatch, no_judge):
    from tests.test_classroom_work import _review
    google = _own(room, [_kid(1, "Ava Stone", student_copy({**FULL, 3: "push", 7: "6"}))], monkeypatch)
    _set_up(room, google, points={9: 2})
    detail = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]}).json()
    assert detail["own"] is True and detail["from_lulia"] is False and detail["papers"][0]["status"] == "ready"
    done = _grade(room, "sub1")
    assert done.status_code == 200, done.text
    paper = done.json()["paper"]
    # The same words and the numbers are marked by rule. A different word ("push" for "pull", box 3) and the sentences in
    # 8 and 9 go to the judge, which here is a stand-in that gives nothing.
    assert paper["possible"] == 10 and paper["earned"] == 6
    assert [item["n"] for item in no_judge[0][0]] == [3, 8, 9]
    review = _review(room, paper["submission_id"])
    assert review["submission_method"] == "classroom_slides" and review["student_id"] == room["kids"][1]
    typed = {g["question_number"]: g["student_response"] for g in review["grades"]}
    assert typed[3] == "push" and typed[7] == "6" and typed[9] == FULL[9]
    assert "Ava" not in str(typed)
    assert "Find the GCF" in review["grades"][6]["question_text"]
    # The judge saw the sentences, never the name typed on the cover.
    for items, _ in no_judge:
        assert "Ava" not in str(items)


def test_a_changed_key_grades_the_copy_again(room, monkeypatch):
    google = _own(room, [_kid(1, "Ava Stone", student_copy(FULL))], monkeypatch)
    view = _set_up(room, google)
    first = _grade(room, "sub1").json()["paper"]
    assert room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]}).json()["papers"][0]["status"] == "graded"
    boxes = [{**b, "answer": "5" if b["number"] == 7 else b["answer"]} for s in view["slides"] for b in s["boxes"]]
    assert room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes}).status_code == 200
    row = room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]}).json()["papers"][0]
    assert row["status"] == "key_changed"
    again = _grade(room, "sub1").json()
    assert again["status"] == "graded" and again["paper"]["submission_id"] != first["submission_id"]
    assert again["paper"]["earned"] == first["earned"] - 1
    # Saving the same key again does not leave the copy waiting.
    assert room["client"].put(_own_url(room), json={"class_id": room["class_id"], "boxes": boxes}).status_code == 200
    assert _grade(room, "sub1").json()["status"] == "unchanged"
    assert room["client"].get(f"{BASE}/{room['course']}/work1", params={"class_id": room["class_id"]}).json()["papers"][0]["status"] == "graded"


def test_another_teacher_and_another_class_see_nothing(room, monkeypatch):
    from tests.test_scan_batches import _auth, _new_class, _register
    google = _own(room, [_kid(1, "Ava Stone", student_copy(FULL))], monkeypatch)
    _set_up(room, google)
    stranger = TestClient(room["app"], headers=_auth(_register("own-slides-b")))
    assert stranger.get(_own_url(room), params={"class_id": room["class_id"]}).status_code == 404
    other = _new_class(room["teacher"])
    _sql("""INSERT INTO google_integration_sources (id,teacher_id,provider,class_id,external_id,name,url)
            VALUES (gen_random_uuid(),%s,'classroom',%s,%s,'Homeroom','https://classroom.google.com/c/1')""",
         room["teacher"]["teacher_id"], other, room["course"])
    # Set up in one class, a homeroom course shows it there only.
    assert room["client"].get(BASE, params={"class_id": other}).json()["work"] == []


def test_the_setup_is_never_a_finished_sheet_but_its_papers_reach_the_gradebook(room, monkeypatch):
    google = _own(room, [_kid(1, "Ava Stone", student_copy(FULL))], monkeypatch)
    view = _set_up(room, google)
    sid = _grade(room, "sub1").json()["paper"]["submission_id"]
    materials = room["client"].get(f"/api/v1/class-folders/{room['class_id']}/materials").json()
    assert view["assignment_id"] not in str(materials)
    approve = room["client"].post(f"/api/v1/submissions/{sid}/approve")
    if approve.status_code == 200:
        book = room["client"].get(f"/api/v1/gradebook/classes/{room['class_id']}").json()
        assert any(c.get("assignment_id") == view["assignment_id"] for c in book["columns"])


# ---------------------------------------------------------------------------
# Slides built from tables (Phase 155)
# ---------------------------------------------------------------------------
# Shaped like a real teacher's lesson slides: every place to type is a yellow table cell, beside its row's words and
# under its column's heading, on a 10 x 5.625 inch Google slide.
WORDS = ["Tissue", "Organ", "Organ system", "Structure", "Function"]
GILLS = ["1. What job do gills and lungs both do?", "2. Why does a fish need gills instead of lungs?",
         "3. Which body system do both belong to?"]
EVIDENCE = "Evidence: Name an organ and describe its structure."
REASONING = "Reasoning: Explain how that structure helps it do its job."


def _table(slide, x, y, rows, widths, height=0.45):
    shape = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)),
                                   Inches(height * len(rows)))
    table = shape.table
    for c, width in enumerate(widths):
        table.columns[c].width = Inches(width)
    for r, row in enumerate(rows):
        table.rows[r].height = Inches(height)
        for c, words in enumerate(row):
            table.cell(r, c).text = words
    return shape


def body_systems() -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
    blank = prs.slide_layouts[6]
    cover = prs.slides.add_slide(blank)
    _text(cover, 0.6, 0.8, 8, 0.8, "Animal Body Systems")
    _text(cover, 0.6, 1.6, 8, 0.5, "Lesson 3  |  6.LS.4  |  How structure fits function")
    _table(cover, 0.6, 3.6, [["Name:", ""], ["Date:", ""]], [1.0, 3.0], 0.4)
    levels = prs.slides.add_slide(blank)
    _text(levels, 0.5, 0.3, 9, 0.5, "Bodies are built in levels, from small to large")
    _text(levels, 0.5, 0.8, 9, 0.4, "Fill in the three missing levels. Word bank: organ  •  organ system  •  tissue")
    _table(levels, 0.5, 1.3, [[f"Level {n}" for n in range(1, 6)], ["Cells", "", "", "", "Organism"]], [1.8] * 5)
    _text(levels, 0.5, 2.4, 9, 0.4, "Give an example of each level from YOUR body (example: Level 1 = muscle cells).")
    _table(levels, 0.5, 2.9, [["Tissue example", ""], ["Organ example", ""], ["Organ system example", ""]], [2.5, 6.5])
    vocab = prs.slides.add_slide(blank)
    _text(vocab, 0.5, 0.3, 9, 0.5, "Key vocabulary")
    _text(vocab, 0.5, 0.75, 9, 0.4, "Write each definition in your own words, then give an animal example.")
    _table(vocab, 0.5, 1.2, [["Word", "Definition (your own words)", "Animal example"]] + [[w, "", ""] for w in WORDS],
           [1.8, 4.2, 3.0])
    jobs = prs.slides.add_slide(blank)
    _text(jobs, 0.5, 0.3, 9, 0.5, "Each organ system has a main job")
    _text(jobs, 0.5, 0.75, 9, 0.4, "Fill in the yellow boxes. Some are done for you.")
    _table(jobs, 0.5, 1.2, [["Organ system", "Main organs", "Main job"],
                            ["Digestive", "Mouth, stomach, intestines", ""],
                            ["Respiratory", "", "Takes in oxygen and removes carbon dioxide"],
                            ["Circulatory", "Heart, blood vessels, blood", ""],
                            ["Nervous", "", "Sends and receives signals to control the body"],
                            ["Muscular", "Muscles", ""],
                            ["Skeletal", "", "Supports the body and protects organs"]], [2.0, 3.0, 4.0])
    gills = prs.slides.add_slide(blank)
    _text(gills, 0.5, 0.3, 9, 0.5, "Gills and lungs do the same job in different ways")
    _table(gills, 0.5, 0.9, [["Fish: gills", "Humans: lungs"],
                             ["Thin, feathery folds. Water flows over them.", "Spongy organs full of tiny air sacs."]],
           [4.5, 4.5], 0.6)
    _table(gills, 0.5, 2.3, [[q] if i % 2 == 0 else [""] for i, q in enumerate(x for q in GILLS for x in (q, ""))],
           [9.0], 0.5)
    ticket = prs.slides.add_slide(blank)
    _text(ticket, 0.5, 0.3, 9, 0.6, "Exit ticket: structure and function")
    _text(ticket, 0.5, 0.9, 9, 0.4, "Use one example from this lesson to support the claim.")
    _box(ticket, 0.5, 1.4, 9, 0.6, "Claim: An organ’s structure (shape) is related to its function (job).")
    _table(ticket, 0.5, 2.3, [[EVIDENCE, ""], [REASONING, ""]], [3.0, 6.0], 1.2)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


TABLES = body_systems()
TABLE_LABELS = (["Date:"] + [f"Cells — Level {n}" for n in (2, 3, 4)] + ["Tissue example", "Organ example", "Organ system example"]
                + [f"{w} — {h}" for w in WORDS for h in ("Definition (your own words)", "Animal example")]
                + ["Digestive — Main job", "Respiratory — Main organs", "Circulatory — Main job", "Nervous — Main organs",
                   "Muscular — Main job", "Skeletal — Main organs"] + GILLS + [EVIDENCE, REASONING])


def table_copy(answers: dict[int, str], layout: dict, *, data=TABLES, name="Ava Stone", change=None) -> bytes:
    """A student's copy of the table slides: each numbered box's cell typed in, then ``change(presentation)``."""
    prs = Presentation(io.BytesIO(data))
    cover = next(s for s in prs.slides[0].shapes if s.has_table)
    cover.table.cell(0, 1).text = name
    for box in layout["boxes"]:
        if box["number"] in answers:
            table, r, c = sa.cell_place(box["name"])
            shape = next(s for s in prs.slides[box["slide"]].shapes if s.name == table)
            shape.table.cell(r, c).text = answers[box["number"]]
    if change:
        change(prs)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def test_every_empty_table_cell_is_a_box_with_its_row_and_heading():
    layout = _layout(TABLES)
    assert [b["label"] for b in layout["boxes"]] == TABLE_LABELS
    assert [b["slide"] for b in layout["boxes"]].count(0) == 1          # Date; the Name cell is never read
    assert all(sa.cell_place(b["name"]) for b in layout["boxes"])
    # The key draft and the judge see the slide's directions with each cell's question, not the whole grid again.
    vocab = next(b for b in layout["boxes"] if b["label"] == "Organ — Animal example")
    shown = own_slides.question_text(layout, vocab)
    assert shown.startswith("Organ — Animal example (") and "Write each definition" in shown and "Tissue" not in shown
    jobs = next(b for b in layout["boxes"] if b["label"] == "Respiratory — Main organs")
    assert "Mouth, stomach, intestines" in own_slides.question_text(layout, jobs)


def test_filled_cells_are_words_not_boxes():
    layout = _layout(TABLES)
    words = [line["text"] for line in layout["slides"][3]["lines"]]
    assert "Mouth, stomach, intestines" in words and "Takes in oxygen and removes carbon dioxide" in words
    assert len([b for b in layout["boxes"] if b["slide"] == 3]) == 6


def test_each_cell_is_read_from_a_students_copy_and_the_name_never_is():
    layout = _layout(TABLES)
    typed = {b["number"]: f"answer {b['number']}" for b in layout["boxes"] if b["number"] % 3}
    read = own_slides.read_copy(table_copy(typed, layout), layout)
    assert {n: a for n, a in read.answers.items() if a} == typed
    assert all(read.notes[n] == [own_slides.NOTHING] for n in read.answers if n not in typed)
    assert "Ava" not in repr(read)


def test_a_cell_is_found_when_the_rows_above_it_grew():
    # Google makes a row taller when a student types a long answer, which moves every row under it down.
    layout = _layout(TABLES)
    vocab = [b for b in layout["boxes"] if b["slide"] == 2]
    typed = {b["number"]: "a group of cells that work together to do one job " * 3 for b in vocab}

    def grow(prs):
        table = next(s for s in prs.slides[2].shapes if s.has_table)
        for row in list(table.table.rows)[1:]:
            row.height = Inches(0.85)
        table.height = Inches(0.45 + 5 * 0.85)
    read = own_slides.read_copy(table_copy(typed, layout, change=grow), layout)
    assert all(read.answers[n] == typed[n].strip() for n in typed) and not any(read.notes.get(n) for n in typed)


def test_a_renamed_table_is_still_read_cell_by_cell():
    layout = _layout(TABLES)
    typed = {b["number"]: "x" + str(b["number"]) for b in layout["boxes"]}

    def googled(prs):
        for n, slide in enumerate(prs.slides):
            for m, shape in enumerate(slide.shapes):
                shape.name = f"Google Shape;{n * 40 + m};p{n}"
    read = own_slides.read_copy(table_copy(typed, layout, change=googled), layout)
    assert read.answers == typed and read.notes == {}


def test_a_merged_cell_is_read_once_across_its_columns():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
    for _ in range(2):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
    _text(slide, 0.5, 0.3, 9, 0.5, "Explain the claim")
    shape = _table(slide, 0.5, 1.0, [["Claim: an organ's shape fits its job.", ""], ["My words:", ""]], [3.0, 6.0], 0.8)
    shape.table.cell(0, 0).merge(shape.table.cell(0, 1))
    out = io.BytesIO()
    prs.save(out)
    cells = [s for s in sa.read_deck(out.getvalue())[1] if sa.cell_place(s.name)]
    assert len(cells) == 3 and cells[0].text == "Claim: an organ's shape fits its job." and abs(cells[0].w - 0.9) < 0.001
    [box] = _layout(out.getvalue())["boxes"]
    assert box["label"] == "My words: — Claim: an organ's shape fits its job."


# On Grade from Classroom: the teacher typed the answers into the file after the class got its copies, so the file
# Lulia is given is full. Drive still keeps the version from before.
REVISIONS = [{"id": "1", "modifiedTime": "2026-12-01T09:21:20.211Z"}, {"id": "3", "modifiedTime": "2026-12-01T09:41:46.205Z"},
             {"id": "1078", "modifiedTime": "2026-12-02T20:46:07.919Z"}]


class TableGoogle(OwnGoogle):
    """Drive with the file's versions: ``versions`` is what each version's export link hands over (a file, or a
    SyncError)."""

    def __init__(self, students, *, modified="2026-12-02T20:46:07.963Z", link=None, **kw):
        super().__init__(students, **kw)
        layout = _layout(TABLES)
        self.given = table_copy({b["number"]: "filled in" for b in layout["boxes"]}, layout, name="")
        self.modified, self.fetched, self.listed, self.asked = modified, [], 0, []
        self.versions = {"1": TABLES, "3": TABLES}
        self.link = link

    def link_for(self, revision):
        return self.link or (f"https://docs.google.com/feeds/download/presentations/Export?id={self.material}"
                             f"&revision={revision}&exportFormat=pptx")

    async def pages(self, url, key, params):
        if key == "revisions":
            assert url.endswith(f"/files/{self.material}/revisions")
            self.listed += 1
            return REVISIONS
        return await super().pages(url, key, params)

    async def json(self, method, url, params=None, json=None):
        if url.endswith(f"/files/{self.material}") and self.material in self.open:
            return {"id": self.material, "mimeType": work.SLIDES, "modifiedTime": self.modified}
        if "/revisions/" in url:
            revision = url.rsplit("/", 1)[1]
            assert url.endswith(f"/files/{self.material}/revisions/{revision}") and params == {"fields": "exportLinks"}
            self.asked.append(revision)
            return {"exportLinks": {work.PPTX: self.link_for(revision), "application/pdf": "https://docs.google.com/x"}}
        return await super().json(method, url, params=params, json=json)

    async def google_file(self, url, *, timeout=None):
        if not sync.google_file_host(url):
            raise sync.SyncError("not_google", "Lulia downloads this only from Google.", 502)
        self.fetched.append(url)
        handed = self.versions[url.split("revision=")[1].split("&")[0]]
        if isinstance(handed, Exception):
            raise handed
        return handed


def _tables(room, monkeypatch, **kw):
    google = TableGoogle([], **kw)

    async def api_for(_teacher, provider, **options):
        return google

    monkeypatch.setattr(work, "api_for", api_for)
    monkeypatch.setattr(own_slides, "draft_key", lambda layout, **k: {})
    google.open.add(google.material)
    return google


def test_slides_filled_in_after_they_were_assigned_are_read_as_the_class_got_them(room, monkeypatch):
    google = _tables(room, monkeypatch)
    made = room["client"].post(_own_url(room), json={"class_id": room["class_id"]})
    assert made.status_code == 200, made.text
    setup = made.json()["setup"]
    assert setup["boxes"] == len(TABLE_LABELS) and setup["as_assigned"] == "2026-12-01T09:41:46Z"
    assert [b["label"] for s in setup["slides"] for b in s["boxes"]] == TABLE_LABELS and not setup["changed_after"]
    # The version saved last before the assignment was posted (10:00), and no other once it has the boxes.
    assert google.asked == ["3"] and google.fetched == [google.link_for("3")]


def test_slides_unchanged_since_they_were_assigned_are_read_as_they_are(room, monkeypatch):
    google = _tables(room, monkeypatch, modified="2026-12-01T09:50:00Z")
    google.given = TABLES
    made = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()
    assert made["setup"]["boxes"] == len(TABLE_LABELS) and made["setup"]["as_assigned"] is None
    assert google.listed == 0 and google.fetched == [] and not made["setup"]["changed_after"]


def test_a_version_google_answers_with_a_page_instead_of_slides_is_passed_over(room, monkeypatch):
    # Phase 158: on the live site the version the class got came back as something that was not slides, and Lulia
    # learned the filled-in file without a word. Now the next older version is tried.
    google = _tables(room, monkeypatch)
    google.versions["3"] = b"<!DOCTYPE html><html>Sign in</html>"
    setup = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()["setup"]
    assert setup["boxes"] == len(TABLE_LABELS) and setup["as_assigned"] == "2026-12-01T09:21:20Z"
    assert google.asked == ["3", "1"]


def test_the_teacher_is_told_when_google_gives_no_earlier_version(room, monkeypatch):
    google = _tables(room, monkeypatch)
    google.versions = {"1": sync.SyncError("permission", "Google denied access.", 403), "3": b"not slides"}
    refused = room["client"].post(_own_url(room), json={"class_id": room["class_id"]})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "no_boxes"
    assert "changed after you assigned them" in refused.json()["detail"]["message"]
    # With a box left empty in the file, the setup is made and says what is missing.
    layout = _layout(TABLES)
    google.given = table_copy({b["number"]: "filled in" for b in layout["boxes"] if b["label"] != "Date:"}, layout, name="")
    setup = room["client"].post(_own_url(room), json={"class_id": room["class_id"]}).json()["setup"]
    assert setup["boxes"] == 1 and setup["changed_after"] is True and setup["as_assigned"] is None


def test_an_earlier_version_is_fetched_only_from_google(room, monkeypatch):
    google = _tables(room, monkeypatch, link="https://example.test/steal?token")
    refused = room["client"].post(_own_url(room), json={"class_id": room["class_id"]})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "no_boxes"
    assert google.listed == 1 and google.fetched == []


def test_a_google_download_follows_google_redirects_with_the_token_and_nothing_else(monkeypatch):
    import asyncio

    import httpx

    seen = []

    def answer(request):
        seen.append((request.url.host, request.headers.get("authorization")))
        if request.url.host == "docs.google.com":
            return httpx.Response(307, headers={"location": "https://doc-0s-9k-docs.googleusercontent.com/export/abc?e=1"})
        if request.url.host.endswith("googleusercontent.com"):
            return httpx.Response(200, content=b"PK\x03\x04 slides")
        return httpx.Response(200, content=b"elsewhere")

    real = httpx.AsyncClient
    monkeypatch.setattr(sync.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))
    api = sync.GoogleAPI("tok")
    data = asyncio.run(api.google_file("https://docs.google.com/feeds/download/presentations/Export?id=f&revision=3"))
    assert data == b"PK\x03\x04 slides"
    assert seen == [("docs.google.com", "Bearer tok"), ("doc-0s-9k-docs.googleusercontent.com", "Bearer tok")]

    seen.clear()

    def away(request):
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://example.test/collect"})

    monkeypatch.setattr(sync.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(away), **kw))
    with pytest.raises(sync.SyncError) as refused:
        asyncio.run(api.google_file("https://docs.google.com/feeds/download/presentations/Export?id=f"))
    assert refused.value.code == "not_google" and seen == ["docs.google.com"]
    with pytest.raises(sync.SyncError):
        asyncio.run(api.google_file("http://docs.google.com/plain"))


def test_a_name_on_the_cover_is_never_read_as_the_date():
    layout = _layout(TABLES)
    assert layout["slides"][0]["names"] and layout["boxes"][0]["label"] == "Date:"

    def beside(prs):
        cover = next(s for s in prs.slides[0].shapes if s.has_table)
        cover.table.cell(0, 0).text = "Name: Ava Stone"
        _text(prs.slides[0], 4.8, 3.6, 3, 0.4, "Ava Stone")
    read = own_slides.read_copy(table_copy({}, layout, change=beside), layout, {1})
    assert read.answers == {1: ""} and read.notes[1] == [own_slides.NOTHING] and "Ava" not in repr(read)


def test_a_cell_is_read_even_when_its_answer_matches_other_words_on_the_slide():
    layout = _layout(TABLES)
    lungs = next(b for b in layout["boxes"] if b["label"] == "Respiratory — Main organs")
    read = own_slides.read_copy(table_copy({lungs["number"]: "Muscles"}, layout), layout, {lungs["number"]})
    assert read.answers == {lungs["number"]: "Muscles"} and read.notes == {}
