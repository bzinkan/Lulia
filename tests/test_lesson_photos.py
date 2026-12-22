"""Pictures to look at while being taught (Phase 174): the slides tutorial, every teaching slide and the teacher guide.

Brian, 2026-12-06: "I need a better tutorial for the google slides with a photorealistic pic for each slide for the
students to look at", and the teacher guide "needs better visuals". Nothing here calls Sunburst or a model: the painter,
the judge and storage are stood in for.
"""
import base64
import io
from copy import deepcopy

import pytest
from PIL import Image

from src.lms_agents.tools import lesson_photos
from src.lms_agents.tools import teacher_guide as tg


def _jpeg(size=(60, 40), colour="teal") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="JPEG")
    return out.getvalue()


ART = base64.b64encode(_jpeg()).decode("ascii")
CELLS = "Skin cells packed tightly side by side, seen under a classroom microscope"
MUSCLE = "Long striped muscle fibres lying side by side, seen under a classroom microscope"
NERVE = "A nerve cell with a round body and long branching fibres, seen under a classroom microscope"
HAND = "A child's hand with the skin of the palm seen up close"
HEART = "Heart muscle cells joined end to end in branching rows, seen under a classroom microscope"


def _made(n: int) -> dict:
    return {"key": f"photos/{n:032x}.jpg", "w": 1100, "h": 733}


@pytest.fixture()
def stored(monkeypatch):
    """Storage that keeps what is put in it, in memory."""
    kept: dict[str, dict] = {}
    monkeypatch.setattr(lesson_photos, "_kept", lambda key: lesson_photos.made_of({"key": key, **kept[key]}) if key in kept else None)
    monkeypatch.setattr(lesson_photos, "_keep", lambda key, image, meta: kept.__setitem__(key, meta))
    return kept


# ---- asking for a picture
def test_a_picture_is_asked_for_in_its_subject_s_way_with_no_writing_in_it():
    science = lesson_photos.prompt(CELLS, "Science")
    assert "textbook photograph" in science and "microscope" in science and "No letters, words, numbers, labels" in science
    assert "reconstruction" in lesson_photos.prompt("A busy canal lock in 1830 with a boat inside", "Social Studies")
    assert "Nothing in it has to be counted" in lesson_photos.prompt("A bakery shelf of fresh loaves", "Mathematics")
    assert "illustration" in lesson_photos.prompt(CELLS, "Science", "illustration")
    assert lesson_photos.style_of({"slide_image_style": "standard"}) == "illustration"
    assert lesson_photos.style_of({"slide_image_style": "photorealistic"}) == lesson_photos.style_of(None) == "photo"
    assert lesson_photos.description("a frog") == "" and lesson_photos.description(None) == ""
    assert lesson_photos.description("  A frog   on a lily pad in a pond ") == "A frog on a lily pad in a pond"
    assert lesson_photos.made_of({"key": "photos/../../x.jpg", "w": 10, "h": 10}) is None
    assert lesson_photos.made_of({**_made(1), "w": "wide"}) is None and lesson_photos.made_of(_made(1)) == _made(1)


def test_a_picture_is_used_only_once_the_judge_passes_it_and_is_never_painted_twice(monkeypatch, stored):
    painted, verdicts = [], [{"ok": False, "problem": "letters in a corner"}, {"ok": True, "problem": ""}]
    monkeypatch.setattr(lesson_photos, "_paint", lambda client, text: painted.append(text) or _jpeg((1536, 1024)))
    monkeypatch.setattr(lesson_photos, "look", lambda *a, **k: verdicts.pop(0))

    def make(show, **kw):
        return lesson_photos.make(show, "Science", "6", client=None, image_client=None,
                                  may_paint=kw.get("may_paint", lambda: True))

    made = make(CELLS)
    assert made == {"key": lesson_photos.store_key(lesson_photos.prompt(CELLS, "Science")), "w": 1100, "h": 733}
    assert len(painted) == 2                                     # the first failed its check and was painted again
    assert make(CELLS) == made and len(painted) == 2             # the same words: the kept picture, nothing painted
    verdicts[:] = [{"ok": False, "problem": "wrong"}] * 2
    assert make(MUSCLE) is None and len(painted) == 4            # two failures: no picture
    assert make(NERVE, may_paint=lambda: False) is None and len(painted) == 4     # the day's limit

    answers = iter([RuntimeError("refused"), _jpeg((1536, 1024))])

    def refuses_once(client, text):
        item = next(answers)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(lesson_photos, "_paint", refuses_once)
    verdicts[:] = [{"ok": True, "problem": ""}]
    assert make(HAND)                                            # a refusal is asked once more

    def cannot_check(*a, **k):
        raise TimeoutError

    monkeypatch.setattr(lesson_photos, "_paint", lambda client, text: _jpeg((1536, 1024)))
    monkeypatch.setattr(lesson_photos, "look", cannot_check)
    assert make("A red blood cell drifting in plasma, seen up close") is None     # nobody could check it


