"""Synthetic West Virginia course rows with no downloaded agency prose."""
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from scripts import standards_mountain as wv
from scripts.standards_virginia import _RULES


def _p(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def _table(code, text):
    return f"<w:tbl><w:tr><w:tc>{_p(code)}</w:tc><w:tc>{_p(text)}</w:tc></w:tr></w:tbl>"


def _root(xml):
    return ET.fromstring(f'<w:body xmlns:w="{wv._WORD[1:-1]}" xmlns:m="{wv._MATH[1:-1]}">{xml}</w:body>')


def _section(prefix, body):
    start, end = wv._SECTIONS[prefix]
    return _p(start) + "".join(_p(line) for line in wv._EVIDENCE.get(prefix, ())) + body + (_p(end) if end else "")


def test_combined_reader_keeps_graded_science_and_separate_high_school_course_codes(monkeypatch):
    monkeypatch.setitem(_RULES, "S", (*_RULES["S"][:3], (1,)))
    monkeypatch.setitem(wv._COURSES, "S", (("Biology", "B", 1),))
    doc = BytesIO()
    content = (_p("STANDARDS FOR SCIENCE (2520.3C)") + _p("1.4. Effective Date. -- July 1, 2022.")
               + _p("Science - Kindergarten") + _table("S.K.1", "Identify.")
               + _section("S", _p("Biology") + _table("S.B.1", "Compare.")))
    with ZipFile(doc, "w") as archive:
        archive.writestr("word/document.xml", b"<doc>" + ET.tostring(_root(content)) + b"</doc>")
    assert list(wv.MOUNTAIN_READERS["WV", "Science"](doc.getvalue())) == [
        (("K",), "S.K.1", "Identify."), (wv._HIGH, "S.B.1", "Compare.")]


def test_social_course_codes_keep_declared_grade_and_strikeout(monkeypatch):
    monkeypatch.setitem(wv._COURSES, "SS", (("History", "US", 1), ("Psychology", "P", 1)))
    strike = '<w:rPr><w:strike/></w:rPr><w:t>ss.</w:t></w:r><w:r>'
    psych = _table("SS.P.1", "Observe.").replace("<w:t>SS.P.1", strike + "<w:t>SS.P.1")
    content = _p("History") + _table("SS.US.1", "Interpret.") + _p("Psychology") + psych
    section = _section("SS", content) + _table("SS.P.1", "Appendix.")
    assert list(wv._course_rows(_root(section), "SS", None)) == [
        (("10",), "SS.US.1", "Interpret."), (wv._HIGH, "SS.P.1", "Observe.")]
    with pytest.raises(ValueError, match="sequence"):
        list(wv._course_rows(_root(section.replace("<w:strike/>", "")), "SS", None))


@pytest.mark.parametrize("damage", ["heading", "order", "duplicate", "sequence", "wording", "scope", "appendix"])
def test_changed_course_layout_is_rejected(monkeypatch, damage):
    monkeypatch.setitem(wv._COURSES, "M", (("Algebra", "A1HS", 1), ("Senior", "TMS", 1)))
    first, last = _table("M.A1HS.1", "Solve."), _table("M.TMS.1", "Explain.")
    section = _section("M", _p("Algebra") + first + _p("Senior") + last)
    assert [g for g, _, _ in wv._course_rows(_root(section), "M", None)] == [("9", "10"), ("12",)]
    change = {
        "heading": ("High School Mathematics", "Unknown"),
        "order": (_p("Algebra"), _p("Senior")),
        "duplicate": (last, last + last),
        "sequence": ("M.TMS.1", "M.TMS.2"),
        "wording": ("Explain.", "\uf070"),
        "scope": (wv._EVIDENCE["M"][0], "Unknown"),
        "appendix": (wv._SECTIONS["M"][1], ""),
    }
    with pytest.raises(ValueError):
        list(wv._course_rows(_root(section.replace(*change[damage])), "M", None))


def test_math_symbols_and_fractional_exponents_survive_word_formatting():
    markup = ('<w:p><w:r><w:rPr><w:rFonts w:ascii="Symbol"/></w:rPr><w:t>\uf070</w:t></w:r>'
              '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>1/12</w:t></w:r></w:p>')
    assert wv._math_text("M.A1HS.5", _root(markup), None) == "π¹⁄¹²"
    with pytest.raises(ValueError, match="superscript"):
        wv._math_text("M.A1HS.5", _root(markup.replace("1/12", "x+2")), None)


def test_embedded_formula_cannot_be_skipped_or_replaced_with_flattened_text():
    with pytest.raises(ValueError, match="formula count"):
        wv._math_text("M.C.3", _root(_p("Only prose.")), None)
    bad = "<w:p>" + "<m:oMath><m:r><m:t>z= x-μσ</m:t></m:r></m:oMath>" * 4 + "</w:p>"
    with pytest.raises(ValueError, match="statistics expression"):
        wv._math_text("M.ASHS.20", _root(bad), None)
