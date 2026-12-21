"""New York's two social studies publications remain separate by grade."""
import pytest

from scripts.standards_ny_high_social import _key_ideas, new_york_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def test_reading_order_and_activity_boundaries():
    rows = _key_ideas([(14, [
        (72, 43, "Cambria", "9.4 A title and"),
        (72, 79, "Cambria", "a second line"),
        (72, 69, "Cambria", "before the third."),
        (72, 105, "Cambria", "(Standards: 2, 3)"),
        (90, 108, "Cambria", "9.4 a An understanding."),
        (107, 134, "Wingdings", "An activity."),
    ])])
    assert rows == {"9.4": "A title and a second line before the third.", "9.4a": "An understanding."}


def test_two_page_breaks_and_grade_guards():
    pages = [
        (27, [(72, 728, "", "10.10 The text"), (503, 743, "", "Page 26")]),
        (28, [(72, 39, "", "continues."), (72, 65, "", "(Standards: 2)")]),
        (46, [(108, 722, "", "12.G2b More text")]),
        (47, [(108, 16, "", "on a new page.")]),
    ]
    assert _key_ideas(pages) == {"10.10": "The text continues.", "12.G2b": "More text on a new page."}
    with pytest.raises(ValueError, match="Missing cross-page"):
        _key_ideas(pages[1:])
    with pytest.raises(ValueError, match="placement"):
        _key_ideas([(13, [(72, 58, "", "11.4 Another grade.")])])
    with pytest.raises(ValueError, match="publication"):
        list(new_york_social(b"unrecognized PDF"))


def test_publication_scope_and_grade_12_courses():
    scope = "NY", "Social Studies"
    assert REFERENCE[scope[0], "8", scope[1]] == "ny-social-2017"
    name = "ny-high-social-2017"
    assert all(REFERENCE[scope[0], grade, scope[1]] == name for grade in ("9", "10", "11", "12"))
    codes = PUBLICATIONS[name].codes
    assert [len(codes[g]) for g in ("9", "10", "11", "12")] == [44, 44, 46, 49]
    assert {"12.G1", "12.G1A", "12.E2", "12.E4D"} <= codes["12"]
