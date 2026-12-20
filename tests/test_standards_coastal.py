"""Offline boundaries for the four coastal publication readers."""
import pytest

from scripts import standards_coastal as coastal


def _fixture(monkeypatch, counts, grades, *pages):
    totals = tuple(grades.count(grade) for grade in "K12345678")
    monkeypatch.setattr(coastal, counts, totals)
    name = "_arkansas_lines" if counts == "_AR_COUNTS" else "_pages"
    monkeypatch.setattr(coastal, name, lambda *args: iter(pages))


def test_ar_math_keeps_nested_conditions_and_angle_continuation(monkeypatch):
    _fixture(monkeypatch, "_AR_COUNTS", "K4",
             (7, [(54, 400, "K.CAR.1.:"), (108, 402, "Use objects."), (108, 418, "•"),
                  (126, 416, "Limit to ten."), (54, 449, "Shapes"), (240, 691, "Contents")]),
             (19, [(54, 700, "4.GM.1: Describe a one-")]),
             (20, [(54, 38, "Grade 4 Math Standards"), (108, 80, "degree angle.")]))
    assert list(coastal._ar_math(b"")) == [
        (("K",), "K.CAR.1", "Use objects. • Limit to ten."),
        (("4",), "4.GM.1", "Describe a one-degree angle."),
    ]


def test_ar_math_retains_pdf_superscripts():
    pdf = pytest.importorskip("pymupdf")
    with pdf.open() as doc:
        for _ in range(43):
            doc.new_page()
        page = doc[21]
        page.insert_text((108, 200), "cm", fontsize=12)
        page.insert_text((124, 196), "3", fontsize=8)
        data = doc.tobytes()
    assert any(t == "cm³" for x, y, t in dict(coastal._arkansas_lines(data))[22])


def test_sc_ela_filters_placeholders_but_preserves_anchored_support(monkeypatch):
    _fixture(monkeypatch, "_SC_ELA_COUNTS", "1",
             (43, [(72, 120, "ELA.1.F.1.1"), (180, 120, "There is not an indicator for first grade."),
                   (72, 180, "ELA.1.R.1.2"), (180, 180, "Instruction of this indicator begins in fourth grade."),
                   (72, 220, "ELA.1.F.3.4"), (180, 220, "Read these")]),
             (44, [(72, 741, "Approved"), (198, 86, "words. *"), (78, 112, "Indicator Insight:"),
                   (78, 136, "ELA.1.F.3.4 *with prompting and support."),
                   (78, 155, "ELA.1.F.3.4 Commentary about examples.")]))
    assert list(coastal._sc_ela(b"")) == [
        (("1",), "ELA.1.F.3.4", "Read these words. *with prompting and support."),
    ]


def test_ms_social_joins_pages_but_excludes_objectives_and_compacted_courses(monkeypatch):
    _fixture(monkeypatch, "_MS_COUNTS", "166",
             (30, [(72, 401, "1.CR.2"), (72, 411, "Describe the")]),
             (31, [(72, 67, "CIVIL RIGHTS"), (72, 78, "Standard"), (72, 89, "school community."),
                   (292, 90, "1."), (310, 90, "Discuss.")]),
             (64, [(72, 83, "6. 3"), (72, 103, "Label a map.")]),
             (69, [(72, 370, "6.16"), (72, 400, "Identify these regions:")]),
             (70, [(106, 112, "• Oceania")]),
             (82, [(72, 120, "7.3"), (72, 144, "Compacted course.")]))
    assert list(coastal._ms_social(b"")) == [
        (("1",), "1.CR.2", "Describe the school community."),
        (("6",), "6.3", "Label a map."),
        (("6",), "6.16", "Identify these regions: • Oceania"),
    ]


def test_sc_math_joins_stacked_fraction_skips_insights_and_compacted_course(monkeypatch):
    _fixture(monkeypatch, "_SC_MATH_COUNTS", "4",
             (55, [(72, 100, "4.NR.2. Heading"), (77, 214, "4.NR.2.6  Compare"),
                   (145, 231, "benchmarks 0,"), (286, 214, "1"), (286, 224, "2, and 1"),
                   (145, 256, "using models."), (345, 216, "Extra guidance."),
                   (266, 744, "Emended July 2026")]),
             (86, [(77, 121, "7.MGSR.1.2  Compacted course.")]))
    assert list(coastal._sc_math(b"")) == [
        (("4",), "4.NR.2.6", "Compare benchmarks 0, 1/2, and 1 using models."),
    ]


@pytest.mark.parametrize("code, reason", [
    ("2.NR.2.6", "misplaced"),
    ("4.NR.2.6", "fraction"),
    ("4.NR.1.4", "totals"),
])
def test_sc_math_rejects_wrong_grade_broken_fraction_or_missing_rows(monkeypatch, code, reason):
    _fixture(monkeypatch, "_SC_MATH_COUNTS", "44", (55, [(77, 200, code), (145, 200, "Compare.")]))
    with pytest.raises(ValueError, match=reason):
        list(coastal._sc_math(b""))


def test_duplicate_identifiers_are_rejected_before_overwrite(monkeypatch):
    _fixture(monkeypatch, "_MS_COUNTS", "6",
             (64, [(72, 83, "6. 3"), (72, 103, "First."), (72, 200, "6.3")]))
    with pytest.raises(ValueError, match="Repeated"):
        list(coastal._ms_social(b""))
