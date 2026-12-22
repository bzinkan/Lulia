"""Grade, code and layout boundaries in Northeast agency tables."""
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


@pytest.mark.parametrize("key", [("PA", "Science"), ("ME", "Math"), ("ME", "Science")])
def test_unseen_school_tables_never_use_saved_page_coordinates(key):
    with pytest.raises(ValueError, match="publication"):
        list(reader.NORTHEAST_READERS[key](b"changed agency PDF"))


@pytest.mark.parametrize("key", [("PA", "Science"), ("ME", "Math"), ("ME", "Science")])
def test_partial_school_tables_cannot_certify_a_grade(monkeypatch, key):
    monkeypatch.setattr(reader, "_table_lines", lambda *args: [])
    with pytest.raises(ValueError, match="inventory"):
        list(reader.NORTHEAST_READERS[key](b""))


def _table(page, x, text, *, font="Calibri", size=10):
    return page, x, 140, font, size, [{"text": text, "flags": 0, "size": size}]


def test_pa_grade_spans_and_separate_secondary_technology():
    rows = reader._pa_columns([
        _table(35, 205, "3.4.K-2.A", font="Calibri-Bold"),
        _table(35, 205, "Describe the observed pattern."),
        _table(35, 413, "Refer to other standards in this document to"),
        _table(35, 413, "build a learning progression."),
        _table(35, 600, "3.4.6-8.A", font="Calibri-Bold"),
        _table(35, 600, "Predict a change."),
        _table(37, 374, "3.5.3-5.A", font="Calibri-Bold"),
        _table(37, 374, "Create a model."),
        _table(37, 575, "3.5.6-8.A", font="Calibri-Bold"),
        _table(37, 575, "Belongs to a different subject."),
    ])
    assert rows == {
        "3.4.K-2.A": ("K-2", ["Describe the observed pattern."]),
        "3.4.6-8.A": ("6-8", ["Predict a change."]),
        "3.5.3-5.A": ("3-5", ["Create a model."]),
    }
    assert reader._PA_BANDS["6-8"] == ("6", "7", "8")


def test_pa_keep_last_small_print_line_without_next_column():
    start = _table(24, 665, "3.2.5.A", font="Calibri-Bold")
    tail = _table(24, 665, "from the sun.", size=8)
    lines = [start, _table(24, 664, "Trace the energy"), tail]
    assert reader._pa_columns(lines)["3.2.5.A"][1][-1] == "from the sun."
    with pytest.raises(ValueError, match="identifier"):
        reader._pa_columns(lines + [start])
    with pytest.raises(ValueError, match="Unscoped"):
        reader._pa_columns(lines + [_table(24, 769, "Other column.")])


def test_me_tracks_three_columns_across_page_breaks_and_resets_for_new_strand():
    assert reader._me_columns([
        _table(6, 121, "K.NBT.A.1: Count"),
        _table(6, 322, "1.NBT.B.2a: Compose"),
        _table(6, 525, "2.NBT.A.1: Group"),
        _table(7, 121, "objects."),
        _table(7, 344, "numbers."),
        _table(7, 525, "hundreds."),
        _table(7, 200, "Group heading", size=16),
        _table(7, 525, "Grade 2"),
        _table(7, 525, "2.NBT.B.5: Add numbers."),
    ]) == {
        "K.NBT.A.1": ["Count", "objects."], "1.NBT.B.2a": ["Compose", "numbers."],
        "2.NBT.A.1": ["Group", "hundreds."], "2.NBT.B.5": ["Add numbers."],
    }


def test_me_negative_powers_degree_symbol_and_fraction_note():
    assert reader._me_text([
        _part("3"), {"text": "-5", "flags": 3, "size": 8.04},
        _part(" to 4\uf0b0."), {"text": "1", "flags": 1, "size": 3.48},
    ]) == "3⁻⁵ to 4°."


def test_me_stacked_rate_fraction_is_bound_to_the_printed_question():
    first = _table(21, 145, "7.RP.A.1: Find")
    digits = [_table(21, 340, n, font="CambriaMath", size=8) for n in "1214"]
    last = _table(21, 346, "miles per hour.")
    assert reader._me_columns([first, *digits, last]) == {
        "7.RP.A.1": ["Find", "(1/2) / (1/4) miles per hour."],
    }
    with pytest.raises(ValueError, match="fraction"):
        reader._me_columns([first, *digits[:-1], last])
    with pytest.raises(ValueError, match="fraction"):
        reader._me_columns([*digits, last])


