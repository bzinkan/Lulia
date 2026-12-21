"""Current Pennsylvania social studies board publications."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_pa_social import _benchmark, _economics, board_bundle, pennsylvania_social


def test_all_four_official_files_required_and_draft_disallowed(tmp_path):
    data = BytesIO()
    with ZipFile(data, "w") as output:
        output.writestr("pa-economics-2026.pdf", b"Proposed rulemaking")
    with pytest.raises(ValueError, match="four Pennsylvania"):
        pennsylvania_social(data.getvalue())
    (tmp_path / "pa-civics-2003.pdf").write_bytes(b"Voluntary draft")
    with pytest.raises(ValueError, match="document changed"):
        board_bundle(tmp_path)


def test_economics_retains_band_labels_and_excludes_blank_cells():
    pages = [[], [], [
        (169, 180, "6.1.K-2.B"), (169, 194, "Other grade."),
        (291, 180, "6.1.3-5.B"), (291, 194, "Name goods and services."),
        (411, 180, "6.1.6-8.B"), (411, 194, "Compare goods and services."),
        (411, 215, "Intentionally blank"), (291, 561, "Page footer"),
    ]]
    assert list(_economics(pages)) == [
        (("3",), "6.1.3-5.B", "Name goods and services."),
        (("6",), "6.1.6-8.B", "Compare goods and services."),
    ]


def test_lettered_standards_require_grade_header_and_sequence():
    pages = [[] for _ in range(14)]
    with pytest.raises(ValueError, match="Missing column"):
        list(_benchmark("5", pages))
    pages[5] = [(86, 106, "5.1.3. GRADE 3"), (28, 158, "B. Orphan statement.")]
    with pytest.raises(ValueError, match="Unexpected letter"):
        list(_benchmark("5", pages))


def test_economics_keeps_the_first_row_of_each_continuation_and_respects_bands():
    pages = [[], [], [], [
        (290.7, 97.2, "6.2.3-5.E"), (290.7, 111.5, "First elementary item."),
        (411.2, 97.2, "6.2.6-8.E"), (411.2, 111.5, "First middle item."),
        (567.9, 97.2, "6.2.9-12.E"), (567.9, 111.5, "First high school item."),
    ], [(567.9, 115.7, "6.3.9-12.A"), (567.9, 130, "New section.")]]
    assert list(_economics(pages)) == [
        (("3",), "6.2.3-5.E", "First elementary item."),
        (("6",), "6.2.6-8.E", "First middle item."),
        (("9", "12"), "6.2.9-12.E", "First high school item."),
        (("9", "12"), "6.3.9-12.A", "New section."),
    ]
    pages[-1][0] = (567.9, 115.7, "6.3.6-8.A")
    with pytest.raises(ValueError, match="entry in 9-12"):
        list(_economics(pages))


def test_published_benchmarks_include_all_four_areas_without_inventing_grade_lists():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    codes = PUBLICATIONS["pa-social-2026"].codes
    assert {k: len(v) for k, v in codes.items()} == {"3": 88, "6": 100, "9": 102, "12": 102}
    assert {"6.2.3-5.E", "6.3.3-5.A", "6.3.3-5.F"} <= codes["3"]
    assert {"6.1.6-8.E", "6.1.6-8.L", "6.2.6-8.E", "6.3.6-8.A", "6.3.6-8.F"} <= codes["6"]
    assert codes["9"] & codes["12"] == {
        f"6.{topic}.9-12.{letter}"
        for topic, count in enumerate((13, 10, 9, 7), 1) for letter in "ABCDEFGHIJKLM"[:count]
    }
    for grade, entries in codes.items():
        assert {code.split(".")[0] for code in entries} == {"5", "6", "7", "8"}
        assert all(code.startswith("6.") or code.split(".")[2] == grade for code in entries)
