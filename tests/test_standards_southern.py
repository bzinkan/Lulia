"""Guard grade boundaries, nested expectations and formulas with synthetic agency rows."""
from hashlib import sha256

import pytest

from scripts import standards_southern as south


@pytest.mark.parametrize("reader", south.SOUTHERN_READERS.values())
def test_unreviewed_bytes_do_not_produce_a_grade_list(reader):
    with pytest.raises(ValueError, match="Unreviewed"):
        list(reader(b"another edition"))


def _section(number, title, content):
    return [(72, 75, f"§110.{number}. English, {title}."),
            (108, 112, "Knowledge and skills."),
            *((x, 218, label) for x, label in content),
            (72, 603, f"Source: The provisions of this §110.{number} adopted in a sample.")]


def test_grade_sections_do_not_pick_up_electives_headers_or_footers(monkeypatch):
    body = b"sample"
    monkeypatch.setitem(south._FILES, "110b", (3, sha256(body).hexdigest()))
    monkeypatch.setitem(south._TX_COUNTS, "ELA", (0,) * 6 + (1, 1, 1))
    pages = [(g, _section(g + 16, f"Grade {g}, Adopted 2017", [
        (108, "(1)"), (144, f"Listening. The student listens in grade {g}.")])) for g in range(6, 9)]
    pages[0][1].insert(3, (72, 745, "Page footer"))
    pages[1][1].insert(0, (72, 40, "Page header"))
    pages[-1][1].extend(_section(25, "Reading (Elective Credit)", [(108, "unexpected elective")]))
    monkeypatch.setattr(south, "_pages", lambda *_: pages)
    assert list(south.SOUTHERN_READERS["TX", "ELA"](body)) == [
        ((str(g),), f"{g}.1", f"The student listens in grade {g}.") for g in range(6, 9)]
    with pytest.raises(ValueError, match="Unreviewed"):
        list(south.SOUTHERN_READERS["TX", "Math"](body))
    pages.pop(1)
    with pytest.raises(ValueError, match="coverage"):
        list(south.SOUTHERN_READERS["TX", "ELA"](body))


def test_section_number_must_match_its_grade_and_edition():
    page = _section(22, "Grade 7, Adopted 2017", [])
    with pytest.raises(ValueError, match="grade heading"):
        list(south._sections([(1, page)], {"§110.22": "Grade 6, Adopted 2017."}))


_HEAD = [(108, "(1)"), (144, "Literacy. The student reads. The student is expected to:")]


def test_reading_details_stay_with_their_lettered_expectation():
    rows = _HEAD + [(144, "(A)"), (180, "notice:"),
                    (180, "(i)"), (216, "new words; and"),
                    (180, "(ii)"), (216, "multi-"), (216, "syllable words; and"),
                    (144, "(B)"), (180, "explain meanings.")]
    assert dict(south._statements("K", rows)) == {
        "K.1": "The student reads.",
        "K.1.A": "notice: (i) new words; and (ii) multi-syllable words; and",
        "K.1.B": "explain meanings.",
    }


@pytest.mark.parametrize("tail", [
    [(144, "(B)"), (180, "missing A.")],
    [(144, "(A)"), (180, "notice:"), (180, "(ii)"), (216, "missing first.")],
    [(144, "(A)"), (180, "unfinished")],
    [(144, "(A)"), (216, "wrong column.")],
])
def test_incomplete_outline_is_not_promoted(tail):
    with pytest.raises(ValueError):
        list(south._statements("K", _HEAD + tail))


def test_slope_indexes_are_subscripts():
    rows = []
    for n in range(1, 4):
        rows.extend([(108, f"({n})"), (144, "Algebra. The student models a graph.")])
    rows.extend([(108, "(4)"), (144, "Algebra. The student plots. The student is expected to:"),
                 (144, "(A)"), (180, "use (y2 - y1)/(x2 - x1) with (x1, y1), (x2, y2).")])
    assert dict(south._statements("8", rows))["8.4.A"] == "use (y₂ - y₁)/(x₂ - x₁) with (x₁, y₁), (x₂, y₂)."
    rows[-1] = (180, "use (y2 - y1) only.")
    with pytest.raises(ValueError, match="slope"):
        list(south._statements("8", rows))


def test_oklahoma_detached_formula_text_does_not_leak_into_another_objective():
    lines = [(90, 320, "A strand."), (198, 345, "7.A.1.1 Model the relationship"),
             (633, 342, "%"), (633, 353, "&"), (639, 344, "= 𝑘"),
             (230, 355, "relationships."), (198, 440, "7.A.2.4 Discuss solutions."),
             (655, 344, "or y=kx; distinguish")]
    rows = south._ok_rows(lines, "7")
    assert south._ok_text("7.A.1.1", rows["7.A.1.1"]) == "Model the relationship y/x = k or y=kx; distinguish relationships."
    assert rows["7.A.2.4"] == ["Discuss solutions."]
    with pytest.raises(ValueError, match="objective"):
        south._ok_rows(lines, "6")


def test_oklahoma_math_recovers_only_checked_fractions():
    assert south._ok_text("7.GM.3.2", ["Use $$ ' and 3.14."]) == "Use 22/7 and 3.14."
    assert south._ok_text("4.GM.2.3", ["Report in cm3."]) == "Report in cm³."
    with pytest.raises(ValueError, match="notation"):
        south._ok_text("7.GM.3.2", ["Use $$ and 3.14."])
    with pytest.raises(ValueError, match="objective"):
        south._ok_text("7.GM.3.3", ["Use $$ ' and 3.14."])
