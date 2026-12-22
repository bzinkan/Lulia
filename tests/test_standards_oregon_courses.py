"""Oregon grades, annotation boundaries and subject-specific publication routing."""
import pytest

from scripts.standards_editions import statements
from scripts.standards_oregon_courses import _ela_rows, _math_page
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


def test_oregon_ela_routes_each_grade_to_its_pinned_publication():
    name = "or-ela-2019"
    assert {g: len(cs) for g, cs in PUBLICATIONS[name].codes.items()} == {
        "K": 75, "1": 83, "3": 87, "4": 85, "6": 77, "7": 74, "8": 76}
    assert all(("OR", g, "ELA") not in REFERENCE for g in ("2", "5", "11", "12"))
    assert all(REFERENCE["OR", g, "ELA"] == "or-ela-high-2019" for g in ("9", "10"))
    assert "2028" in PUBLICATIONS[name].transition
    assert list(_ela_rows("6", [
        "6.L.2a* Keep punctuation.*", "6.RL.8 (Not applicable to literature)", "6.w.3d A new example.",
    ])) == [(("6",), "6.L.2a", "Keep punctuation."), (("6",), "6.w.3d", "A new example.")]
    for values in (["K.L.2 A different grade."], ["6.W.3d First.", "6.w.3d Second."]):
        with pytest.raises(ValueError, match="misplaced"):
            list(_ela_rows("6", values))


def test_oregon_clusters_and_high_school_placements():
    rows = ["HS.NQ.A Cluster title. HS.NQ.A.1 One.", "HS.NQ.A.2 Two.", "HS.NQ.B Another title.",
            "HS.NQ.B.3 Three.", "HS.NQ.B.4 Four.", "HS.NQ.B.5 Last", "statement."]
    result = list(_math_page(6, rows))
    band = ("9", "10", "11", "12")
    assert len(result) == 5
    assert result[0] == (band, "HS.NQ.A.1", "One.")
    assert result[-1] == (band, "HS.NQ.B.5", "Last statement.")
    for bad in (rows[:-1], rows[1:], rows + rows[-2:]):
        with pytest.raises(ValueError, match="math page"):
            list(_math_page(6, bad))
    for grade in band:
        name = REFERENCE["OR", grade, "Math"]
        assert name == "or-hs-math-2021" and len(PUBLICATIONS[name].codes[grade]) == 55
    assert REFERENCE["OR", "8", "Math"] == "or-math-2021"


@pytest.mark.parametrize("name", ["or-ela-2019", "or-hs-math-2021"])
def test_oregon_reader_rejects_unknown_editions(name):
    pub = PUBLICATIONS[name]
    with pytest.raises(ValueError, match="Unexpected Oregon"):
        statements(pub.state, pub.subject, pub.url, b"unrecognised edition")


@pytest.mark.parametrize("subject", ["Math", "ELA"])
def test_publisher_copy_cannot_cross_state_or_subject_boundaries(subject):
    pub = PUBLICATIONS[REFERENCE["DC", "K", subject]]
    with pytest.raises(ValueError, match="adoption"):
        statements("OH", subject, pub.url, b"unscoped")
    with pytest.raises(ValueError, match="adoption"):
        statements("DC", "ELA" if subject == "Math" else "Math", pub.url, b"wrong subject")
    assert PUBLICATIONS[REFERENCE["VT", "K", subject]].wording["K"] is not pub.wording["K"]
    assert "Districts" in PUBLICATIONS[REFERENCE["NH", "K", subject]].transition


def test_two_oregon_high_school_grades_keep_the_cross_file_holds():
    from src.lms_agents.tools.standards_sources import comparison, source_disagreement

    high = PUBLICATIONS["or-ela-high-2019"]
    assert high.codes["9"] == high.codes["10"] and len(high.codes["9"]) == 74
    for grade in ("9", "10"):
        info = comparison("OR", grade, "ELA", high.codes[grade])
        assert info["source_disagreements"] == ["9-10.L.4C", "9-10.RI.2", "9-10.RI.9", "9-10.RL.9"]
        assert info["guidance_url"].endswith("#page=98") and "2028" in info["transition"]
    assert not comparison("OR", "8", "ELA", []).get("source_disagreements")
    row = dict(tier="state", state_code="OR", subject="ELA")
    for code in ("9-10.RI.2", "9–10.L.4c", "9-10.RI.9", "9-10.RL.9"):
        assert source_disagreement(dict(row, code=code))
        assert not source_disagreement(dict(row, code=code, uploaded_by="teacher"))
    assert not source_disagreement(dict(row, code="9-10.RI.10"))
    with pytest.raises(ValueError, match="secondary ELA"):
        statements("OR", "ELA", high.url, b"wrong edition")
