"""The Ohio edition readers must never borrow adjacent text or another grade's standards."""

import pytest

from scripts import standards_ohio as ohio


def test_science_reads_detailed_headings_only(monkeypatch):
    def pages(body, first, last):
        assert (first, last) == (19, 206)
        yield 19, ["Kindergarten continued", "CONTENT STATEMENT", "K.ESS.1: Fictional short-\nterm work.",
                   "Supporting idea.", "CONTENT ELABORATION", "More text."]
        yield 20, ["K.ESS.1: Example from another section."]
        yield 33, ["Grade 1", "1.PS.1: Grade overview."]
        yield 39, ["Grade 1 continued", "CONTENT STATEMENT", "1.PS.1: Long- and short-term observations."]

    monkeypatch.setattr(ohio, "_pages", pages)
    rows = ohio.OHIO_READERS["OH", "Science"](b"")
    assert next(rows) == (("K",), "K.ESS.1", "Fictional short-term work.")
    assert next(rows) == (("1",), "1.PS.1", "Long- and short-term observations.")
    with pytest.raises(ValueError, match="grade totals"):
        next(rows)


@pytest.mark.parametrize("blocks", [
    ["Grade 3 continued", "CONTENT STATEMENT", "4.ESS.1: Wrong grade."],
    ["Grade 3 continued", "CONTENT STATEMENT", "3.LS.1:"],
    ["Grade 3 continued", "CONTENT STATEMENT"],
    ["Grade 3 continued", "CONTENT STATEMENT", "3.LS.1: Label.", "CONTENT STATEMENT"],
])
def test_science_rejects_unusable_headings(monkeypatch, blocks):
    monkeypatch.setattr(ohio, "_pages", lambda *_: [(65, blocks)])
    with pytest.raises(ValueError, match="page 65"):
        next(ohio._science(b""))


def test_social_numbering_restarts_across_grades_only(monkeypatch):
    def pages(body, first, last):
        assert (first, last) == (11, 29)
        yield 11, ["Kindergarten", "1. A fictional region.", "2. A border."]
        yield 12, ["Grade 1", "Content Statements:", "1. A different\nregion.\n2. \nOther.\nContent Statement:"]
        yield 13, ["Grade 1, continued", "3. The 1900s-\n2000s."]

    monkeypatch.setattr(ohio, "_pages", pages)
    rows = ohio.OHIO_READERS["OH", "Social Studies"](b"")
    assert [next(rows) for _ in range(5)] == [
        (("K",), "K.1", "A fictional region."), (("K",), "K.2", "A border."),
        (("1",), "1.1", "A different region."), (("1",), "1.2", "Other."),
        (("1",), "1.3", "The 1900s-2000s."),
    ]
    with pytest.raises(ValueError, match="grade totals"):
        next(rows)


@pytest.mark.parametrize("blocks", [
    ["Grade 1", "1. Read an example.\n2. Split", "continuation.\nContent Statements:\n3.", "Third."],
    ["Grade 1", "1. Read an example.\n2. Split\ncontinuation.", "GEOGRAPHY\nSTRAND", "3.\nThird."],
])
def test_social_continuations_and_new_numbers_can_cross_pdf_blocks(monkeypatch, blocks):
    # PyMuPDF 1.25.5 and 2.2 group the same words into different blocks.
    monkeypatch.setattr(ohio, "_pages", lambda *_: [(12, blocks)])
    rows = ohio._social(b"")
    assert [next(rows) for _ in range(3)] == [
        (("1",), "1.1", "Read an example."),
        (("1",), "1.2", "Split continuation."),
        (("1",), "1.3", "Third."),
    ]


@pytest.mark.parametrize("blocks", [
    ["1. No grade."],
    ["Grade 1", "Grade 2", "1. Ambiguous grade."],
    ["Grade 1", "2. Missing first statement."],
    ["Grade 1", "1. One.", "1. Duplicated."],
    ["Grade 1", "1. \nContent Statements:"],
])
def test_social_rejects_incomplete_or_repeated_statements(monkeypatch, blocks):
    monkeypatch.setattr(ohio, "_pages", lambda *_: [(12, blocks)])
    with pytest.raises(ValueError, match="page 12"):
        list(ohio._social(b""))
