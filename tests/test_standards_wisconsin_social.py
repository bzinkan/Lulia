"""Check grade suffixes and body text independently of the table positions."""
import pytest

from scripts.standards_wisconsin_social import _page
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_printed_grade_suffixes_and_page_36_shared_heading():
    blocks = [(94, 348, 242, 363, "Econ3.b: Money\nSS.Econ3.b.1"),
              (187, 365, 309, 390, "Describe money."),
              (317, 349, 420, 380, "SS.Econ3.b.5\nCompare tools."),
              (447, 349, 560, 380, "SS.Econ3.b.m Explain the govern-\nment."),
              (576, 349, 699, 380, "SS.Econ3.b.h Use teacher-\nprovided examples.")]
    assert list(_page(36, blocks)) == [
        (("1",), "SS.Econ3.b.1", "Describe money."),
        (("5",), "SS.Econ3.b.5", "Compare tools."),
        (("6", "7", "8"), "SS.Econ3.b.m", "Explain the government."),
        (("9", "10", "11", "12"), "SS.Econ3.b.h", "Use teacher-provided examples."),
    ]
    with pytest.raises(ValueError, match="Merged"):
        list(_page(36, [(187, 220, 300, 220, "SS.Econ3.b.1 First. SS.Econ3.b.5 Second.")]))


def test_wisconsin_does_not_fill_blank_elementary_and_intermediate_boxes():
    pub = PUBLICATIONS["wi-social-2018"]
    assert len(set().union(*pub.codes.values())) == 254
    assert sum(map(len, pub.codes.values())) == 698
    assert {grade for grade, codes in pub.codes.items() if "SS.ECON3.C.M" in codes} == {"6", "7", "8"}
    assert {grade for grade, codes in pub.codes.items() if "SS.HIST4.C.E" in codes} == {"K", "1", "2"}