def test_the_judge_passes_only_a_right_picture_with_no_writing_that_suits_children(monkeypatch):
    from src.lms_agents.tools import science_drawings

    replies = iter([{"shows_it": True, "has_writing": False, "for_children": True},
                    {"shows_it": True, "has_writing": True, "for_children": True, "problem": "a label"},
                    {"shows_it": True, "has_writing": False, "for_children": False},
                    None])
    monkeypatch.setattr(science_drawings, "_ask", lambda *a, **k: next(replies))
    verdicts = [lesson_photos.look(None, b"", CELLS, "Science", "6")["ok"] for _ in range(4)]
    assert verdicts == [True, False, False, False]


def test_painting_many_runs_side_by_side_and_names_each_by_its_words(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr("src.lms_agents.tools.claude_client.llm_api_key", lambda: "test")
    monkeypatch.setattr("src.lms_agents.tools.claude_client.get_client", lambda **kw: object())
    asked = []

    def make(show, subject, grade, *, client, image_client, may_paint, style):
        asked.append((show, style))
        return None if show == MUSCLE else _made(len(asked))

    monkeypatch.setattr(lesson_photos, "make", make)
    out = lesson_photos.paint([CELLS, MUSCLE, "  " + CELLS, "short"], teacher_id=None, subject="Science", style="photo",
                              image_client=object())
    assert set(out) == {CELLS} and sorted(asked) == sorted([(CELLS, "photo"), (MUSCLE, "photo")])
    monkeypatch.delenv("OPENAI_API_KEY")
    assert lesson_photos.paint([CELLS], teacher_id=None, subject="Science") == {}      # no painter, no pictures


def test_a_picture_is_read_once_and_the_memory_of_them_stays_small(monkeypatch):
    reads = []
    monkeypatch.setattr(lesson_photos, "_ARTS", type(lesson_photos._ARTS)())
    monkeypatch.setattr(lesson_photos, "_ARTS_KEPT", 3)
    monkeypatch.setattr(lesson_photos, "_read", lambda key, **kw: reads.append(key) or _jpeg())
    assert lesson_photos.art(_made(1)) == ART and lesson_photos.art(_made(1)) == ART and len(reads) == 1
    for n in range(2, 7):
        lesson_photos.art(_made(n))
    assert len(lesson_photos._ARTS) == 3
    monkeypatch.setattr(lesson_photos, "_read", lambda key, **kw: b"not a jpeg")
    assert lesson_photos.art(_made(9)) == "" and lesson_photos.art({"key": "x"}) == ""


# ---- the slides tutorial
TUTORIAL = [
    {"kind": "hook", "title": "What covers your hand?", "lines": ["Your skin is made of tiny cells.", "Look at your own hand."],
     "pictures": [HAND]},
    {"kind": "idea", "title": "Cells packed into a sheet", "lines": ["Skin cells sit tightly side by side.",
                                                                     "Together they form a tissue."], "pictures": [CELLS]},
    {"kind": "compare", "title": "Two tissues, two jobs", "lines": ["Muscle fibres are long so they can pull.",
                                                                   "Nerve cells branch so they can carry signals."],
     "pictures": [MUSCLE, NERVE]},
    {"kind": "look", "title": "Look closely", "lines": ["Which tissue would you find in your heart?"], "pictures": [HEART]},
]


def test_the_tutorial_is_a_few_slides_each_with_its_own_picture():
    from src.lms_agents.tools.student_slide_lesson import pictures_of, tutorial_slides

    slides = tutorial_slides(TUTORIAL)
    assert [s["kind"] for s in slides] == ["hook", "idea", "compare", "look"]
    assert pictures_of({"slides": slides}) == [HAND, CELLS, MUSCLE, NERVE, HEART]
    twice = deepcopy(TUTORIAL)
    twice[3]["pictures"] = [CELLS]
    assert tutorial_slides(twice)[3]["pictures"] == []            # a picture asked for twice is kept on its first slide
    one = deepcopy(TUTORIAL)
    one[2]["pictures"] = [MUSCLE]
    assert tutorial_slides(one)[2]["kind"] == "idea"              # a comparison needs its two pictures
    assert tutorial_slides(TUTORIAL[:2]) == []
    six = tutorial_slides([*TUTORIAL[:3], *deepcopy(TUTORIAL[1:3]), TUTORIAL[3]])
    assert len(six) == 5 and six[-1]["kind"] == "look"            # a slide too many: the last look stays
    long = deepcopy(TUTORIAL)
    long[1]["title"] = "Cells packed into a sheet " * 4
    assert len(tutorial_slides(long)[1]["title"]) <= 70           # a long title is cut at a word
    assert tutorial_slides([*TUTORIAL[:3], {"kind": "idea", "title": "Question 3", "lines": ["x"]}]) == []
    assert tutorial_slides([*TUTORIAL[:3], {"kind": "idea", "title": "Empty", "lines": []}]) == []


def _science_row(pictures: dict) -> dict:
    from src.lms_agents.tools.slide_artwork import TUTORIAL_PICTURES
    from src.lms_agents.tools.student_slide_lesson import FIELD, tutorial_slides

    slides = tutorial_slides(TUTORIAL)
    content = {"title": "Tissues", "instructions": "Answer each question.", "questions": [
        {"question_number": 1, "question_text": "What is a tissue?", "answer": "A group of cells that work together"},
        {"question_number": 2, "question_text": "Why are muscle fibres long?", "answer": "They contract"}],
        FIELD: {"tutorial": [line for s in slides for line in (s["title"], *s["lines"])], "slides": slides},
        TUTORIAL_PICTURES: pictures}
    return {"assignment_id": "a", "title": "Tissues", "output_template_id": "worksheet", "version": 1, "status": "complete",
            "content_json": content, "work_order": {"grade_level": "6", "subject": "Science"},
            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "A group of cells"},
                                          {"question_number": 2, "correct_answer": "They contract"}]}}


