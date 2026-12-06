"""Science drawings painted by Sunburst for one sheet (Phase 173).

A `science_drawing` visual says in words what to draw; the sheet's pictures are
painted once, checked, kept in storage and drawn back by the renderer with code's
own numbers. These tests use a storage of their own in memory, a stand-in painter
and a stand-in checker, so no model, no network and no bucket is touched.

Run: docker compose exec api pytest tests/test_science_drawings.py -v
"""
from __future__ import annotations

import base64
import io
import json
import re
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from src.lms_agents.tools import science_drawings as sd
from src.lms_agents.tools import visual_renderer as vr

NERVE = {"type": "science_drawing", "subject": "nerve cell",
         "show": "one nerve cell: a rounded cell body with a nucleus, many short branching dendrites, and one long axon",
         "labels": ["cell body", "dendrite", "axon"]}
SKIN = {"type": "science_drawing", "subject": "skin cells",
        "show": "a sheet of flat skin cells packed tightly together, seen from above"}


# ---------------------------------------------------------------------------
# Stand-ins
# ---------------------------------------------------------------------------
def painting() -> bytes:
    """A 1024 square with white paper round a drawing: three parts at known places."""
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([200, 400, 420, 620], fill=(230, 120, 120), outline="black", width=6)    # cell body
    d.line([420, 510, 900, 510], fill=(90, 90, 200), width=24)                         # axon
    d.line([200, 450, 120, 330], fill=(60, 160, 60), width=14)                         # dendrite
    out = io.BytesIO()
    im.save(out, format="PNG")
    return out.getvalue()


class Store:
    def __init__(self, monkeypatch):
        from src.lms_agents.tools import storage
        self.files: dict[str, bytes] = {}
        monkeypatch.setattr(sd, "_read", lambda key, **_: self.files.get(key))
        monkeypatch.setattr(storage, "put_bytes", self.put)
        sd._URIS.clear()

    def put(self, bucket, key, data, content_type=None, **_):
        self.files[key] = data


class Painter:
    """An Images client that paints the same picture and counts its paintings."""
    def __init__(self):
        self.prompts: list[str] = []
        self.images = SimpleNamespace(generate=self.generate)

    def generate(self, *, model, prompt, **_):
        self.prompts.append(prompt)
        return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(painting()).decode())])


class Checker:
    """A Messages client standing in for both the placer and the reader.

    ``place`` gives the dots it puts down (one dict per placing); ``read`` says what the reader reads each number as
    (one dict per reading); ``look`` answers the check of a picture with nothing to label."""
    def __init__(self, place=(), read=(), look=None):
        self.place, self.read, self.look = list(place), list(read), look
        self.calls: list[tuple[str, str]] = []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, *, model, messages, **_):
        text = messages[0]["content"][-1]["text"]
        kind = "place" if "give one point" in text else "read" if "white circle" in text else "look"
        self.calls.append((kind, model))
        if kind == "place":
            reply = {"points": self.place.pop(0) if self.place else {}}
        elif kind == "read":
            reply = self.read.pop(0) if self.read else {"numbers": {}, "shows_it": False, "has_writing": False}
        else:
            reply = self.look or {"shows_it": True, "has_writing": False, "problem": ""}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reply))])


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(sd, "_models", lambda: ("placer-model", "judge-model"))
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: False)
    return Store(monkeypatch)


GOOD_POINTS = {"cell body": [231, 221], "dendrite": [81, 101], "axon": [571, 221]}     # inside each part


def reading(*names, ok=True):
    return {"numbers": {str(i): n for i, n in enumerate(names, 1)}, "shows_it": ok, "has_writing": False}


def sheet(*visuals) -> dict:
    return {"title": "Specialized cells", "questions": [
        {"question_number": i, "question_text": f"Question {i}", "answer": "a", "visual": v} for i, v in enumerate(visuals, 1)]}


def draw(content, checker, painter=None):
    return sd.draw_sheet(content, {"grade_level": "6", "subject": "Science"}, client=checker,
                         image_client=painter or Painter())


# ---------------------------------------------------------------------------
# What a visual asks for
# ---------------------------------------------------------------------------
def test_a_science_drawing_asks_for_its_words_and_parts(monkeypatch):
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: False)
    req = sd.request({**NERVE, "labels": ["axon", "Axon", " dendrite ", ""]})
    assert req["labels"] == ["axon", "dendrite"]
    assert req["show"].startswith("one nerve cell")
    assert sd.request({"type": "shapes", "items": [{"name": "rectangle"}]}) is None
    assert sd.request({"type": "science_drawing", "show": "a cell"}) is None          # too little to draw from
    built = sd.request({"type": "science_drawing", "subject": "frog", "labels": ["eye", "leg"]})
    assert built["show"] == "a frog showing its eye, leg"
    assert len(sd.labels_of({"labels": [f"part {i}" for i in range(12)]})) == sd.MAX_LABELS


