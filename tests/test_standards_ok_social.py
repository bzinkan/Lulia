"""Oklahoma 2026 social studies objective boundaries."""
import pytest

from scripts.standards_ok_social import _read
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_REVIEW


def _text(number, *lines):
    return "\n".join(("Oklahoma Academic Standards for Social Studies", *lines, str(number - 2)))


def _practices():
    return [f"6.P.{n}.{i} Discuss the issue." for n, count in enumerate((2, 4, 2, 2), 1)
            for i in range(1, count + 1)]


def test_objectives_keep_subparts_and_cross_page_text_but_exclude_headings():
    first = _text(51, "6.P.1 Explore.", *_practices(), "Grade 6 Content Standards", "6.C.1 Heading.",
                  "6.C.1.1 Describe the place.", "A.\u200b Name the")
    second = _text(52, "region.", "6.C.2 Investigate.", "6.C.2.1 Locate the river.",
                   "6.C.2.2. Identify the country.")
    rows = list(_read("6", [(51, first), (52, second)], (1, 2)))
    assert len(rows) == 13
    assert rows[-3] == (("6",), "6.C.1.1", "Describe the place. A. Name the region.")
    assert rows[-1] == (("6",), "6.C.2.2", "Identify the country.")


def test_missing_repeated_or_out_of_scope_rows_block_the_comparison():
    for problem in ("", "6.C.1.1 Describe the graph.\n6.C.1.1 Compare data.",
                    "5.C.1.1 Check the graph.", "6.C.1.1 Explain", "6.C.1.1. Wrong punctuation."):
        with pytest.raises(ValueError, match="Oklahoma social studies"):
            list(_read("6", [(51, _text(51, *_practices(), problem))], (1,)))


def test_edition_retains_the_grade_6_review_and_excludes_separate_high_school_courses():
    name = "ok-social-2026"
    pub = PUBLICATIONS[name]
    assert set(pub.codes) == set("K12345678")
    assert [len(pub.codes[g]) for g in "K12345678"] == [34, 43, 46, 24, 23, 47, 42, 44, 58]
    assert all(REFERENCE["OK", g, "Social Studies"] == name for g in pub.codes)
    assert "6.C.2.2" in pub.codes["6"] & SOURCE_REVIEW[name]
    assert "8.C.13.5" in pub.codes["8"]
