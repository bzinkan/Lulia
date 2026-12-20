"""Synthetic Word filing checks. No web access or local publication cache required."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts import standards_virginia as va


def _word(title, date, content):
    doc = BytesIO()
    with ZipFile(doc, "w") as z:
        z.writestr("word/document.xml", (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f'<w:body>{_paragraph("STANDARDS FOR " + title)}'
            f'{_paragraph("1.4. Effective Date. -- " + date + ".")}'
            f'{content}</w:body></w:document>'
        ))
    return doc.getvalue()


def _paragraph(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def _table(code, paragraphs):
    return (f"<w:tbl><w:tr><w:tc>{_paragraph(code)}</w:tc>"
            f"<w:tc>{paragraphs}</w:tc></w:tr></w:tbl>")


def _counts(monkeypatch, prefix, *counts):
    monkeypatch.setitem(va._RULES, prefix, (*va._RULES[prefix][:3], counts))


def test_ela_distinguishes_foundations_from_numbers_and_excludes_other_courses(monkeypatch):
    _counts(monkeypatch, "ELA", 1)
    codes = ["ELA.K." + n for n in ("I", "II", "III", "IV", "V", "1")]
    content = _paragraph("English Language Arts – Kindergarten") + "".join(
        _table(c, _paragraph("Read.") + _paragraph("Explain.")) for c in codes
    )
    content += _table("LM.K-2.1", _paragraph("Library media."))
    content += _table("ELA.TE.1", _paragraph("Technical English."))
    body = _word("ENGLISH LANGUAGE ARTS (2520.1A)", "August 10, 2020", content)
    assert list(va.VIRGINIA_READERS["WV", "ELA"](body)) == [
        (("K",), code, "Read. Explain.") for code in codes
    ]
    assert list(va._numbers("ELA", 2, 1)) == ["I", "II", "III", "1"]
    assert list(va._numbers("ELA", 9, 1)) == ["1"]
    assert va._heading("ELA", 12) == "English Language Arts – Grade 12"


_SUP = '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'


def test_math_preserves_exponents_and_temperature_units(monkeypatch):
    _counts(monkeypatch, "M", 1, 1)
    examples = (
        f'<w:p><w:r><w:t>3</w:t></w:r><w:r>{_SUP}<w:t>–5</w:t></w:r></w:p>'
        f'<w:p><w:r><w:t>–7</w:t></w:r><w:r>{_SUP}<w:t>o </w:t></w:r><w:r><w:t>C</w:t></w:r></w:p>'
    )
    content = _paragraph("Mathematics – Kindergarten") + _table("M.K.1", _paragraph("Count."))
    content += _paragraph("Mathematics – Grade 1") + _table("M.1.1", examples)
    content += _table("M.A1HS.1", _paragraph("Algebra I."))
    content += _paragraph("Appendix A") + _table("M.GHS.5", _paragraph("Alternate sequence."))
    body = _word("MATHEMATICS (2520.2B)", "July 1, 2024", content)
    assert list(va.VIRGINIA_READERS["WV", "Math"](body)) == [
        (("K",), "M.K.1", "Count."), (("1",), "M.1.1", "3⁻⁵ –7° C"),
    ]


def test_social_studies_reads_the_final_visible_words_and_preserves_spacing(monkeypatch):
    _counts(monkeypatch, "SS", 1)
    paragraph = (
        '<w:p><w:pPr><w:rPr><w:strike/></w:rPr></w:pPr><w:r><w:t>well</w:t></w:r>'
        '<w:r><w:rPr><w:strike/></w:rPr><w:t>-</w:t></w:r>'
        '<w:r><w:t>known</w:t><w:tab/></w:r>'
        '<w:r><w:t>ground</w:t><w:noBreakHyphen/><w:t>breaking</w:t></w:r>'
        '<w:r><w:rPr><w:strike/></w:rPr><w:t> removed</w:t></w:r>'
        '<w:r><w:rPr><w:strike w:val="0"/></w:rPr><w:t> work</w:t></w:r></w:p>'
    )
    content = _paragraph("Kindergarten Standards") + _table("SS.K.1", paragraph)
    body = _word("SOCIAL STUDIES (2520.4)", "July 1, 2025", content)
    assert list(va.VIRGINIA_READERS["WV", "Social Studies"](body)) == [
        (("K",), "SS.K.1", "well known ground‑breaking work")
    ]


_HEADING = _paragraph("Science - Kindergarten")
_ROW = _table("S.K.1", _paragraph("Compare.*"))


def test_science_retains_engineering_marker_and_omits_course_codes(monkeypatch):
    _counts(monkeypatch, "S", 1)
    body = _word("SCIENCE (2520.3C)", "July 1, 2022", _HEADING + _ROW + _table("S.B.1", _paragraph("Course.")))
    assert list(va.VIRGINIA_READERS["WV", "Science"](body)) == [(("K",), "S.K.1", "Compare.*")]


@pytest.mark.parametrize("data, reason", [
    (_HEADING, "Missing West Virginia"),
    (_HEADING + _HEADING + _ROW, "grade order"),
    (_ROW, "sequence"),
    (_HEADING + _ROW * 2, "sequence"),
    (_HEADING + _table("S.1.1", _paragraph("Other grade.")), "sequence"),
    (_HEADING + _table("S.K.1", _paragraph("")), "wording"),
    (_HEADING + _table("S.K.1", "<w:p><w:r><w:drawing/></w:r></w:p>"), "Word element"),
    (_HEADING + _table("S.K.1", f"<w:p><w:r>{_SUP}<w:t>a</w:t></w:r></w:p>"), "superscript"),
    (_HEADING + _table("S.K.1", "<w:p><w:del/></w:p>"), "paragraph markup"),
])
def test_invalid_sequence_or_unreadable_wording(monkeypatch, data, reason):
    _counts(monkeypatch, "S", 1)
    with pytest.raises(ValueError, match=reason):
        list(va.VIRGINIA_READERS["WV", "Science"](_word("SCIENCE (2520.3C)", "July 1, 2022", data)))


@pytest.mark.parametrize("policy, date", [
    ("MATHEMATICS (2520.2B)", "July 1, 2022"),
    ("SCIENCE (2520.3C)", "July 1, 2016"),
])
def test_wrong_policy_or_superseded_filing(policy, date):
    with pytest.raises(ValueError, match="policy or effective date"):
        list(va.VIRGINIA_READERS["WV", "Science"](_word(policy, date, _HEADING + _ROW)))
