"""Keep grade columns, course scope and benchmark wording distinct in Minnesota."""
import pytest

from scripts.standards_minnesota_science import _benchmarks
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_minnesota_reads_only_the_benchmark_column_and_omits_footnote_markers():
    lines = [(81, 50, "K"), (81, 262, "1.1.1 Broad standard."),
             (81, 461, "0E.1.1.1.1 Ask how weather data"),
             (96, 461, "can help a family prepare.* (P: 1, CC: 7, CI: ESS3)"),
             (209, 50, "3"), (209, 461, "3E.4.2.2.1 Describe the pattern in the data. (P 8, CC: 1, CI: ESS1)")]
    assert list(_benchmarks(lines)) == [
        (("K",), "0E.1.1.1.1", "Ask how weather data can help a family prepare."),
        (("3",), "3E.4.2.2.1", "Describe the pattern in the data."),
    ]
    for altered in (lines[1:], lines[:-1], [*lines[:2], *lines[3:]], [(81, 50, "3"), *lines[1:]]):
        with pytest.raises(ValueError):
            list(_benchmarks(altered))


def test_minnesota_high_school_checks_the_course_and_keeps_the_entire_band():
    body = [(81, 461, "9C.1.2.1.1 Explain the behavior of the liquid"),
            (96, 461, "sample (pH).* ** (P:3, CC :2, CI: PS1)")]
    grade = [(81, 50, "9-12")]
    assert list(_benchmarks([*grade, (96, 50, "Chemist"), (111, 50, "ry"), *body])) == [
        (("9", "10", "11", "12"), "9C.1.2.1.1", "Explain the behavior of the liquid sample (pH)."),
    ]
    with pytest.raises(ValueError, match="course"):
        list(_benchmarks([*grade, (96, 50, "Physics"), *body]))
    with pytest.raises(ValueError, match="incomplete"):
        list(_benchmarks([*grade, (96, 50, "Chemistry"), body[0]]))


def test_minnesota_science_preserves_high_school_codes_and_avoids_example_duplicates():
    codes = PUBLICATIONS["mn-science-2019"].codes
    assert len(set().union(*codes.values())) == 201
    assert sum(map(len, codes.values())) == 414
    assert {g for g in codes if "0E.1.1.1.1" in codes[g]} == {"K"}
    assert {g for g in codes if "5L.1.2.1.3" in codes[g]} == {"5"}
    assert codes["9"] == codes["10"] == codes["11"] == codes["12"]
    assert {c[:2] for c in codes["9"]} == {"9E", "9L", "9C", "9P"}
    assert len(codes["9"]) == 71
