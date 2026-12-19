"""Phase 51: "Change look" on a finished sheet, with the ink saver.

A look change renders the stored content again and stores a new version. It
makes no model call, and the questions, the key and the checker's report are
copied through unchanged. Ink saver is the grade's own page with a stylesheet
that takes out fills and colour.

Run: docker compose exec api pytest tests/test_change_look.py -v
"""
from __future__ import annotations

import uuid

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner
from src.lms_agents.tools import create_orchestrator as orch
from src.lms_agents.tools import sheet_looks as looks
from src.lms_agents.tools import template_renderer as tr

try:  # tests/ has no __init__.py; pytest puts the directory on sys.path
    from test_chat_first_phase1 import (  # noqa: F401 - `stored` is a fixture
        ASSIGNMENT_ID, TEACHER_ID, _content, _inserted, _row, _rubric, stored,
    )
    from test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401 - `world` is a fixture
except ImportError:  # pragma: no cover
    from tests.test_chat_first_phase1 import (  # noqa: F401
        ASSIGNMENT_ID, TEACHER_ID, _content, _inserted, _row, _rubric, stored,
    )
    from tests.test_chat_first_phase2 import ARTIFACT_ID, CLASS_ID, _artifact, turn, world  # noqa: F401

WO4 = {"grade_level": "4", "subject": "Mathematics", "topic": "comparing fractions"}


def _render(theme, work_order=WO4, template="worksheet", key=False):
    content = _content()
    return crew.render_python_view(template, content, _rubric(content), theme, key, work_order=work_order)


# ---------------------------------------------------------------------------
# 1. The renderer
# ---------------------------------------------------------------------------
def test_ink_saver_is_the_grade_look_with_a_stylesheet_on_top():
    colour, ink = _render("retro_earth"), _render("ink_saver")
    assert 'id="ink-saver"' in ink and 'id="ink-saver"' not in colour
    assert "look-workbook" in ink                      # the grade's own page, not the classic sheet
    # taking the stylesheet out again gives the colour page byte for byte
    start = ink.index('\n<style id="ink-saver">')
    end = ink.index("</style>", start) + len("</style>\n")
    assert ink[:start] + ink[end:] == colour
    assert ink.index('id="ink-saver"') > ink.rindex("<style", 0, ink.index('id="ink-saver"') - 10)   # last stylesheet in the head
    assert ink.index("</head>") > ink.index('id="ink-saver"')


def test_ink_saver_keeps_one_colour_pictures_and_drops_header_art():
    css = looks._INK_SAVER_CSS
    assert ".pic-flat { display: none !important; }" in css and ".pic-ink { display: inline !important; }" in css
    assert "img.lk-art { display: none !important; }" in css
    # other images (a library diagram) are greyed, never hidden
    assert "img { display: none" not in css and "svg, img { filter: grayscale(1)" in css


def test_ink_saver_on_every_band_and_both_views():
    for grade, body in (("K", "look-cut_paper"), ("6", "look-workbook"), ("9", "look-field_notes"), ("11", "look-academic"),
                        ("", None)):
        wo = {**WO4, "grade_level": grade}
        for key in (False, True):
            html = _render("ink_saver", work_order=wo, key=key)
            assert 'id="ink-saver"' in html
            if body:
                assert body in html
            else:
                assert "look-" not in html.split("<body", 1)[1].split(">", 1)[0]   # no grade: the classic sheet, in black and white


def test_ink_saver_twice_adds_one_stylesheet_and_survives_a_missing_head():
    once = looks.apply_ink_saver("<html><head></head><body>x</body></html>")
    assert looks.apply_ink_saver(once) == once and once.count('id="ink-saver"') == 1
    assert 'id="ink-saver"' in looks.apply_ink_saver("<p>no head</p>")


def test_a_deck_never_wears_the_ink_saver():
    assert looks.base_theme("ink_saver") == "retro_earth" and looks.base_theme("modern_clean") == "modern_clean"
    content = {**_content(), "deck": {"meta": {"grade": "4", "subject": "Mathematics"}, "title": "T", "objective": "I can.",
                                      "teach": [{"title": "One", "bullets": ["a", "b"]}]}}
    html = tr.render_template("slide_deck", content, theme="ink_saver")
    assert 'id="ink-saver"' not in html and html == tr.render_template("slide_deck", content, theme="retro_earth")


