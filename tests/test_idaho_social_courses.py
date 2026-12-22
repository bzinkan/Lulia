"""Offline course references, independent of state coverage or teacher approvals."""
import pytest

from scripts import standards_idaho_courses as reader
from src.lms_agents.tools import idaho_course_evidence as idaho
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest
from tests.test_course_standards import catalog  # noqa: F401 - shared fixture


def test_printed_sequences_are_complete_and_disjoint_from_grade_lists():
    index = idaho.registry()
    source = PUBLICATIONS[index["source"]]
    assert source.sha256 == index["sha256"]
    assert set(source.codes) == {"K", "1", "2", "3", "4", "5"}
    assert set(index["courses"]) == set(reader._SECTIONS)
    all_codes = set()
    continuations = {}
    for title, (grade, start, end, sequences) in reader._SECTIONS.items():
        course = index["courses"][title]
        assert course["grade_band"] == grade
        entries = course["statements"]
        assert list(entries) == list(reader._codes(sequences))
        assert all_codes.isdisjoint(entries)
        all_codes.update(entries)
        for code, item in entries.items():
            assert start <= item["page"] <= end
            assert len(item["digest"]) == 64
            if "through" in item:
                assert item["through"] == item["page"] + 1
                continuations[item["through"]] = code
    assert len(all_codes) == 328
    assert continuations == reader._CONTINUATIONS
    assert "6-12.HT2.5" in index["courses"]["United States History II"]["statements"]


def test_agency_duplicates_remain_available_only_as_locations():
    history = idaho.review("United States History I", [], grade="9")
    assert history["course_codes"]["6-12.US1.5"] == {"page": 38, "shared": True}
    assert history["course_codes"]["6-12.US1.6"]["shared"]
    assert history["course_codes"]["6-12.US1.8"]["through"] == 39
    assert history["publication_count"] == 63
    assert history["pages"] == history["updates"] == {}
    assert idaho.review("United States History II", [], grade="8") is None
    assert idaho.review("United States History II", [], grade="9")["course_codes"]["6-12.HT2.5"]["shared"]


def test_page_continuation_and_new_code_do_not_leak_into_each_other():
    pages = [
        (38, [(72, "Survey"), (79, "Code"), (156, "Standard"),
              (79, "6-12.US1.8"), (156, "Compare:"), (192, "• A")]),
        (39, [(79, "Code"), (156, "Standard"), (192, "• B"),
              (79, "6-12.US1.9"), (156, "Analyze a time-"), (156, "line.")]),
    ]
    result = reader._section("Survey", pages, ["6-12.US1.8", "6-12.US1.9"])
    assert result == {
        "6-12.US1.8": {"page": 38, "through": 39, "digest": wording_digest("Compare: • A • B")},
        "6-12.US1.9": {"page": 39, "digest": wording_digest("Analyze a time-line.")},
    }
    pages[1][1].pop(2)
    with pytest.raises(ValueError, match="continuation"):
        reader._section("Survey", pages, ["6-12.US1.8", "6-12.US1.9"])


@pytest.mark.parametrize("lines", [
    [(79, "Code"), (156, "Standard"), (79, "X"), (156, "Content.")],
    [(72, "Survey"), (79, "Code"), (156, "Heading is not an expectation.")],
    [(72, "Survey"), (79, "Code"), (79, "X"), (156, "Read."), (79, "X"), (156, "Copy.")],
    [(72, "Survey"), (79, "Code"), (79, "X")],
    [(72, "Survey"), (79, "Code"), (79, "Y"), (156, "Another course.")],
])
def test_missing_heading_ambiguous_columns_and_course_drift_fail_closed(lines):
    with pytest.raises(ValueError, match="Idaho"):
        reader._section("Survey", [(34, lines)], ["X"])


def test_changed_document_rejected_before_extraction():
    with pytest.raises(ValueError, match="pinned edition"):
        reader.extract(b"other edition")


@pytest.fixture
def course(monkeypatch):
    source = reader.SOURCE
    entry = {"page": 28, "digest": wording_digest("Trace the route.")}
    config = {
        "source": source, "sha256": PUBLICATIONS[source].sha256,
        "courses": {"World Geography": {"grade_band": "6-9", "statements": {"6-9.WG.1.1": entry}}},
    }
    monkeypatch.setattr(idaho, "registry", lambda: config)
    return config


def _row(key, **values):
    return {
        "tier": "state", "state_code": "ID", "grade_level": "6-9", "subject": "Social Studies",
        "framework_id": "state", "standard_id": key, "code": "6-9.WG.1.1",
        "description": "Trace the route.", **values,
    }


def test_preserve_saved_choice_and_only_offer_separate_replacement(course):
    old = _row("old", description="Old direction.")
    rows = [_row("new"), old, _row("z")]
    result = idaho.review("World Geography", rows, ["old"], grade=9)
    assert not result["pages"]
    assert result["updates"] == {"old": {"standard_id": "new", "page": 28}}
    assert idaho.review("World Geography", rows, ["z"], grade=9)["pages"] == {"z": 28}
    assert idaho.review("World Geography", rows, ["old", "new"], grade=9)["updates"] == {}
    assert idaho.review("World Geography", rows, grade="9")["pages"] == {"new": 28}
    course["sha256"] = "changed"
    assert idaho.review("World Geography", rows, grade="9") is None


