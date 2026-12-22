import pytest

from scripts.standards_wyoming_math import _read, wyoming_math


def test_wyoming_math_content_boundaries_and_high_school():
    assert list(_read([
        (73, "Grade 4 Math Content & Performance Standards"),
        (109, "4.NF.3 Understand fractions."),
        (118, "4.NF.3b"), (154, "Decompose"), (205, "a fraction."),
        (144, "\u2022 The Proficient student is able to:"), (166, "A. Explain the sum."),
        (73, "High School Math Content & Performance Standards"),
        (109, "F.IF.1 Understand functions."),
    ])) == [
        (("4",), "4.NF.3", "Understand fractions. 4.NF.3b Decompose a fraction."),
        (("9", "10", "11", "12"), "F.IF.1", "Understand functions."),
    ]


def test_wyoming_math_grade_one_has_no_printed_parent_for_time_and_money():
    assert list(_read([
        (73, "Grade 1 Math Content & Performance Standards"),
        (117, "1.MD.3a Tell time."), (117, "1.MD.3b Identify coins."),
    ])) == [(("1",), "1.MD.3a", "Tell time."), (("1",), "1.MD.3b", "Identify coins.")]


def test_wyoming_math_rejects_unexpected_edition_and_grade():
    with pytest.raises(ValueError, match="edition"):
        wyoming_math(b"replacement")
    with pytest.raises(ValueError, match="Misplaced"):
        list(_read([(73, "Grade 3 Math Content & Performance Standards"), (109, "4.NF.3 Wrong.")]))
