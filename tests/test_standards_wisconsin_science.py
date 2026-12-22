"""Synthetic cells from Wisconsin's science tables. No network or publisher files."""

import pytest

from scripts import standards_wisconsin_science as wi


def _table(section, priority, *cells, continued=False):
    lines = [
        (90, 95, 12, f"Standard SCI.{section}: Topic"),
        (187, 125, 12, "Performance Indicators (by Grade Band)"),
        (188, 145, 11, "K-2"), (318, 145, 11, "3-5"),
        (447, 145, 11, "6-8 (m)"), (577, 145, 11, "9-12 (h)"),
        (95, 164, 11, priority + ":"),
    ]
    if continued:
        lines.append((95, 178, 11, "(cont’d)"))
    return lines + list(cells)


def test_columns_retain_explicit_grades_bands_and_split_codes():
    table = _table(
        "ESS3", "SCI.ESS3.B",
        (187, 166, 9, "SCI.ESS3.B.K"), (187, 180, 9, "First."),
        (317, 166, 10, "SCI.ESS3.B.3,4"), (317, 180, 10, "Shared."),
        (446, 166, 10, "SCI.ESS3.B.m"), (446, 180, 10, "Middle."),
        (317, 209, 10, "SCI.ESS3.B.5"), (317, 221, 10, "Separate."),
        (576, 166, 10, "SCI.ESS3.B.h"), (576, 180, 10, "Upper."),
    )
    example = [(90, 90, 14, "SCI.ESS3: Example Three-Dimensional Performance Indicators")]
    assert list(wi._indicators([(91, table), (93, example)])) == [
        (("K",), "SCI.ESS3.B.K", "First."),
        (("3", "4"), "SCI.ESS3.B.3,4", "Shared."),
        (("5",), "SCI.ESS3.B.5", "Separate."),
        (("6", "7", "8"), "SCI.ESS3.B.m", "Middle."),
        (("9", "10", "11", "12"), "SCI.ESS3.B.h", "Upper."),
    ]


def test_only_contiguous_labeled_continuations_are_combined():
    code = (187, 166, 10, "SCI.SEP2.K-2")
    start = _table("SEP2", "SEP2", code, (187, 181, 10, "Build a scale-"), (187, 192, 10, "model."))
    end = _table("SEP2", "SEP2", code, (187, 181, 10, "Make revisions."), continued=True)
    assert list(wi._indicators([(35, start), (36, end)])) == [
        (("K", "1", "2"), "SCI.SEP2.K-2", "Build a scale-model. Make revisions."),
    ]
    with pytest.raises(ValueError, match="continuation"):
        list(wi._indicators([(35, start), (37, end)]))
    with pytest.raises(ValueError, match="duplicate"):
        list(wi._indicators([(35, start), (36, start)]))


def test_conflicting_printed_code_is_not_reassigned_or_merged():
    code = (317, 166, 10, "SCI.LS4.A.3")
    correct = _table("LS4", "SCI.LS4.A", code, (317, 180, 10, "Evidence."))
    conflict = _table("LS4", "SCI.LS4.C", code, (317, 180, 10, "Adaptation."))
    assert list(wi._indicators([(65, correct), (66, conflict)])) == [
        (("3",), "SCI.LS4.A.3", "Evidence."),
    ]
    with pytest.raises(ValueError, match="priority"):
        list(wi._indicators([(67, conflict)]))


@pytest.mark.parametrize("x, code, issue", [
    (187, "SCI.CC1.3-5", "grade column"),
    (187, "SCI.CC1.1,2", "grade column"),
    (446, "SCI.CC1.6", "grade column"),
    (205, "SCI.CC1.K-2", "alignment"),
    (187, "SCI.CC2.K-2", "priority"),
    (187, "Unlabeled", "without an indicator"),
    (187, "SCI.CC1.K-2", "missing indicator text"),
])
def test_ambiguous_or_damaged_cells_fail_closed(x, code, issue):
    with pytest.raises(ValueError, match=issue):
        list(wi._indicators([(25, _table("CC1", "CC1", (x, 166, 10, code)))]))


def test_published_wisconsin_memberships_and_review_holds():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_REVIEW

    name = "wi-science-2017"
    codes = PUBLICATIONS[name].codes
    assert {g: len(rows) for g, rows in codes.items()} == dict(zip(
        ("K", *map(str, range(1, 13))), (35, 35, 33, 37, 39, 37, 61, 61, 61, 63, 63, 63, 63), strict=True))
    assert all(REFERENCE["WI", g, "Science"] == name for g in codes)
    for code, grades in {
        "SCI.CC1.K-2": {"K", "1", "2"}, "SCI.PS3.D.5": {"5"}, "SCI.ESS2.A.4": {"4"},
        "SCI.ESS2.A.5": {"5"}, "SCI.ESS3.B.3,4": {"3", "4"},
        "SCI.PS4.C.M": {"6", "7", "8"}, "SCI.LS4.D.H": {"9", "10", "11", "12"},
        "SCI.LS4.C.3": set(), "SCI.PS4.A.M": set(),
    }.items():
        assert {g for g, rows in codes.items() if code in rows} == grades
    assert SOURCE_REVIEW[name] == {
        "SCI.LS4.A.3", "SCI.LS1.D.2", "SCI.PS4.C.M", "SCI.LS4.D.3", "SCI.LS4.D.M", "SCI.LS4.D.H",
    }
