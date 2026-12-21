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


def test_no_supporting_page_creates_an_oregon_or_california_choice():
    for key, page in [(("CA", "9", "Social Studies"), 6), (("OR", "K", "Social Studies"), 12)]:
        result = classroom_coverage(*key, [])
        assert result["status"] == "unavailable" and "publication" not in result
        assert result["agency_note"]["url"].endswith(f"#page={page}")
