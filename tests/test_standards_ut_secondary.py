"""Guard Utah course markers, grade guides and page-spanning statements."""
import pytest

from scripts.standards_ut_secondary import _check_guides, _course, evidence
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison


def _utah_pages():
    pages = {n: ["UTAH CORE STATE STANDARDS for SOCIAL STUDIES", "Course background",
                 f"UTAH STUDIES | {n - 8}"] for n in range(9, 17)}
    pages[9][1] = "UTAH STUDIES"
    for strand, count in enumerate((5, 8, 4, 6, 5), 1):
        # Put the strand on the same page as its first standard.
        lines = [f"UT Strand {strand}: Heading", "] Guiding question?"]
        for number in range(1, count + 1):
            lines.append(f"\uf06e UT Standard {strand}.{number}: Students will compare maps. (history)")
        pages[strand + 10][1:-1] = lines
    pages[16][1] = pages[15].pop(-2)
    return pages


def test_page_wrap_stays_with_the_starting_page_and_course():
    pages = _utah_pages()
    pages[11][-2] = "\uf06e UT Standard 1.5: Students will explain interconnec-"
    pages[12].insert(1, "tions across present-day borders. (geography)")
    rows = list(_course("7", pages))
    assert len(rows) == 28
    assert rows[4] == ("7", "UT Standard 1.5",
                       "Students will explain interconnections across present-day borders. (geography)", 11)
    assert rows[5][1] == "UT Standard 2.1"


@pytest.mark.parametrize("replacement", [
    "\uf06e U.S. I Standard 1.1: Students will compare maps. (history)",
    "\uf06e UT Standard 1.2: Students will compare maps. (history)",
    "\uf06e UT Standard 1.1: Students will compare",
    "UT Strand 1: Background",
    "a.",
])
def test_wrong_course_duplicate_and_incomplete_rows_stop_the_list(replacement):
    pages = _utah_pages()
    pages[11][3] = replacement
    with pytest.raises(ValueError):
        list(_course("7", pages))


def test_rejects_another_course_footer_and_unpinned_files():
    pages = _utah_pages()
    pages[12][-1] = "UNITED STATES HISTORY I | 4"
    with pytest.raises(ValueError, match="footer"):
        list(_course("7", pages))
    with pytest.raises(ValueError, match="publication"):
        evidence(b"changed", {})
    with pytest.raises(ValueError, match="both grades"):
        _check_guides({"7": b"missing eighth grade"})
    with pytest.raises(ValueError, match="guide digest"):
        _check_guides({"7": b"replacement", "8": b"replacement"})


def test_middle_school_code_scope_and_course_guidance():
    name = "ut-social-7-12"
    subject = "Social Studies"
    pub = PUBLICATIONS[name]
    assert set(pub.codes) == {"7", "8"}
    assert REFERENCE["UT", "6", subject] == "ut-social-2022"
    assert all(("UT", str(year), subject) not in REFERENCE for year in range(9, 13))
    lookups = ["1.1", "a.", "UT Standard 1.1", "U.S. I Standard 1.1", "U.S. II Standard 1.1"]
    for grade, prefix, count in [("7", "UT", 28), ("8", "U.S. I", 27)]:
        match = comparison("UT", grade, subject, lookups)
        assert match["id"] == name and match["expected"] == count and match["matched"] == 1
        assert all(code.startswith(prefix + " STANDARD ") for code in pub.codes[grade])
        assert match["guidance_url"].endswith("/R277-700")
        assert "local" in match["transition"]
