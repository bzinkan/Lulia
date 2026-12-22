"""Published codes for Massachusetts history and social science."""
import pytest

from scripts.standards_massachusetts import _pairs, massachusetts_social


def field(row, kind, value):
    return f'<span id="MA_ctl{row}_RadLabel{kind}">{value}</span>'


def test_keep_the_agency_grade_formats_and_pair_by_id():
    html = "".join([
        field("02", "Code", "HSS.K.T4.01 "), field("03", "Code", "8.T1.1"),
        field("04", "Code", "HSS.Pre-K.T1.01"), field("05", "Code", "HSS.WHI.T1.01"),
        field("04", "Text", "Preschool."), field("05", "Text", "High school."),
        field("03", "Text", "Describe a civic process."),
        field("02", "Text", "Draw a map.<br />Explain a route."),
    ])
    assert list(_pairs(html)) == [
        (("K",), "HSS.K.T4.01", "Draw a map. Explain a route."),
        (("8",), "8.T1.1", "Describe a civic process."),
    ]
    with pytest.raises(ValueError, match="Incomplete"):
        massachusetts_social(html.encode())


def test_unpaired_rows_and_duplicate_ids_fail():
    code = field("07", "Code", "HSS.7.T4c.01")
    with pytest.raises(ValueError, match="Unpaired"):
        list(_pairs(code + field("03", "Text", "Other statement.")))
    with pytest.raises(ValueError, match="Duplicate"):
        list(_pairs(code + code))


def test_massachusetts_navigator_keeps_each_grade_and_excludes_course_rows():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    pub = PUBLICATIONS["ma-social-2018"]
    assert pub.suffix == "html"
    assert set(pub.codes) == set("K12345678")
    assert [len(pub.codes[g]) for g in "K12345678"] == [16, 27, 23, 20, 39, 36, 51, 35, 50]
    assert "HSS.K.T1.01" in pub.codes["K"]
    assert "HSS.7.T4C.01" in pub.codes["7"]
    assert "8.T1.1" in pub.codes["8"]
