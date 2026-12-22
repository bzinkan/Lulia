"""Printed symbols, sequence checks and holds on the Montana math comparison."""
import pytest

from scripts.standards_mt_math import _math, grade_tables
from scripts.standards_western import montana_math
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_grade_inventory_and_questionable_printed_numerator():
    book = PUBLICATIONS["mt-math-2026"]
    assert {g: len(c) for g, c in book.codes.items()} == dict(zip("K12345678", (25, 24, 27, 25, 28, 26, 28, 23, 28)))
    assert "MT.5.NF.5" in SOURCE_REVIEW["mt-math-2026"]
    assert _math("MT.5.NF.5", "Compare 𝑞 𝑏𝑏= 𝑛𝑛 ×𝑎 𝑛𝑛 ×𝑏𝑏 with 𝑎 𝑏𝑏.") == "Compare q/b = (n × a)/(n × b) with a/b."
    with pytest.raises(ValueError, match="Unreviewed standards publication"):
        list(montana_math(b"changed"))


@pytest.mark.parametrize("code,raw,expected", [
    ("MT.8.EE.2", "Solve 𝑥𝑥2 = 𝑝𝑝 or 𝑥𝑥3 = 𝑝𝑝.", "Solve x² = p or x³ = p."),
    ("MT.8.F.3", "Graph 𝑦𝑦= 𝑚𝑚𝑚𝑚+ 𝑏𝑏.", "Graph y= mx+ b."),
    ("MT.4.NF.1", "Compare 𝑎 𝑏𝑏 with (𝑛𝑛 × 𝑎𝑎) (𝑛𝑛 × 𝑏𝑏).", "Compare a/b with (n × a)/(n × b)."),
    ("MT.3.NF.1", "Compare 1 𝑏𝑏 with 𝑎 𝑏𝑏 .", "Compare 1/b with a/b."),
])
def test_symbols(code, raw, expected):
    assert _math(code, raw) == expected
    with pytest.raises(ValueError):
        _math(code, "A damaged expression.")


def test_nested_parts_grade_and_page_break(monkeypatch):
    monkeypatch.setattr("scripts.standards_mt_math._COUNTS", {"6": ("NS", (1,))})
    pages = [(50, [(54, 90, 11, "• Use a two-"), (72, 100, 11, "part rule:")]),
             (51, [(740, 16, 8, "5 1"), (90, 50, 11, "o compare. (MT.6.NS.1)")])]
    assert grade_tables(pages) == [(("6",), "MT.6.NS.1", "Use a two-part rule: compare.")]
    for broken in (pages[:1], pages[1:], pages + pages, [(47, pages[0][1]), (48, pages[1][1])]):
        with pytest.raises(ValueError):
            grade_tables(broken)
    with pytest.raises(ValueError):
        _math("MT.6.NS.1", "Solve 𝑧.")
