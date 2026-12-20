"""Exercise NYSED's coding conventions and column boundaries without real catalog data."""
from __future__ import annotations

import pytest

from scripts import standards_eastern as reader


@pytest.mark.parametrize("read", reader.EASTERN_READERS.values())
def test_rejects_changed_files_and_missing_tables(monkeypatch, read):
    with pytest.raises(ValueError, match="unreviewed"):
        list(read(b"unreviewed"))
    monkeypatch.setattr(reader, "_pages", lambda *args, **kwargs: [])
    with pytest.raises(ValueError, match="incomplete"):
        list(read(b""))


def _ela(text, x=54, y=125, font="Arial-BoldMT"):
    return x, y, font, text


def test_ela_keeps_subparts_excludes_placeholders_and_preserves_grade_pair():
    rows = reader._ela_rows([
        (23, [_ela("KW4: Draw a picture."), _ela("W5:"), _ela("Begins in Grade 4")]),
        (101, [_ela("9-10W1:Write an argument."), _ela("9-10W1a:"),
               _ela("State a claim.", font="Cambria"), _ela("9-10W1b: Present evidence.")]),
    ])
    assert {k: reader._join(v) for k, v in rows.items()} == {
        "KW4": "Draw a picture.",
        "9-10W1": "Write an argument. 9-10W1a: State a claim. 9-10W1b: Present evidence.",
    }


def test_ela_joins_only_the_reversed_word_on_the_same_baseline():
    lines = [_ela("ehension.", 513, 161, "Cambria"), _ela("Aid compr", 153, 161, "Cambria")]
    assert list(reader._ela_lines(68, lines)) == [("Cambria", "Aid comprehension.")]
    with pytest.raises(ValueError, match="changed split"):
        list(reader._ela_lines(68, [lines[0], _ela("Aid compr", 153, 162)]))


@pytest.mark.parametrize("lines", [
    ["1R1: Wrong grade."], ["KR1: First.", "KR1: Second."],
    ["KR1: First.", "KR2a: Unrelated."], ["KR1: First.", "KR1b: Missing part."],
])
def test_ela_does_not_attach_unrelated_subparts(lines):
    with pytest.raises(ValueError):
        reader._ela_rows([(21, [_ela(s) for s in lines])])


def _ss(x, y, text, bold=False):
    return x, y, "TimesNewRomanPS-BoldMT" if bold else "TimesNewRomanPSMT", text


def test_social_reads_key_ideas_and_concepts_but_excludes_activities_and_intro_references():
    lines = [
        _ss(45, 20, "5.3 and 5.4 are examples."),
        _ss(45, 30, "5.4 Geographic ideas", True), _ss(45, 42, "and places.", True),
        _ss(63, 77, "5.4b Regions include:"), _ss(135, 112, "South America"), _ss(135, 98, "Caribbean"),
        _ss(99, 130, "Students will draw a map."),
        _ss(63, 144, "5.5b. Different idea."), _ss(117, 158, "Follow-up activities."),
    ]
    assert reader._social_rows([(77, lines)]) == {
        "5.4": ["Geographic ideas", "and places."],
        "5.4b": ["Regions include:", "Caribbean", "South America"],
        "5.5b": ["Different idea."],
    }


@pytest.mark.parametrize("rows", [
    [_ss(45, 45, "3.4 Wrong grade.", True)], [_ss(63, 44, "5.1 Wrong column.")],
    [_ss(63, 45, "5.1b Statement."), _ss(63, 86, "5.1b Duplicate.")],
])
def test_social_rejects_duplicate_or_misplaced_statements(rows):
    with pytest.raises(ValueError, match="misplaced or duplicate"):
        reader._social_rows([(75, rows)])


def _math(x, s, bold=False):
    return x, 100, "Calibri-Bold" if bold else "Calibri", s


def test_math_reads_left_column_notes_but_not_crosswalks_or_later_section_notes():
    assert reader._math_rows([
        (20, [_math(39, "NY-K.OA", True), _math(44, "2a. Add."), _math(460, "Coherence: NY-1.OA.1"),
              _math(44, "2b. Subtract."), _math(62, "Note: Within ten.")]),
        (21, [_math(44, "3. Decompose."), _math(39, "Note on teaching:", True), _math(62, "Unrelated.")]),
    ]) == {"NY-K.OA.2": ["a. Add.", "b. Subtract.", "Note: Within ten."], "NY-K.OA.3": ["Decompose."]}


def test_math_preserves_three_separate_measurement_identifiers():
    rows = reader._math_rows([(32, [_math(39, "NY-1.MD", True), _math(44, "3a. Tell time."),
                                    _math(44, "3b. Identify coins."), _math(44, "3c. Find a value.")])])
    assert list(rows) == ["NY-1.MD.3a", "NY-1.MD.3b", "NY-1.MD.3c"]


@pytest.mark.parametrize("domain, labels", [
    ("NY-2.OA", ["1. Wrong grade."]), ("NY-1.OA", ["1b. Orphan."]),
    ("NY-1.OA", ["1. Count.", "1. Count again."]), ("NY-1.OA", ["1a. First.", "1c. Missing part."]),
])
def test_math_rejects_shifted_or_repeated_rows(domain, labels):
    with pytest.raises(ValueError):
        reader._math_rows([(26, [_math(39, domain, True), *[_math(44, s) for s in labels]])])
