"""Oklahoma 2021 ELA page boundaries, grade identity and objective wording."""
from contextlib import nullcontext
import sys
from types import SimpleNamespace

import pytest

from scripts import standards_oklahoma as ok


def _header(grade):
    label = "Kindergarten" if grade == "K" else f"Grade {grade}"
    return 220, 32, f"Oklahoma Academic Standards for English Language Arts {label}"


def test_columns_keep_published_codes_and_mastery_notes():
    lines = [
        _header("5"),
        (41, 115, "5.5.R.1   Students will identify verbs"),
        (95, 130, "in a paragraph."),
        (400, 115, "5.5.W.4"),
        (454, 115, "Students will edit."),
        (454, 130, "Grade of Mastery: 4"),
        (41, 180, "Standard 6: Research"),
        (41, 196, "Students will gather evidence."),
        (41, 218, "5.6.R.1 Students will compare sources."),
        (743, 563, "69"),
    ]
    assert list(ok._objectives("5", 69, lines)) == [
        ("5.5.R.1", "Students will identify verbs in a paragraph."),
        ("5.5.W.4", "Students will edit. Grade of Mastery: 4"),
        ("5.6.R.1", "Students will compare sources."),
    ]


def test_sequential_skills_stay_with_their_objective():
    lines = [_header("1"), (41, 159, "1.2.SE.1*"), (100, 159, "Students will spell"),
             (104, 172, "a."), (122, 172, "sample words"), (104, 250, "*sequential skills"),
             (41, 277, "1.2.SE.2 Students will practice."), (370, 328, "Fluency"),
             (181, 347, "Students will read with fluency.")]
    assert list(ok._objectives("1", 27, lines)) == [
        ("1.2.SE.1", "Students will spell a. sample words *sequential skills"),
        ("1.2.SE.2", "Students will practice."),
    ]


def test_unnumbered_code_and_uncoded_review_do_not_merge():
    lines = [_header("5"), (41, 335, "5.2.PC Students will edit."),
             (313, 400, "Phonics and Word Study"), (161, 416, "Students will decode."),
             (173, 442, "Students will review earlier expectations.")]
    assert list(ok._objectives("5", 63, lines)) == [("5.2.PC", "Students will edit.")]


@pytest.mark.parametrize("lines,reason", [
    ([_header("2")], "grade header"),
    ([_header("1"), (41, 120, "2.2.PC Students will edit.")], "grade or column"),
    ([_header("1"), (95, 120, "1.2.SE.1 Students will edit.")], "grade or column"),
    ([_header("1"), (41, 120, "1.2.SE.1* Students will edit.")], "skill note"),
    ([_header("1"), (41, 120, "1.2.SE.1")], "wording"),
    ([_header("1"), (41, 120, "1.2.SE.1 Students will edit. Students will read.")], "wording"),
])
def test_rejects_ambiguous_grade_and_incomplete_wording(lines, reason):
    with pytest.raises(ValueError, match=reason):
        list(ok._objectives("1", 27, lines))


def _mock_pdf(monkeypatch, lines, length=127):
    def get_text(fmt, flags):
        return {"blocks": [{"lines": [
            {"bbox": (x, y, 755, y + 12), "spans": [{"text": part} for part in parts]}
            for x, y, *parts in lines
        ]}]}

    doc = [SimpleNamespace(get_text=get_text)] * length
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(open=lambda **kw: nullcontext(doc)))


def test_reader_retains_split_spans_bullets_and_phonics_symbols(monkeypatch):
    _mock_pdf(monkeypatch, [_header("K"), (41, 200, "K.2.", "PWS.3\u200b  Students will identify"),
                            (113, 215, "● /ă/."), (743, 563, "18")])
    monkeypatch.setattr(ok, "_SECTIONS", (("K", 18, 18, (0, 1, 0, 0, 0, 0, 0, 0)),))
    assert list(ok.ok_ela_2021(b"")) == [(("K",), "K.2.PWS.3", "Students will identify ● /ă/.")]


def test_reader_checks_edition_duplicates_and_missing_objectives(monkeypatch):
    _mock_pdf(monkeypatch, [], length=126)
    with pytest.raises(ValueError, match="publication length"):
        list(ok.ok_ela_2021(b""))
    _mock_pdf(monkeypatch, [_header("K"), (41, 188, "K.1.L.1 Students will listen.")])
    with pytest.raises(ValueError, match="Repeated"):
        list(ok.ok_ela_2021(b""))
    _mock_pdf(monkeypatch, [_header("K")])
    with pytest.raises(ValueError, match="objective totals"):
        list(ok.ok_ela_2021(b""))


def test_two_digit_high_school_grade_does_not_fall_back_to_grade_one(monkeypatch):
    lines = [_header("11"), (41, 115, "11.7.R Students will analyze images."),
             (400, 120, "11.7.W Students will produce media.")]
    _mock_pdf(monkeypatch, lines)
    monkeypatch.setattr(ok, "_SECTIONS", (("11", 119, 119, (0, 0, 0, 0, 0, 0, 2, 0)),))
    assert list(ok.ok_ela_2021(b"")) == [
        (("11",), "11.7.R", "Students will analyze images."),
        (("11",), "11.7.W", "Students will produce media."),
    ]
    with pytest.raises(ValueError, match="grade or column"):
        list(ok._objectives("1", 119, [_header("1"), *lines[1:]]))