def test_the_chip_offers_colour_and_ink_saver():
    assert list(looks.TEACHER_LOOKS) == ["retro_earth", "illustrated", "workbook", "academic", "full_colour", "ink_saver"]     # full colour: Phase 86
    assert looks.look_label("ink_saver") == "Ink saver" and looks.look_label(None) == "Standard"


# ---------------------------------------------------------------------------
# 2. change_look: a new row, nothing but the look changed, no model
# ---------------------------------------------------------------------------
def test_change_look_stores_a_new_version_with_the_same_content(stored, monkeypatch):
    monkeypatch.setattr(crew, "_get_client", lambda: pytest.fail("a look change must not reach for a model"))
    source = _row()
    out = refiner.change_look(source, TEACHER_ID, "ink_saver")
    assert out["applied"] and out["version"] == 2 and out["source_assignment_id"] == ASSIGNMENT_ID
    assert out["look"] == "ink_saver" and out["summary"] == "Same sheet in Ink saver."
    sql, params, content, rubric, work_order = _inserted(stored)
    assert content == source["content_json"] and rubric == source["answer_key"]
    assert work_order["design_theme"] == "ink_saver" and work_order["work_order_id"].startswith("LOOK-")
    assert "ink_saver" in params                                   # the design_theme column
    assert {"score": 84, "approved": True} in [p.adapted if hasattr(p, "adapted") else p for p in params]   # the checker's report is kept
    assert 'id="ink-saver"' in out["student_html"] and 'id="ink-saver"' in out["answer_key_html"]
    # the source row is not touched: one INSERT, no UPDATE
    assert not [s for s, _ in stored if s.lstrip().upper().startswith("UPDATE")]


def test_change_look_back_to_colour_and_same_look_is_a_no_op(stored):
    ink_row = _row(design_theme="ink_saver", version=2)
    ink_row["work_order"]["design_theme"] = "ink_saver"
    same = refiner.change_look(ink_row, TEACHER_ID, "ink_saver")
    assert same["applied"] is False and "already in Ink saver" in same["note"] and stored == []
    back = refiner.change_look(ink_row, TEACHER_ID, "retro_earth")
    assert back["applied"] and back["version"] == 3 and 'id="ink-saver"' not in back["student_html"]
    assert _inserted(stored)[4]["design_theme"] == "retro_earth"


def test_change_look_refuses_decks_fixed_copies_and_unknown_looks(stored):
    with pytest.raises(refiner.RefineUnavailable, match="Slides"):
        refiner.change_look(_row(output_template_id="slide_deck"), TEACHER_ID, "ink_saver")
    with pytest.raises(refiner.RefineUnavailable, match="online activity"):
        refiner.change_look(_row(output_template_id="label_diagram"), TEACHER_ID, "ink_saver")   # Label the Diagram (Phase 49)
    with pytest.raises(refiner.RefineUnavailable, match="fixed copy"):
        refiner.change_look(_row(content_json=None), TEACHER_ID, "ink_saver")
    with pytest.raises(refiner.RefineUnavailable, match="finished"):
        refiner.change_look(_row(status="generating"), TEACHER_ID, "ink_saver")
    with pytest.raises(ValueError, match="Pick one of"):
        refiner.change_look(_row(), TEACHER_ID, "playful_primary")     # a theme the chip does not offer
    assert stored == []


def test_a_refine_of_an_ink_saver_sheet_stays_ink_saver():
    # refine_assignment renders with the source row's design_theme; this is that render
    row = _row(design_theme="ink_saver")
    views = refiner.render_views("worksheet", row["content_json"], row["answer_key"], row["design_theme"], work_order=row["work_order"])
    assert 'id="ink-saver"' in views["student_html"] and 'id="ink-saver"' in views["answer_key_html"]


# ---------------------------------------------------------------------------
# 3. The Create turn
# ---------------------------------------------------------------------------
def test_look_detection():
    for text in ("ink saver version", "can I get this in black and white", "save ink please", "no color", "greyscale"):
        assert orch.look_from_text(text) == "ink_saver", text
    for text in ("back to colour", "put the color back", "undo the ink saver"):
        assert orch.look_from_text(text) == "retro_earth", text
    for text in ("make 2 and 5 easier", "add a question about colour mixing", "comparing fractions", "make slides for this"):
        assert orch.look_from_text(text) is None, text


