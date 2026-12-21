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
