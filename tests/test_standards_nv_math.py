"""Nevada grade-specific standards stay in their published grade and domain."""
from types import SimpleNamespace

import pytest

from scripts.standards_nv_math import _check, _extract, _join, _page
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def test_nevada_grade_inventory_and_incomplete_line_hold():
    for grade, n in zip("K12345678", (22, 21, 26, 25, 28, 26, 29, 24, 28), strict=True):
        name = REFERENCE["NV", grade, "Math"]
        source = PUBLICATIONS[name]
        assert set(source.codes) == {grade} and len(source.codes[grade]) == n
        assert all(key.startswith(grade + ".") for key in source.codes[grade])
        assert source.info_url == "https://doe.nv.gov/nevada-academic-standards/math/standards/"
    result = comparison("NV", "1", "Math", ["1.G.A.3", "1.G.A.4"])
    assert result["source_review"] == ["1.G.A.3"]
    assert result["unexpected"] == ["1.G.A.4"]


def test_read_footnote_and_page_continuation_independently():
    first = [(True, "5.NF"), (True, "B. Fractions"), (False, "7."), (False, "Divide fractions.1"),
             (False, "a. Use"), (False, "1Limit this task."), (False, "Include diagrams.")]
    second = [(False, "a diagram."), (True, "5.MD"), (True, "A. Measures"), (False, "1. Convert.")]
    groups, notes = _extract([first, second])
    assert _join(groups["5.NF.B.7"]) == "Divide fractions.1 a. Use a diagram."
    assert _join(notes[1]) == "Limit this task. Include diagrams."
    assert _join(groups["5.MD.A.1"]) == "Convert."
    with pytest.raises(ValueError, match="inventory"):
        list(_check(groups, notes))
    with pytest.raises(ValueError, match="repeated"):
        _extract([first, second, second])
    with pytest.raises(ValueError, match="cluster"):
        _extract([[(True, "2.OA"), (False, "1. Count.")]])


def test_mathematical_notation_in_grade_specific_examples():
    text = "32 × 3–5 = 3–3 = 1/33 = 1/27. 1/2/1/4 and V = s3 and A = 6 s2."
    block = {"lines": [{"spans": [{"text": text, "flags": 4}]}]}
    page = SimpleNamespace(get_text=lambda kind: {"blocks": [block]})
    assert list(_page(page)) == [(0, "3² × 3⁻⁵ = 3⁻³ = 1/3³ = 1/27. (1/2)/(1/4) and V = s³ and A = 6 s².")]
