import pytest

from scripts.standards_wyoming_social import _benchmarks
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_columns_do_not_interleave_child_benchmarks_or_cross_references():
    lines = [(55, 12, "SS2.1.1 First"), (180, 12, "SS5.1.1 Other column."),
             (55, 18, "sentence."), (55, 24, "SS2.1.1.a Child."),
             (55, 30, "K-2-ETS1-1"), (55, 33, "CV5.5.1")]
    assert list(_benchmarks(lines)) == [
        (("K", "1", "2"), "SS2.1.1", "First sentence. SS2.1.1.a Child."),
        (("3", "4", "5"), "SS5.1.1", "Other column."),
    ]
    with pytest.raises(ValueError, match="child"):
        list(_benchmarks(lines[3:]))
    with pytest.raises(ValueError, match="column"):
        list(_benchmarks([(400, 10, "SS2.1.1 Moved.")]))


def test_wyoming_band_membership_and_unresolved_print():
    codes = PUBLICATIONS["wy-social-2018"].codes
    assert [len(codes[g]) for g in ("K", "3", "6", "9")] == [19, 26, 28, 28]
    assert codes["K"] == codes["1"] == codes["2"]
    assert codes["9"] == codes["10"] == codes["11"] == codes["12"]
    assert not codes["K"] & codes["3"]
    assert "SS.5.2.1" in codes["5"] and "SS5.2.1" not in codes["5"]
    assert "SS.5.2.1" in SOURCE_REVIEW["wy-social-2018"]
