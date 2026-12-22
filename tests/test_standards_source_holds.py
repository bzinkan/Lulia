"""Agency disagreements are visible for review and unavailable for automatic planning."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units as units
from src.lms_agents.tools.standards_coverage import classroom_coverage
from src.lms_agents.tools.standards_match import match_topic, rank_topic_candidates, resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_DISAGREEMENTS, SOURCE_REVIEW


def _row(code="3.3.5.D", **overrides):
    return dict({"standard_id": "one", "framework_id": "public", "tier": "state", "state_code": "PA",
                 "framework_name": "State science", "subject": "Science", "grade_level": "5", "code": code,
                 "description": "Observe the stars.", "parent_id": None, "domain": "Earth", "hits": 1}, **overrides)


def _cursor(*rows):
    cursor = Mock()
    cursor.fetchall.return_value = list(rows)
    return cursor


def _lookup(cursor, code="3.3.5.D", **overrides):
    scope = dict(teacher_id="teacher", state_code="PA", grade="5", subject="Science")
    blocked = set()
    found = resolve_standard_rows(cursor, [code], disputed=blocked, **{**scope, **overrides})
    return found, blocked


@pytest.mark.parametrize("code", sorted(SOURCE_DISAGREEMENTS["pa-science-2022"]))
def test_single_local_entry_requires_review_even_without_a_local_conflict(monkeypatch, code):
    pub = PUBLICATIONS["pa-science-2022"]
    grade = next(g for g in pub.codes if code in pub.codes[g])
    scope = "PA", grade, "Science"
    held = _row(code, grade_level=grade)
    db = _cursor(held)
    db.cursor.return_value = db
    monkeypatch.setattr(units, "get_connection", lambda: db)
    plan = units.load_state_units(*scope)
    assert not plan["standards"] and not plan["units"] and not plan["is_fallback"]
    assert not plan["full_year_available"] and "Curriculum" in plan["note"]
    assert plan["conflicting_codes"] == [code]
    assert db.execute.call_count == 1
    review = units.load_state_units(*scope, for_review=True)
    assert not review["conflicting_codes"]
    assert classroom_coverage(*scope, review["standards"])["code_checks"] == {code: "sources"}
    assert _lookup(db, code, grade=grade) == ({}, {code})


@pytest.mark.parametrize("edition,code", [
    (edition, code) for edition in ("ks-math-2025", "ia-math-2024")
    for code in sorted(SOURCE_REVIEW[edition])
])
def test_math_review_codes_remain_visible_but_cannot_drive_automatic_work(monkeypatch, edition, code):
    pub = PUBLICATIONS[edition]
    grade = code[0]
    scope = pub.state, grade, "Math"
    assert code in pub.codes[grade]
    held = _row(code, grade_level=grade, state_code=pub.state, subject="Math", framework_name="State math")
    db = _cursor(held)
    db.cursor.return_value = db
    monkeypatch.setattr(units, "get_connection", lambda: db)
    plan = units.load_state_units(*scope)
    assert not plan["standards"] and not plan["units"] and not plan["is_fallback"]
    shelf = units.load_state_units(*scope, for_review=True)
    details = classroom_coverage(*scope, shelf["standards"])
    assert details["code_checks"] == {code: "review"}
    assert code in details["publication"]["source_review"]
    assert "source_disagreements" not in details["publication"]
    assert _lookup(db, code, grade=grade, state_code=pub.state, subject="Math") == ({}, {code})
    own = dict(held, tier="custom", state_code=None)
    assert _lookup(_cursor(own), code, grade=grade, state_code=pub.state, subject="Math") == ({code: own}, set())


def test_hold_precedes_identical_copies_and_never_substitutes_national_or_another_grade():
    row = _row()
    rows = [row, dict(row, standard_id="two"), dict(row, tier="national", state_code=None)]
    assert _lookup(_cursor(*rows)) == ({}, {row["code"]})
    assert _lookup(_cursor(row), grade="6", allow_other_grade=True) == ({}, {row["code"]})
    assert _lookup(_cursor(row), grade=None) == ({}, {row["code"]})
    assert _lookup(_cursor(row), subject=None) == ({}, {row["code"]})


def test_unscoped_and_fallback_topic_search_never_offer_disputed_public_wording():
    row = _row()
    assert not rank_topic_candidates(_cursor(row), "stars")[1]
    result = match_topic(_cursor(row), "stars", subject="Science", grade="5", state_code="PA", use_haiku=False)
    assert not result["matches"]


def test_hold_only_applies_to_the_public_code_and_subject_in_this_state():
    code = "3.3.5.D"
    own = _row(tier="custom", standard_id="own", state_code=None)
    assert _lookup(_cursor(_row(), own)) == ({code: own}, set())
    for row in [_row(state_code="ME"), _row(subject="Math"), _row("3.3.5.A")]:
        assert _lookup(_cursor(row), row["code"], state_code=row["state_code"], subject=row["subject"]) == (
            {row["code"]: row}, set())
    chosen = _row()
    details = units.standard_details([code], "PA", "5", "Science", course={"standards": [chosen]})
    assert details[code]["standard_id"] == chosen["standard_id"]


def test_mixed_list_keeps_unaffected_codes_and_local_review_labels(monkeypatch):
    held = _row()
    allowed = _row("3.3.5.A", standard_id="two", description="Draw a diagram.")
    other = _row("3.1.5.A", standard_id="three", description="Collect information.")
    db = _cursor(held, allowed, other, dict(other, standard_id="four", description="Different wording."))
    db.cursor.return_value = db
    monkeypatch.setattr(units, "get_connection", lambda: db)
    scope = "PA", "5", "Science"
    plan = units.load_state_units(*scope)
    assert [item["code"] for item in plan["standards"]] == ["3.3.5.A"]
    assert plan["conflicting_codes"] == ["3.1.5.A", "3.3.5.D"]
    shelf = units.load_state_units(*scope, for_review=True)
    review = classroom_coverage(*scope, shelf["standards"], conflicts=shelf["conflicting_codes"])
    assert review["code_checks"]["3.3.5.D"] == "sources"
    assert review["code_checks"]["3.1.5.A"] == "conflict"


def test_high_school_course_starters_do_not_preselect_disputed_public_codes():
    from src.lms_agents.tools.course_standards import _suggested_ids

    held = _row("3.4.9-12.G", strand="Earth", grade_level="9-12")
    available = [held, dict(held, standard_id="two", code="3.4.9-12.A")]
    assert _suggested_ids("Earth", "Science", "PA", available, available) == ["two"]
