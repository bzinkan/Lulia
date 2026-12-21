"""Synthetic page fixtures for Utah and Idaho agency publication checks."""
from types import SimpleNamespace

import pytest

from scripts import standards_west as west


def _pages(monkeypatch, content):
    page = SimpleNamespace(get_text=lambda *args: content)
    monkeypatch.setattr(west, "_pages", lambda *args: [(7, page)])


def test_utah_bands_preserve_official_spelling_and_strand_breaks():
    lines = [
        "KINDERGARTEN", "\x84 Standard K.3.1: Dis\xad", "cover weather patterns over time.",
        "GRADE 1", "This introduction belongs to another grade.",
        "\x84  Standard 2.R13:\tChoose a source.", "Strand2 : READING", "General introduction.",
        "\x84 Standard 7–8.W.1: Write a response.", "a. Compare evidence.",
        "Strand: WRITING", "Directions for the next section.",
        "\x84 Standard 11–12.SL.2: Ask a follow-up question.",
    ]
    assert list(west._utah_rows(lines)) == [
        (("K",), "K.3.1", "Discover weather patterns over time."),
        (("2",), "2.R13", "Choose a source."),
        (("7", "8"), "7–8.W.1", "Write a response. a. Compare evidence."),
        (("11", "12"), "11–12.SL.2", "Ask a follow-up question."),
    ]


def test_utah_mastered_slots_are_omitted_without_losing_partial_reading_codes(monkeypatch):
    _pages(monkeypatch, "Header\nPage number\n\x84 Standard K.R.1: Mastered in preschool.\n"
           "\x84 Standard K.R.10: Begins in grade 1.\n\x84 Standard 2.R13: Not applicable for RL.\n"
           "Read a map.\n\x84 Standard 9–10.W.5: Mastered in grade 5.")
    rows = west._utah(b"", "ELA")
    assert next(rows) == (("2",), "2.R13", "Not applicable for RL. Read a map.")
    with pytest.raises(ValueError, match="grade and band totals"):
        list(rows)


def test_utah_rejects_unexpected_identifiers():
    with pytest.raises(ValueError, match="heading"):
        list(west._utah_rows(["\x84 Standard P3.SL.2: Preschool."]))


def test_idaho_social_keeps_lettered_examples_in_the_statement_column(monkeypatch):
    _pages(monkeypatch, [
        (79, 0, 0, 0, "K.SS.2.1 \nDraw a map including:"),
        (192, 0, 0, 0, "a. A school.\nb. A park."),
        (72, 0, 0, 0, "Economics"),
        (79, 0, 0, 0, "K.SS.3.1\nDescribe a trade."),
    ])
    rows = west._idaho_social(b"")
    assert next(rows) == (("K",), "K.SS.2.1", "Draw a map including: a. A school. b. A park.")
    assert next(rows) == (("K",), "K.SS.3.1", "Describe a trade.")
    with pytest.raises(ValueError, match="totals"):
        list(rows)


def test_idaho_science_separates_bands_optional_codes_and_supporting_content(monkeypatch):
    _pages(monkeypatch, "\n".join(f"{code} Students who demonstrate understanding can:\n"
                                  f"{text}\nSupporting Content\nExamples."
                                  for code, text in [("MS-LS-1.2", "Model a cell."),
                                                     ("HS-PSC-3.4*", "Plan a design. ---OPTIONAL"),
                                                     ("HS-ESS-1.1", "Compare models.")]))
    rows = west._idaho_science(b"")
    assert next(rows) == (("6", "7", "8"), "MS-LS-1.2", "Model a cell.")
    assert next(rows) == (("9", "10", "11", "12"), "HS-ESS-1.1", "Compare models.")
    with pytest.raises(ValueError, match="totals"):
        list(rows)


@pytest.mark.parametrize("column", [
    "K-PS-1.1 Students who demonstrate understanding can:\nDo this.",
    "HS-PSC-3.4* Students who demonstrate understanding can:\nNo optional tag.\nSupporting Content",
])
def test_idaho_science_refuses_unbounded_or_ambiguous_text(monkeypatch, column):
    _pages(monkeypatch, column)
    with pytest.raises(ValueError, match="Idaho science"):
        list(west._idaho_science(b""))
