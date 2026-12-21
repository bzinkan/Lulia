"""Montana content text must have a unique printed guide counterpart."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_mt_science import _pair, montana_science, mt_science_bundle
from src.lms_agents.tools.standards_sources import PUBLICATIONS


_HEADING = "Sixth-Eighth Grades"
_STATEMENT = "Construct a model from the collected evidence."
_PAGE = f"""Science Content Standards for {_HEADING}
EARTH AND SPACE SCIENCE content standards are that each student will:
\uf0b7
{_STATEMENT}\uf020
"""


def test_montana_guide_wrap_and_printed_grade_band():
    guide = f"{_STATEMENT}\nMS- E SS1-2. NGSS Identifier"
    assert list(_pair(_PAGE, guide, _HEADING, "MS-ESS", 1)) == [
        (("6", "7", "8"), "MS-ESS1-2", _STATEMENT),
    ]


@pytest.mark.parametrize("guide", [
    "Build a model from the collected evidence. MS-ESS1-2. NGSS Identifier",
    _STATEMENT + " MS-LS1-2. NGSS Identifier",
    _STATEMENT + " MS-ESS1-2",
    _STATEMENT + " MS-ESS1-2. NGSS Identifier\n" + _STATEMENT,
])
def test_montana_no_inferred_identifier(guide):
    with pytest.raises(ValueError):
        list(_pair(_PAGE, guide, _HEADING, "MS-ESS", 1))


def test_montana_requires_original_publications(tmp_path):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("partial.pdf", b"")
    with pytest.raises(ValueError, match="nine"):
        list(montana_science(data.getvalue()))
    (tmp_path / "Montana-Science-Content-Standards-2016.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="file changed"):
        mt_science_bundle(tmp_path)


def test_montana_science_index_excludes_unresolved_high_school_tables():
    codes = PUBLICATIONS["mt-science-2016"].codes
    assert set(codes) == set("K12345678")
    assert len(set().union(*codes.values())) == 124
    assert sum(map(len, codes.values())) == 228
    assert "K-PS2-1" in codes["K"] and "MS-ESS3-4" in codes["7"]
    assert codes["6"] == codes["7"] == codes["8"]
