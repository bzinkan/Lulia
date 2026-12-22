"""Utah's published 2016 content and practice tables remain edition-specific."""
import pytest

from scripts.standards_ut_math import _grade, _line
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def _practices(grade):
    return [(14, 72, f"\x84 Standard {grade}.MP.{i} Practice.") for i in range(1, 9)]


def test_utah_content_and_course_scope():
    for level, grades in (("elementary", "K12345"), ("middle", "678")):
        name = f"ut-math-{level}-2016"
        source = PUBLICATIONS[name]
        assert set(source.codes) == set(grades)
        for grade in grades:
            view = comparison("UT", grade, "Math", [])
            assert view["id"] == name and view["edition"] == "January 2016"
            assert "November 2026" in view["transition"]
            assert view["guidance_url"].endswith("November2026BoardSummary.pdf#page=1")
            assert all(".MP." not in code for code in source.codes[grade])
    assert "1.MD.5" in PUBLICATIONS["ut-math-elementary-2016"].codes["1"]
    assert "8.NS.3" in PUBLICATIONS["ut-math-middle-2016"].codes["8"]
    assert all(("UT", grade, "Math") not in REFERENCE for grade in ("9", "10", "11", "12"))


def test_utah_table_boundaries_and_continuation():
    blocks = _practices("4") + [
        (42, 72, "\x84 Standard 4.NF.2 Compare with a"),
        (43, 99, "benchmark fraction."),
        (43, 99, "a. Explain the answer."),
        (43, 79, "A new strand"),
    ]
    assert list(_grade("4", blocks)) == [(("4",), "4.NF.2", "Compare with a benchmark fraction. a. Explain the answer.")]
    with pytest.raises(ValueError, match="continuation"):
        list(_grade("4", blocks + [(43, 99, "An unrelated example.")]))
    with pytest.raises(ValueError, match="identifier"):
        list(_grade("4", blocks + [blocks[8]]))
    with pytest.raises(ValueError, match="identifier"):
        list(_grade("4", blocks + [(43, 72, "\x84 Standard 5.NF.2 Different grade.")]))
    with pytest.raises(ValueError, match="practice"):
        list(_grade("4", blocks[1:]))


def test_utah_exponents_preserve_sign_and_exact_handwriting_glyph():
    def span(text, flags=0, font="MyriadPro-Regular"):
        return {"text": text, "font": font, "flags": flags}

    assert _line(33, [span("3"), span("–5", 1)]) == "3^(-5)"
    glyph = [span("∏\u2009", font="LucidaHandwriting-Italic"), span("2", 1)]
    assert _line(33, glyph) == "π^(2)"
    assert _line(34, glyph).startswith("∏")
    assert _line(33, [span("∏\u2009")]) == "∏"
    with pytest.raises(ValueError, match="superscript"):
        _line(33, [span("ref", 1)])
