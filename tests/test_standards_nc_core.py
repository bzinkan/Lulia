"""North Carolina text export boundaries and repeated objective checks."""

import pytest

from scripts.standards_nc_core import _HEADINGS, _read, nc_science_2023
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_nc_grade_slots_and_review_codes():
    for key, size, sample in [("nc-math-2017", 210, "NC.4.NBT. 7"),
                              ("nc-science-2023", 161, "PS.3 1.3")]:
        publication = PUBLICATIONS[key]
        assert len(publication.codes) == 9 and "9" not in publication.codes
        assert sum(map(len, publication.codes.values())) == size
        assert sample in SOURCE_REVIEW[key]


def test_math_collects_skills_and_excludes_high_school():
    lines = ["Kindergarten", "* NC.K.CC.1 Count objects.", "   * Count by tens.",
             "Standard: Other heading.", *_HEADINGS[1:], "North Carolina Math 1", "* NC.M1.A.1 Test."]
    assert _read(lines, "Math") == [(("K",), "NC.K.CC.1", "Count objects. • Count by tens.")]
    with pytest.raises(ValueError, match="course boundary"):
        _read(lines[:-2], "Math")
    with pytest.raises(ValueError, match="grade"):
        _read([lines[0], "* NC.1.CC.1 Wrong grade.", *lines[2:]], "Math")


def test_science_duplicate_tables_must_agree():
    rest = [v.replace("Seventh", "7th") for v in _HEADINGS[1:]] + ["K-12 Science, Biology"]
    lines = ["North Carolina Standard Course of Study K-12 Science",
             "Kindergarten", "* PS.K.1.1 Identify an object.", *rest,
             "K-12 Science - Kindergarten", "* PS.K.1.1 Sketch an object.", *rest]
    with pytest.raises(ValueError, match="copies disagree"):
        list(nc_science_2023("\r\n".join(lines).encode()))