def test_a_subject_the_library_draws_is_never_painted(monkeypatch):
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: subject == "plant cell")
    assert sd.request({"type": "science_drawing", "subject": "plant cell", "labels": ["nucleus"]}) is None
    assert sd.request({"type": "labeled_diagram", "subject": "animal cell", "labels": ["nucleus"]}) is not None


def test_the_same_request_has_the_same_signature(monkeypatch):
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: False)
    one, two = sd.request(NERVE), sd.request(dict(NERVE))
    assert sd.signature(one) == sd.signature(two)
    assert sd.signature(one) != sd.signature(sd.request({**NERVE, "labels": ["axon"]}))
    assert sd.count_different(sheet(NERVE, dict(NERVE), SKIN)) == 2


# ---------------------------------------------------------------------------
# Painting one picture
# ---------------------------------------------------------------------------
def test_numbers_print_only_when_every_number_is_read_back_as_its_part(store):
    checker = Checker(place=[GOOD_POINTS], read=[reading("cell body", "dendrite", "axon")])
    painter = Painter()
    content, report = draw(sheet(NERVE, dict(NERVE)), checker, painter)
    assert report == {"wanted": 1, "drawn": 1, "missed": {}}
    assert len(painter.prompts) == 1, "the same picture on two questions is painted once"
    prompt = painter.prompts[0]
    assert "No letters, words, numbers, labels" in prompt and "cell body, dendrite, axon" in prompt
    first, second = (q["visual"]["drawn"] for q in content["questions"])
    assert first == second and first["mode"] == "numbers"
    assert set(first["points"]) == {"cell body", "dendrite", "axon"}
    assert [model for _, model in checker.calls] == ["placer-model", "judge-model"], "placed by one, read by the other"
    key = first["key"]
    assert re.fullmatch(r"drawings/[0-9a-f]{32}\.jpg", key) and key in store.files
    assert json.loads(store.files[key[:-4] + ".json"])["mode"] == "numbers"
    with Image.open(io.BytesIO(store.files[key])) as kept:
        assert max(kept.size) <= 900 and kept.size != (1024, 1024), "the white paper round it is trimmed"


def test_a_wrong_number_is_placed_again_and_then_becomes_lines(store):
    # The dendrite's dot is read as the cell body twice: the picture prints, the student draws lines instead.
    checker = Checker(place=[GOOD_POINTS, {"dendrite": [86, 108]}],
                      read=[reading("cell body", "cell body", "axon"), reading("cell body", "cell body", "axon")])
    content, report = draw(sheet(NERVE), checker)
    drawn = content["questions"][0]["visual"]["drawn"]
    assert report["drawn"] == 1 and drawn["mode"] == "lines" and "points" not in drawn
    assert [kind for kind, _ in checker.calls] == ["place", "read", "place", "read"]


def test_a_second_placing_that_is_read_right_makes_numbers(store):
    checker = Checker(place=[GOOD_POINTS, {"dendrite": [86, 108]}],
                      read=[reading("cell body", "unsure", "axon"), reading("cell body", "dendrite", "axon")])
    content, _ = draw(sheet(NERVE), checker)
    drawn = content["questions"][0]["visual"]["drawn"]
    assert drawn["mode"] == "numbers" and drawn["points"]["dendrite"] == [86.0, 108.0]


def test_a_picture_with_writing_in_it_is_painted_again_then_left_out(store):
    painter = Painter()
    checker = Checker(look={"shows_it": True, "has_writing": True, "problem": "it says SKIN"})
    content, report = draw(sheet(SKIN), checker, painter)
    assert len(painter.prompts) == 2
    assert report == {"wanted": 1, "drawn": 0, "missed": {"failed": 1}}
    assert "drawn" not in content["questions"][0]["visual"]
    assert not store.files, "a picture that failed its check is never kept"


def test_a_kept_picture_is_used_again_with_no_call(store):
    draw(sheet(SKIN), Checker())
    refuse = SimpleNamespace(images=SimpleNamespace(generate=lambda **_: pytest.fail("painted again")))
    quiet = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: pytest.fail("checked again")))
    content, report = sd.draw_sheet(sheet(dict(SKIN)), {"grade_level": "6"}, client=quiet, image_client=refuse)
    assert report["drawn"] == 1 and content["questions"][0]["visual"]["drawn"]["mode"] == "picture"


