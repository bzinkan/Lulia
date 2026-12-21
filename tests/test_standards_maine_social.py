import pytest

from scripts.standards_maine_social import _expectations, maine_social


def test_maine_band_includes_both_indicator_columns():
    assert list(_expectations("Grades 9-Diploma", [
        "Civics & Government 1: Students compare.", "(F1) Describe.", "(D1) Analyze."
    ])) == [
        (("9", "10", "11", "12"), "9-Diploma.Civics.Government.1",
         "Students compare. (F1) Describe. (D1) Analyze.")
    ]
    with pytest.raises(ValueError, match="indicator"):
        list(_expectations("Grades 6-8", ["History 1: Students compare.", "(F1) Describe."]))


def test_maine_elementary_history_continuation():
    assert list(_expectations("Grade 4", [
        "History 1: Students compare.", "Students distinguish opinions.", "History 2: Students explain."
    ])) == [
        (("4",), "4.History.1", "Students compare. Students distinguish opinions."),
        (("4",), "4.History.2", "Students explain."),
    ]


def test_maine_edition_change():
    with pytest.raises(ValueError, match="edition"):
        maine_social(b"other")
