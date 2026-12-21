"""Synthetic Wisconsin content tables. No agency PDF, live catalog or model required."""

from contextlib import nullcontext
import sys
from types import SimpleNamespace

import pytest

from scripts import standards_wisconsin_math as wi


_HEADER = [(96, 95, "Cluster Statement"), (190, 95, "Notation"), (262, 95, "Standard")]


def test_table_keeps_tagged_rows_but_restores_line_order_inside_each_cell():
    # A late right-hand fragment (pp.42 and 50) and a vertically offset
    # notation (p.124) require different treatment.
    lines = [
        *_HEADER, (96, 127, "A. Cluster heading"),
        (189, 127, "M.1.OA.A.1"), (261, 127, "Compare"), (261, 138, "+ 4."),
        (600, 127, "2"), (189, 158, "M.1.OA.A.2"), (261, 147, "Check multi-"),
        (261, 158, "digit numbers."), (279, 170, "a."), (297, 170, "Estimate."),
    ]
    assert wi._table(50, "1", lines) == {
        "M.1.OA.A.1": "Compare 2 + 4.",
        "M.1.OA.A.2": "Check multi-digit numbers. a. Estimate.",
    }


def test_previous_ids_are_references_and_two_tables_can_share_a_page():
    lines = [
        *_HEADER, (189, 135, "M.K.CC.B.6"), (189, 150, "[WI.2010."), (189, 165, "K.CC.B.5]"),
        (261, 135, "Count."), (96, 240, "Cluster Statement Notation"), (262, 240, "Standard"),
        (185, 259, "M.K.MD.A.1"), (261, 259, "Measure."),
    ]
    assert wi._table(42, "K", lines) == {"M.K.CC.B.6": "Count.", "M.K.MD.A.1": "Measure."}


def test_typesetting_exception_only_applies_to_one_code_on_one_page():
    lines = [*_HEADER, (185, 226, "M .6.NS.B.2"), (261, 226, "Divide.")]
    assert wi._table(109, "6", lines) == {"M.6.NS.B.2": "Divide."}
    with pytest.raises(ValueError, match="notation"):
        wi._table(110, "6", lines)


def test_raised_digits_remain_exponents_and_missing_base_is_not_invented():
    def span(text, flags=0):
        return {"text": text, "flags": flags}

    assert wi._line([span("3"), span("-5", 3), span(" × x"), span("2", 1)]) == "3⁻⁵ × x²"
    assert wi._line([span("("), span("2", 1), span(")")]) == "(²)"
    with pytest.raises(ValueError, match="exponent"):
        wi._line([span("unknown", 3)])
    with pytest.raises(ValueError, match="unreadable"):
        wi._line([span("\ufffd")])


@pytest.mark.parametrize("lines", [
    [(189, 130, "M.1.G.A.1"), (261, 130, "Missing table header.")],
    [*_HEADER, (261, 130, "Before notation.")],
    [*_HEADER, (189, 130, "M.2.G.A.1"), (261, 130, "Other grade.")],
    [*_HEADER, (189, 130, "M.1.G.A.1")],
    [*_HEADER, (189, 130, "M.1.G.A.1"), (261, 130, "First."), (189, 160, "M.1.G.A.1")],
    [*_HEADER, (189, 130, "M.1.G.A.1"), (189, 150, "[WI.2010."), (261, 130, "Incomplete reference.")],
    [*_HEADER, (189, 130, "M.1.G.A.1"), (189, 150, "[WI.2010."), (189, 160, "M.1.G.A.2")],
])
def test_damaged_or_misassigned_cells_are_rejected(lines):
    with pytest.raises(ValueError, match="Wisconsin"):
        wi._table(54, "1", lines)


def test_review_scope_does_not_assign_high_school_pathways_to_grades():
    assert {g: sum(counts) for g, (_, counts) in wi._TABLES.items()} == {
        "K": 23, "1": 20, "2": 26, "3": 24, "4": 29, "5": 26, "6": 29, "7": 24, "8": 28,
    }


def test_document_reader_rejects_grade_shift_and_cross_page_duplicate(monkeypatch):
    def page(*lines):
        cells = [{"bbox": (x, y), "spans": [{"text": text, "flags": 0}]} for x, y, text in lines]
        return SimpleNamespace(get_text=lambda *args, **kwargs: {"blocks": [{"lines": cells}]})

    class Document(dict):
        metadata = {"title": "Wisconsin Standards for Mathematics"}

    pages = Document.fromkeys(range(239))
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(open=lambda **kwargs: nullcontext(pages)))
    monkeypatch.setattr(wi, "_TABLES", {"2": (58, (1, 1))})
    row = [*_HEADER, (189, 127, "M.2.OA.A.1"), (261, 127, "Count."), (690, 555, "49")]
    pages[57] = page((90, 72, "Grade 1 Content Standards"), *row)
    with pytest.raises(ValueError, match="grade heading"):
        list(wi.wisconsin_math(b""))
    pages[57] = page((90, 72, "Grade 2 Content Standards"), *row)
    pages[58] = page(*row)
    with pytest.raises(ValueError, match="identifiers"):
        list(wi.wisconsin_math(b""))
    pages[58] = page(*_HEADER, (189, 127, "M.2.NBT.A.1"), (261, 127, "Group."))
    assert list(wi.wisconsin_math(b"")) == [(("2",), "M.2.OA.A.1", "Count."), (("2",), "M.2.NBT.A.1", "Group.")]
