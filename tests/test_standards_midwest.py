"""Grade boundary, notation and full-identifier checks with fictional source text."""
from io import BytesIO

from openpyxl import Workbook
import pytest

from scripts import standards_midwest as mw


def _book(*rows, name="Sheet1"):
    doc = Workbook()
    doc.active.title = name
    doc.active.append(["Title"])
    for values in rows:
        doc.active.append(values)
    buffer = BytesIO()
    doc.save(buffer)
    doc.close()
    return buffer.getvalue()


def _reader(subject):
    return mw.MIDWEST_READERS["MO", subject]


def test_ela_prefers_printed_suffix_and_complete_research_codes(monkeypatch):
    monkeypatch.setitem(mw._MO_COUNTS, "ELA", (0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 1))
    body = _book(
        ["ELA", "3.W.2.A.f", 3, "W", "", 2, "", "A", "", "g", "Write:", "f", "a story."],
        ["ELA", "6.W.1.A.a", 6, "W", "", 1, "", "A", "", "", "Make a list."],
        ["ELA", "9-10.W.1.A.b", "9 to 10", "W", "", 1, "", "A", "", "", "Check sources."],
    )
    assert list(_reader("ELA")(body)) == [
        (("3",), "3.W.2.A.f", "Write: a story."),
        (("6",), "6.W.1.A.a", "Make a list."),
        (("9", "10"), "9-10.W.1.A.b", "Check sources."),
    ]


def test_math_joins_both_clauses_and_preserves_exponents_but_skips_algebra(monkeypatch):
    monkeypatch.setitem(mw._MO_COUNTS, "Mathematics", (0,) * 8 + (1,))
    row = [328, "Mathematics", 8, "", "EEI", "", "A", "", 2, "a", "8.EEI.A.2a",
           "Investigate.", "a", "Compare x2 = p and x3 = p."]
    body = _book(row, [374, "Mathematics", "A1", "Algebra"])
    assert list(_reader("Math")(body)) == [
        (("8",), "8.EEI.A.2a", "Investigate. Compare x² = p and x³ = p."),
    ]
    for detail, issue in [("", "exponents"), ("Compare x2.", "exponents")]:
        with pytest.raises(ValueError, match=issue):
            list(_reader("Math")(_book([*row[:-1], detail])))


def test_ecology_component_separates_repeated_codes_only_for_confirmed_heading(monkeypatch):
    monkeypatch.setitem(mw._MO_COUNTS, "Science", (0,) * 6 + (2, 2, 2))
    parts = ["Science", "6-8.LS2.C.1", "6-8", "LS", "", "LS2", "", "C"]
    first = [*parts, "Interdependent Relationships in Ecosystems", 1, "Explain.", "Boundary."]
    second = [*parts, "Resilience", 1, "Predict."]
    assert list(_reader("Science")(_book(first, second))) == [
        (("6", "7", "8"), "6-8.LS2.A.1", "Explain."),
        (("6", "7", "8"), "6-8.LS2.C.1", "Predict."),
    ]
    with pytest.raises(ValueError, match="repeated"):
        list(_reader("Science")(_book(second, second)))


def test_engineering_requires_the_printed_components_to_agree(monkeypatch):
    monkeypatch.setitem(mw._MO_COUNTS, "Science", (0, 0, 1, 0, 1))
    grade2 = ["Science", "2.ETS1.B1", 2, "", "", "ETS1", "", "B", "", 1, "Plan."]
    grade4 = ["Science", "4.ETS1B.1", 4, "", "", "ETS1", "", "B", "", 1, "Test."]
    assert [code for _, code, _ in _reader("Science")(_book(grade2, grade4))] == [
        "2.ETS1.B.1", "4.ETS1.B.1",
    ]
    grade4[7] = "A"
    with pytest.raises(ValueError, match="Inconsistent"):
        list(_reader("Science")(_book(grade2, grade4)))


def test_social_uses_full_codes_and_only_the_elementary_tab(monkeypatch):
    monkeypatch.setitem(mw._MO_COUNTS, "Social Studies", (1, 0, 1, 0, 1))
    body = _book(
        ["Social Studies", "K.EG.4.A.b", "K", "E.4", "", "A", "", "b", "Select."],
        ["Social Studies", "2. PC.1.B.a", 2, "PC.1", "", "B", "", "a", "Describe."],
        ["Social Studies", "4.GS.3.B.a", 4, "GS.2", "", "B", "", "a", "Discuss."],
        name="K-5",
    )
    assert [code for _, code, _ in _reader("Social Studies")(body)] == [
        "K.EG.4.A.b", "2.PC.1.B.a", "4.GS.3.B.a",
    ]


@pytest.mark.parametrize("label,detail,expected", [
    ("3.W.2.A.b", "One.", "Inconsistent"),
    ("3.W.2.A.a", "", "Incomplete"),
    ("3.W.2.A.a", "One.", "grade counts"),
])
def test_partial_or_inconsistent_workbook_is_rejected(label, detail, expected):
    body = _book(["ELA", label, 3, "W", "", 2, "", "A", "", "a", "Draft:", "a", detail])
    with pytest.raises(ValueError, match=expected):
        list(_reader("ELA")(body))


