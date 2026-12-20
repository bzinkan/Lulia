"""Synthetic extraction tests for subject-specific western publication layouts."""
import pytest

from scripts import standards_western as reader


@pytest.mark.parametrize("read", reader.WESTERN_READERS.values())
def test_reviewed_bytes_and_complete_lists_required(monkeypatch, read):
    with pytest.raises(ValueError, match="Unreviewed"):
        list(read(b"other document"))
    def empty_pages(body, digest, first, last):
        return [(number, []) for number in range(first, last + 1)]

    monkeypatch.setattr(reader, "_pages", empty_pages)
    with pytest.raises(ValueError, match="[Ii]ncomplete|Missing"):
        list(read(b""))


def _line(text, x=36, y=122, size=12):
    return x, y, size, text


def test_nevada_science_repeats_agree_and_guidance_stays_separate(monkeypatch):
    monkeypatch.setattr(reader, "_COUNTS", {"3-5": 1})
    text = "Construct a small device to move an object without touching it."
    row = [_line(f"3-5-ETS1-1. {text} * [Notes"), _line("More notes]")]
    pages = [(n, row) for n in (50, 65, 80)]
    assert list(reader._expectations(pages)) == [(("3", "4", "5"), "3-5-ETS1-1", text)]
    for last in ([], [_line("3-5-ETS1-1. A different wording.")]):
        with pytest.raises(ValueError, match="inconsistent"):
            list(reader._expectations(pages[:2] + [(80, last)]))


def test_nevada_continuation_skips_headers_and_page_numbers(monkeypatch):
    monkeypatch.setattr(reader, "_COUNTS", {"HS": 1})
    pages = [
        (158, [_line("HS-LS1-7. Compare the patterns of energy flow in", y=705)]),
        (159, [_line("Header", y=60), _line("Footer", y=729), _line("two examples. [Notes]")]),
    ]
    assert list(reader._expectations(pages)) == [
        (("9", "10", "11", "12"), "HS-LS1-7", "Compare the patterns of energy flow in two examples.")
    ]
    with pytest.raises(ValueError, match="continuation"):
        list(reader._expectations(pages[1:]))


def test_nevada_social_studies_course_and_printed_identifiers(monkeypatch):
    monkeypatch.setattr(reader, "_NV_TABLES", ((23, 23, "6-8.EWC", 3),))
    rows = [_line(t, 156) for t in ("SS.6-8.EWC.1.Explore.", "SS.6-8.EWC.2 Compare.", "SS.6.8.EWC.3. Read.")]
    monkeypatch.setattr(reader, "_pages", lambda *_: [(23, [_line("Skill", 30), *rows])])
    assert list(reader._nv_social(b""))[-1] == (("6", "7", "8"), "SS.6.8.EWC.3", "Read.")
    rows[1] = _line("SS.6-8.WGGS.2. Other course.", 156)
    with pytest.raises(ValueError, match="expected"):
        list(reader._nv_social(b""))


def test_montana_subparts_and_verified_math_glyphs(monkeypatch):
    monkeypatch.setattr(reader, "_MT_COUNTS", {"1": (0, 0, 4, 0, 1)})
    lines = [_line(f"• Solve. (MT.1.NBT.{i})", 54) for i in (1, 2)]
    lines += [_line("• Explain >, =, 𝑎𝑎𝑎𝑎𝑎𝑎 <. (MT.1.NBT.3)", 54),
              _line("• Compare:", 54), _line("o length and width. (MT.1.NBT.4)", 90),
              _line("• Use two-", 54), _line("dimensional shapes. (MT.1. G.1)", 72)]
    monkeypatch.setattr(reader, "_pages", lambda *_: [(37, lines)])
    assert list(reader._mt_math(b""))[2:] == [
        (("1",), "MT.1.NBT.3", "Explain >, =, and <."),
        (("1",), "MT.1.NBT.4", "Compare: length and width."),
        (("1",), "MT.1. G.1", "Use two-dimensional shapes."),
    ]
    lines.append(_line("• Wrong grade. (MT.2.NBT.1)", 54))
    with pytest.raises(ValueError, match="misplaced"):
        list(reader._mt_math(b""))


def _wa(text, x=72, size=10.5):
    return _line(text, x, size=size)


def test_washington_skill_band_and_single_grade_course_headings(monkeypatch):
    monkeypatch.setattr(reader, "_WA_COUNTS", {"6-8": 3})
    lines = [_wa("C o m p o n e n t s"), _wa("By the end of 8th grade, students will:"),
             _wa("SSS1.6-8.1 Read a source."), _wa("Sample question?", 350),
             _wa("(World) By the end of 6th grade, students will:"), _wa("H1.6-8.1 Compare two eras:"),
             _wa("• Early period.", 86, 10), _wa("(WA) By the end of 7th grade, students will:"),
             _wa("H1.6-8.2 Discuss local gov-"), _wa("ernment.", 81), _wa("Crosswalk", 81, 9.5)]
    monkeypatch.setattr(reader, "_pages", lambda *_: [(80, lines)])
    assert list(reader._wa_social(b"")) == [
        (("6", "7", "8"), "SSS1.6-8.1", "Read a source."),
        (("6",), "H1.6-8.1", "Compare two eras: • Early period."),
        (("7",), "H1.6-8.2", "Discuss local government."),
    ]
    del lines[1]
    with pytest.raises(ValueError, match="course"):
        list(reader._wa_social(b""))


def test_washington_skip_suggested_eras_without_losing_second_grade_band(monkeypatch):
    monkeypatch.setattr(reader, "_WA_COUNTS", {"9-10": 1, "11-12": 1})
    rows = [_wa("C o m p o n e n t s"), _wa("H1.9-10.1 Examine events."),
            _wa("The following themes and developments help"), _wa("• Sample.", 86, 10),
            _wa("By the end of 11th/12th grade, students will:"), _wa("H1.11-12.1 Evaluate events.")]
    monkeypatch.setattr(reader, "_pages", lambda *_: [(104, rows)])
    assert list(reader._wa_social(b"")) == [
        (("9", "10"), "H1.9-10.1", "Examine events."), (("11", "12"), "H1.11-12.1", "Evaluate events.")
    ]