def _overlap(a, b) -> bool:
    return a[0] < b[0] + b[2] - 0.01 and b[0] < a[0] + a[2] - 0.01 and a[1] < b[1] + b[3] - 0.01 and b[1] < a[1] + a[3] - 0.01


def test_each_tutorial_slide_shows_its_picture_beside_its_words_in_the_file_and_the_preview(monkeypatch):
    from pptx import Presentation

    from src.lms_agents.tools.assignment_pptx import SLIDE_H, SLIDE_W
    from src.lms_agents.tools.student_slides import (
        build_student_slides_bytes, drive_variant, student_slides_html, tutorial_plan,
    )

    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), CELLS: _made(2), MUSCLE: _made(3), NERVE: _made(4), HEART: _made(5)})
    plan = tutorial_plan(row["content_json"])
    assert [p["label"] for p in plan] == ["Think about it", "Learn", "Compare", "Look closely"]
    assert [len(p["pictures"]) for p in plan] == [1, 1, 2, 1]
    for page in plan:
        boxes = [box for _, box in page["pictures"]]
        for x, y, w, h in boxes:
            assert 0 < x and x + w <= SLIDE_W and 0 < y and y + h + 0.4 <= SLIDE_H        # the caption fits under it
            assert abs(w / h - 1100 / 733) < 0.01                                          # whole, never cropped
            assert not _overlap((x, y, w, h + 0.34), page["text_box"])
        if len(boxes) == 2:
            assert not _overlap(*boxes)

    raw, count = build_student_slides_bytes(row, pictures=False)
    deck = Presentation(io.BytesIO(raw))
    texts = [" | ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame) for slide in deck.slides]
    assert ["Think about it" in texts[1], "Learn" in texts[2], "Compare" in texts[3], "Look closely" in texts[4]] == [True] * 4
    assert "Lesson tutorial" not in " ".join(texts) and "Question 1" in texts[5]
    assert [sum(s.shape_type == 13 for s in slide.shapes) for slide in list(deck.slides)[1:5]] == [1, 1, 2, 1]
    assert sum(t.count("Illustration") for t in texts) == 5
    html, preview = student_slides_html(row)
    assert preview == count and html.count(">Illustration<") == 5
    assert html.index("Think about it") < html.index("Compare") < html.index("Look closely") < html.index("Question 1")
    assert "A group of cells" not in html and "They contract" not in " ".join(texts)

    legacy = deepcopy(row)
    legacy["content_json"].pop("tutorial_pictures")
    legacy["content_json"]["student_slide_lesson"].pop("slides")
    assert drive_variant(row) != drive_variant(legacy)


def test_a_tutorial_slide_whose_picture_could_not_be_made_never_talks_about_it(monkeypatch):
    from src.lms_agents.tools.student_slide_lesson import FIELD
    from src.lms_agents.tools.student_slides import build_student_slides_bytes, student_slides_html, tutorial_plan

    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    row = _science_row({HAND: _made(1), MUSCLE: _made(3)})
    plan = tutorial_plan(row["content_json"])
    assert [p["label"] for p in plan] == ["Think about it", "Learn", "Learn"]   # a last look with no picture is left out
    assert [len(p["pictures"]) for p in plan] == [1, 0, 1]
    assert plan[1]["text_box"][2] > 12 and plan[2]["text_box"][2] < 6         # words across, then beside the one picture

    pointing = deepcopy(row)
    slides = pointing["content_json"][FIELD]["slides"]
    slides[1]["lines"] = ["Look at the picture of skin cells.", "Skin cells sit tightly side by side."]
    slides[2]["lines"] = ["Compare the two pictures.", "Muscle fibres are long so they can pull."]
    plan = tutorial_plan(pointing["content_json"])
    assert plan[1]["lines"] == ["Skin cells sit tightly side by side."]
    assert plan[2]["lines"] == ["Muscle fibres are long so they can pull."]

    bare = deepcopy(row)
    bare["content_json"]["tutorial_pictures"] = {}
    bare["content_json"][FIELD]["slides"][1]["lines"] = ["Look at this picture."]
    plan = tutorial_plan(bare["content_json"])
    assert [p["title"] for p in plan] == ["Two tissues, two jobs"]             # a hook is only its picture
    html, _ = student_slides_html(bare)
    raw, _ = build_student_slides_bytes(bare, pictures=False)
    assert "Lesson tutorial" not in html and b"Lesson tutorial" not in raw and "What covers your hand?" not in html


def test_missing_art_keeps_the_lesson_without_pointing_at_missing_objects():
    from src.lms_agents.tools.student_slide_lesson import FIELD
    from src.lms_agents.tools.student_slides import tutorial_plan

    slide = {"kind": "idea", "title": "Unit prices", "pictures": ["Two wrapped packets."],
             "lines": ["Notice the separate wrappers. Each pack gets a row.",
                       "Notice the 3 in 3.25. It stands for three dollars."]}
    plan = tutorial_plan({FIELD: {"slides": [slide]}})
    assert plan[0]["lines"] == ["Each pack gets a row.", slide["lines"][1]]
    assert "lesson:slide:0:line:0" in str(plan[0]["keys"])
    assert slide["lines"][0].startswith("Notice")


def test_new_tutorial_pictures_are_painted_and_kept_ones_stay_when_the_slides_are_remade(monkeypatch):
    from src.lms_agents.tools import student_slide_lesson as lesson
    from src.lms_agents.tools.slide_artwork import TUTORIAL_PICTURES

    asked = []
    monkeypatch.setattr(lesson_photos, "paint", lambda shows, **kw: asked.append((list(shows), kw["style"])) or {
        d: _made(n) for n, d in enumerate(shows, start=10)})
    slides = lesson.tutorial_slides(TUTORIAL)
    order = {"teacher_id": "t", "subject": "Science", "grade_level": "6", "slide_image_style": "standard"}
    painted = lesson.paint(order, {"slides": slides}, before={HAND: _made(1), "Something no slide asks for any more": _made(2)})
    assert asked == [([CELLS, MUSCLE, NERVE, HEART], "illustration")] and painted[HAND] == _made(1) and len(painted) == 5

    saved = {"tutorial": ["x"], "slides": slides}
    original = {"title": "Tissues", "questions": [], lesson.FIELD: saved, TUTORIAL_PICTURES: painted}
    revised = {"title": "Tissues", "questions": [], "instructions": "Read first."}
    asked.clear()
    lesson.refresh(original, revised, {"delivery": "student_slides", **order})
    assert revised[TUTORIAL_PICTURES] == painted and asked == []           # nothing new to paint


# ---- every teaching slide
def test_every_teach_slide_gets_its_own_picture_and_an_older_deck_keeps_its_one(monkeypatch):
    from pptx import Presentation

    from src.lms_agents.tools import slide_artwork
    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes
    from src.lms_agents.tools.slide_html_builder import deck_slides

    depot = {"title": "A rail depot", "bullets": ["Goods moved quickly."],
             "image_description": "A nineteenth-century freight depot with crates on the platform"}
    bridge = {"title": "Rails west", "bullets": ["Tracks crossed rivers."],
              "image_description": "A steam train crossing a wooden trestle bridge over a wide river"}
    table = {"title": "Miles of track", "bullets": ["It grew fast."], "image_description": "A map of the country",
             "visual": {"type": "data_table", "headers": ["Year", "Miles"], "rows": [["1840", "2,800"]]}}
    content = {"title": "Railways", "deck": {"title": "Railways", "teach": [depot, bridge, table]}}
    order = {"teacher_id": "teacher", "subject": "Social Studies", "grade_level": "5", "slide_image_style": "photorealistic"}
    asked = []

    def paint(shows, *, teacher_id, subject, grade=None, style="photo"):
        asked.append((list(shows), teacher_id, subject, style))
        return {d: _made(n) for n, d in enumerate(shows, start=1)}

    monkeypatch.setattr(lesson_photos, "paint", paint)
    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    content[slide_artwork.TEACHING_FIELD] = slide_artwork.make_teaching_art(order, content)
    assert asked == [([depot["image_description"], bridge["image_description"]], "teacher", "Social Studies", "photo")]
    teach = [s["body"] for s in deck_slides(content, order) if s["kind"] == "teach"]
    assert ["data:image/jpeg;base64," in body for body in teach] == [True, True, False]
    # A social studies picture carries Lulia's own label (`slide_artwork.painted_caption`), never "Illustration" alone.
    assert ">Lulia generated historical reconstruction<" in teach[0]
    assert ">Lulia generated illustration of the setting<" in teach[1]
    row = {"title": "Railways", "output_template_id": "slide_deck", "work_order": order, "content_json": content}
    raw, _ = build_editable_pptx_bytes(row, pictures=False)
    slides = list(Presentation(io.BytesIO(raw)).slides)
    assert [any(s.shape_type == 13 for s in slide.shapes) for slide in slides[1:3]] == [True, True]
    assert slide_artwork.teaching_art(content, {**bridge, "title": "Another title"}) == ART
    assert slide_artwork.teaching_art(content, {**bridge, "image_description": "A different teaching scene, painted"}) == ""

    asked.clear()          # a change keeps every picture whose words stayed, and paints only a new one
    changed = deepcopy(content)
    changed["deck"]["teach"][1] = {**bridge, "image_description": "Workers laying iron rails across an open prairie"}
    art = slide_artwork.make_teaching_art(order, changed, before=content[slide_artwork.TEACHING_FIELD])
    assert asked == [(["Workers laying iron rails across an open prairie"], "teacher", "Social Studies", "photo")]
    assert art["pictures"][depot["image_description"]] == _made(1)

    asked.clear()          # a deck made before Phase 174 kept one picture inline: it stays, and the others are painted
    old = {"description": depot["image_description"], "image": ART}
    art = slide_artwork.make_teaching_art(order, content, before=old)
    assert asked == [([bridge["image_description"]], "teacher", "Social Studies", "photo")]
    assert art["image"] == ART and set(art["pictures"]) == {bridge["image_description"]}
    assert slide_artwork.teaching_art({**content, slide_artwork.TEACHING_FIELD: old}, depot) == ART


# ---- the teacher guide
def _science_guide(*pictures):
    from tests.test_teacher_guide import RAW

    raw = deepcopy(RAW)
    raw["art"] = {"scene": "a science classroom", "piece": None}
    for step, picture in zip(raw["steps"], pictures):
        step["picture"] = picture
    return tg.clean(raw)


def test_a_science_guide_never_shows_a_real_thing_as_counting_tiles_or_the_same_picture_twice():
    dots = {"type": "tiles", "rows": 3, "columns": 5, "filled": 15}
    tissue = {"type": "illustration", "show": CELLS}
    guide = _science_guide(dots, tissue, tissue)
    found = {f["where"]: f["what"] for f in tg.problems(guide, "Science")}
    assert "steps.1.picture" in found and "counting" in found["steps.1.picture"]
    assert "steps.3.picture" in found and "same picture as step 2" in found["steps.3.picture"]
    cleaned = tg.without(guide, tg.problems(guide, "Science"))
    assert [s["picture"] for s in cleaned["steps"]] == [None, tissue, None]

    three = _science_guide(tissue, {"type": "illustration", "show": MUSCLE}, {"type": "illustration", "show": NERVE})
    assert tg.problems(three, "Science") == []                                   # most steps may have their own
    assert [f["where"] for f in tg.problems(three, "Mathematics")] == ["steps.3.picture"]   # math keeps two
    from tests.test_teacher_guide import RAW
    assert tg.problems(tg.clean(RAW), "Mathematics") == []


def test_the_writer_is_told_a_science_step_shows_the_real_thing():
    system = tg._system()
    assert "a cell is never a square or a dot" in system and "under a microscope" in system
    assert "no cells, organs" not in system


def test_a_guide_s_step_pictures_are_painted_and_checked_and_the_page_calls_them_illustrations(monkeypatch):
    from src.lms_agents.tools.teacher_guide_pages import picture_html

    guide = _science_guide({"type": "illustration", "show": CELLS}, {"type": "illustration", "show": MUSCLE})
    asked = []

    def paint(shows, *, teacher_id, subject, grade=None, style="photo", image_client=None):
        asked.append((list(shows), subject, style))
        return {d: _made(n) for n, d in enumerate(shows, start=1) if d != MUSCLE}

    monkeypatch.setattr(lesson_photos, "paint", paint)
    monkeypatch.setattr(lesson_photos, "art", lambda made: ART if lesson_photos.made_of(made) else "")
    work = {"teacher_id": None, "subject": "Science", "grade_level": "6", "guide_art": {
        "wanted": tg.art_wanted(guide), "scene": ART}}
    art = tg.draw(work, guide, client=object())
    assert asked == [([CELLS, MUSCLE], "Science", "photo")]
    assert art["step1"] == ART and "step2" not in art and art["scene"] == ART            # the scene was kept
    html = picture_html(guide["steps"][0]["picture"], art, step=1, large=True)
    assert "data:image/jpeg;base64," in html and "<figcaption>Illustration</figcaption>" in html
    assert picture_html(guide["steps"][1]["picture"], art, step=2) == ""                # no picture, never a stand-in
