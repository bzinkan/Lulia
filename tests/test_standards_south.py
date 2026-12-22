"""Tennessee publication boundaries, column positions, grade bands and superscripts."""
import pytest

from scripts import standards_south as tn


def _pages(monkeypatch, *pages):
    monkeypatch.setattr(tn, "_pages", lambda *args, **kwargs: iter(pages))


def test_science_follows_numbers_across_pages_and_skips_heading_continuations(monkeypatch):
    _pages(monkeypatch,
           ("3", 37, [(5, 0, "37"), (80, 90, "3.PS4: Waves and Energy"), (80, 96, "Transfer"),
                      (80, 110, "1) Make a prediction")], []),
           ("3", 38, [(5, 0, "38"), (80, 110, "and test it."), (80, 115, "2) Describe the result."),
                      (80, 130, "3.ETS1: Engineering"), (80, 145, "1) Compare devices.")], []))
    rows = tn._science(b"")
    assert next(rows) == (("3",), "3.PS4.1", "Make a prediction and test it.")
    assert next(rows) == (("3",), "3.PS4.2", "Describe the result.")
    with pytest.raises(ValueError, match="science totals"):
        next(rows)


@pytest.mark.parametrize("lines", [
    ["2.PS1: Matter", "1) Wrong grade."], ["3.PS1: Matter", "2) Skips one."],
    ["1) No heading."], ["3.PS1: Matter", "1)", "2) Missing wording."],
])
def test_science_cannot_start_with_missing_sections(monkeypatch, lines):
    _pages(monkeypatch, ("3", 36, [(80, 90, text) for text in lines], []))
    with pytest.raises(ValueError):
        list(tn._science(b""))


def test_exponents_survive_equation_extraction():
    def span(text, flags=0):
        return tn._span({"text": text, "flags": flags})

    assert span("3") + span("-5", 3) == "3⁻⁵"
    assert span("x", 2) + span("2", 3) == "x²"
    assert span("th", 3) == "th"


def test_math_excludes_cluster_names_and_retains_lettered_parts(monkeypatch):
    _pages(monkeypatch, ("8", 67, [(45, 90, "A. Heading"), (214, 30, "Content Standards"),
                                   (190, 94, "8.NS.A.1 Compare."), (190, 113, "a. Give a reason."),
                                   (227, 120, "Expressions and Equations (EE)"),
                                   (190, 124, "8.EE.A.1 Simplify 3⁻³."), (455, 739, "Revised November 6, 2020")], []))
    rows = tn._math(b"")
    assert next(rows) == (("8",), "8.NS.A.1", "Compare. a. Give a reason.")
    assert next(rows) == (("8",), "8.EE.A.1", "Simplify 3⁻³.")
    with pytest.raises(ValueError, match="mathematics totals"):
        next(rows)


def test_social_uses_the_whole_cell_even_when_code_is_centered(monkeypatch):
    _pages(monkeypatch, ("3", 45, [(150, 145, "Content Standard"), (95, 206, "3.01"),
                                   (150, 175, "Locate both."), (167, 183, "• North"), (420, 183, "• South"),
                                   (657, 218, "G, T"), (95, 238, "3.02"), (150, 238, "Label them.")],
                         [170, 230, 260]))
    rows = tn._social(b"")
    assert next(rows) == (("3",), "3.01", "Locate both. • North • South")
    assert next(rows) == (("3",), "3.02", "Label them.")
    with pytest.raises(ValueError, match="social studies totals"):
        next(rows)


@pytest.mark.parametrize("code, borders", [("K.01", [200]), ("K.02", [100, 200]), ("1.01", [100, 200])])
def test_social_rejects_gaps_and_missing_borders(monkeypatch, code, borders):
    _pages(monkeypatch, ("K", 24, [(95, 149, code), (150, 149, "Examine a map.")], borders))
    with pytest.raises(ValueError, match="borders"):
        next(tn._social(b""))


def test_ela_distinguishes_individual_and_banded_standards(monkeypatch):
    _pages(monkeypatch,
           (None, 41, [(131, 90, "11.RL.RRTC.10 Read independently."), (358, 90, "11.RI.RRTC.10 Read aloud.")], []),
           (None, 46, [(131, 100, "9-10.SL.CC.2 Compare"), (131, 114, "forms of media."), (468, 114, "RL/RI.7"),
                       (131, 140, "8.SL.CC.2 Different scope.")], []))
    rows = tn._ela(b"")
    assert next(rows) == (("11",), "11.RL.RRTC.10", "Read independently.")
    assert next(rows) == (("11",), "11.RI.RRTC.10", "Read aloud.")
    assert next(rows) == (("9", "10"), "9-10.SL.CC.2", "Compare forms of media.")
    with pytest.raises(ValueError, match="ELA grade totals"):
        next(rows)


def test_ela_rejects_band_at_grade_specific_location(monkeypatch):
    _pages(monkeypatch, (None, 41, [(131, 87, "9-10.RL.RRTC.10 Unexpected grouping.")], []))
    with pytest.raises(ValueError, match="scope"):
        next(tn._ela(b""))