def test_look_turn_changes_the_sheet_on_screen(world, monkeypatch):
    calls = []

    def _change(source, tid, look):
        calls.append((source["assignment_id"], look))
        new_id = str(uuid.uuid4())
        world["artifacts"][new_id] = _artifact("complete", assignment_id=new_id, version=2)
        return {"applied": True, "assignment_id": new_id, "version": 2, "summary": "Same sheet in Ink saver."}

    monkeypatch.setattr(refiner, "change_look", _change)
    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, tid, aid: _row(assignment_id=aid))
    monkeypatch.setattr(orch, "record_event", lambda *a, **k: True)
    tid = turn(message="ready-made sheets on comparing fractions", class_id=CLASS_ID)["thread_id"]
    world["artifacts"][ARTIFACT_ID] = _artifact("complete")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID

    out = turn(thread_id=tid, action="look", look="ink_saver", message="Ink saver look", artifact_id=ARTIFACT_ID)
    assert out["message"]["kind"] == "look" and calls == [(ARTIFACT_ID, "ink_saver")]
    assert "Same sheet in Ink saver." in out["message"]["text"] and "Nothing else changed" in out["message"]["text"]
    new_id = out["message"]["artifact_id"]
    assert world["threads"][tid]["artifact_ids"][-1] == new_id and world["threads"][tid]["context"]["artifact_id"] == new_id
    assert world["refined"] == [] and world["enqueued"] == []          # never the refiner's model path, never a generation

    # typed: the same route, not a model edit
    out = turn(thread_id=tid, message="black and white version please", artifact_id=ARTIFACT_ID)
    assert out["message"]["kind"] == "look" and calls[-1] == (ARTIFACT_ID, "ink_saver") and world["refined"] == []
    out = turn(thread_id=tid, message="back to colour", artifact_id=ARTIFACT_ID)
    assert calls[-1] == (ARTIFACT_ID, "retro_earth")


def test_look_turn_explains_instead_of_failing(world, monkeypatch):
    monkeypatch.setattr(orch, "_load_assignment_row", lambda cur, tid, aid: _row(assignment_id=aid, output_template_id="slide_deck"))
    tid = turn(message="ready-made sheets on comparing fractions", class_id=CLASS_ID)["thread_id"]
    with pytest.raises(orch.CreateError, match="no sheet"):
        turn(thread_id=tid, action="look", look="ink_saver")
    world["artifacts"][ARTIFACT_ID] = _artifact("generating", stage="writing")
    world["threads"][tid]["artifact_ids"].append(ARTIFACT_ID)
    world["threads"][tid]["context"]["artifact_id"] = ARTIFACT_ID
    out = turn(thread_id=tid, action="look", look="ink_saver")
    assert out["message"]["kind"] == "info" and "Still making" in out["message"]["text"]
    with pytest.raises(orch.CreateError, match="Pick a look"):
        turn(thread_id=tid, action="look", look="bold_bright")
    world["artifacts"][ARTIFACT_ID] = _artifact("complete", output_template_id="slide_deck")
    out = turn(thread_id=tid, action="look", look="ink_saver")
    assert out["message"]["kind"] == "info" and "Slides are for a screen" in out["message"]["text"]


def test_router_and_artifact_summary_know_the_look():
    from src.lms_agents.routers import create as create_router
    assert "look" in create_router.TURN_ACTIONS and "look" in create_router.TurnRequest.model_fields
    row = {"assignment_id": ASSIGNMENT_ID, "title": "t", "status": "complete", "output_template_id": "worksheet",
           "version": 2, "questions": [1], "file_paths": {}, "design_theme": "ink_saver", "has_content": True}
    s = orch._artifact_summary(row)
    assert s["look"] == "ink_saver" and [l["id"] for l in s["looks"]] == ["retro_earth", "illustrated", "workbook", "academic", "full_colour", "ink_saver"]
    assert orch._artifact_summary({**row, "design_theme": None})["look"] == "retro_earth"
    assert orch._artifact_summary({**row, "output_template_id": "slide_deck"})["looks"] == []       # no chip on a deck
    assert orch._artifact_summary({**row, "output_template_id": "label_diagram"})["looks"] == []    # nor on an online activity
    assert orch._artifact_summary({**row, "has_content": False})["looks"] == []                      # nor on a fixed shelf copy
    assert orch._artifact_summary({**row, "design_theme": "modern_clean"})["look"] is None            # an older themed sheet: neither is ticked
    assert "design_theme" in orch.ARTIFACT_COLUMNS
