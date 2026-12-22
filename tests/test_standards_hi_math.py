"""Hawaiʻi retains the adopted publisher text during its staggered math transition."""
import pytest

from scripts.standards_editions import statements
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def test_hawaii_current_math_has_state_provenance_and_school_level_dates():
    name = "hi-ccss-math-2010"
    source = PUBLICATIONS[name]
    assert source.state == "HI" and source.subject == "Math"
    assert source.edition == "Common Core 2010"
    assert source.info_url == "https://sites.google.com/k12.hi.us/mathematics/standards"
    assert source.sha256 == "2d28ded26c7394f55525550e32bb96786da2e9a3276ccca8873e80ebcdebab11"
    counts = (22, 21, 26, 25, 28, 26, 29, 24, 28, 156, 156, 156, 156)
    for grade, n in zip(["K", *map(str, range(1, 13))], counts, strict=True):
        assert REFERENCE["HI", grade, "Math"] == name
        view = comparison("HI", grade, "Math", [])
        assert view["id"] == name and view["expected"] == n
        assert view["matched"] == 0 and view["guidance_url"] == source.info_url
        for term in ("2027–28", "2028–29", "2029–30", "course"):
            assert term in view["transition"]
    assert len(set().union(*source.codes.values())) == 385
    assert source.codes["9"] == source.codes["10"] == source.codes["11"] == source.codes["12"]
    assert "N-RN.1" in source.codes["9"] and "N-RN.1" not in source.codes["8"]


def test_shared_math_pdf_never_creates_an_adoption_or_equates_prefixed_spelling():
    source = PUBLICATIONS["hi-ccss-math-2010"]
    assert comparison("HI", "K", "Math", ["K.CC.1"])["matched"] == 1
    assert comparison("HI", "K", "Math", ["CCSS.Math.Content.K.CC.1"])["matched"] == 0
    assert comparison("HI", "K", "ELA", [])["id"] != "hi-ccss-ela-2010"
    with pytest.raises(ValueError, match="missing state adoption reference"):
        statements("HI", "ELA", PUBLICATIONS["vt-ccss-ela-2010"].url, b"")
    with pytest.raises(ValueError, match="missing state adoption reference"):
        statements("HI", "Math", source.url + "?different", b"")
