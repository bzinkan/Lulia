"""Use synthetic tables to check the HIDOE grade and continuation boundaries."""
from xml.etree import ElementTree

import pytest

from scripts.standards_hawaii_ela import _grade_table


def _table(*rows):
    table = ElementTree.Element("tbl")
    for cells in rows:
        row = ElementTree.SubElement(table, "tr")
        for text in cells:
            cell = ElementTree.SubElement(row, "tc")
            ElementTree.SubElement(ElementTree.SubElement(cell, "p"), "t").text = text
    return table


def test_merged_kindergarten_cell_and_lettered_rows_stay_in_their_own_grade():
    table = _table(
        ["Kindergarten", "1st Grade", "2nd Grade"],
        ["K.RI.2", "Name.", "1.RI.2", "Read.", "2.RI.2", "Study."],
        ["", "Integrated task.", "", "a", "Retell.", "", "a", "Discuss."],
        ["", "", "", "b", "Explain.", "", "b", "Conclude."],
    )
    assert list(_grade_table(table)) == [
        (("K",), "K.RI.2", "Name. Integrated task."),
        (("1",), "1.RI.2", "Read. a Retell. b Explain."),
        (("2",), "2.RI.2", "Study. a Discuss. b Conclude."),
    ]


def test_band_membership_and_nested_requirements_exclude_navigation():
    table = _table(
        ["9th-10th Grade", "11th-12th Grade"],
        ["9/10.W.6", "Read.", "11/12.W.6", "Write."],
    )
    cell = table.findall("tr")[1].findall("tc")[1]
    cell.append(_table(["a", "Cite a source."], ["Return to Table of Contents"]))
    assert list(_grade_table(table)) == [
        (("9", "10"), "9/10.W.6", "Read. a Cite a source."),
        (("11", "12"), "11/12.W.6", "Write."),
    ]


def test_exclude_unaddressed_print_concepts_and_reject_swapped_columns():
    table = _table(["2nd Grade"], ["2.RF.1", "(Not addressed in 2nd grade)"])
    assert not list(_grade_table(table))
    with pytest.raises(ValueError, match="misaligned"):
        list(_grade_table(_table(["2nd Grade"], ["3.RF.1", "Read."])))
