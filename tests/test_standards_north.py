"""Fail closed on shifted columns, dropped subparts or grade-band leakage."""
from __future__ import annotations

import pytest

from scripts import standards_north as reader


@pytest.mark.parametrize("read", reader.NORTH_READERS.values())
def test_reader_requires_reviewed_bytes_and_complete_inventory(read, monkeypatch):
    with pytest.raises(ValueError, match="Unreviewed"):
        list(read(b"unreviewed"))
    monkeypatch.setattr(reader, "_pages", lambda *_: [])
    with pytest.raises(ValueError, match="incomplete"):
        list(read(b""))


def _wi(x, text, size=10):
    return x, "Lato-Regular", size, text


def test_wi_interleaved_columns_keep_small_print_and_literal_cross_references():
    lines = [
        _wi(72, "Overarching statement"),
        (75, "Lato-Black", 11, "Print Concepts - Kindergarten"),
        _wi(75, "RF.K.1 Read one-"), _wi(275, "RF.1.1 Demonstrate understanding."),
        _wi(475, "Not applicable in grade 2."), _wi(110, "syllable words."),
        _wi(95, "a. Review L.K.6c.", 8), _wi(475, "RF.2.2 Sort the words."),
        (72, "Lato-Italic", 9, "Continues on next page."),
    ]
    rows = reader._wi_rows([(26, lines)])
    assert {c: reader._join(t) for c, t in rows.items()} == {
        "RF.K.1": "Read one-syllable words. a. Review L.K.6c.",
        "RF.1.1": "Demonstrate understanding.",
        "RF.2.2": "Sort the words.",
    }


def test_wi_page_breaks_keep_subparts_under_the_correct_parent():
    rows = {"W.6.2": ["Write.", "a. Argue."], "W.11-12.2": ["Write. a. Argue. b. Explain."],
            "SL.7.1": ["Discuss."]}
    reader._wi_column(55, "W", "6", ["W.6.2", "Write.", "b.", "Explain.", "c. Narrate."], rows)
    reader._wi_column(60, "W", "11-12", ["W.11-12.2", "Write.", "c. Narrate.", "W.11-12.3 Revise."], rows)
    reader._wi_column(70, "SL", "7", ["d. Reflect.", "SL.7.2 Listen."], rows)
    assert reader._join(rows["W.6.2"]) == reader._join(rows["W.11-12.2"]) == "Write. a. Argue. b. Explain. c. Narrate."
    assert rows["W.11-12.3"] == ["Revise."]
    assert rows["SL.7.1"] == ["Discuss.", "d. Reflect."]
    assert rows["SL.7.2"] == ["Listen."]


def test_wi_preserves_the_printed_nine_ten_writing_code():
    rows = {}
    reader._wi_column(62, "W", "9-10", ["W.9.10.9 Use evidence."], rows)
    assert rows == {"W.9.10.9": ["Use evidence."]}
    with pytest.raises(ValueError, match="misplaced"):
        reader._wi_column(62, "W", "11-12", ["W.9.10.9 Use evidence."], {})


@pytest.mark.parametrize("page, lines", [
    (54, ["W.6.1 First.", "W.6.1 Second."]),
    (54, ["W.7.1 Wrong grade."]), (54, ["R.6.1 Wrong strand."]),
    (55, ["W.6.2", "Changed opening.", "b. Second."]),
    (70, ["SL.6.2 Missing continuation."]),
])
def test_wi_rejects_misplaced_or_damaged_rows(page, lines):
    with pytest.raises(ValueError):
        reader._wi_column(page, "SL" if page == 70 else "W", "6", lines, {"W.6.2": ["Write. a. First."]})


def _ny(text, x=45, size=9):
    return x, "Tahoma-Bold", size, text


def test_ny_keeps_science_band_and_engineering_mark_but_excludes_guidance_and_crosswalks(monkeypatch):
    pages = [
        (15, [_ny("K-2-ETS1-1."), _ny("Explore different tools and select a suitable design.*", 100),
              _ny("The performance expectations above were developed using..."),
              _ny("K-2-ETS1-2. Cross-reference.")]),
        (48, [_ny("MS-ESS3-1 Construct a science-"), _ny("based explanation of the process. [Clarification:", 100),
              _ny("Some examples.]"), _ny("MS-ESS3-1. Cross-reference.", size=7)]),
    ]
    monkeypatch.setattr(reader, "_NY_COUNTS", {"K-2": 1, "MS": 1})
    monkeypatch.setattr(reader, "_pages", lambda *_: pages)
    assert list(reader._ny_science(b"")) == [
        (("K", "1", "2"), "K-2-ETS1-1", "Explore different tools and select a suitable design.*"),
        (("6", "7", "8"), "MS-ESS3-1", "Construct a science-based explanation of the process."),
    ]


@pytest.mark.parametrize("page, lines", [
    (9, [_ny("MS-PS1-1. Wrong band.")]), (29, [_ny("3-PS1-1. Wrong grade.")]),
    (4, [_ny("K-PS1-1. First."), _ny("K-PS1-1. Second.")]),
])
def test_ny_rejects_duplicates_and_wrong_grade_placement(page, lines):
    with pytest.raises(ValueError, match="duplicate or misplaced"):
        reader._ny_rows([(page, lines)])