@pytest.mark.parametrize("change", [
    {"tier": "custom"}, {"state_code": "IN"}, {"subject": "Science"}, {"uploaded_by": "teacher"},
    {"grade_level": "6-8"}, {"grade_level": "9-12"}, {"grade_level": "9"}, {"framework_id": None},
    {"description": "Trace the route!"}, {"code": "6-9.GWH.1.1"}, {"code": "6–9.WG.1.1"},
])
def test_exact_course_scope_wording_and_identifier_are_required(course, change):
    result = idaho.review("World Geography", [_row("x", **change)], grade="9")
    assert result["pages"] == result["updates"] == {}


def test_no_aliases_or_cross_framework_evidence(course):
    rows = [_row("a"), _row("b", framework_id="other")]
    assert not idaho.review("World Geography", rows, grade="9")["pages"]
    assert idaho.review("World Geography", rows, grade="10") is None
    assert idaho.review("World Geography", rows, grade="9-12") is None
    assert idaho.review("World Geography", rows, grade="9", subject="ELA") is None
    assert idaho.review("Honors World Geography", rows, grade="9") is None
    assert idaho.review("WG", rows, grade="9") is None
    other_code = [_row("a"), _row("b", code="6-9.GWH.1.1")]
    assert not idaho.review("World Geography", other_code, grade="9")["pages"]


def test_grade_nine_idaho_picker_saves_only_on_teacher_request(catalog):
    from src.lms_agents.tools.auth import make_token
    from tests.test_print_for_class import _sql

    client, (owner, other), (p2, p4), (exact, previous, _) = catalog
    _sql("UPDATE teachers SET state_code='ID' WHERE teacher_id IN (%s, %s)", owner, other)
    _sql("UPDATE teacher_courses SET name='World Geography', subject='Social Studies' WHERE teacher_id=%s", owner)
    _sql("UPDATE classes SET name='World Geography', subject='Social Studies' WHERE teacher_id=%s", owner)
    _sql("""UPDATE standards_frameworks SET state_code='ID', name='Idaho test framework' WHERE framework_id=(
            SELECT framework_id FROM standards WHERE standard_id=%s)""", exact)
    # Actual printed 6-9 band and wording, checked against the unmodified publication digest.
    statement = "Apply latitude and longitude to locate places on Earth."
    for key, text in [(previous, "Earlier wording."), (exact, statement)]:
        _sql("""UPDATE standards SET code='6-9.WG.2.1', subject='Social Studies', domain='World Geography',
                grade_level='6-9', description=%s WHERE standard_id=%s""", text, key)

    headers = {"Authorization": "Bearer " + make_token(owner, owner + "@example.com")}
    foreign = {"Authorization": "Bearer " + make_token(other, other + "@example.com")}
    path = f"/api/v1/classes/{p2}/course-standards"
    other_period = f"/api/v1/classes/{p4}/course-standards"
    edit = {"include_available": True}
    options = client.get(path, params=edit, headers=headers).json()
    assert (options["course_name"], options["grade_level"], options["state_code"]) == ("World Geography", "9", "ID")
    assert options["standards"] == [] and options["source"] == "unmapped"
    assert options["course_evidence"]["pages"][exact] == 29
    assert exact in options["suggested_standard_ids"] and previous not in options["suggested_standard_ids"]
    assert client.get(path, headers=headers).json()["standards"] == []
    assert client.get(path, params=edit, headers=foreign).status_code == 404

    # The fixture's second period is grade 10. Show no 6-9 evidence there,
    # even though an explicit course choice is shared across both periods.
    outside = client.get(other_period, params=edit, headers=headers).json()
    assert outside["grade_level"] == "10" and "course_evidence" not in outside
    assert outside["suggested_standard_ids"] == []
    assert client.put(path, headers=headers, json={"standard_ids": [exact]}).status_code == 200
    assert client.put(path, headers=foreign, json={"standard_ids": []}).status_code == 404
    selected = client.get(other_period, headers=headers).json()
    assert selected["source"] == "teacher" and "course_evidence" not in selected
    assert [s["standard_id"] for s in selected["standards"]] == [exact]

    # A prior teacher selection remains intact until a replacement is saved.
    _sql("UPDATE course_standard_selections SET standard_ids=ARRAY[%s::uuid] WHERE course_id=%s",
         previous, selected["course_id"])
    reopened = client.get(path, params=edit, headers=headers).json()
    assert [s["standard_id"] for s in reopened["standards"]] == [previous]
    assert exact not in reopened["suggested_standard_ids"]
    assert reopened["course_evidence"]["updates"][previous] == {
        "standard_id": exact, "description": statement, "page": 29,
    }
    assert client.put(path, headers=headers, json={"standard_ids": [previous, exact]}).status_code == 422
    assert client.get(path, headers=headers).json()["standards"][0]["standard_id"] == previous
    assert client.put(path, headers=headers, json={"standard_ids": [exact]}).status_code == 200
    assert client.get(path, headers=headers).json()["standards"][0]["standard_id"] == exact
