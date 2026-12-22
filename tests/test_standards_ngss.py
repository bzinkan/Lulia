"""Offline scope and extraction checks for explicit NGSS state adoption."""
from dataclasses import replace

import pytest

from scripts import standards_ngss as reader
from scripts.standards_editions import statements
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, _references, comparison


def test_adoption_scope_and_editions_are_jurisdiction_specific():
    names = {name for name in PUBLICATIONS if "-ngss-" in name}
    assert names == {"ct-ngss-2015", "dc-ngss-2013", "de-ngss-2013", "hi-ngss-2016", "md-ngss-2013",
                     "nh-ngss-2016", "ri-ngss-2013", "vt-ngss-2013", "wa-ngss-2013"}
    assert len({PUBLICATIONS[n].info_url for n in names}) == 9
    for name in names:
        pub = PUBLICATIONS[name]
        assert len(pub.codes) == 13 and sum(map(len, pub.codes.values())) == 551
        assert all(REFERENCE[pub.state, g, "Science"] == name for g in pub.codes)
        assert {g for g, codes in pub.codes.items() if "3-5-ETS1-1" in codes} == {"3", "4", "5"}
        assert "MS-ESS1-4" in pub.codes["6"] and "MS-ESS1-4" not in pub.codes["9"]
    nh = comparison("NH", "6", "Science", [])
    assert "2017" in nh["transition"] and "education.nh.gov" in nh["guidance_url"]
    assert "2028" in comparison("WA", "12", "Science", [])["transition"]
    assert "transition" not in comparison("VT", "12", "Science", [])
    assert "transition" not in comparison("OH", "12", "ELA", [])
    with pytest.raises(ValueError, match="missing state adoption"):
        statements("CA", "Science", PUBLICATIONS["ct-ngss-2015"].url, b"")


def test_duplicate_reference_fails_closed_even_for_identical_publisher_bytes():
    pub = PUBLICATIONS["de-ngss-2013"]
    with pytest.raises(ValueError, match="Conflicting publications"):
        _references({"edition": pub, "proposed": replace(pub, edition="new")})


def test_formatting_preserves_position_and_punctuation_and_omits_small_notes():
    def run(x, end, text, size=9, font="Tahoma-Bold"):
        return {"text": text, "bbox": [x, 1, end, 2], "size": size, "font": font}
    assert reader._statement_line([
        run(10, 14, "Com"), run(14, 20, "pare"), run(22, 36, "two models"),
        run(36, 37, ".", 6.96), run(38, 50, " [Clarification]", 6.96, "Tahoma")
    ]) == "Compare two models."
    assert reader._statement_line([run(10, 22, "MS-ESS1-4.", 9, "Tahoma")]) == "MS-ESS1-4."


def test_only_complete_expectations_in_explicit_bands(monkeypatch):
    lines = ["K-2-ETS1-1.", "Compare two", "solutions.*", "3-ESS2-1. Read the chart."]
    monkeypatch.setattr(reader, "_boxes", lambda _: [(1, lines)])
    rows = reader.ngss(b"")
    assert next(rows) == (("K", "1", "2"), "K-2-ETS1-1", "Compare two solutions.")
    assert next(rows) == (("3",), "3-ESS2-1", "Read the chart.")
    with pytest.raises(ValueError, match="Incomplete"):
        next(rows)


@pytest.mark.parametrize("lines", [[], ["4-PS2-A."], ["K-PS2-1.", "Truncated"],
                                   ["K-PS2-1. Complete. [Private note]."], ["Unnumbered.", "3-ESS2-1. Read."]])
def test_unrecognized_table_content_requires_review(monkeypatch, lines):
    monkeypatch.setattr(reader, "_boxes", lambda _: [(1, lines)])
    with pytest.raises(ValueError, match="NGSS"):
        next(reader.ngss(b""))
