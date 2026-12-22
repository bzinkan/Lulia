"""Montana grade books keep their own identifiers and pending manual review."""
import pytest

from scripts.standards_mt_ela import _column_rows, _paired_book, _paired_lines, _rows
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


def test_pair_duplicate_and_missing_identifiers_with_combined_guide():
    rows = [("RI.K.2", "Retell."), ("RI.K.2", "Connect.")]
    guide = "2 Retell. (RI.K.2) First grade. (RI.1.2) 3 Connect. (RI.K.3)"
    assert list(_paired_lines(rows, "K", guide)) == ["RI.K.2 Retell.", "RI.K.3 Connect."]
    writing = [("W.9-10.9", "Draw."), ("W.9-10.9.b", "Apply. Write routinely in class.")]
    combined = "10 Write routinely in class. (W.9-10.10)"
    assert list(_rows(_paired_lines(writing, "9-10", combined), "9-10")) == [
        (("9", "10"), "W.9-10.9", "Draw. W.9-10.9.b Apply."),
        (("9", "10"), "W.9-10.10", "Write routinely in class."),
    ]


@pytest.mark.parametrize("guide", [
    "2 Retell. (RI.K.2) 3 Connect. (RI.K.2)",
    "2 Retell. (RI.K.2) 3 Make a link. (RI.K.3)",
    "2 Retell. (RI.K.2) 3 Try to Connect. (RI.K.3)",
    "2 Retell. (RI.K.2) 3 Connect. (RI.K.3) 3 Connect. (RI.K.3)",
])
def test_reject_misnumbered_changed_or_repeated_guide_rows(guide):
    with pytest.raises(ValueError, match="combined guide"):
        list(_paired_lines([("RI.K.2", "Retell."), ("RI.K.2", "Connect.")], "K", guide))


@pytest.mark.parametrize("text, guide", [
    ("Apply.", "10 Write routinely daily. (W.9-10.10)"),
    ("Apply. Write routinely daily.", "10 Write routinely daily. (W.11-12.10)"),
    ("Apply. Write routinely weekly.", "10 Write routinely daily. (W.9-10.10)"),
])
def test_reject_wrong_or_missing_writing_clause(text, guide):
    with pytest.raises(ValueError, match="Range of Writing"):
        list(_paired_lines([("W.9-10.9.b", text)], "9-10", guide))


def test_two_column_order_and_uncertain_rows():
    class Page:
        rows = [(72, 134, "RL.9-10.10"), (72, 90, "RL.9-10.9"),
                (140, 90, "Compare."), (140, 121, "By the end of grade 9,"),
                (140, 134, "read and comprehend.")]

        def get_text(self, mode):
            assert mode == "dict"
            return {"blocks": [{"lines": [
                {"bbox": [x, y], "spans": [{"text": value}]} for x, y, value in self.rows
            ]}]}

    page = Page()
    assert list(_column_rows(page)) == [
        ("RL.9-10.9", "Compare."),
        ("RL.9-10.10", "By the end of grade 9, read and comprehend."),
    ]
    page.rows.append((72, 180, "RL.9-10.11"))
    with pytest.raises(ValueError, match="uncertain row"):
        list(_column_rows(page))


def test_all_new_montana_comparisons_require_review():
    for band, required in [("K", {"RI.K.2", "RI.K.3", "RW.K.5"}), ("9-10", {"W.9-10.9", "W.9-10.10"})]:
        name = f"mt-ela-{band.lower()}-2011"
        source = PUBLICATIONS[name]
        assert source.edition == "2011" and len(source.companion_sha256) == 64
        assert set(source.codes) == set(band.split("-"))
        for grade, codes in source.codes.items():
            assert REFERENCE["MT", grade, "ELA"] == name
            assert len(codes) == 41 and required <= codes
            held = set(comparison("MT", grade, "ELA", codes)["source_review"])
            assert required <= held < codes
            assert len(held) == (15 if band == "K" else 26)
        with pytest.raises(ValueError, match="both publications"):
            _paired_book(None, b"unrecognized", b"", band)