def test_ia_keeps_clauses_across_pages_and_omits_anchor_and_inapplicable_slots(monkeypatch):
    pages = [(22, [(36, 120, "Grade 2"), (54, 220, "1. Write a note.")]),
             (23, [(90, 90, "a. Sign it. (WF. 2.1) (DOK 1)"),
                   (54, 120, "4. (Begins in grade 3) (W.2.4)")]),
             (26, [(54, 130, "1. Anchor (W.2.1)")]),
             (70, [(36, 140, "Grades 11–12"), (54, 165, "6. Practice. (L.11-"),
                   (72, 183, "12.6)"), (54, 200, "8. (Not applicable to literature) (RL.11-12.8)")])]
    monkeypatch.setattr(mw, "_pages", lambda *args: pages)
    monkeypatch.setattr(mw, "_IA_COUNTS", (0, 0, 1) + (0,) * 8 + (1, 1))
    assert list(mw.MIDWEST_READERS["IA", "ELA"](b"")) == [
        (("2",), "WF.2.1", "Write a note. a. Sign it."),
        (("11", "12"), "L.11-12.6", "Practice."),
    ]


@pytest.mark.parametrize("line,reason", [
    ("1. Respond. (W.K.2)", "Misplaced"),
    ("1. Respond. (W.3.1)", "Misplaced"),
    ("1. Respond.", "Unfinished"),
])
def test_ia_honors_printed_grade_and_item_number(monkeypatch, line, reason):
    monkeypatch.setattr(mw, "_pages", lambda *args: [(14, [(36, 80, "Kindergarten"), (54, 90, line)])])
    with pytest.raises(ValueError, match=reason):
        list(mw._ia_entries(b""))


def test_idaho_carries_subparts_and_bands_but_excludes_future_and_optional_tasks(monkeypatch):
    pages = [
        (10, [(260, 80, "Kindergarten"), (60, 100, "Foundational Reading Skills Strand"),
              (524, 110, "K.FR-"), (60, 125, "Print Concepts (PC)"), (60, 145, "1. Read."),
              (74, 155, "1a. Turn the page."), (554, 742, "6")]),
        (11, [(524, 70, "K.RC-"), (60, 88, "Text Complexity (TC)"),
              (60, 100, "1. (Text Complexity begins in grade 2.)")]),
        (52, [(230, 70, "Grades 9/10"), (524, 110, "9/10.W-"), (60, 125, "Range of Writing (RW)"),
              (60, 145, "2. (Teachers can assign this at their discretion.)"), (60, 180, "3. Write a well-")]),
        (53, [(60, 65, "organized paragraph."), (54, 81, "*Note: Supplementary guidance.")]),
    ]
    monkeypatch.setattr(mw, "_pages", lambda *args: pages)
    assert list(mw._id_entries(b"")) == [
        ("K", "K.FR-PC.1", "Read. 1a. Turn the page."),
        ("9-10", "9/10.W-RW.3", "Write a well-organized paragraph."),
    ]


@pytest.mark.parametrize("heading,sub", [("2.VD-", "Vocabulary (AV)"), ("1.VD-", "Mechanics (M)")])
def test_idaho_grade_and_strand_must_agree(monkeypatch, heading, sub):
    monkeypatch.setattr(mw, "_pages", lambda *args: [
        (14, [(230, 65, "Grade 1"), (522, 112, heading), (60, 136, sub)]),
    ])
    with pytest.raises(ValueError, match="Misplaced Idaho"):
        list(mw._id_entries(b""))


def test_iowa_math_retains_state_codes_and_excludes_other_columns(monkeypatch):
    monkeypatch.setattr(mw, "_IA_MATH_PAGES", {"2": range(37, 38)})
    monkeypatch.setattr(mw, "_pages", lambda *args: [
        (37, [(36, 72, "Domain"), (177, 96, "Standard"),
              (39, 117, "2.MD.IA.C.2 Name two coins. Conceptual"), (368, 117, "Procedural"),
              (39, 143, "2.MD.C.8 Count."), (57, 161, "a. Add 5¢."), (459, 161, "Reasoning")]),
    ])
    assert list(mw._ia_math_entries(b"")) == [
        ("2", "2.MD.IA.C.2", "Name two coins."),
        ("2", "2.MD.C.8", "Count. a. Add 5¢."),
    ]


@pytest.mark.parametrize("line", ["1.OA.A.1 Count.", "Missing a label."])
def test_iowa_math_rejects_page_mismatch_or_missing_label(monkeypatch, line):
    monkeypatch.setattr(mw, "_pages", lambda *args: [(19, [(39, 100, line)])])
    with pytest.raises(ValueError, match="Iowa math"):
        list(mw._ia_math_entries(b""))
