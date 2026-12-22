"""Iowa’s math column and stacked formula safeguards."""
import pytest

from scripts import standards_iowa_math as ia


def test_numeric_and_variable_fraction_reading_order():
    assert ia._statement("3.NF.A.1", ["1", "𝑏𝑏 and", "𝑎", "𝑏𝑏 of", "1", "𝑏𝑏."]) == "1/b and a/b of 1/b."
    assert ia._statement("4.NF.C.6", ["62", "100and compare."]) == "62/100 and compare."
    assert ia._statement("4.NF.C.5", ["3", "10 𝑎𝑎𝑎𝑎", "30", "100,", "3", "10 +", "4", "100 =", "34", "100."]) == (
        "3/10 as 30/100, 3/10 + 4/100 = 34/100."
    )
    assert ia._statement("5.NF.B.5", ["𝑎", "𝑏𝑏 =", "𝑛𝑛×𝑎", "𝑛𝑛×𝑏𝑏", "and", "𝑎", "𝑏𝑏"]) == (
        "a/b = (n×a)/(n×b) and a/b"
    )


def test_ambiguous_glyphs_are_scoped_to_the_printed_equation():
    expression = ["2", "3 +", "5", "4 =", "8", "12 +", "15", "12 =", "23", "12.",
                  "𝑎", "𝑏𝑏 +", "𝑐", "𝑑𝑑 =", "(𝑎𝑎𝑎𝑎 + 𝑏𝑏𝑏𝑏)", "𝑏𝑏𝑏"]
    assert ia._statement("5.NF.A.1", expression) == (
        "2/3 + 5/4 = 8/12 + 15/12 = 23/12. a/b + c/d = (ad + bc)/bd"
    )
    with pytest.raises(ValueError, match="symbol"):
        ia._statement("3.OA.A.1", ["𝑎𝑎𝑎𝑎"])


@pytest.mark.parametrize("parts", [["1", "0"], ["1"], ["1", "part"], ["missing"]])
def test_fraction_loss_is_an_error(parts):
    with pytest.raises(ValueError, match="Iowa"):
        ia._statement("3.G.A.2", parts)


def test_table_boundaries_and_grade_scope(monkeypatch):
    monkeypatch.setattr(ia, "_PAGES", {"3": (47, 47)})
    lines = [(36, 44, "Domain"), (176, 92, "Standard"), (39, 121, "3.G.A.2 Mark"),
             (143, 120, "1"), (143, 129, "4."), (368, 121, "Conceptual")]
    monkeypatch.setattr(ia, "_pages", lambda *_: [(47, lines)])
    assert list(ia._upper(b"")) == [("3", "3.G.A.2", "Mark 1/4.")]
    lines.append((39, 188, "4.NF.A.1 Other grade."))
    with pytest.raises(ValueError, match="Misplaced"):
        list(ia._upper(b""))


def test_negative_quotient_and_nested_rate():
    assert ia._statement("7.NS.A.2", ["then −(", "𝑝", "𝑞𝑞)=", "(−𝑝𝑝)", "𝑞", "=", "𝑝", "(−𝑞𝑞)."]) == (
        "then −(p/q)= (−p)/q = p/(−q)."
    )
    assert ia._statement("7.RP.A.1", ["1", "2 mile", "1", "4 hour", "complex fraction",
                                      "1", "2", "1", "4", "and", "1", "2"]) == (
        "1/2 mile 1/4 hour complex fraction (1/2)/(1/4) and 1/2"
    )


def test_repeated_variables_are_checked_per_formula():
    assert ia._statement("7.RP.A.2", ["𝑡𝑡= 𝑝𝑝𝑝𝑝"]) == "t= pn"
    assert ia._statement("6.EE.B.7", ["𝑝𝑝𝑝𝑝= 𝑞𝑞"]) == "px= q"
    assert ia._statement("8.EE.A.1", ["32 × 3−5 = 3−3 =", "1", "33 =", "1", "27 ."]) == (
        "3² × 3⁻⁵ = 3⁻³ = 1/3³ = 1/27."
    )
    with pytest.raises(ValueError, match="formula"):
        ia._statement("8.EE.A.1", ["32 × 35 = 33 =", "1", "33 =", "1", "27 ."])


def test_only_two_printed_parentheses_can_be_restored_on_page_81(monkeypatch):
    from unittest.mock import MagicMock
    import pymupdf

    document = MagicMock()
    lines = [{"bbox": (75, 475), "spans": [{"text": "then −\ufffd"}]},
             {"bbox": (112, 475), "spans": [{"text": "𝑞𝑞\ufffd="}]}]
    document.__enter__.return_value[80].get_text.return_value = {"blocks": [{"lines": lines}]}
    monkeypatch.setattr(pymupdf, "open", lambda **kwargs: document)
    monkeypatch.setattr(ia, "_pages", lambda *_: [])
    assert list(ia._tables(b"", 80, 85)) == [(81, [(75, 475, "then −("), (112, 475, "𝑞𝑞)=")])]
    lines[0]["bbox"] = (120, 475)
    with pytest.raises(ValueError, match="Unrecognized"):
        list(ia._tables(b"", 80, 85))
    lines.pop(0)
    with pytest.raises(ValueError, match="parentheses"):
        list(ia._tables(b"", 80, 85))
