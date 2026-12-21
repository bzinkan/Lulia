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


def test_new_york_math_uses_only_printed_3_to_8_placements():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    codes = PUBLICATIONS["ny-math-2017"].codes
    assert {g: len(v) for g, v in codes.items()} == {
        "K": 24, "1": 23, "2": 26, "3": 27, "4": 28, "5": 26, "6": 35, "7": 20, "8": 27,
    }
    assert {c for c in codes["7"] if ".SP." in c} == {f"NY-7.SP.{n}" for n in (1, 3, 4, 8)}
    for grade, stem, labels in [("3", "NY-3.NBT.4", "AB"), ("6", "NY-6.SP.1", "ABC")]:
        assert {c for c in codes[grade] if c.startswith(stem)} == {stem + part for part in labels}


def test_math_continuations_split_labels_and_column_boundaries():
    rows = reader._math_rows([
        (47, [_math(40, "NY-3.OA", True), _math(44, "5."), _math(62, "Apply a property.")]),
        (61, [_math(40, "NY-4.NF", True), _math(44, "4. Begin."), _math(67, "a. First.")]),
        (62, [_math(67, "b. Second.")]),
        (65, [_math(40, "NY-4.MD", True), _math(44, "4. Display"), _math(401, "eighths.")]),
        (72, [_math(40, "NY-5.NF", True), _math(44, "5. Scale."), _math(395, "e.g.,")]),
        (73, [_math(44, "6. Solve."), _math(395, "Coherence:")]),
    ])
    assert {c: reader._join(text) for c, text in rows.items()} == {
        "NY-3.OA.5": "Apply a property.", "NY-4.NF.4": "Begin. a. First. b. Second.",
        "NY-4.MD.4": "Display eighths.", "NY-5.NF.5": "Scale.", "NY-5.NF.6": "Solve.",
    }
    with pytest.raises(ValueError, match="missing first part"):
        reader._math_rows([(62, [_math(67, "b. Unattached.")])])


@pytest.mark.parametrize("code,raw,rendered", [
    ("NY-3.MD.2", "Use cm3.", "Use cm³."),
    ("NY-4.NF.1", "Relate 𝑎 𝑏𝑏 to 𝑎𝑎 × 𝑛 𝑏𝑏 × 𝑛𝑛.", "Relate a/b to (a × n)/(b × n)."),
    ("NY-5.MD.2", "Plot \ufffd 1 2 , 1 4 , 1 8\ufffd.", "Plot (1/2, 1/4, 1/8)."),
    ("NY-6.EE.7", "Solve 𝑥 𝑝𝑝 = q.", "Solve x/p = q."),
    ("NY-7.NS.3", "Limit to 𝒂 𝒃𝒃𝒄 𝒅.", "Limit to (a/b)/(c/d)."),
    ("NY-8.EE.2", "Solve x2 = p and x3 = p.", "Solve x² = p and x³ = p."),
])
def test_math_expressions_are_specific_to_each_printed_number(code, raw, rendered):
    assert reader._math_text(code, [raw]) == rendered
    with pytest.raises(ValueError, match="recheck rendered"):
        reader._math_text(code, [raw, raw])
    with pytest.raises(ValueError, match="recheck rendered"):
        reader._math_text(code, ["Changed wording."])
    with pytest.raises(ValueError, match="damaged"):
        reader._math_text("NY-7.SP.1", ["Unexpected 𝑥 𝑝𝑝."])
