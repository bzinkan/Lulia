"""Pennsylvania department tables and high school course boundaries."""
import pytest

from scripts.standards_pennsylvania import _cells, _lines


def test_math_keeps_grade_columns_and_ignores_assessment_references():
    lines = [(72, 150, "CC.2.1.PreK.A.1"), (72, 162, "Name numbers in order."),
             (171, 150, "CC.2.1.K.A.1"), (171, 162, "Name the numbers in order."),
             (271, 150, "C.2.3.4.A.2"), (269, 162, "Sort two-"),
             (269, 173, "dimensional figures."), (269, 190, "M04.C-G.1.1.2"),
             (392, 150, "CC.2.2.HS.D.1"), (392, 162, "Express a quantity.")]
    assert list(_cells(reversed(lines), "Math")) == [
        (("K",), "CC.2.1.K.A.1", "Name the numbers in order."),
        (("4",), "C.2.3.4.A.2", "Sort two-dimensional figures."),
    ]


def test_ela_retains_explicit_grade_bands_and_unusual_printed_codes():
    lines = [(473, 151, "CC.1.5.9–10.E"), (473, 163, "Select a tone for the audience."),
             (473, 201, "C.E.1.1.1"), (618, 151, "CC.1.5.11–12E"),
             (618, 163, "Adjust the language to the context.")]
    assert list(_cells(lines, "ELA")) == [
        (("9", "10"), "CC.1.5.9–10.E", "Select a tone for the audience."),
        (("11", "12"), "CC.1.5.11–12E", "Adjust the language to the context."),
    ]
    with pytest.raises(ValueError, match="incomplete"):
        list(_cells(lines[:-1], "ELA"))
    with pytest.raises(ValueError, match="subject"):
        list(_cells(lines, "Math"))


def test_bullets_attached_to_words_are_removed_without_losing_the_statement():
    class Page:
        def get_text(self, kind, flags):
            return {"blocks": [{"lines": [
                {"bbox": (470, 151), "dir": (1, 0), "spans": [{"text": text}]}
                for text in ("\uf0b7 Use combined", "Intentionally Blank", "•")
            ]}]}
    assert list(_lines(Page())) == [(470, 151, "Use combined")]


def test_published_pennsylvania_codes_and_course_exceptions_are_disjoint():
    from scripts.standards_launch import exceptions
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    math = PUBLICATIONS["pa-math-2014-core"]
    primary = PUBLICATIONS["pa-ela-2014-k5"]
    secondary = PUBLICATIONS["pa-ela-2014-612"]
    assert set(math.codes) == set("K12345678")
    assert sum(map(len, math.codes.values())) == 104
    assert sum(map(len, primary.codes.values())) == 332
    assert sum(map(len, secondary.codes.values())) == 378
    assert "C.2.3.4.A.2" in math.codes["4"]
    assert "CC.1.4.5G" in primary.codes["5"]
    assert "CC.1.5.11-12E" in secondary.codes["11"]
    assert secondary.codes["11"] == secondary.codes["12"]
    notes = exceptions()
    for grade in ("9", "10", "11", "12"):
        for state, subject in (("PA", "Math"), ("MI", "Math"), ("MI", "Social Studies")):
            assert (state, grade, subject) in notes