def test_the_daily_limit_stops_painting(store, monkeypatch):
    monkeypatch.setattr(sd, "_limiter", lambda teacher_id: (lambda: False))
    content, report = draw(sheet(SKIN), Checker())
    assert report["missed"] == {"limit": 1}
    assert "Ask again tomorrow" in sd.missing_note(report)


class Refusing(Painter):
    """Sunburst refusing the first ``times`` requests (a one-off 400 it then paints on asking again)."""
    def __init__(self, times):
        super().__init__()
        self.times = times

    def generate(self, **kwargs):
        if self.times:
            self.times -= 1
            self.prompts.append(kwargs["prompt"])
            raise RuntimeError("400 bad request")
        return super().generate(**kwargs)


def test_a_refused_painting_is_asked_for_once_more(store):
    painter = Refusing(1)
    content, report = draw(sheet(SKIN), Checker(), painter)
    assert report == {"wanted": 1, "drawn": 1, "missed": {}} and len(painter.prompts) == 2

    painter = Refusing(5)
    content, report = draw(sheet({**SKIN, "show": SKIN["show"] + " seen from the side"}), Checker(), painter)
    assert report["missed"] == {"failed": 1} and len(painter.prompts) == 2, "two tries, never more"


def test_the_painting_prompt_reads_as_one_sentence():
    text = sd.prompt(sd.request({"type": "science_drawing", "subject": "two cells",
                                 "show": "Two separate cells side by side."}), "g68")
    assert text.startswith("Draw two separate cells side by side. ") and ".." not in text
    assert sd.prompt(sd.request({"type": "science_drawing", "subject": "DNA",
                                 "show": "DNA as a twisted ladder"}), "g68").startswith("Draw DNA as a twisted ladder.")


