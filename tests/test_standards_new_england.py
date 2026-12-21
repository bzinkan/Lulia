"""Grade scopes and statement boundaries in New England agency publications."""
from __future__ import annotations

import pytest

from scripts import standards_new_england as reader


def test_ct_disciplines_omit_vocabulary_and_grade_number_titles():
    lines = [
        "Kindergarten students will…", "Dimension 1: Develop Questions",
        "K.Inq.1.a.\t\x07Ask \u200b\u200babout", "a familiar place.", "CT Core Standards: other codes",
        "Key academic vocabulary: words", "•", "K-1. Places",
        "K.Geo.1.b", "Describe your com\xad", "munity.", "•",
        "K.His.10.a. Read two first-", "hand accounts.",
    ]
    assert list(reader._numbered(lines, reader._CT, reader._CT_END)) == [
        ("K.Inq.1.a", "Ask about a familiar place."),
        ("K.Geo.1.b", "Describe your community."),
        ("K.His.10.a", "Read two first-hand accounts."),
    ]


def test_ma_science_preserves_assigned_year_band_and_suffixes():
    lines = [
        "2-ETS", "ETS1. Engineering Design", "2.K-2-ETS1-3. Compare", "two designs.*",
        "Clarification Statement:", "•", "For example.", "[Other grade.]",
        "4.3-5-ETS1-5(MA). Draw a model.", "Grade 5: Physical Science", "5-PS",
        "6.MS-ESS1-1a. Observe the sky.", "State Assessment Boundary:", "Supporting text.",
        "8.MS-ESS1-1b. Interpret the data.", "[Elsewhere.]",
        "8.MS-ETS2-4(MA). Analyze a process.", "ETS3. Other topic",
    ]
    assert list(reader._numbered(lines, reader._MA, reader._MA_END)) == [
        ("2.K-2-ETS1-3", "Compare two designs.*"),
        ("4.3-5-ETS1-5(MA)", "Draw a model."),
        ("6.MS-ESS1-1a", "Observe the sky."),
        ("8.MS-ESS1-1b", "Interpret the data."),
        ("8.MS-ETS2-4(MA)", "Analyze a process."),
    ]


@pytest.mark.parametrize("line,problem", [
    ("K-LS1-1. Read the model.*", "expected 2 standards"),
    ("K-LS1-1. Truncated", "incomplete"),
    ("1-LS1-1. Wrong grade.", "unexpected grade"),
    ("K-LS1-1. ", "expected 2 standards"),
])
def test_ma_fails_closed_on_partial_pages(monkeypatch, line, problem):
    import pymupdf

    class Page:
        def get_text(self, **kw):
            return line

    class PDF:
        def __enter__(self):
            return [Page()]

        def __exit__(self, *exc):
            pass

    monkeypatch.setattr(pymupdf, "open", lambda **kw: PDF())
    with pytest.raises(ValueError, match=problem):
        list(reader._grade_pages(b"", [(1, 1, 2)] * 9, reader._MA, reader._MA_END))


_INDEX = [(72, "Arial", "SS7.4.2: Page overview")]
_DETAIL = [
    (72, "Arial", "Inquiry Topic"), (78, "TimesNewRomanPS-BoldMT", "SS7.4.2 A title"),
    (78, "TimesNewRomanPSMT", "Compare trade routes in Afro-"),
    (78, "TimesNewRomanPS-ItalicMT", "Eurasia"),
    (282, "Arial", "Related anchors"), (78, "Calibri-Bold", "Guiding Questions for Instruction:"),
    (78, "TimesNewRomanPSMT", "Do not include."),
]


def test_ri_detail_has_one_matching_entry_and_omits_headings():
    assert list(reader._ri_entries([_INDEX, _DETAIL])) == [(("7",), "SS7.4.2", "Compare trade routes in Afro-Eurasia")]


@pytest.mark.parametrize("pages", [
    [_INDEX], [_DETAIL], [_INDEX, _DETAIL, _DETAIL], [_INDEX, _DETAIL[:2]],
    [_INDEX, _DETAIL[:2] + [(78, "Arial", "Unknown typeface")]],
    [_INDEX, _DETAIL[:3] + _DETAIL],
    [[(72, "Arial", "SS7.4.3: Another code")], _DETAIL],
])
def test_ri_rejects_missing_mismatched_or_repeated_details(pages):
    with pytest.raises(ValueError):
        list(reader._ri_entries(pages))
