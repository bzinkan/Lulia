"""Montana grade books keep their own identifiers and pending manual review."""
import pytest

from scripts.standards_mt_ela import _rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_REVIEW, comparison


def test_grade_book_parent_and_lettered_parts():
    lines = ["RF.3.3", "Know words.", "RF.3.3a", "Read words.", "RF.3.4a", "Read aloud.",
             "W.3.9", "Begins at grade 4", "RL.3.8", "(Not applicable to literature)"]
    assert list(_rows(lines, "3")) == [
        (("3",), "RF.3.3", "Know words. RF.3.3a Read words."),
        (("3",), "RF.3.4a", "Read aloud."),
    ]
    assert list(_rows(["W..4.1", "Write."], "4")) == [(("4",), "W..4.1", "Write.")]
    assert list(_rows(["RL.11-12.1", "Read."], "11-12")) == [(("11", "12"), "RL.11-12.1", "Read.")]


@pytest.mark.parametrize("labels", [
    ["L.1.1", "Test.", "L.1.1", "More."], ["L.2.4"], ["W.1.4"], ["L.1.1", "L.1.2.b"], ["Missing heading"],
])
def test_reject_duplicate_misplaced_and_incomplete_labels(labels):
    with pytest.raises(ValueError, match="Montana"):
        list(_rows(labels, "1"))


def test_2011_grade_books_review_scope_and_literal_disputes():
    bands = {**dict(zip("12345678", [41, 40, 45, 43, 43, 41, 41, 41], strict=True)), "11-12": 41}
    for band, length in bands.items():
        name = f"mt-ela-{band}-2011"
        source = PUBLICATIONS[name]
        assert source.edition == "2011" and "July 2027" in source.transition
        assert set(source.codes) == set(band.split("-"))
        for grade, codes in source.codes.items():
            assert REFERENCE["MT", grade, "ELA"] == name
            assert len(codes) == length and f"RL.{band}.8" not in codes
            assert set(comparison("MT", grade, "ELA", codes)["source_review"]) == SOURCE_REVIEW[name]
    assert {"RF.1.1", "RF.1.2"} <= SOURCE_REVIEW["mt-ela-1-2011"]
    assert "RW.7.1" in SOURCE_REVIEW["mt-ela-7-2011"]
    assert "W..4.1" in SOURCE_REVIEW["mt-ela-4-2011"]
    assert {"L.11-12.4", "L.11-12.5"} <= SOURCE_REVIEW["mt-ela-11-12-2011"]
