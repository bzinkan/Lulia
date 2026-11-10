"""The bundled picture library (Fluent UI Emoji, MIT: every picture as a
one-colour drawing and as a flat-colour one) and the visuals that draw from it.

The review set of 2026-11-09 asked `picture_choice` for 96 single nouns and got
the word "picture" in a box. Pictures of things now come from a closed, curated
vocabulary bundled in the repo: no network, no generation, the same drawing
every time. These tests cover the files themselves (every one is checked), the
file check that guards what gets bundled, the vocabulary rules, the rendering
rules (all or nothing for plain words, when a word is printed), the templates,
the slides and the prompt. No browser and no network are needed.

Run: docker compose exec api pytest tests/test_picture_library.py -v
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import picture_library as pl
from src.lms_agents.tools import slide_html_builder as shb
from src.lms_agents.tools import template_renderer as tr
from src.lms_agents.tools import visual_renderer as vr

PAGE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">%s</svg>'
PETS = {"type": "picture_choice", "options": ["cat", "dog", "fish"]}


# ---------------------------------------------------------------------------
# 1. The bundled files
# ---------------------------------------------------------------------------
def test_every_bundled_picture_is_a_checked_file():
    manifest = json.loads(pl.MANIFEST_PATH.read_text(encoding="utf-8"))
    pictures = manifest["pictures"]
    assert len(pictures) >= 380 and pl.picture_names() == list(pictures)
    assert manifest["source"]["license"] == "MIT" and re.fullmatch(r"[0-9a-f]{40}", manifest["source"]["ref"])
    licence = (pl.ASSET_DIR / "LICENSE-fluentui-emoji.txt").read_text(encoding="utf-8")
    assert "MIT License" in licence and "Microsoft Corporation" in licence          # the notice travels with the files
    files = set()
    for name, entry in pictures.items():
        text = (pl.ASSET_DIR / entry["file"]).read_text(encoding="utf-8")
        assert pl.check_svg(text) == [], name
        assert not re.search(r"<(script|style|image|use|text|foreignObject|a)\b|href|url\(|\bon\w+=", text), name
        assert set(re.findall(r'(?:fill|stroke)="([^"]+)"', text)) <= {"none", "currentColor", "#fff"}, name
        assert entry["from"].startswith(f"assets/{entry['folder']}/") and "High Contrast" in entry["from"], name
        assert entry["file"] not in files, name
        files.add(entry["file"])
        assert pl.picture_svg(name, 40), name
        # the same drawing in flat colour, under flat/ with the same file name
        flat = (pl.FLAT_DIR / entry["file"]).read_text(encoding="utf-8")
        assert pl.check_svg(flat, colours=True) == [], name
        assert not re.search(r"<(script|style|image|use|text|foreignObject|a|defs|filter|\w+Gradient)\b|href|url\(|\bon\w+=", flat), name
        assert all(re.fullmatch(r"none|#[0-9a-f]{6}", p) for p in re.findall(r'(?:fill|stroke)="([^"]+)"', flat)), name
        assert entry["flat_from"].startswith(f"assets/{entry['folder']}/") and "/Flat/" in entry["flat_from"], name
        assert pl.has_flat(name), name
    on_disk = {p.name for p in pl.ASSET_DIR.glob("*.svg")}
    assert on_disk == files                                                           # no stray drawing in the folder
    assert {p.name for p in pl.FLAT_DIR.glob("*.svg")} == files                       # every picture has both, nothing more
    total = sum((pl.ASSET_DIR / f).stat().st_size for f in files)
    assert total < 1_600_000                                                          # about 1.3 MB in the repo
    assert sum((pl.FLAT_DIR / f).stat().st_size for f in files) < 1_400_000           # and about 1.1 MB in flat colour


def test_the_file_check_refuses_anything_but_plain_shapes():
    good, problems = pl.normalize_svg(
        '<svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M1 1h4v4z" fill="#212121"/><path d="M2 2h1v1z" fill="white"/></svg>')
    assert problems == [] and 'fill="currentColor"' in good and 'fill="#fff"' in good
    assert 'width="32"' not in good and 'viewBox="0 0 32 32"' in good and pl.check_svg(good) == []
    bad = {
        "script": PAGE % '<script>alert(1)</script><path d="M0 0h1v1z"/>',
        "event attribute": PAGE % '<path d="M0 0h1v1z" onclick="x()"/>',
        "link": '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 32 32">'
                '<path d="M0 0h1v1z" xlink:href="http://example.com/x"/></svg>',
        "foreign content": PAGE % '<foreignObject><p>hi</p></foreignObject><path d="M0 0h1v1z"/>',
        "image": PAGE % '<image href="http://example.com/a.png"/><path d="M0 0h1v1z"/>',
        "style": PAGE % '<style>path{fill:url(http://example.com)}</style><path d="M0 0h1v1z"/>',
        "gradient": PAGE % '<defs><linearGradient id="g"/></defs><path d="M0 0h1v1z" fill="url(#g)"/>',
        "mask": PAGE % '<mask id="m"><path d="M0 0h1v1z"/></mask><path d="M0 0h1v1z" mask="url(#m)"/>',
        "a real clip": PAGE % '<g clip-path="url(#c)"><path d="M0 0h1v1z"/></g><defs><clipPath id="c"><rect width="8" height="8"/></clipPath></defs>',
        "text": PAGE % '<text>cat</text><path d="M0 0h1v1z"/>',
        "nothing drawn": PAGE % "<g/>",
        "doctype": '<!DOCTYPE svg [<!ENTITY a "b">]>' + PAGE % '<path d="M0 0h1v1z"/>',
        "not xml": "<svg><path></svg",
        "no viewBox": '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h1v1z"/></svg>',
        "too big": PAGE % ('<path d="' + "M0 0h1v1z" * 8000 + '"/>'),
    }
    for why, text in bad.items():
        for colours in (False, True):                                              # a flat-colour file is held to the same rules
            out, problems = pl.normalize_svg(text, colours=colours)
            assert problems and out == "", (why, colours)
    # a clip the size of the page is an export artefact: dropped, the drawing kept
    out, problems = pl.normalize_svg(
        PAGE % '<g clip-path="url(#c)"><path d="M0 0h1v1z" fill="#212121"/></g><defs><clipPath id="c"><rect width="32" height="32" fill="white"/></clipPath></defs>')
    assert problems == [] and "clip" not in out and "defs" not in out and "<path" in out
    assert pl.check_svg(PAGE % '<path d="M0 0h1v1z" fill="#212121"/>') == ["not stored in normalised form"]


def test_the_vocabulary_is_closed_and_exact():
    assert pl.resolve("cat") == "cat" and pl.resolve(" The Cats ") == "cat" and pl.resolve("FIREFIGHTER") == "firefighter"
    assert pl.resolve("chicken") == "hen" and pl.resolve("alligator") == "crocodile" and pl.resolve("t-rex") == "t-rex"
    assert pl.resolve("ice cream") == "ice cream" and pl.resolve("fire engine") == "fire truck"
    for word in ("mop", "jam", "mail carrier", "bus driver", "crossing guard", "hop", "jump", "stump", "catalog",
                 "ball next to box", "", None, 3):
        assert pl.resolve(word) is None and not pl.has_picture(word), word        # nothing is guessed
    words = [w for n, e in pl._manifest()["pictures"].items() for w in [n] + (e.get("also") or [])]
    assert len(words) == len(set(words))                                           # one word, one picture
    assert not [w for w in pl.picture_names() if vr.shape_name(w)]                 # a shape name is always the shape
    groups = pl.groups()
    assert set(groups) == {"animals", "food", "things", "clothes", "vehicles", "nature and places", "people", "body",
                           "actions and feelings"}
    assert sum(len(v) for v in groups.values()) == len(pl.picture_names())
    brief = pl.vocabulary_brief()
    assert "  animals: cat, dog, pig" in brief and "firefighter" in brief and brief.count("\n") == len(groups) - 1
    svg = pl.picture_svg("dog", 48, x=10, y=20)
    assert svg.startswith('<svg x="10.0" y="20.0" width="48" height="48" viewBox="0 0 32 32"') and "currentColor" in svg
    assert pl.picture_svg("mop") is None


# ---------------------------------------------------------------------------
# 2. Picture choices
# ---------------------------------------------------------------------------
def test_picture_choice_draws_library_pictures_with_their_words():
    out = vr.render_visual(PETS)
    assert out.count('<div class="pc-art pc-tile pic-c') == 3 and ">picture<" not in out
    for word in PETS["options"]:
        assert f'<div class="pc-word">{word}</div>' in out
    assert out == vr.render_visual(copy.deepcopy(PETS))                            # the same drawing every time
    assert 'class="pc-key"' not in vr.render_visual(vr.for_answer_key(PETS))       # the words are already there
    # "words": false for sound and "which one is a ..." questions; the key then names each picture
    quiet = {**PETS, "words": False}
    student = vr.render_visual(quiet)
    assert student.count("<svg") == 3 and 'class="pc-word"' not in student and "pc-drawn" in student
    assert not re.search(r">(cat|dog|fish)<", student)
    key = vr.render_visual(vr.for_answer_key(quiet))
    assert key.count('class="pc-key"') == 3 and '<div class="pc-key">dog</div>' in key
    # other words for the same drawing print as the teacher wrote them
    assert '<div class="pc-word">chicken</div>' in vr.render_visual({"type": "picture_choice", "options": ["chicken", "duck"]})


def test_plain_words_are_drawn_all_or_nothing():
    """"Which is the naming word? cat / run / big": if cat and run had pictures
    and big did not, the pictures would mark the answer."""
    grammar = vr.render_visual({"type": "picture_choice", "options": ["cat", "run", "big"]})
    assert "<svg" not in grammar and grammar.count('class="pc-card"') == 3
    helpers = vr.render_visual({"type": "picture_choice", "options": ["firefighter", "mail carrier", "doctor"]})
    assert "<svg" not in helpers and '<div class="pc-word">mail carrier</div>' in helpers
    scene = vr.render_visual({"type": "picture_choice", "options": ["tall green plant in warm sunny window", "sun"]})
    assert "<svg" not in scene
    assert not vr.choices_are_drawn({"options": ["cat", "run", "big"]}) and vr.choices_are_drawn(PETS)
    # an explicit {"picture": ...} is the model's own choice and is always drawn when it exists
    explicit = vr.render_visual({"type": "picture_choice",
                                 "options": [{"picture": "firefighter"}, {"picture": "doctor", "label": "Dr. Lee"},
                                             {"picture": "mail carrier"}]})
    assert explicit.count("<svg") == 2 and '<div class="pc-word">Dr. Lee</div>' in explicit
    assert '<div class="pc-word">mail carrier</div>' in explicit                   # no picture: the word


def test_pictures_beside_shapes_and_clocks_carry_no_words():
    mixed = {"type": "picture_choice", "options": ["circle", "ball"]}              # "Circle the flat shape."
    student = vr.render_visual(mixed)
    assert student.count("<svg") == 2 and 'class="pc-word"' not in student
    key = vr.render_visual(vr.for_answer_key(mixed))
    assert '<div class="pc-key">circle</div>' in key and '<div class="pc-key">ball</div>' in key
    forced = vr.render_visual({**mixed, "words": True})
    assert '<div class="pc-word">ball</div>' in forced and '<div class="pc-word">circle</div>' not in forced


# ---------------------------------------------------------------------------
# 3. A row of pictures, and counting
# ---------------------------------------------------------------------------
def test_pictures_row_names_nothing_on_the_student_copy():
    one = {"type": "pictures", "items": ["butterfly"]}
    student = vr.render_visual(one)
    assert student.count("<svg") == 2 and "<text" not in student                   # the row and the drawing in it
    assert ">butterfly</text>" in vr.render_visual(vr.for_answer_key(one))
    assert ">butterfly</text>" in vr.render_visual({**one, "words": True})
    row = {"type": "pictures", "letters": True, "items": ["cat", {"picture": "dog", "label": "Max"}, "apple", "zzz"]}
    out = vr.render_visual(row)
    assert out.count("<svg") == 4 and ">A</text>" in out and "B · Max" in out and ">zzz</text>" in out
    assert ">cat<" not in out and "· cat" not in out
    key = vr.render_visual(vr.for_answer_key(row))
    assert "A · cat" in key and "B · Max" in key and "C · apple" in key
    assert "no pictures" in vr.render_visual({"type": "pictures"})
    assert len(vr._picture_items({"items": ["cat"] * 40})) == 24
    assert vr._picture_items({"picture": "cat"})[0]["name"] == "cat"
    assert vr.natural_width({"type": "pictures", "items": ["cat", "dog", "fish"]}) == 308
    for t in ("pictures", "picture"):
        assert vr.VISUAL_HANDLERS[t] is vr._render_pictures
    assert "pictures" in vr.supported_visual_types() and "pictures" in vr.KEY_REVEAL_TYPES


def test_a_caption_never_names_the_one_picture_shown():
    cat = {"type": "pictures", "items": ["cat"]}
    assert "visual-label" not in vr.render_visual({**cat, "label": "A cat"})
    assert "A cat" in vr.render_visual(vr.for_answer_key({**cat, "label": "A cat"}))
    assert "What sound does it start with?" in vr.render_visual({**cat, "label": "What sound does it start with?"})
    assert "A cat" in vr.render_visual({**cat, "words": True, "label": "A cat"})    # the word is printed anyway


def test_counting_objects_counts_real_things():
    apples = vr.render_visual({"type": "counting_objects", "count": 6, "icon": "apple"})
    assert apples.count("<svg") == 7 and "currentColor" in apples                  # the row and six apples
    assert apples.count(pl.picture_svg("apple", 40, x=6, y=6)) == 1
    stars = vr.render_visual({"type": "counting_objects", "count": 6, "icon": "star"})
    assert stars.count("<svg") == 1 and stars.count("<polygon") == 6               # the built-in icons are unchanged
    assert vr.render_visual({"type": "counting_objects", "count": 3, "icon": "mop"}).count("<circle") == 3
    assert vr.render_visual({"type": "counting_objects", "count": 3}).count("<circle") == 3


# ---------------------------------------------------------------------------
# 4. Templates, slides, prompt
# ---------------------------------------------------------------------------
def _sheet() -> dict:
    return {
        "title": "Animals and Sounds", "instructions": "Look at each picture.",
        "questions": [
            {"question_number": 1, "question_text": "Which one says moo?", "answer": "the cow", "difficulty": "easy",
             "standard_code": "K.L.1", "visual": {"type": "picture_choice", "options": ["cow", "duck", "pig"], "words": False}},
            {"question_number": 2, "question_text": "What is this?", "answer": "a frog", "difficulty": "easy",
             "standard_code": "K.L.1", "visual": {"type": "pictures", "items": ["frog"]}},
            {"question_number": 3, "question_text": "How many are there?", "answer": "4", "difficulty": "easy",
             "standard_code": "K.CC.5", "visual": {"type": "counting_objects", "count": 4, "icon": "banana"}},
        ],
    }


@pytest.mark.parametrize("template", ["worksheet", "exit_ticket", "quiz_test", "homework_packet", "task_cards", "study_guide"])
def test_templates_draw_pictures_and_name_them_only_on_the_key(template):
    content = _sheet()
    before = copy.deepcopy(content)
    student = tr.render_template(template, content)
    key = tr.render_template(template, content, answer_key=True)
    copies = 2 if student.count("Which one says moo?") == 2 else 1                   # a short exit ticket prints twice
    assert student.count('<div class="pc-art pc-tile pic-c') == 3 * copies, template
    assert 'class="pc-key"' not in student and '<div class="pc-key">cow</div>' in key, template
    assert ">frog</text>" not in student and ">frog</text>" in key, template
    assert student.count(pl.picture_svg("banana", 40, x=6, y=6)) == copies, template
    assert ">picture<" not in student and 'class="visual-placeholder"' not in student, template
    assert content == before and student == tr.render_template(template, content), template


def test_slides_show_the_pictures():
    content = _sheet()
    content["deck"] = {"objective": "I can name animals.", "teach": [], "worked_example": {}}
    wo = {"grade_level": "K", "subject": "ELA"}
    student = {s["n"]: s["body"] for s in shb.deck_slides(content, wo) if s["kind"] == "practice"}
    teacher = {s["n"]: s["body"] for s in shb.deck_slides(content, wo, teacher=True) if s["kind"] == "practice"}
    assert 'class="pc-row pc-drawn"' in student[1] and student[1].count('<svg width="80"') == 3
    assert 'class="pc-key"' not in student[1] and 'class="pc-key"' in teacher[1]
    assert 'width="100%" height="100%"' in student[2] and ">frog</text>" not in student[2] and ">frog</text>" in teacher[2]
    assert "pictures" in shb._BIG_VISUALS
    assert shb._choice_options(PETS) == [] and shb._choice_options({"options": ["cat", "run", "big"]}) == ["cat", "run", "big"]
    htmls = shb.build_slide_htmls({"title": "t", "questions": [{"question_text": "Which is a pet?", "visual": PETS}]},
                                  None, {"grade_level": "K", "subject": "ELA"})
    assert 'class="drawn-choices"' in htmls[1] and htmls[1].count('<svg width="80"') == 3


def test_the_prompt_lists_exactly_the_pictures_that_exist():
    rules = crew._CONTENT_STATIC_RULES
    assert "<<PICTURE LIST>>" not in rules and "PICTURE LIST (every picture that exists" in rules
    listed = rules.split("PICTURE LIST (every picture that exists", 1)[1].split("\n\n", 1)[0]
    names = [n.strip() for line in listed.splitlines()[1:] for n in line.split(":", 1)[1].split(",")]
    assert names == pl.picture_names()                                             # nothing more, nothing less
    assert '"type": "pictures"' in rules and '"words": false hides the words' in rules
    assert "the whole row prints as plain words" in rules and '"icon": "apple"' in rules
    assert rules == crew._CONTENT_STATIC_RULES and len(listed) < 4000              # static text: the cached block
    old = {"questions": [{"question_number": 1, "question_text": "Which is a pet?", "answer": "cat",
                          "difficulty": "easy", "standard_code": "K.L.1"}]}
    for visual in (PETS, {"type": "pictures", "items": ["cat"]}, {"type": "counting_objects", "count": 3, "icon": "cat"}):
        new = copy.deepcopy(old)
        new["questions"][0]["visual"] = copy.deepcopy(visual)
        _, _, errors = refiner.normalize_and_check(old, new, refiner.parse_intent("give question 1 a picture", "worksheet", 1))
        assert not [e for e in errors if "visual" in e], visual


# ---------------------------------------------------------------------------
# 5. Settled in code when a sheet is written (the first live sheet got these wrong)
# ---------------------------------------------------------------------------
def test_fresh_content_is_tidied_and_unlisted_words_are_reported():
    content = {"questions": [
        {"question_number": 1, "question_text": "Which picture starts with the sound /c/?", "answer": "cat",
         "visual": {"type": "picture_choice", "letters": True, "options": ["cat", "sun", "pig"]}},
        {"question_number": 2, "question_text": "Which picture starts with the sound /m/?", "answer": "mop",
         "visual": {"type": "picture_choice", "options": ["mop", "hen", "pig"]}},
        {"question_number": 3, "question_text": "Circle the clock that shows 3:00.", "answer": "B",
         "visual": {"type": "picture_choice", "letters": True, "options": [{"clock": "2:00"}, {"clock": "3:00"}]}},
        {"question_number": 4, "question_text": "Which word names an animal?", "answer": "cat",
         "visual": {"type": "picture_choice", "options": ["cat", "run", "big"]}},
        {"question_number": 5, "question_text": "Which picture rhymes with log?", "answer": "dog",
         "visual": {"type": "picture_choice", "options": ["dog", "cat", "sun"], "words": True}},
        {"question_number": 6, "question_text": "Which picture shows a pet?", "answer": "the dog",
         "visual": {"type": "picture_choice", "options": ["dog", "bus", "sun"]}},
        {"question_number": 7, "question_text": "How many are there?", "answer": "3", "visual": {"type": "ten_frame", "value": 3}},
    ]}
    changes = vr.tidy_picture_choices(content)
    v = [q["visual"] for q in content["questions"]]
    assert "letters" not in v[0] and v[0]["words"] is False                        # a sound question: no words, no stray letters
    assert "words" not in v[1]                                                     # the row prints as words anyway (mop)
    assert v[2]["letters"] is True and "words" not in v[2]                         # the answer names a letter: kept
    assert "words" not in v[3] and "words" not in v[5]                             # not a question about sounds
    assert v[4]["words"] is True                                                   # the model's own choice stands
    assert len(changes) == 2 and "question 1" in changes[0]
    assert vr.tidy_picture_choices(content) == []                                  # settles in one pass
    assert vr.tidy_picture_choices({}) == [] and vr.tidy_picture_choices(None) == []
    student = vr.render_visual(v[0])
    assert student.count("<svg") == 3 and 'class="pc-word"' not in student and 'class="pc-letter"' not in student
    assert vr.unlisted_picture_options(content) == ["Question 2: no picture for 'mop'"]
    assert vr.unlisted_picture_options({"questions": [content["questions"][3]]}) == []   # a words question is left alone


def test_the_crew_tidies_what_it_writes_and_tells_the_next_round():
    import inspect
    assert "tidy_picture_choices(result)" in inspect.getsource(crew.run_content_agent)
    qa = inspect.getsource(crew.run_qa_agent)
    assert "unlisted_picture_options(content_output)" in qa and "PICTURE LIST" in qa
    post_check = qa.split("unlisted = unlisted_picture_options(content_output)", 1)[1].split("log.info(f\"[QA Agent] Score", 1)[0]
    assert 'result["approved"]' not in post_check and 'result["score"]' not in post_check   # it never rejects a sheet by itself
    rules = crew._CONTENT_STATIC_RULES
    assert '{"type": "picture_choice", "options": ["cat", "sun", "pig"], "words": false}' in rules
    assert "Add it ONLY when the answer is given as a letter" in rules


def test_the_prompt_offers_short_words_for_phonics():
    """The second live sheet used gum, fin and kid (no pictures) because the
    kindergarten pack wants three-letter words. The prompt now lists the short
    words that do have pictures and says what to do when none fits."""
    short = pl.short_words()
    assert {"cat", "hen", "bus", "sun", "bed", "web", "pig"} <= set(short) and all(len(w) == 3 for w in short)
    assert all(pl.has_picture(w) for w in short) and "mop" not in short and "gum" not in short
    rules = crew._CONTENT_STATIC_RULES
    assert "<<SHORT PICTURE WORDS>>" not in rules
    assert "Three-letter words on the list (for phonics items that need short words): " + ", ".join(short) in rules
    assert "change the target\nsound or the question. NEVER put an unlisted word in a picture question" in rules


def test_cards_and_drawings_take_their_colours_from_the_theme():
    """Page looks (cut paper for K-2, workbook for 3-5) recolour a sheet through
    the --t-* variables. A fixed grey on a card border or a label would stay
    grey on a brown-ink page, so none is allowed in the picture-card rules, and
    every library picture is drawn in the ink variable."""
    css = vr.get_visual_css()
    cards = css[css.index(".pc-row {"):css.index(".hotspot-diagram")]
    assert "border: 2px solid var(--t-text," in cards and "color: var(--t-text," in cards
    without_fallbacks = cards
    while "var(--t-" in without_fallbacks:                                        # drop var(--t-x, #fallback)
        start = without_fallbacks.index("var(--t-")
        without_fallbacks = without_fallbacks[:start] + "VAR" + without_fallbacks[without_fallbacks.index(")", start) + 1:]
    assert "#" not in without_fallbacks and "rgb" not in without_fallbacks
    for word in ("grey", "gray", "black", "white"):
        assert word not in without_fallbacks
    drawn = vr.render_visual(PETS)
    assert drawn.count('style="color:var(--t-text, #1C1917)"') == 3 and "currentColor" in drawn
    assert 'style="color:#3b2a1e"' in pl.picture_svg("cat", 40, color="#3b2a1e")   # a caller may name the ink outright


def test_pictures_sit_on_a_tile_a_look_can_colour():
    cards = vr.render_visual(PETS)
    for slot in ("c0", "c1", "c2"):
        assert f'<div class="pc-art pc-tile pic-{slot}"><svg' in cards
    mixed = vr.render_visual({"type": "picture_choice", "options": [{"shape": "circle"}, {"clock": "3:00"}, {"picture": "cat"}]})
    assert mixed.count("pc-tile") == 1                                              # shapes and clocks get no tile
    row = vr.render_visual({"type": "pictures", "items": ["cat", "dog", "zzz"]})
    assert row.count('<rect class="pic-tile pic-c') == 2 and 'fill="var(--pic-tile, transparent)"' in row   # invisible by default
    assert ".pic-tile { rx: var(--pic-tile-radius, 0); }" in vr.get_visual_css()   # a row's tile rounds like a card's
    assert "pic-tile" not in vr.render_visual({"type": "counting_objects", "count": 3, "icon": "apple"})


# ---------------------------------------------------------------------------
# 6. Flat colour: the second style of every picture, hidden unless a look shows it
# ---------------------------------------------------------------------------
def test_a_flat_colour_file_keeps_its_colours_and_loses_its_effects():
    flat, problems = pl.normalize_svg(
        '<svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M1 1h4v4z" fill="#F3C07B"/><path d="M2 2h1v1z" fill="white"/><path d="M3 3h1v1z" stroke="#abc"/></svg>',
        colours=True)
    assert problems == [] and 'fill="#f3c07b"' in flat and 'fill="#ffffff"' in flat and 'stroke="#aabbcc"' in flat
    assert "currentColor" not in flat and pl.check_svg(flat, colours=True) == []
    assert pl.check_svg(flat) == ["not stored in normalised form"]                 # it is not a one-colour file
    assert pl.normalize_svg(PAGE % '<path d="M0 0h1v1z" fill="currentColor"/>', colours=True)[1]   # ink has no place in one
    # the effects a few Flat drawings carry (violin: gradients, teacher: a drop shadow) are flattened
    effects = PAGE % (
        '<path d="M0 0h1v1z" fill="url(#solid)"/><path d="M5 5h1v1z" fill="url(#shade)"/>'
        '<g filter="url(#shadow)"><path d="M9 9h1v1z" fill="#F59F00"/></g>'
        '<defs><linearGradient id="solid"><stop offset="0" stop-color="#413E44"/><stop offset="1" stop-color="#31243C"/></linearGradient>'
        '<linearGradient id="shade"><stop offset="0" stop-color="#201728"/><stop offset="1" stop-color="#3B3244" stop-opacity="0"/></linearGradient>'
        '<filter id="shadow"><feOffset dy="4"/><feGaussianBlur stdDeviation="2"/></filter></defs>')
    out, problems = pl.normalize_svg(effects, colours=True)
    assert problems == [] and 'fill="#413e44"' in out and 'fill="#f59f00"' in out   # a gradient becomes its first colour
    assert "M5 5" not in out and out.count("<path") == 2                            # shading that fades out is left out
    assert not re.search(r"url\(|filter|defs|Gradient|stop", out)
    assert pl.normalize_svg(effects)[1]                                             # a one-colour file is never flattened
    for unknown in ('fill="url(#nowhere)"', 'filter="url(#nowhere)"', 'mask="url(#shadow)"'):
        assert pl.normalize_svg(PAGE % f'<path d="M0 0h1v1z" {unknown}/>', colours=True)[1], unknown


def test_every_picture_is_drawn_in_two_layers_and_only_the_ink_one_shows():
    cat = pl.picture_svg("cat", 40)
    assert cat.count('<g class="pic-ink">') == 1 and cat.count('<g class="pic-flat" display="none">') == 1
    ink, flat = cat.split('<g class="pic-flat" display="none">')
    assert "currentColor" in ink and "currentColor" not in flat and re.search(r'fill="#[0-9a-f]{6}"', flat)
    assert "display:" not in cat          # hidden by SVG attribute: a look's stylesheet can outrank that, not an inline style
    for name in pl.picture_names():
        svg = pl.picture_svg(name, 40)
        assert svg.count('class="pic-ink"') == 1 and svg.count('class="pic-flat" display="none"') == 1, name
    # one Flat drawing sits on a slightly taller page than its one-colour twin: it is fitted into the same box
    assert '<g class="pic-flat" display="none"><svg x="0" y="0" width="32" height="32" viewBox="0 0 32 33">' in pl.picture_svg("swan")
    # wherever a picture is drawn, both layers are there
    assert vr.render_visual(PETS).count('class="pic-flat" display="none"') == 3
    assert vr.render_visual({"type": "pictures", "items": ["cat", "dog", "zzz"]}).count('class="pic-flat" display="none"') == 2
    apples = vr.render_visual({"type": "counting_objects", "count": 6, "icon": "apple"})
    assert apples.count('class="pic-ink"') == 6 and apples.count('class="pic-flat" display="none"') == 6
    student = tr.render_template("worksheet", _sheet())
    assert student.count('class="pic-flat" display="none"') == student.count('class="pic-ink"') == 8   # 3 + 1 + 4
    # nothing here turns colour on: that is a look's rule, in the look's stylesheet
    assert "pic-flat" not in vr.get_visual_css() and "pic-ink" not in vr.get_visual_css()
    assert "pic-flat" not in student.split("</head>", 1)[0]


def test_a_picture_without_its_flat_file_is_the_ink_drawing_alone(tmp_path, monkeypatch):
    """A look hides .pic-ink to show colour. A picture whose flat file is gone
    must not carry that class, or the look would leave an empty box."""
    monkeypatch.setattr(pl, "FLAT_DIR", tmp_path)
    pl._drawing.cache_clear()
    try:
        cat = pl.picture_svg("cat", 40)
        assert cat and "pic-ink" not in cat and "pic-flat" not in cat and "currentColor" in cat
        assert not pl.has_flat("cat") and pl.has_picture("cat")
    finally:
        monkeypatch.undo()
        pl._drawing.cache_clear()
    assert pl.has_flat("cat")


# ---------------------------------------------------------------------------
# 7. With the page layout and the looks (Phases 38 and 39)
# ---------------------------------------------------------------------------
def _sounds(items) -> list[dict]:
    qs = [{"question_number": i, "question_text": "Which picture starts with the sound /b/?", "answer": "bed",
           "visual": {"type": "picture_choice", "options": ["cup", "bed", "pig"], "words": False}} for i in range(1, 9)]
    qs[3] = {"question_number": 4, "question_text": "Say the word. What is the first sound?", "answer": "/p/",
             "visual": {"type": "pictures", "items": items}}
    return qs


def test_a_row_of_pictures_joins_two_across_by_its_width():
    """A worksheet prints two across when every visual reads at half the page. A
    `pictures` row is as wide as what it holds, so it is measured like clocks and
    shapes. Before, one "what is this?" question sent a kindergarten sheet back
    to one column and a third page."""
    assert "pictures" in tr._MEASURED_VISUALS and "pictures" not in tr._NARROW_VISUALS
    assert tr.two_column(_sounds(["pig"])) and tr.two_column(_sounds(["cat", "dog", "hen", "pig"]))
    assert not tr.two_column(_sounds(["cat", "dog", "hen", "pig", "cow"]))        # five across needs the page
    assert vr.natural_width({"type": "pictures", "items": ["cat"] * 4}) <= tr.HALF_WIDTH_PX < vr.natural_width({"type": "pictures", "items": ["cat"] * 5})
    page = tr.render_template("worksheet", {"title": "Beginning Sounds", "questions": _sounds(["pig"])})
    assert page.count('class="q-row') == 4                                         # eight questions, two to a row


def test_the_k2_look_shows_colour_and_every_other_sheet_shows_ink():
    """The switch itself is a stylesheet rule of the cut-paper look; the layers
    are the same on every sheet, so a stored sheet needs no re-generation."""
    content = {"title": "Beginning Sounds", "questions": _sounds(["pig"])}
    k = tr.render_template("worksheet", content, meta={"grade": "K", "subject": "ELA"})
    g4 = tr.render_template("worksheet", content, meta={"grade": "4", "subject": "ELA"})
    classic = tr.render_template("worksheet", content)
    for page in (k, g4, classic):
        assert page.count('<g class="pic-flat" display="none">') == page.count('<g class="pic-ink">') == 22   # 7 rows of 3, and the pig
    assert "body.look-cut_paper .pic-flat { display: inline; }" in k and "body.look-cut_paper .pic-ink { display: none; }" in k
    assert 'class="sheet-body look-cut_paper"' in k and "look-cut_paper" not in g4 + classic
    for page in (g4, classic):
        assert ".pic-flat" not in page and ".pic-ink" not in page                  # no rule: the ink layer shows
