"""Alabama regular mathematics pathway, grade qualification and table layout."""
from types import SimpleNamespace

import pytest

from scripts.standards_al_math import _column, _parents
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison, wording_digest


def test_alabama_math_regular_grades_and_restarted_numbers():
    name = "al-math-2019"
    pub = PUBLICATIONS[name]
    assert pub.edition == "2019"
    assert pub.sha256 == "2daf781d6db591d3d007d0479cbc00bd2b6d7811f296dae61bf5ab7d5b1a18f3"
    totals = (23, 23, 27, 26, 29, 23, 28, 22, 30)
    assert set(pub.codes) == set("K12345678")
    for grade, total in zip("K12345678", totals, strict=True):
        assert REFERENCE["AL", grade, "Math"] == name
        assert pub.codes[grade] == {f"{grade}.{i}" for i in range(1, total + 1)}
        view = comparison("AL", grade, "Math", [f"{grade}.1", "1"])
        assert view["expected"] == total and view["matched"] == 1
    assert all(("AL", str(g), "Math") not in REFERENCE for g in range(9, 13))


def test_alabama_parent_scope_and_wrapping():
    rows = [(175, "1. Compare two- and three-"), (193, "dimensional shapes."),
            (193, "a. Use a drawing."), (175, "Examples: draw a box."),
            (175, "2. Use two- and three-digit numbers.")]
    assert list(_parents("K", rows)) == [
        (("K",), "K.1", "Compare two- and three-dimensional shapes."),
        (("K",), "K.2", "Use two- and three-digit numbers."),
    ]
    assert list(_parents("1", [(181, "5. Count. Example: count to two")])) == [(("1",), "1.5", "Count.")]
    assert list(_parents("8", [(172, "28. Explain real-world"), (190, "applications")])) == [
        (("8",), "8.28", "Explain real-world applications")
    ]
    for tail in ([], [(193, "a. Detail.")], [(175, "2. Next statement.")]):
        with pytest.raises(ValueError, match="continuation|Incomplete"):
            list(_parents("K", [rows[0], *tail]))


def test_alabama_mixed_strand_and_numbered_spans():
    def line(top, spans):
        return {"bbox": (0, top), "spans": [{"bbox": (x,), "text": text} for x, text in spans]}

    page = SimpleNamespace(get_text=lambda *a, **k: {"blocks": [{"lines": [
        line(22, [(636, "Grade 5 Mathematics")]),
        line(221, [(63, "Other column. "), (217, "16."), (232, " "), (235, "Make a line plot.")]),
    ]}]})
    assert _column(page, "5") == [(217, "16. Make a line plot.")]
    with pytest.raises(ValueError, match="heading"):
        _column(page, "4")


def test_grade_five_fraction_layout_must_match_every_denominator():
    runs = [(217, "16. Make a line plot to display a data set of measurements in fractions of a unit ("),
            (603, "1"), (603, "2,"), (614, "1"), (614, "4,"), (624, "1"), (624, "8).")]
    row, = _parents("5", runs)
    assert row[-1].endswith("(1/2, 1/4, 1/8).")
    place, = _parents("5", [(217, "3. Compare with"), (615, "1"),
                             (613, "10 of what it represents in"), (235, "the next place.")])
    assert place[-1] == "Compare with 1/10 of what it represents in the next place."
    for damaged in [runs[:-1], runs[:-1] + [(624, "6).")], runs[:1] + runs[3:],
                    [(217, "3. Compare one place with another.")]]:
        with pytest.raises(ValueError, match="fraction"):
            list(_parents("5", damaged))


def test_alabama_math_rendered_fraction_fingerprint():
    text = "Make a line plot to display a data set of measurements in fractions of a unit (1/2, 1/4, 1/8)."
    assert PUBLICATIONS["al-math-2019"].wording["5"]["5.16"] == wording_digest(text)