def test_no_painter_means_no_pictures(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(sd, "in_library", lambda subject, labels: False)
    content, report = sd.draw_sheet(sheet(SKIN), {})
    assert report["missed"] == {"off": 1} and "drawn" not in content["questions"][0]["visual"]


def test_a_sheet_paints_at_most_four_pictures(store):
    many = [{"type": "science_drawing", "show": f"a drawing of animal number {i} in a meadow"} for i in range(6)]
    painter = Painter()
    content, report = draw(sheet(*many), Checker(), painter)
    assert report["wanted"] == sd.MAX_PER_SHEET == len(painter.prompts)


def test_nothing_to_paint_calls_nothing():
    plain = sheet({"type": "data_table", "headers": ["a"], "rows": [[1]]})
    assert sd.draw_sheet(plain, {}, client=object(), image_client=object()) == (plain, {})


# ---------------------------------------------------------------------------
# Keeping a picture through changes, and out of every prompt
# ---------------------------------------------------------------------------
def test_a_change_keeps_every_picture_whose_words_did_not_change(store):
    content, _ = draw(sheet(SKIN, NERVE), Checker(place=[GOOD_POINTS], read=[reading("cell body", "dendrite", "axon")]))
    shown = sd.for_model(content)
    assert "drawn" not in json.dumps(shown), "a storage key never reaches a model"
    revised = json.loads(json.dumps(shown))
    revised["questions"][1]["visual"]["labels"] = ["axon", "cell body"]             # the labels changed
    kept = sd.carry(content, revised)
    assert kept["questions"][0]["visual"]["drawn"] == content["questions"][0]["visual"]["drawn"]
    assert "drawn" not in kept["questions"][1]["visual"]
    assert [r["labels"] for r in sd.wanted(kept)] == [["axon", "cell body"]]


def test_a_change_paints_only_the_questions_it_wrote(store):
    # An old sheet's word-bank diagram on question 1 is left as it was; the question the change rewrote is painted.
    old_diagram = {"type": "labeled_diagram", "subject": "animal cell", "labels": ["nucleus", "cell membrane"]}
    original = sheet(old_diagram, {"type": "data_table", "headers": ["a"], "rows": [[1]]})
    revised = json.loads(json.dumps(original))
    revised["questions"][1] = {**revised["questions"][1], "question_text": "What kind of cells are these?", "visual": dict(SKIN)}
    asked = sd.changed(original, revised)
    assert asked == {sd.signature(sd.request(SKIN))}
    painter = Painter()
    content, report = sd.draw_sheet(revised, {}, client=Checker(), image_client=painter, only=asked)
    assert report["drawn"] == 1 and len(painter.prompts) == 1
    assert "drawn" not in content["questions"][0]["visual"] and "drawn" in content["questions"][1]["visual"]
    # A question rewritten with the same picture words, after its picture could not be made, is tried again.
    retried = json.loads(json.dumps(revised))
    retried["questions"][1]["question_text"] = "Look closely. What kind of cells are these?"
    assert sd.changed(revised, retried) == asked


def test_a_drawing_for_other_words_is_not_shown():
    visual = {**SKIN, "drawn": {"sig": "0" * 32, "key": "drawings/" + "a" * 32 + ".jpg", "mode": "picture", "w": 10, "h": 10}}
    assert sd.drawn_of(visual) is None
    assert sd.drawn_of({**visual, "drawn": {**visual["drawn"], "key": "../secrets.jpg"}}) is None


def test_slides_carry_pictures_on_teach_slides_too(store):
    deck = {"questions": [], "deck": {"teach": [{"title": "Nerve cells", "visual": dict(SKIN)}],
                                      "worked_example": {"title": "x", "visual": {"type": "data_table"}}}}
    content, report = draw(deck, Checker())
    assert report["drawn"] == 1 and content["deck"]["teach"][0]["visual"]["drawn"]["mode"] == "picture"
    assert "drawn" not in json.dumps(sd.for_model(content))


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------
def test_the_student_copy_numbers_the_parts_and_the_key_names_them(store):
    from src.lms_agents.tools.template_renderer import _visual_for

    content, _ = draw(sheet(NERVE), Checker(place=[GOOD_POINTS], read=[reading("cell body", "dendrite", "axon")]))
    q = content["questions"][0]
    student = vr.render_visual(_visual_for(q, False))
    key = vr.render_visual(_visual_for(q, True))
    assert 'class="diagram-ink" href="data:image/jpeg;base64,' in student
    assert "Word bank" in student and "diagram-key-label" not in student
    assert "diagram-key-label" in key and ">axon<" in key and "Word bank" not in key
    ink = re.search(r'class="diagram-ink" href="data:image/jpeg;base64,([^"]+)"', student).group(1)
    with Image.open(io.BytesIO(base64.b64decode(ink))) as printed:
        r, g, b = printed.convert("RGB").getpixel((printed.width // 2, printed.height // 2))
        assert r == g == b, "a sheet prints the grey copy"


def test_a_picture_without_proved_numbers_asks_for_lines(store):
    checker = Checker(place=[GOOD_POINTS, {}], read=[reading("unsure", "unsure", "unsure")])
    content, _ = draw(sheet(NERVE), checker)
    from src.lms_agents.tools.template_renderer import _visual_for
    student = vr.render_visual(_visual_for(content["questions"][0], False))
    key = vr.render_visual(_visual_for(content["questions"][0], True))
    assert "Draw a line from each word to its part of the picture." in student
    assert "callout" not in student and "<text" not in student, "no number on a part nobody proved"
    assert "Students draw a line" in key


def test_a_picture_never_made_prints_a_note_never_a_shape():
    page = vr.render_visual({**SKIN})
    assert "Picture not drawn" in page and "<svg" not in page


def test_a_caption_that_names_the_answer_is_left_off_the_student_copy(store):
    content, _ = draw(sheet({**SKIN, "label": "Skin cells"}), Checker())
    visual = content["questions"][0]["visual"]
    assert "Skin cells" not in vr.render_visual(visual)
    assert "Skin cells" in vr.render_visual(vr.for_answer_key(visual))
    assert "Figure 1" in vr.render_visual({**visual, "label": "Figure 1"})


def test_a_slide_shows_the_colour_copy(store):
    from src.lms_agents.tools.slide_html_builder import deck_slides

    deck = {"title": "Cells", "questions": [], "deck": {
        "title": "Cells", "objective": "I can name the parts of a nerve cell.",
        "teach": [{"title": "A nerve cell", "bullets": ["It carries signals"], "visual": dict(NERVE)}]}}
    content, _ = draw(deck, Checker(place=[GOOD_POINTS], read=[reading("cell body", "dendrite", "axon")]))
    slides = deck_slides(content, {"grade_level": "6", "subject": "Science"}, teacher=False)
    body = next(s["body"] for s in slides if "A nerve cell" in s["body"])
    assert "diagram-colour" in body and ">axon<" in body, "a teach slide names the parts"


# ---------------------------------------------------------------------------
# The checker's fixed rule
# ---------------------------------------------------------------------------
def test_a_rectangle_for_a_cell_is_sent_back():
    from src.lms_agents.crews.assignment_crew import QA_FIXED_CHECKS, _detect_stand_in_drawings

    assert "science_drawing" in QA_FIXED_CHECKS
    cells = sheet({"type": "shapes", "items": [{"name": "rectangle"}], "label": "Cell model"}, dict(SKIN))
    found = _detect_stand_in_drawings({"subject": "Science"}, cells)
    assert len(found) == 1 and "question 1" in found[0] and "science_drawing" in found[0]
    assert _detect_stand_in_drawings({"subject": "Math"}, cells) == [], "a math sheet's shapes are the lesson"
    many = sheet(*({"type": "science_drawing", "show": f"a drawing of animal number {i} in a meadow"} for i in range(5)))
    assert any("5 different science drawings" in f for f in _detect_stand_in_drawings({"subject": "Science"}, many))


def test_the_judge_never_sees_a_storage_key():
    from src.lms_agents.crews.assignment_crew import printed_view

    visual = {**SKIN, "drawn": {"sig": "x", "key": "drawings/" + "a" * 32 + ".jpg"}}
    view = printed_view(sheet(visual), None)
    assert "drawings/" not in json.dumps(view) and view["questions"][0]["visual"]["show"] == SKIN["show"]


def test_a_missing_picture_is_named_for_the_teacher():
    from src.lms_agents.tools.trust import trust_summary

    trust = trust_summary({"score": 92, "drawings": {"wanted": 2, "drawn": 1, "missed": {"failed": 1}}},
                          has_content=True, source=None)
    assert trust["label"].startswith("Quality 92")
    assert trust["check_these"] == [{"slide": None, "what": "1 science picture could not be drawn. "
                                                            "Ask to remake that question to try again."}]
    assert trust_summary({"score": 92, "drawings": {"wanted": 1, "drawn": 1, "missed": {}}},
                         has_content=True, source=None)["check_these"] == []


# ---------------------------------------------------------------------------
# Dots on the drawing, and one painting for one thing
# ---------------------------------------------------------------------------
def test_a_dot_beside_a_part_is_moved_onto_it_and_a_stray_dot_is_dropped():
    image, w, h = sd.trim(painting())
    moved = sd.on_ink(image, {"axon": [571, 236], "cell body": [231, 221], "nothing": [840, 20]})
    assert moved["cell body"] == [231.0, 221.0], "a dot already on its part stays where it is"
    x, y = moved["axon"]
    assert x == 571 and 221 <= y < 236, "a dot on the paper under the axon goes up onto it"
    assert "nothing" not in moved, "a dot with no drawing near it is no dot"


def test_the_same_thing_without_labels_is_the_same_painting(store):
    plain = {k: v for k, v in NERVE.items() if k != "labels"}
    painter = Painter()
    checker = Checker(place=[GOOD_POINTS], read=[reading("cell body", "dendrite", "axon")])
    content, report = draw(sheet(NERVE, plain), checker, painter)
    assert len(painter.prompts) == 1 and report == {"wanted": 2, "drawn": 2, "missed": {}}
    labelled, bare = (q["visual"]["drawn"] for q in content["questions"])
    assert bare["key"] == labelled["key"] and bare["mode"] == "picture" and labelled["mode"] == "numbers"
    assert sd.count_different(content) == 1
    # A change that adds the bare picture later uses the painting the sheet already has.
    later = sheet(NERVE)
    later["questions"][0]["visual"]["drawn"] = labelled
    later["questions"].append({"question_number": 2, "question_text": "Use the nerve cell above.", "visual": dict(plain)})
    quiet = SimpleNamespace(images=SimpleNamespace(generate=lambda **_: pytest.fail("painted again")))
    again, report = sd.draw_sheet(later, {}, client=Checker(), image_client=quiet)
    assert again["questions"][1]["visual"]["drawn"]["key"] == labelled["key"] and report["drawn"] == 1


def test_a_half_page_with_a_drawing_prints_one_copy_a_page():
    from src.lms_agents.tools.template_renderer import ticket_fits_twice

    words = [{"question_number": i, "question_text": "Why?"} for i in range(1, 5)]
    assert ticket_fits_twice(words)
    assert not ticket_fits_twice(words[:3] + [{**words[3], "visual": dict(SKIN)}]), "a 3 inch picture does not fit twice"
