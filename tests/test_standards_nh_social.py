"""Check NH's rotated grade-band tables, including the page 19 interleaving."""

import pytest

from scripts.standards_nh_social import _table, new_hampshire_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def test_read_each_column_in_order_and_exclude_themes_and_strand_titles():
    rows = list(_table(19, [
        (370, 132, "Grades K-2"), (594, 132, "Grades 3-4"),
        (72, 149, "SS:CV:4: Heading in the left column"),
        (294, 149, "SS:CV:2:4.2: Explain how people can"),
        (517, 149, "SS:CV:4:4.1:Describe self-"),
        (294, 160, "contribute to the town. (Themes: A: X)"),
        (517, 160, "government in a community. (Themes B: Y)"),
    ]))
    assert rows == [
        (("K", "1", "2"), "SS:CV:2:4.2", "Explain how people can contribute to the town."),
        (("3", "4"), "SS:CV:4:4.1", "Describe self-government in a community."),
    ]


def test_reject_changed_bytes_bad_headers_crossed_columns_and_partial_rows():
    with pytest.raises(ValueError, match="publication"):
        list(new_hampshire_social(b"another publication"))
    with pytest.raises(ValueError, match="headings"):
        list(_table(77, [(480, 100, "Grades 8-12")]))
    for code, error in [("8", "misplaced"), ("12", "incomplete")]:
        with pytest.raises(ValueError, match=error):
            list(_table(77, [
                (480, 100, "Grades 9-12"), (294, 200, f"SS:WH:{code}:1.2: Missing the ending"),
            ]))


def test_nh_framework_uses_only_printed_bands_and_five_strands():
    name = "nh-social-2006"
    codes = PUBLICATIONS[name].codes
    for grades, count in [(tuple("K12"), 39), (("3", "4"), 66), (("5", "6"), 63),
                          (("7", "8"), 54), (("9", "10", "11", "12"), 106)]:
        for grade in grades:
            assert REFERENCE["NH", grade, "Social Studies"] == name
            assert len(codes[grade]) == count and codes[grade] == codes[grades[-1]]
            assert {code.split(":")[2] for code in codes[grade]} == {grades[-1]}
            assert {code.split(":")[1] for code in codes[grade]} == {"CV", "EC", "GE", "HI", "WH"}
    assert len(set().union(*codes.values())) == 328
