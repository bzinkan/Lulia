"""North Carolina grade objectives, including irregular print in the public exports."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_nc_social import _objectives, _verified, north_carolina_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_objective_boundaries_and_parent_codes():
    text = """North Carolina Content Standards Kindergarten Social Studies
I.1.1 Inquiry belongs to a separate band.
Standards
Objectives
K.C&G.1 A parent standard.
* K.C&G.1.2 First statement.K.C&G.1.3 Second statement.
March 11, 2026"""
    assert list(_objectives(text, "K")) == [
        (("K",), "K.C&G.1.2", "First statement."),
        (("K",), "K.C&G.1.3", "Second statement."),
    ]
    with pytest.raises(ValueError, match="grade"):
        list(_objectives(text, "1"))
    with pytest.raises(ValueError, match="objectives"):
        list(_objectives(text.replace("2026", "2022"), "K"))


def test_grade_files_are_pinned_and_complete():
    with pytest.raises(ValueError, match="file changed"):
        _verified("nc-2.txt", b"replaced")
    buf = BytesIO()
    with ZipFile(buf, "w") as bundle:
        bundle.writestr("nc-1.txt", b"one grade only")
    with pytest.raises(ValueError, match="nine"):
        list(north_carolina_social(buf.getvalue()))


def test_grade_codes_keep_irregular_punctuation():
    codes = PUBLICATIONS["nc-social-2026"].codes
    assert set(codes) == set("K12345678")
    assert [len(codes[g]) for g in "K12345678"] == [17, 18, 14, 14, 19, 23, 18, 20, 25]
    review = SOURCE_REVIEW["nc-social-2026"]
    assert {"1 B.1.2", "5 G 1.4", "6.C&G. 1.2", "8.G1.5", "K.C&G.1.3"} <= review
    assert "1 B.1.2" in codes["1"] and "1.B.1.2" not in codes["1"]
    assert not any(c.startswith("I.") for items in codes.values() for c in items)
