"""Boundaries of the Massachusetts and Rhode Island framework entries."""
from __future__ import annotations

import pytest

from scripts import standards_northeast as reader


def _heading(text):
    return 34, 54, 100, "Georgia-Bold", 16, text


def _ela(text, x=72, font="Calibri-Bold"):
    return 34, x, 125, font, 11, text


def test_ela_splits_standards_on_numbered_rows_only_and_keeps_subparts():
    lines = [
        _heading("Kindergarten Reading Standards for Foundational Skills"), _heading("[RF]"),
        _ela("1."), _ela("Read the sentence.", 90, "Calibri"), _ela("a. Point to each", 108),
        _ela("word.", 126, "Calibri"), _ela("For example, count them.", 90, "Calibri-BoldItalic"),
        _ela("b. Read aloud.", 108), _ela("2. Read a single-"), _ela("syllable word.", 90, "Calibri"),
        _heading("Grades 9–10 Reading Standards for Literature [RL]"), _ela("1. Compare accounts."),
        _ela("6. Attend to precision.", 90, "Calibri-Italic"),
    ]
    groups = reader._ela_slots(lines, "MA")
    assert {k: reader._join(v) for k, v in groups.items()} == {
        "RF.K.1": "Read the sentence. a. Point to each word. b. Read aloud.",
        "RF.K.2": "Read a single-syllable word.", "RL.9-10.1": "Compare accounts.",
    }


@pytest.mark.parametrize("headers", [[], [_heading("Kindergarten Writing Standards [W]"), _ela("1. Write.")]])
def test_ela_rejects_unscoped_and_duplicate_entries(headers):
    with pytest.raises(ValueError, match="misplaced or duplicate"):
        reader._ela_slots([*headers, _ela("1. Write.")], "RI")


def test_partial_ela_never_returns_a_grade(monkeypatch):
    monkeypatch.setattr(reader, "_lines", lambda *args: [])
    with pytest.raises(ValueError, match="inventory"):
        list(reader.NORTHEAST_READERS["RI", "ELA"](b""))


def _part(text, *, small=False):
    return {"text": text, "size": 7 if small else 11, "flags": int(small)}


def _line(x, text):
    return 24, x, 120, "Calibri", 11, [_part(text)]


def test_math_preserves_exponents_and_fractions_but_drops_footnotes():
    power = [_part("x"), _part("3", small=True), _part(" = p")]
    assert reader._math_text(power, "8.EE.A.2") == "x³ = p"
    assert reader._math_text([_part("Objects."), _part("3", small=True)], "K.OA.A.1") == "Objects."
    fraction = [_part("1", small=True), _part("∕"), _part("2", small=True)]
    assert reader._math_text(fraction, "4.NF.A.2") == "1∕2"


def test_math_continues_past_examples_blank_lines_and_page_breaks():
    lines = [
        _line(510, "4.NF"), _line(54, "B. Compare."), _line(72, "3. Compare two fractions."),
        _line(108, "a. Draw them."), _line(90, "For example, draw"), _line(90, "two bars."),
        _line(12, " "), (25, *_line(108, "b. Explain.")[1:]), _line(54, "C. Interpret."),
        _line(72, "4. Use a model."),
    ]
    assert reader._math_slots(lines, "4") == {
        "4.NF.B.3": ["3. Compare two fractions.", "a. Draw them.", "b. Explain."],
        "4.NF.C.4": ["4. Use a model."],
    }


@pytest.mark.parametrize("domain", ["5.G", "4.G", ""])
def test_math_without_correct_grade_or_cluster_fails(domain):
    with pytest.raises(ValueError):
        reader._math_slots([_line(500, domain), _line(72, "1. Draw a circle.")], "4")


@pytest.mark.parametrize("state", ["MA", "RI"])
def test_unknown_file_cannot_use_reviewed_image_transcription(state):
    with pytest.raises(ValueError, match="inline symbols"):
        list(reader.NORTHEAST_READERS[state, "Math"](b"unreviewed"))
