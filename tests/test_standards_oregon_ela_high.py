"""Oregon's June 2019 curriculum copy, grades 9 and 10 only."""
import pytest

from scripts.standards_oregon_courses import _HIGH_ELA, _high_ela_rows, high_school_ela


def _pages():
    pages = {page: [f"9-10.{label} Statement for {label}." for label in labels.split()]
             for page, labels in _HIGH_ELA.items()}
    pages[77][7] = "9-10.RL.8 (Not applicable to literature)"
    pages[77][-1] = "9-10.RL.10 Read in grade 9 as needed at"
    pages[78].insert(0, "the high end of the range. By the end of grade 10, read independently and proficiently.")
    pages[81][3] = "9-10.L.1a* Parallel structures.*"
    pages[81].insert(0, "A reference to 9-10.L.1a* in the introduction.")
    return pages


def test_distinct_literature_and_information_codes_and_complete_continuation():
    rows = list(_high_ela_rows(_pages()))
    assert len(rows) == 74
    assert all(band == ("9", "10") for band, _, _ in rows)
    statements = {code: text for _, code, text in rows}
    assert len(statements) == 74
    assert "9-10.RL.8" not in statements
    assert statements["9-10.RL.9"] == "Statement for RL.9."
    assert statements["9-10.RI.9"] == "Statement for RI.9."
    assert statements["9-10.RL.10"] == (
        "Read in grade 9 as needed at the high end of the range. "
        "By the end of grade 10, read independently and proficiently."
    )
    assert statements["9-10.L.1a"] == "Parallel structures."
    assert "9-10.w.3d" in statements


@pytest.mark.parametrize("page,index,changed", [
    (78, 9, "9-10.RL.9 Duplicate from the assessment copy."),
    (78, 0, "Different continuation."),
    (77, -1, "9-10.RL.10 Altered ending."),
    (77, 7, "9-10.RL.8 No longer reserved."),
    (80, 7, "9-10.W.3d Changed case."),
    (82, 0, "11-12.L.4a Other grade band."),
    (83, -1, "9-10.SL.6 Truncated statement"),
])
def test_unexpected_table_changes_stop_the_reader(page, index, changed):
    pages = _pages()
    pages[page][index] = changed
    with pytest.raises(ValueError, match="Oregon"):
        list(_high_ela_rows(pages))


def test_wrong_publication_is_rejected_before_opening():
    with pytest.raises(ValueError, match="Unexpected Oregon"):
        list(high_school_ela(b"another Oregon publication"))