def test_me_rejects_duplicate_subparts():
    row = _table(7, 344, "1.NBT.B.2a: Compose a group.")
    with pytest.raises(ValueError, match="Duplicate"):
        reader._me_columns([row, row])


def test_me_science_continues_each_column_independently():
    def bold(n, x, label):
        return _table(n, x, label, font="Arial-BoldMT")

    assert reader._me_science_slots([
        bold(3, 108, "2-LS3-1 Example, not an expectation."),
        bold(26, 158, "3-LS1-1 Trace a"),
        bold(26, 370, "4-LS1-1 Draw a"),
        bold(27, 158, "cycle."),
        _table(27, 158, "Further explanation: consider the seasons."),
        bold(27, 370, "structure."),
    ]) == {"3-LS1-1": ("3", ["Trace a", "cycle."]), "4-LS1-1": ("4", ["Draw a", "structure."])}
    assert reader._ME_SCIENCE_BANDS["MS"] == ("6", "7", "8")
    assert reader._ME_SCIENCE_BANDS["HS"] == ("9", "10", "11", "12")


def test_me_science_rejects_duplicate_and_orphan_text():
    first = _table(4, 455, "2-PS1-1 Plan a test.", font="Arial-BoldMT")
    with pytest.raises(ValueError, match="expectation"):
        reader._me_science_slots([first, first])
    with pytest.raises(ValueError, match="Unscoped"):
        reader._me_science_slots([first, _table(4, 200, "Other column.", font="Arial-BoldMT")])


def test_rhode_island_printed_numbers_are_preserved_but_cannot_clear_a_review():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, comparison, source_disagreement

    source = PUBLICATIONS["ri-ela-2021"]
    assert len(source.codes["2"]) == 43
    review = comparison("RI", "2", "ELA", source.codes["2"])
    assert review["source_review"] == [f"W.2.{n}" for n in range(5, 10)]
    assert review["guidance_url"] == source.url + "#page=22"
    assert "W.2.7" in review["transition"]
    assert "source_review" not in comparison("RI", "3", "ELA", [])
    assert "W.2.9" not in PUBLICATIONS["ma-ela-2017"].codes["2"]
    row = dict(tier="state", state_code="RI", subject="ELA", code="W.2.9")
    for code in ("W.2.4", "W.2.10", "W.2.50", "RL.2.7", "W.3.5", "W.2.9A"):
        assert not source_disagreement(dict(row, code=code))
    for change in (dict(state_code="MA"), dict(subject="Math"), dict(tier="custom"),
                   dict(uploaded_by="teacher"), dict(tier="national")):
        assert not source_disagreement(dict(row, **change))


@pytest.mark.parametrize("code", ["W.2.5", "w.2.6.a", "CCSS.ELA-Literacy.W.2.7", "CCSS.W.2.8.a", "CCSS.ELA.W.2.9"])
def test_rhode_island_disputed_writing_cannot_resolve_through_a_state_alias(code):
    from unittest.mock import Mock

    from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows
    from src.lms_agents.tools.standards_sources import source_disagreement

    state = dict(code=code, tier="state", state_code="RI", subject="ELA", grade_level="2",
                 standard_id="held", framework_id="ri", description="Disputed text.")
    national = dict(state, tier="national", state_code=None, standard_id="fallback", framework_id="ccss")
    private = dict(state, tier="custom", uploaded_by="teacher", standard_id="own", framework_id="mine")
    assert source_disagreement(state)
    assert not source_disagreement(national) and not source_disagreement(private)
    for rows, expected in (([state], None), ([state, national], None), ([national], "fallback"),
                           ([state, national, private], "own")):
        cursor, disputed = Mock(), set()
        cursor.fetchall.return_value = [dict(row) for row in rows]
        result = resolve_standard_rows(cursor, [code], teacher_id="teacher", state_code="RI",
                                       grade="2", subject="ELA", disputed=disputed)
        assert result.get(code, {}).get("standard_id") == expected
        assert disputed == (set() if expected else {code_key(code)})
