"""Real photos of the specimens taught most (Phase 177).

Brian, 2026-12-06: "Start item 4". Cheek cells, onion skin, the main tissues, blood, a leaf cut across, pond life and a
few rocks come from a small library of real photographs a person chose once, kept in the repo with their credits:
public domain or CC0 first, CC BY only with its credit wherever it prints, nothing share-alike or non-commercial. A week's
figures may be one of them, and a slide or guide picture that names one of them gets the photo once the judge says it
fits; everything else is a Sunburst painting captioned Illustration, as before.

Covered here: the library itself (files, hashes, licences, credits), which photo some words name, the print copy, a
week's figures, lesson pictures, and every place a photo prints carrying its credit.
No model, no Sunburst, no network: the judge and storage are stood in for.
Run: docker compose exec api pytest tests/test_specimen_photos.py -v
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json
import shutil
import zipfile
from copy import deepcopy
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from src.lms_agents.tools import lesson_photos
from src.lms_agents.tools import specimen_photos as sp
from src.lms_agents.tools import week_figures as wf
from src.lms_agents.tools.template_renderer import render_template
from tests.test_week_figures import CHEEK, FIG_A, SCI6, WEEK_DAYS, _sheet, pictures  # noqa: F401 - pictures is a fixture

ROOT = Path(__file__).resolve().parent.parent
CHEEK_CREDIT = "Photo: Daliasalloum, CC BY 4.0"
BCC_CREDIT = "Photo: Berkshire Community College, CC0"
BLOOD = "A drop of human blood under a classroom microscope: red blood cells and a few white blood cells"
SKIN = "Skin cells packed tightly side by side, seen under a classroom microscope"


def _photo_figure(letter="A", photo="cheek_cells", caption="Cheek cells"):
    w, h = sp.size(photo)
    return {"letter": letter, "caption": caption, "show": sp.described(photo), "job": "look", "photo": photo, "w": w, "h": h}


PHOTO_A = _photo_figure()


# ---------------------------------------------------------------------------
# 1. The library
# ---------------------------------------------------------------------------
def test_every_photo_may_be_used_in_lulia_and_says_whose_it_is():
    entries = sp.read_manifest_file()["specimens"]
    assert len(entries) >= 25 and list(sp.library()) == list(entries)        # nothing in it was refused
    for pid, entry in entries.items():
        assert sp.problems(pid, entry) == []
        credit = entry["credit"]
        assert credit["licence"] in {"CC0", "CC BY 2.0", "CC BY 4.0"}
        assert credit["page"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert sp.credit(pid) == f"Photo: {credit['short_author']}, {credit['licence']}"
        with Image.open(sp.ASSET_DIR / entry["file"]) as im:
            assert im.size == (entry["w"], entry["h"]) and max(im.size) <= 1000 and not im.info.get("exif")
        assert len(base64.b64encode(sp.raw(pid))) <= lesson_photos._ART_LIMIT     # it fits inside a slide or a page
    assert {e["kind"] for e in entries.values()} == {"microscope", "rock", "mineral"}
    # What item 4 asked for: cheek cells, onion skin, the main tissues, blood, a leaf section, pond life, a few rocks.
    for pid in ("cheek_cells", "onion_skin", "simple_columnar", "skeletal_muscle", "cardiac_muscle", "smooth_muscle",
                "neuron", "compact_bone", "blood", "leaf_section", "paramecium", "granite", "basalt", "sandstone",
                "shale", "limestone"):
        assert sp.is_id(pid), pid
    # The folder holds the photos, the manifest and the credits, and nothing else.
    files = {p.name for p in sp.ASSET_DIR.iterdir()}
    assert files == {e["file"] for e in entries.values()} | {"manifest.json", "README.md"}
    readme = (sp.ASSET_DIR / "README.md").read_text(encoding="utf-8")
    assert all(e["file"] in readme and e["credit"]["page"] in readme and e["credit"]["licence_url"] in readme
               for e in entries.values())


def test_the_build_script_s_table_and_the_library_agree():
    spec = importlib.util.spec_from_file_location("build_specimen_library", ROOT / "scripts" / "build_specimen_library.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    entries = sp.read_manifest_file()["specimens"]
    assert [p["id"] for p in build.PICKS] == list(entries)
    for pick in build.PICKS:
        made = build.entry_for(pick, entries[pick["id"]]["w"], entries[pick["id"]]["h"], entries[pick["id"]]["sha256"])
        assert made == entries[pick["id"]], pick["id"]
        assert sp.licence_ok(pick["licence"][0])


def test_only_licences_lulia_may_sell_under_are_allowed():
    for ok in ("CC0", "CC0 1.0", "Public domain", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0"):
        assert sp.licence_ok(ok), ok
    for bad in ("CC BY-SA 4.0", "CC BY-SA 2.0", "CC BY-NC 2.0", "CC BY-ND 4.0", "CC BY-NC-SA 3.0", "GFDL", "",
                "All rights reserved", "CC BY 4.0 SA", "CC BY", None):
        assert not sp.licence_ok(bad), bad
    granite = deepcopy(sp.get("granite"))
    shared = {**granite, "credit": {**granite["credit"], "licence": "CC BY-SA 2.0"}}
    assert any("not one Lulia may use" in p for p in sp.problems("granite", shared, check_file=False))
    nameless = {**granite, "credit": {**granite["credit"], "short_author": " "}}
    assert sp.problems("granite", nameless, check_file=False) == ["granite: credit has no short_author"]


@pytest.fixture
def small_library(tmp_path, monkeypatch):
    """A library of three photos in a folder of its own: one sound, one whose file changed, one with no author."""
    entries = deepcopy({k: v for k, v in sp.read_manifest_file()["specimens"].items()
                        if k in ("cheek_cells", "granite", "blood")})
    for entry in entries.values():
        shutil.copy(sp.ASSET_DIR / entry["file"], tmp_path / entry["file"])
    (tmp_path / "granite.jpg").write_bytes((tmp_path / "granite.jpg").read_bytes() + b"changed")
    entries["blood"]["credit"]["author"] = ""
    (tmp_path / "manifest.json").write_text(json.dumps({"specimens": entries}), encoding="utf-8")
    monkeypatch.setattr(sp, "ASSET_DIR", tmp_path)
    for cached in (sp.library, sp._colour, sp._ink):
        cached.cache_clear()
    yield tmp_path
    for cached in (sp.library, sp._colour, sp._ink):
        cached.cache_clear()


def test_a_photo_whose_file_changed_or_whose_credit_is_incomplete_is_never_used(small_library):
    assert sp.ids() == ["cheek_cells"]
    assert sp.raw("granite") == b"" and sp.credit("blood") == "" and sp.uri("blood") == ""
    assert sp.match("A drop of blood under a microscope") is None
    assert lesson_photos.made_of({"photo": "granite"}) is None


# ---------------------------------------------------------------------------
# 2. Which photo some words name
# ---------------------------------------------------------------------------
def test_a_description_names_one_photo_or_none():
    assert sp.match("Three cheek cells stained blue, as seen under a classroom microscope") == "cheek_cells"
    # A person's own cells are still the specimen; a person in the picture is a scene (the real run's miss).
    assert sp.match("Cheek cells from the inside of a person's mouth, stained blue") == "cheek_cells"
    assert sp.match("A student’s blood smear under a microscope") == "blood"
    assert sp.match("Onion root tip cells, a few of them dividing") == "root_tip"          # not onion skin
    assert sp.match("A piece of vesicular basalt full of round holes") == "vesicular_basalt"   # not basalt
    assert sp.match("A lilac leaf cut across, seen under a microscope") == "leaf_section"
    assert sp.match(BLOOD) == "blood"
    assert sp.match("Cross-section of a leaf with its palisade cells") == "leaf_section"
    for nothing in ("A labeled diagram of a cheek cell", "Compare cheek cells with onion skin cells",
                    "A piece of granite beside a piece of basalt", "A student looking into a microscope at cheek cells",
                    "Long striped muscle fibres lying side by side", SKIN, "", None):
        assert sp.match(nothing) is None, nothing


def test_a_week_is_offered_the_photos_its_words_name_then_those_its_topics_touch():
    cells = sp.offer("What cells look like. Topic: cells. Objective: compare cheek cells and onion skin cells")
    assert set(cells[:2]) == {"cheek_cells", "onion_skin"} and "paramecium" in cells and "granite" not in cells
    rocks = sp.offer("Igneous rocks: granite and obsidian. Topic: the rock cycle")
    assert set(rocks[:2]) == {"granite", "obsidian"} and "basalt" in rocks and "cheek_cells" not in rocks
    assert sp.offer("Adding fractions with like denominators") == []
    assert len(sp.offer("cells tissues muscle bone blood nerve rocks minerals leaf")) == sp.OFFER_LIMIT
    lines = sp.catalog_lines(["cheek_cells", "unicorn"])
    assert lines.startswith('- "cheek_cells": Cheek cells, under a microscope, stained blue. Shows: Three flat')
    assert "unicorn" not in lines


# ---------------------------------------------------------------------------
# 3. The print copy and the credits
# ---------------------------------------------------------------------------
def test_the_print_copy_keeps_red_cells_light_where_plain_grey_would_darken_them():
    im = Image.new("RGB", (300, 100), "white")
    draw = ImageDraw.Draw(im)
    draw.rectangle([100, 0, 199, 99], fill=(220, 40, 60))      # a red cell
    draw.rectangle([200, 0, 299, 99], fill=(90, 40, 120))      # a purple nucleus
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=95)
    grey = Image.open(io.BytesIO(sp.make_ink(out.getvalue(), "grey")))
    red = Image.open(io.BytesIO(sp.make_ink(out.getvalue(), "red")))
    assert grey.mode == red.mode == "L"
    assert grey.getpixel((150, 50)) < 90 and red.getpixel((150, 50)) > 170 and red.getpixel((250, 50)) < 40
    # A deep blue stain: plain grey prints it near black; "light" lifts it so a darker nucleus still stands out.
    blue = Image.new("RGB", (300, 100), "white")
    ImageDraw.Draw(blue).rectangle([100, 0, 199, 99], fill=(60, 70, 200))
    ImageDraw.Draw(blue).rectangle([200, 0, 299, 99], fill=(20, 20, 90))
    out = io.BytesIO()
    blue.save(out, format="JPEG", quality=95)
    plain = Image.open(io.BytesIO(sp.make_ink(out.getvalue(), "grey")))
    light = Image.open(io.BytesIO(sp.make_ink(out.getvalue(), "light")))
    assert light.getpixel((150, 50)) - plain.getpixel((150, 50)) > 30
    assert light.getpixel((150, 50)) - light.getpixel((250, 50)) > 40 and light.getpixel((20, 50)) > 240
    assert sp.get("cheek_cells")["ink"] == sp.get("neuron")["ink"] == "light"
    with Image.open(io.BytesIO(sp.raw("blood", ink=True))) as blood:
        assert blood.mode == "L" and blood.size == sp.size("blood")
    assert sp.raw("unicorn") == b"" and sp.uri("cheek_cells").startswith("data:image/jpeg;base64,/9j/")


def test_credits_name_the_author_and_licence_and_the_full_credit_says_where_and_what_changed():
    assert sp.credit("granite") == "Photo: James St. John, CC BY 2.0" and sp.credit("unicorn") == ""
    assert sp.credits_line(["granite", "basalt", "onion_skin"]) == "Photos: James St. John, CC BY 2.0; " \
                                                                   "Berkshire Community College, CC0"
    assert sp.credits_line(["granite"]) == "Photo: James St. John, CC BY 2.0" and sp.credits_line(["unicorn"]) == ""
    full = sp.full_credit("conglomerate")
    assert "James St. John" in full and "CC BY 2.0 (https://creativecommons.org/licenses/by/2.0/)" in full
    assert "Wikimedia Commons (https://commons.wikimedia.org/wiki/File:" in full and full.endswith("cropped and resized.")
    assert sp.full_credit("granite").endswith("; resized.")


# ---------------------------------------------------------------------------
# 4. A week's figures
# ---------------------------------------------------------------------------
def test_the_chooser_is_offered_the_week_s_photos():
    photos = wf.photos_for(WEEK_DAYS)
    assert "cheek_cells" in photos and "granite" not in photos
    asked = wf.prompt(WEEK_DAYS, "6", "Science", photos)
    assert "REAL PHOTOS" in asked and '- "cheek_cells": Cheek cells' in asked and "no \"after\" changes a photo" in asked
    assert "REAL PHOTOS" not in wf.prompt(WEEK_DAYS, "6", "Science")


def test_code_keeps_only_photos_it_offered_each_once_and_never_changes_one():
    raw = {"figures": [
        {"letter": "A", "photo": "cheek_cells", "caption": "Cheek cells", "job": "look", "days": ["mon"]},
        {"letter": "B", "photo": "granite", "caption": "Granite", "days": ["mon"]},                  # not offered
        {"letter": "C", "photo": "cheek_cells", "caption": "Cheek cells again", "days": ["tue"]},     # twice
        {"letter": "D", "show": CHEEK, "caption": "A torn cell", "job": "after", "of": "A",
         "change": "a tear across the middle", "days": ["tue"]},                                      # changes a photo
        {"letter": "E", "photo": "\"onion_skin\"", "caption": "Onion skin", "job": "after", "of": "A",
         "change": "something", "days": ["tue"]},                                                     # a photo as an after
    ]}
    got = wf.settle(raw, WEEK_DAYS, photos=["cheek_cells", "onion_skin"])
    assert [(f["letter"], f.get("photo"), f["job"]) for f in got] == [("A", "cheek_cells", "look"),
                                                                     ("B", "onion_skin", "compare")]
    assert got[0]["show"] == sp.described("cheek_cells") and got[0]["show"].startswith("A real photo of cheek cells")
    assert wf.settle(raw, WEEK_DAYS) == []        # nothing offered: a photo with no drawing is not a figure


def test_a_photo_needs_no_painting_and_travels_with_the_day(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    chosen = wf.settle({"figures": [
        {"photo": "cheek_cells", "caption": "Cheek cells", "days": ["mon", "tue"]},
        {"show": CHEEK, "caption": "One cheek cell", "days": ["mon"]}]}, WEEK_DAYS, photos=["cheek_cells"])
    drawn, report = wf.draw(chosen, "6", None)
    assert [f["letter"] for f in drawn] == ["A"] and drawn[0]["photo"] == "cheek_cells"
    assert (drawn[0]["w"], drawn[0]["h"]) == sp.size("cheek_cells")
    assert report == {"wanted": 2, "drawn": 1, "photos": 1, "why": "off"}
    assert wf._usable(drawn[0]) and not wf._usable({**drawn[0], "photo": "unicorn"})
    day = wf.for_day({wf.FIELD: {"items": drawn, "drawn": True}}, "tue")
    assert day[0]["photo"] == "cheek_cells" and "days" not in day[0]
    content = wf.attach({"questions": []}, {wf.FIELD: day})
    assert content[wf.FIELD][0]["photo"] == "cheek_cells" and wf.of_content(content)
    assert wf.judge_view(content) == [{"figure": "A", "caption": "Cheek cells", "the_photo_shows": sp.described("cheek_cells")}]
    told = wf.writer_block({wf.FIELD: day, "question_count": 6})
    assert "- Figure A (Cheek cells): A real photo of cheek cells" in told and "real photo shows the specimen" in told


def test_a_photo_figure_prints_with_its_credit_wherever_it_prints(pictures):
    html = render_template("worksheet", _sheet("In Figure A, what shape are the cells?", figures=(PHOTO_A,)), meta=SCI6)
    assert f'<span class="fig-credit">{CHEEK_CREDIT}</span>' in html and html.count('class="fig-ink"') == 1
    assert sp.uri("cheek_cells") in html and sp.uri("cheek_cells", ink=True) in html     # colour hidden, grey prints
    both = render_template("worksheet", _sheet("Compare Figures A and B.", figures=(
        PHOTO_A, _photo_figure("B", "onion_skin", "Onion skin cells"))), meta=SCI6)
    assert wf.PHOTOS_NOT_SAME_SCALE in both and both.count('class="fig-credit"') == 2 and BCC_CREDIT in both
    mixed = render_template("worksheet", _sheet("Compare Figures A and B.", figures=(
        PHOTO_A, {**FIG_A, "letter": "B"})), meta=SCI6)
    assert wf.MIXED_NOT_SAME_SCALE in mixed and mixed.count('class="fig-credit"') == 1
    ticket = render_template("exit_ticket", {"title": "Cells", "questions": _sheet("In Figure A, what is dark?")["questions"],
                                             wf.FIELD: [PHOTO_A]}, meta=SCI6)
    assert ticket.count(CHEEK_CREDIT) == 2                    # both half-page tickets
    assert CHEEK_CREDIT in render_template("quiz_test", _sheet("In Figure A, what is dark?", figures=(PHOTO_A,)), meta=SCI6)


def test_a_photo_figure_carries_its_credit_into_slides_forms_and_word(monkeypatch):
    sheet = _sheet("In Figure A, what is dark?", figures=(PHOTO_A,))
    with Image.open(io.BytesIO(base64.b64decode(wf.question_art(sheet, "In Figure A, what is dark?")))) as im:
        assert im.height == 460 + 56 + 30 + 2 * 16              # the photo, its letter and caption, and its credit
    with Image.open(io.BytesIO(wf.sheet_art(sheet))) as im:
        assert im.mode == "RGB" and im.height == 460 + 56 + 30 + 2 * 16
    from src.lms_agents.tools.assignment_docx import build_docx_bytes
    row = {"assignment_id": "x", "title": "Cells", "output_template_id": "worksheet", "status": "complete", "version": 1,
           "content_json": sheet, "work_order": {"grade_level": "6", "subject": "Science"},
           "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "the nucleus"}]}}
    with zipfile.ZipFile(io.BytesIO(build_docx_bytes(row))) as docx:
        assert len([n for n in docx.namelist() if n.startswith("word/media/")]) == 1
    monkeypatch.setattr(sp, "credit", lambda pid: "")            # a photo that cannot say whose it is never prints
    assert wf.question_art(sheet, "In Figure A, what is dark?") == "" and wf.content_plates(sheet) == ""


def test_the_guide_s_figures_show_a_photo_s_credit(pictures):
    from src.lms_agents.tools import teacher_guide_pages as pages
    from tests.test_teacher_guide import _content

    content = {**_content(), wf.FIELD: [PHOTO_A]}
    shown = [s for s in pages.board_slides(content) if s["step"] == "figures"]
    assert len(shown) == 1 and CHEEK_CREDIT in shown[0]["html"]
    assert CHEEK_CREDIT in pages.render_guide(content, {"grade_level": "6", "subject": "Science"})


# ---------------------------------------------------------------------------
# 5. Lesson pictures: slides, the tutorial, the guide's steps
# ---------------------------------------------------------------------------
def test_a_lesson_picture_may_be_a_real_photo_and_says_whose_it_is():
    made = lesson_photos.made_of({"photo": "blood", "w": 1, "h": 1})
    assert made == {"photo": "blood", "w": sp.size("blood")[0], "h": sp.size("blood")[1]}   # the library's size
    assert lesson_photos.made_of({"photo": "unicorn"}) is None
    assert lesson_photos.art(made) == sp.b64("blood") and lesson_photos.is_photo(made)
    assert lesson_photos.caption(made) == BCC_CREDIT
    painted = {"key": "photos/" + "0" * 32 + ".jpg", "w": 1100, "h": 733}
    assert lesson_photos.caption(painted) == "Illustration" and not lesson_photos.is_photo(painted)


@pytest.fixture
def kept_checks(monkeypatch):
    kept: dict[str, bytes] = {}
    monkeypatch.setattr(lesson_photos, "_read", lambda key, quiet=False: kept.get(key))
    monkeypatch.setattr("src.lms_agents.tools.storage.put_bytes",
                        lambda bucket, key, data, content_type=None: kept.__setitem__(key, data))
    return kept


def test_a_science_description_that_names_a_specimen_gets_its_photo_once_the_judge_says_it_fits(monkeypatch, kept_checks):
    asked = []

    def fits(client, photo, show, subject, grade):
        asked.append(photo)
        torn = "torn" in show.lower()
        return {"fits": not torn, "problem": "it is not torn" if torn else ""}

    monkeypatch.setattr(lesson_photos, "fits", fits)
    photo = lesson_photos.made_of({"photo": "blood"})
    assert lesson_photos.library_photo(BLOOD, "Science", "6", client=object()) == photo
    assert lesson_photos.library_photo(BLOOD, "Life Science", "6", client=object()) == photo
    assert asked == ["blood"] and len(kept_checks) == 1                 # the judge's answer is kept: asked once
    assert lesson_photos.library_photo("Torn cheek cells under a classroom microscope", "Science", "6",
                                       client=object()) is None        # it does not fit: painted instead
    assert lesson_photos.library_photo(BLOOD, "Science", "6", client=object(), style="illustration") is None
    assert lesson_photos.library_photo(BLOOD, "Mathematics", "6", client=object()) is None
    assert lesson_photos.library_photo(SKIN, "Science", "6", client=object()) is None
    assert asked == ["blood", "cheek_cells"]
    monkeypatch.setattr(lesson_photos, "fits", lambda *a, **k: None)   # no verdict: no photo, and nothing kept
    assert lesson_photos.library_photo("Smooth muscle cells under a classroom microscope", "Science", "6",
                                       client=object()) is None
    assert len(kept_checks) == 2


def test_the_judge_is_shown_the_photo_and_must_say_yes_or_no(monkeypatch):
    from src.lms_agents.tools import science_drawings as sd

    seen = {}

    def ask(client, model, image, text, max_tokens=900):
        seen.update(image=image, text=text)
        return seen.get("answer")

    monkeypatch.setattr(sd, "_ask", ask)
    seen["answer"] = {"fits": True, "problem": ""}
    assert lesson_photos.fits(object(), "blood", BLOOD, "Science", "6") == {"fits": True, "problem": ""}
    assert seen["image"] == sp.raw("blood") and "real photograph of blood, a stained drop of blood" in seen["text"]
    assert BLOOD in seen["text"]
    seen["answer"] = {"fits": "yes"}
    assert lesson_photos.fits(object(), "blood", BLOOD, "Science", "6") is None
    assert lesson_photos.fits(object(), "unicorn", BLOOD, "Science", "6") is None


def test_painting_uses_a_photo_where_one_fits_and_paints_the_rest(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("src.lms_agents.tools.claude_client.llm_api_key", lambda: "test")
    monkeypatch.setattr("src.lms_agents.tools.claude_client.get_client", lambda **kw: object())
    monkeypatch.setattr(lesson_photos, "library_photo", lambda show, subject, grade, *, client, style="photo":
                        lesson_photos.made_of({"photo": "blood"}) if "blood" in show else None)
    painted = []
    made = {"key": "photos/" + "1" * 32 + ".jpg", "w": 1100, "h": 733}
    monkeypatch.setattr(lesson_photos, "make", lambda show, *a, **k: painted.append(show) or made)
    out = lesson_photos.paint([BLOOD, SKIN], teacher_id=None, subject="Science")           # no painter: the photo only
    assert out == {BLOOD: lesson_photos.made_of({"photo": "blood"})} and painted == []
    out = lesson_photos.paint([BLOOD, SKIN], teacher_id=None, subject="Science", image_client=object())
    assert out[BLOOD]["photo"] == "blood" and out[SKIN] == made and painted == [SKIN]
    assert lesson_photos.paint([SKIN], teacher_id=None, subject="Science") == {}           # nothing fits, no painter


def _deck_with(description: str, made: dict) -> tuple[dict, dict]:
    from src.lms_agents.tools import slide_artwork

    slide = {"title": "Blood up close", "bullets": ["Most cells are red."], "notes": "Ask what they notice.",
             "image_description": description}
    content = {"title": "Blood", "deck": {"title": "Blood", "teach": [slide]},
               slide_artwork.TEACHING_FIELD: {"pictures": {description: made}}}
    return content, {"grade_level": "6", "subject": "Science"}


def test_a_teach_slide_s_photo_prints_its_credit_and_its_notes_carry_the_full_credit():
    from pptx import Presentation

    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes, deck_outline
    from src.lms_agents.tools.slide_html_builder import deck_slides

    content, order = _deck_with(BLOOD, {"photo": "blood"})
    teach = next(s for s in deck_slides(content, order) if s["kind"] == "teach")
    assert f">{BCC_CREDIT}<" in teach["body"] and 'alt="Photograph"' in teach["body"] and ">Illustration<" not in teach["body"]
    assert teach["notes"].startswith("Ask what they notice.\n\nPhoto credit: Blood: ") and sp.get("blood")["credit"]["page"] in teach["notes"]
    assert [s["notes"] for s in deck_outline(content, order)] == [s["notes"] for s in deck_slides(content, order)]
    raw, _ = build_editable_pptx_bytes({"title": "Blood", "output_template_id": "slide_deck", "work_order": order,
                                        "content_json": content}, "teacher", pictures=False)
    slide = list(Presentation(io.BytesIO(raw)).slides)[1]
    words = " ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame)
    assert BCC_CREDIT in words and "Illustration" not in words and "Photo credit: Blood" in slide.notes_slide.notes_text_frame.text
    painted, _ = _deck_with(BLOOD, {"key": "photos/" + "2" * 32 + ".jpg", "w": 1100, "h": 733})
    assert next(s for s in deck_slides(painted, order) if s["kind"] == "teach")["notes"] == "Ask what they notice."


def test_the_tutorial_s_photo_says_whose_it_is_in_the_file_and_the_preview(monkeypatch):
    from pptx import Presentation

    from src.lms_agents.tools.student_slides import build_student_slides_bytes, student_slides_html, tutorial_plan
    from tests.test_lesson_photos import ART, CELLS, HAND, HEART, MUSCLE, NERVE, _made, _science_row

    real_art = lesson_photos.art
    monkeypatch.setattr(lesson_photos, "art", lambda made: real_art(made) if lesson_photos.is_photo(made) else (
        ART if lesson_photos.made_of(made) else ""))
    row = _science_row({HAND: _made(1), CELLS: {"photo": "stratified_squamous"}, MUSCLE: _made(3), NERVE: _made(4),
                        HEART: _made(5)})
    plan = tutorial_plan(row["content_json"])
    assert [p["captions"] for p in plan] == [["Illustration"], [BCC_CREDIT], ["Illustration", "Illustration"],
                                             ["Illustration"]]
    raw, _ = build_student_slides_bytes(row, pictures=False)
    texts = " | ".join(s.text_frame.text for slide in Presentation(io.BytesIO(raw)).slides for s in slide.shapes
                       if s.has_text_frame)
    assert texts.count(BCC_CREDIT) == 1 and texts.count("Illustration") == 4
    html, _ = student_slides_html(row)
    assert html.count(f">{BCC_CREDIT}<") == 1 and html.count(">Illustration<") == 4 and 'alt="Photograph"' in html


def test_a_guide_step_s_photo_keeps_its_credit_when_the_guide_is_made_again(monkeypatch):
    from src.lms_agents.tools import teacher_guide as tg
    from src.lms_agents.tools.teacher_guide_pages import picture_html
    from tests.test_lesson_photos import ART, MUSCLE, _made, _science_guide

    guide = _science_guide({"type": "illustration", "show": BLOOD}, {"type": "illustration", "show": MUSCLE})
    monkeypatch.setattr(lesson_photos, "paint", lambda shows, **kw: {BLOOD: lesson_photos.made_of({"photo": "blood"}),
                                                                      MUSCLE: _made(2)})
    real_art = lesson_photos.art
    monkeypatch.setattr(lesson_photos, "art", lambda made: real_art(made) if lesson_photos.is_photo(made) else ART)
    work = {"teacher_id": None, "subject": "Science", "grade_level": "6",
            "guide_art": {"wanted": tg.art_wanted(guide), "scene": ART}}          # the scene is kept: no painting
    art = tg.draw(work, guide, client=object())
    assert art["credits"] == {"step1": BCC_CREDIT} and art["step1"] == sp.b64("blood") and art["step2"] == ART
    assert f"<figcaption>{BCC_CREDIT}</figcaption>" in picture_html(guide["steps"][0]["picture"], art, step=1, large=True)
    assert "<figcaption>Illustration</figcaption>" in picture_html(guide["steps"][1]["picture"], art, step=2, large=True)
    monkeypatch.setattr(lesson_photos, "paint", lambda shows, **kw: pytest.fail("a kept picture is painted again"))
    again = tg.draw({**work, "guide_art": art}, guide, client=object())
    assert again["credits"] == {"step1": BCC_CREDIT} and again["step1"] == art["step1"]
