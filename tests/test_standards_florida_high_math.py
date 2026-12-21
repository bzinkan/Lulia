"""High school course samples should not duplicate the full Florida grade band."""
import pytest

from scripts.standards_florida_high_math import _page, _properties
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_florida_high_mathematics_grade_band_and_published_scope():
    high = PUBLICATIONS["fl-math-high-2020"]
    assert high.info_url.startswith("https://")
    assert high.sha256 == PUBLICATIONS["fl-math-best"].sha256
    assert set(high.codes) == {"9", "10", "11", "12"}
    assert high.codes["9"] == high.codes["10"] == high.codes["11"] == high.codes["12"]
    assert len(high.codes["9"]) == 337
    assert all(code.startswith("MA.912.") for code in high.codes["9"])


def test_florida_preserves_stacked_fractions_and_excludes_examples():
    rows = [(12, 4, "MA.912.T.2.3 Work with these angles: 0,"), (9, 4, "𝜋"),
            (9, 4, "6,"), (9, 4, "𝜋"), (9, 4, "3 and"), (9, 4, "𝜋"), (9, 4, "4"),
            (12, 4, "in radians."), (11, 6, "Example: Find the cosine.")]
    assert list(_page(165, rows)) == [
        (("9", "10", "11", "12"), "MA.912.T.2.3", "Work with these angles: 0, 𝜋/6, 𝜋/3 and 𝜋/4 in radians."),
    ]
    with pytest.raises(ValueError):
        list(_page(165, rows[:6] + rows[7:]))
    with pytest.raises(ValueError):
        list(_page(165, [(12, 4, "MA.912.AR.2.2 Unexpected."), *rows[1:]]))


def test_florida_integral_limits_are_read_in_source_order():
    one = ["\uf0b7 ∫𝑓(𝑥)𝑑𝑥", "𝑏", "𝑎", "= −∫𝑓(𝑥)𝑑𝑥", "𝑎", "𝑏"]
    examples = one * 6 + ["+ ∫𝑔(𝑥)𝑑𝑥", "𝑐", "𝑏", "."]
    assert _properties(examples).startswith("• ∫_{𝑎}^{𝑏} 𝑓(𝑥)𝑑𝑥 = −∫_{𝑏}^{𝑎} 𝑓(𝑥)𝑑𝑥")
    with pytest.raises(ValueError):
        _properties(examples[:-2])
