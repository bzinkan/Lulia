"""Agency-specific page boundaries, wording, course scope and grade bands."""
import pytest

from scripts import standards_appalachia as ap


def _pages(monkeypatch, *pages):
    monkeypatch.setattr(ap, "_pages", lambda *args: iter(pages))


def _ar_header(grade):
    return (54, 38, f"Grade {grade} English Language Arts Standards")


def test_arkansas_keeps_printed_code_and_wrapped_text(monkeypatch):
    monkeypatch.setattr(ap, "_AR_FIRST", (7, 11))
    monkeypatch.setattr(ap, "_AR_COUNTS", (0, 3))
    _pages(monkeypatch, (11, [_ar_header(1), (54, 720, "1.FR.19.PE: Decode words such as")]),
           (12, [_ar_header(1), (108, 79, "tree."), (54, 100, "Fluency"),
                 (54, 130, "1.RF.24.F:"), (108, 130, "Read grade-"), (108, 145, "level texts."),
                 (54, 177, "1.V.1: Use examples."), (241, 300, "Return to the Table of Contents")]))
    assert list(ap._arkansas(b"")) == [
        (("1",), "1.FR.19.PE", "Decode words such as tree."),
        (("1",), "1.RF.24.F", "Read grade-level texts."),
        (("1",), "1.V.1", "Use examples."),
    ]


def test_arkansas_keeps_list_items_and_exact_two_digit_grade(monkeypatch):
    monkeypatch.setattr(ap, "_AR_COUNTS", (0,) * 12 + (1,))
    _pages(monkeypatch, (65, [_ar_header(12), (54, 190, "12.L.1.S: Identify the following:"),
                              (108, 213, "•"), (126, 213, "Nouns"), (108, 230, "•"), (126, 230, "Verbs")]))
    assert list(ap._arkansas(b"")) == [(("12",), "12.L.1.S", "Identify the following: • Nouns • Verbs")]


@pytest.mark.parametrize("lines,error", [
    ([_ar_header(2)], "grade header"),
    ([_ar_header(1), (54, 186, "2.RC.1.RF: Write.")], "code"),
    ([_ar_header(1), (108, 92, "continuation.")], "Unscoped"),
    ([_ar_header(1), (54, 186, "1.V.1: Read."), (54, 200, "1.V.1: Write.")], "code"),
    ([_ar_header(1), (54, 186, "1.V.1: Read.")], "grade counts"),
])
def test_arkansas_checks_grade_and_completeness(monkeypatch, lines, error):
    _pages(monkeypatch, (11, lines))
    with pytest.raises(ValueError, match=error):
        list(ap._arkansas(b""))


@pytest.mark.parametrize("boundary", [
    "Clarification Statement: Examples", "State Assessment Boundary: Examples",
    "Science and Engineering Practices", "Clarification statement: Evidence",
])
def test_south_carolina_uses_only_the_printed_expectation(monkeypatch, boundary):
    monkeypatch.setattr(ap, "_SC_SECTIONS", (("6", 103, 104, 1),))
    _pages(monkeypatch, (103, [(72, 551, "Page 101"), (325, 90, "Matter"),
                               (134, 110, "6-PS1-4. Develop"), (78, 125, "a model."),
                               (78, 139, boundary), (78, 152, "More details.")]),
           (104, [(294, 115, "Supporting ideas continued.")]))
    assert list(ap._south_carolina(b"")) == [(("6",), "6-PS1-4", "Develop a model.")]


@pytest.mark.parametrize("lines,error", [
    (["3-PS2-1. Compare forces."], "grade"),
    (["K-PS2-1. Compare forces.", "K-PS2-2. Solve."], "row count"),
    (["K-PS2-1. Compare forces."], "boundary"),
    (["K-PS2-1. Compare", "Clarification Statement: Example"], "wording"),
    (["Supporting ideas."], "grade counts"),
])
def test_south_carolina_rejects_invalid_locations_and_missing_sections(monkeypatch, lines, error):
    _pages(monkeypatch, (14, [(78, 104, s) for s in lines]))
    with pytest.raises(ValueError, match=error):
        list(ap._south_carolina(b""))


_IL_HEAD = "Students who demonstrate understanding can:"
_IL_TAIL = "The performance expectations above were developed using the following elements."


def _il(*parts):
    return [(23, 74, s) for s in parts]


@pytest.mark.parametrize("page,prefix,grades", [
    (5, "K", ("K",)), (21, "K-2", ("K", "1", "2")), (46, "3-5", ("3", "4", "5")),
    (74, "MS", ("6", "7", "8")),
])
def test_illinois_keeps_grade_and_band_prefixes(monkeypatch, page, prefix, grades):
    code = f"{prefix}-ETS1-1" if prefix != "K" else "K-PS2-1"
    lines = _il("Topic heading", _IL_HEAD, f"{code}.", "Design a", "model.* [Clarification",
                "Statement: An example.]", _IL_TAIL, f"{code}. Cross-reference.")
    monkeypatch.setattr(ap, "_IL_SCOPES", {prefix: (page, page, 1, grades)})
    _pages(monkeypatch, (page, lines))
    assert list(ap._illinois(b"")) == [(grades, code, "Design a model.*")]


def test_illinois_does_not_split_on_references_or_include_boundaries():
    lines = _il(_IL_HEAD, "MS-ESS1-1. Draw the system. [C larification Statement: Examples.]",
                "MS-ESS1-2. Use evidence.", "[Assessment Boundary: Some examples.]", _IL_TAIL)
    assert [row[3] for row in ap._illinois_page(67, lines)] == ["Draw the system.", "Use evidence."]


@pytest.mark.parametrize("parts,error", [
    (["K-PS2-1. Observe."], "header"),
    ([_IL_HEAD, "K-PS2-1. Observe."], "boundary"),
    ([_IL_HEAD, "MS-PS2-1. Observe.", _IL_TAIL], "scope"),
    ([_IL_HEAD, "K-PS2-1. Observe", _IL_TAIL], "wording"),
    ([_IL_HEAD, _IL_TAIL], "Empty"),
])
def test_illinois_rejects_incomplete_or_wrong_grade_tables(parts, error):
    with pytest.raises(ValueError, match=error):
        list(ap._illinois_page(5, _il(*parts)))
