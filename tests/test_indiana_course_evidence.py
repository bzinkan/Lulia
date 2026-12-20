"""Course-specific evidence is separate from a teacher's saved selections."""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import course_standards, indiana_course_evidence as evidence
from src.lms_agents.tools.standards_sources import wording_digest


def _word(text):
    return wording_digest(text.casefold())


@pytest.fixture
def files(monkeypatch):
    registry = deepcopy(evidence.registry())
    course = registry["courses"]["Economics"]
    course.update(wording={"E.1.1": wording_digest("Compare prices"), "E.1.2": wording_digest("Compare costs")},
                  normalized_words={"E.1.1": _word("Compare prices"), "E.1.2": _word("Compare costs")},
                  pages={"E.1.1": 5, "E.1.2": 6})
    monkeypatch.setattr(evidence, "registry", lambda: registry)
    return registry


def row(key="111", text="Compare prices", **changes):
    return {**dict(standard_id=key, code="E.1.1", description=text, tier="state", state_code="IN",
                   subject="Social Studies", grade_level="9-12", parent_id=None, framework_id="public",
                   framework_name="Practice", domain="Economics"), **changes}


def catalog(values, saved=None, name="Economics", edit=True):
    db = Mock()
    db.fetchone.side_effect = [dict(name=name, course_id="c", state_code="IN", subject="Social Studies", grade_level="9"),
                               {"ids": saved} if saved is not None else None]
    db.fetchall.return_value = values
    return course_standards.course_catalog(db, "teacher", "class", include_available=edit)


def test_offers_only_review_evidence_when_teacher_opens_picker(files):
    values = [row("001", "Earlier wording"), row(), row("112")]
    result = catalog(values)
    assert result["standards"] == [] and result["source"] == "unmapped"
    assert result["course_evidence"]["pages"] == {"111": 5}
    assert result["course_evidence"]["publication_count"] == 2
    assert result["suggested_standard_ids"] == ["111"]
    assert result["available_standards"][0]["description"] == "Compare prices"
    assert catalog(values[::-1])["suggested_standard_ids"] == ["111"]
    assert "course_evidence" not in catalog(values, edit=False)
    assert not catalog(values, edit=False)["standards"]


def test_exact_preexisting_teacher_choice_always_wins(files):
    values = [row("001", "Earlier wording"), row()]
    for edit in (True, False):
        result = catalog(values, ["001"], edit=edit)
        assert result["standards"][0]["standard_id"] == "001"
        assert result["standards"][0]["description"] == "Earlier wording"
        assert not result.get("suggested_standard_ids")
    assert catalog(values, ["111"])["course_evidence"]["pages"] == {"111": 5}


@pytest.mark.parametrize("values", [
    [row("002", "Compare prices.")],
    [row(), row("112", "Compare costs")],
    [row(), row("112", framework_id="different")],
    [row(grade_level="6-8")],
    [row(tier="custom")],
    [row(state_code="OH")],
    [row(subject="Math")],
    [row(uploaded_by="other")],
])
def test_no_course_evidence_for_ambiguous_or_out_of_scope_rows(files, values):
    assert not evidence.review("Economics", values)["pages"]


def test_explicit_course_not_keyword_and_duplicate_printed_codes_held(files):
    values = [row()]
    assert evidence.review("Economics and Geography", values) is None
    assert evidence.review("U.S. History", values)["pages"] == {}
    assert evidence.review("Economics", values)["pages"] == {"111": 5}
    files["courses"]["Global Economics"]["wording"]["E.1.1"] = _word("Other")
    collision = evidence.review("Economics", values)
    assert not collision["pages"] and "E.1.1" in collision["shared_codes"]
    assert not evidence.review("Economics", [*values, row("112", "Old")], {"112"})["updates"]


@pytest.mark.parametrize("name", ["Honors Economics", "History", "Geography"])
def test_unmatched_course_cannot_take_starters_from_an_unrelated_strand(files, name):
    values = [row(code="IS.4.1", domain=name.removeprefix("Honors "))]
    result = catalog(values, name=name)
    assert "course_evidence" not in result
    assert result["suggested_standard_ids"] == []
    assert [v["standard_id"] for v in result["available_standards"]] == ["111"]


@pytest.mark.parametrize("new_first", [True, False])
def test_opening_the_picker_keeps_a_saved_overlapping_grade_span(files, new_first):
    values = [row(), row("001", "Older wording", grade_level="8-12")]
    if not new_first:
        values.reverse()
    for edit in (True, False):
        result = catalog(values, ["001"], edit=edit)
        assert [v["standard_id"] for v in result["standards"]] == ["001"]
        assert not result.get("suggested_standard_ids")
        if edit:
            assert result["course_evidence"]["pages"] == {}
            assert result["course_evidence"]["updates"] == {}
            assert [v["standard_id"] for v in result["available_standards"]] == ["001"]


def test_guide_differences_stay_manual_even_for_a_single_exact_choice(files):
    files["courses"]["Economics"]["guide"]["held_codes"] = ["E.1.1"]
    values = [row(), row("112", "Earlier wording")]
    for ids in ([], ["112"], ["111"]):
        result = catalog(values, ids)
        evidence = result["course_evidence"]
        assert "E.1.1" in evidence["check_codes"] and evidence["guide_url"].startswith("https://drive.google.com/")
        assert not evidence["pages"] and not evidence["updates"] and not result["suggested_standard_ids"]
        assert [r["standard_id"] for r in result["standards"]] == ids


@pytest.mark.parametrize(("label", "title"), [
    ("United States Government", "U.S. Government"),
    ("United States History", "U.S. History"),
    ("Geography & History of the World", "Geography and History of the World"),
    ("World History & Civilization", "World History and Civilization"),
])
def test_state_course_table_labels_and_pdf_titles_have_the_same_scope(label, title):
    assert evidence.review(label, []) == evidence.review(title, [])
    assert evidence.review(label.lower(), [])["course"] == title
    assert evidence.review("AP " + label, []) is None


def test_verified_registry_dimensions_and_shared_codes():
    src = evidence.registry()
    assert src["state"] == "IN" and src["edition"] == "2026" and src["implementation"] == "2026-27"
    assert len(src["courses"]) == 10 and sum(len(v["wording"]) for v in src["courses"].values()) == 474
    assert all(set(v["pages"]) == set(v["wording"]) == set(v["normalized_words"]) for v in src["courses"].values())
