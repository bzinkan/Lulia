"""A reference link must never supply an automatic planning choice."""
from src.lms_agents.tools.standards_coverage import classroom_coverage
from src.lms_agents.tools.standards_reference_pages import reference_pages
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_every_empty_ct_vt_list_has_only_grade_specific_pages():
    entries = 0
    for state, subject, name, last in (("VT", "Social Studies", "vt-social-2017", 114),
                                       ("CT", "Science", "ct-ngss-2015", 102)):
        source = PUBLICATIONS[name]
        for grade, codes in source.codes.items():
            if state == "CT" and grade not in {"9", "10", "11", "12"}:
                continue
            result = classroom_coverage(state, grade, subject, [])
            assert result["status"] == "unavailable" and result["count"] == 0
            pages = result["publication"]["reference_pages"]
            assert set(pages) == codes
            assert all(1 <= n <= last for n in pages.values())
            assert not reference_pages("new edition", codes)
            assert not reference_pages(source.sha256, codes | {"missing"})
            assert "publication" not in classroom_coverage(state, grade, subject, [], course="school")
            entries += len(pages)
    assert entries == 1208


def test_oregon_has_a_read_only_code_index_and_a_literal_source_hold():
    from src.lms_agents.tools.standards_sources import source_disagreement

    result = classroom_coverage("OR", "K", "Social Studies", [])
    assert result["status"] == "unavailable" and result["count"] == 0
    publication = result["publication"]
    assert publication["source_review"] == ["K.G.GR.2"]
    assert len(publication["reference_pages"]) == publication["expected"] == 20
    assert publication["reference_pages"]["K.G.GR.2"] == 12
    assert publication["reference_pages"]["K.H.CP.4"] == 14
    assert "K.G.GR.3" not in publication["missing"]
    row = dict(state_code="OR", subject="Social Studies", code="K.G.GR.2", tier="state")
    assert source_disagreement(row)
    assert not source_disagreement(dict(row, tier="custom"))
    assert not source_disagreement(dict(row, state_code="CA"))
    assert not source_disagreement(dict(row, code="K.G.GR.1"))
    assert "publication" not in classroom_coverage("OR", "K", "Social Studies", [], course="local")


def test_california_elective_year_keeps_its_course_guidance():
    result = classroom_coverage("CA", "9", "Social Studies", [])
    assert result["status"] == "unavailable" and "publication" not in result
    assert result["agency_note"]["url"].endswith("#page=6")


def test_ela_fallback_guides_preserve_the_national_list_and_point_to_the_grade_section():
    from urllib.parse import urlsplit

    from src.lms_agents.tools.standards_guidance import GRADES, agency_note

    for state, host, pages in (
        ("AK", "education.alaska.gov", [20] * 3 + [22] * 3 + [49] * 3 + [51] * 4),
        ("KY", "www.education.ky.gov", [n + 2 for n in (21, 49, 78, 107, 137, 167, 200, 228, 257, 289, 289, 318, 318)]),
        ("VA", "www.doe.virginia.gov", [12, 19, 26, 32, 39, 46, 53, 60, 67, 75, 82, 90, 98]),
    ):
        for grade, page in zip(GRADES, pages, strict=True):
            args = state, grade, "ELA"
            rows = [dict(tier="national", code="national")]
            view = classroom_coverage(*args, rows)
            assert view["status"] == "national_fallback" and view["count"] == 1
            assert "publication" not in view
            guide = view["agency_note"]
            url = urlsplit(guide["url"])
            assert (url.scheme, url.hostname, url.fragment) == ("https", host, f"page={page}")
            assert f"PDF page {page}" in guide["note"]
            assert "agency_note" not in classroom_coverage(*args, rows, course="local")
            assert "agency_note" not in classroom_coverage(*args, [dict(tier="custom", code="own")])
            assert agency_note(*args, "unverified") is None
        assert agency_note(state, "13", "ELA", "national_fallback") is None
