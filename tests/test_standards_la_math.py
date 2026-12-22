"""Louisiana grade boundaries, equation transcription and edition transition."""
from types import SimpleNamespace

import pytest

from scripts.standards_la_math import _grade, _line, _page
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def test_current_grade_lists_preserve_the_edition_and_exclude_high_school():
    publication = PUBLICATIONS["la-math-2017"]
    grades = "K12345678"
    assert set(publication.codes) == set(grades)
    assert [len(publication.codes[g]) for g in grades] == [23, 22, 26, 26, 29, 26, 29, 24, 28]
    for grade in grades:
        view = comparison("LA", grade, "Math", [])
        assert view["id"] == "la-math-2017"
        assert view["edition"] == "December 2017 update"
        assert "2026–27" in view["transition"] and "2027–28" in view["transition"]
        assert view["guidance_url"].endswith("k-12-lssm-faq.pdf#page=1")
        assert all(c.startswith(grade + ".") and len(c.split(".")) == 4 for c in publication.codes[grade])
    assert "1.MD.D.5" in publication.codes["1"]
    assert "3.NBT.A.3" in publication.codes["3"]
    assert all(("LA", str(n), "Math") not in REFERENCE for n in range(9, 13))


def _span(text, size=11, flags=0, font="Calibri"):
    return {"text": text, "size": size, "flags": flags, "font": font}


def test_number_column_keeps_a_wrapped_range_and_child_clauses():
    def row(x, text):
        return {"bbox": [x, 411, 450, 422], "spans": [_span(text)]}

    lines = [
        row(40, "Number and Operations in Base Ten"), row(528, "2.NBT"),
        row(40, "A. Read and write numbers."), row(54, "1. Use a range from 100–"),
        row(72, "900."), row(80, "a. Explain the range."),
        row(40, "B. Compare."), row(54, "2. Show your comparison."),
    ]
    page = SimpleNamespace(get_text=lambda *args, **kw: {"blocks": [{"lines": lines}]} if args else "Grade 2")
    assert list(_grade("2", _page([page], 1, "2"))) == [
        (("2",), "2.NBT.A.1", "Use a range from 100–900. a. Explain the range."),
        (("2",), "2.NBT.B.2", "Show your comparison."),
    ]
    with pytest.raises(ValueError, match="grade heading"):
        list(_page([page], 1, "1"))


def test_superscripts_symbols_and_fractions():
    def symbol(t):
        return _span(t, font="SymbolMT")

    assert _line(40, [_span("3"), _span("–5", 7, 3)]) == "3^(-5)"
    assert _line(39, [symbol("\uf070"), _span("2", 7, 1)]) == "π^(2)"
    assert _line(32, [_span("–3 "), _span("o", 7, 3), _span("C")]) == "–3 °C"
    assert _line(13, [symbol("\uf07f\uf0b4\uf0b8\uf0b9")]) == "□×÷≠"
    assert _line(27, [_span("15", 11, 3), _span("/12")]) == "15/12"
    assert _line(20, [_span("liters."), _span("5 ", 7, 1)]) == "liters.[5]"
    with pytest.raises(ValueError, match="superscript"):
        _line(40, [_span("note", 7, 3)])
    with pytest.raises(ValueError, match="glyph"):
        _line(40, [_span("\uf070")])


def test_notes_follow_their_item_or_entire_cluster():
    events = [
        ("domain", "3.NBT"), ("cluster", "A. Group.[4]"),
        ("number", "1. Show work.[1]"), ("number", "2. Explain."),
        ("cluster", "B. New group."), ("number", "3. Compare."),
        ("note", "1 Include two"), ("note", "examples."), ("note", "4 A choice of models."),
    ]
    assert [t for _, _, t in _grade("3", events)] == [
        "Show work. [1] Include two examples. [4] A choice of models.",
        "Explain. [4] A choice of models.", "Compare.",
    ]
    with pytest.raises(ValueError, match="Missing Louisiana footnote"):
        list(_grade("3", events[:-1]))


@pytest.mark.parametrize("bad", [
    ("number", "3. Skipped."), ("number", "1. Duplicate."),
    ("domain", "5.NF"), ("domain", "4.NF"), ("cluster", "C. Skipped."),
    ("number", "2. Truncated"),
])
def test_grade_reader_rejects_bad_boundaries(bad):
    with pytest.raises(ValueError):
        list(_grade("4", [("domain", "4.NF"), ("cluster", "A. A group."), ("number", "1. Start."), bad]))
