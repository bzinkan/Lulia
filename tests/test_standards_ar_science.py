"""Arkansas general science source boundaries."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_ar_science import _page, arkansas_science, science_bundle
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest


def _table(*cells):
    return ["Earlier references to 4-ESS2-2", "Students who demonstrate understanding can:",
            *cells, "The performance expectations above were developed using other elements.",
            "Science and Engineering Practices", "4-ESS2-1"]


def test_only_student_expectations_with_engineering_marks_and_decimal_values():
    lines = _table("8-ESS1-4", "Describe the 4.6-billion-year-old history.",
                   "[Clarification Statement: Examples.] [Assessment Boundary: Details.]",
                   "8-ETS1-1 Define constraints.* AR Clarification: Examples.")
    assert list(_page("8", lines, 2)) == [
        (("8",), "8-ESS1-4", "Describe the 4.6-billion-year-old history."),
        (("8",), "8-ETS1-1", "Define constraints.*"),
    ]


def test_table_requires_the_right_grade_count_and_boundaries():
    lines = _table("4-ESS2-2 Interpret data.")
    for invalid in (lines[:3], lines[2:], _table("5-ESS2-2 Interpret data."), _table("4-ESS2-2 Partial")):
        with pytest.raises(ValueError, match="Arkansas science"):
            list(_page("4", invalid, 1))
    with pytest.raises(ValueError, match="table"):
        list(_page("4", lines, 2))


def test_nine_unchanged_grade_files_required(tmp_path):
    body = BytesIO()
    with ZipFile(body, "w") as archive:
        archive.writestr("ar-science-K.pdf", b"wrong file")
    with pytest.raises(ValueError, match="nine grade"):
        list(arkansas_science(body.getvalue()))
    (tmp_path / "ar-science-K.pdf").write_bytes(b"wrong file")
    with pytest.raises(ValueError, match="changed grade K"):
        science_bundle(tmp_path)


def test_general_science_inventory_preserves_grade_and_source_typography():
    name = "ar-science-2015"
    pub = PUBLICATIONS[name]
    assert [len(pub.codes[g]) for g in "K12345678"] == [13, 12, 14, 18, 17, 16, 20, 22, 25]
    assert all(REFERENCE["AR", g, "Science"] == name for g in "K12345678")
    assert all(c.startswith(g + "-") for g, codes in pub.codes.items() for c in codes)
    assert ("AR", "9", "Science") not in REFERENCE
    assert pub.wording["4"]["4-ESS2-2"] == wording_digest(
        "Analyze and interpret data from maps to describe patterns of Earth’s features.")
