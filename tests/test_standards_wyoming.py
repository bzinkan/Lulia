"""Offline Wyoming ELA tests. Synthetic page text, no agency wording."""

import pytest

from scripts.standards_wyoming import _table, wyoming_ela
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_wyoming_core_grade_membership():
    pub = PUBLICATIONS["wy-ela-2012"]
    assert [len(pub.codes[g]) for g in ("K", *map(str, range(1, 13)))] == [
        41, 41, 40, 42, 43, 43, 41, 41, 41, 41, 41, 41, 41]
    assert "RF.1.2" in pub.codes["1"] and "RF.2.2" not in pub.codes["2"]
    assert "W.3.9" not in pub.codes["3"] and "W.4.9" in pub.codes["4"]
    assert pub.codes["9"] == pub.codes["10"] and "RI.9-10.6" in pub.codes["9"]
    assert pub.codes["11"] == pub.codes["12"] and "RL.11-12.10" in pub.codes["12"]
    assert len(set().union(*pub.codes.values())) == 455
    for codes in pub.codes.values():
        assert not any(c.startswith(("RH.", "RST.", "WHST.")) or
                       (c.startswith("RL.") and c.endswith(".8")) for c in codes)


def _page():
    return [
        ("RL", 706, 64, "Gotham-Book"),
        ("Grades 9–10 students:", 177, 106, "Gotham-Bold"),
        ("Grades 11–12 students:", 501, 106, "Gotham-Bold"),
        ("Heading", 77, 115, "Gotham-Medium"),
        ("7.", 78, 121, "Gotham-Book"),
        ("Compare two well-", 95, 121, "Gotham-Book"),
        ("known authors.", 95, 130, "Gotham-BookItalic"),
        ("a. Use examples.", 95, 142, "Gotham-Book"),
        ("7.", 398, 120, "Gotham-Book"),
        ("Find evidence.", 422, 120, "Gotham-Book"),
        ("8.", 78, 160, "Gotham-Book"),
        ("(Not applicable to literature)", 95, 160, "Gotham-Book"),
    ]


def test_wyoming_keeps_lettered_requirements_and_skips_placeholder():
    assert list(_table("RL", _page())) == [
        (("9", "10"), "RL.9-10.7", "Compare two well-known authors. a. Use examples."),
        (("11", "12"), "RL.11-12.7", "Find evidence."),
    ]


def test_wyoming_refuses_misplaced_column_grade_and_strand():
    with pytest.raises(ValueError, match="page label"):
        list(_table("RI", _page()))
    page = _page()
    page[1], page[2] = page[2], page[1]
    with pytest.raises(ValueError, match="columns"):
        list(_table("RL", page))
    with pytest.raises(ValueError, match="placement"):
        list(_table("RL", [*_page(), ("9.", 292, 200, "Gotham-Book")]))
    with pytest.raises(ValueError, match="Detached"):
        list(_table("RL", [*_page(), ("Lost definition.", 452, 201, "Gotham-Book")]))


def test_wyoming_requires_adopted_document():
    import pymupdf

    with pymupdf.open() as doc:
        doc.new_page()
        with pytest.raises(ValueError, match="2012"):
            list(wyoming_ela(doc.tobytes()))
