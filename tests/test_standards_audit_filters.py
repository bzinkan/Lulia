"""An offline availability audit must not claim more than the classroom picker can show."""

import pytest

from scripts import audit_standards as audit


def _row(**changes):
    return {
        "tier": "state", "state_code": "AL", "subject": "Science", "grade_level": "3",
        "framework_id": "edition", "framework_name": "Fixture", "standard_id": "s1", "code": "3.C.1",
        "description": "Use a ruler.", "embedded": True,
        **changes,
    }


def _cell(report):
    return next(row for row in report["cells"] if row["key"] == "AL/3/Science")


def test_teacher_checks_follow_display_codes_and_never_apply_state_rules_to_other_sources():
    from src.lms_agents.tools.standards_coverage import classroom_coverage

    row = _row(code="4.oa.1", state_code="OH", subject="Math", grade_level="4")
    extra = dict(row, code="X.4.1", standard_id="s2")
    alias = dict(row, code="CCSS.Math.Content.4.OA.1")
    reviewed = classroom_coverage("OH", "4", "Math", [row, extra])
    assert reviewed["code_checks"] == {"4.oa.1": "wording", "X.4.1": "other"}
    conflict = classroom_coverage("OH", "4", "Math", [alias, extra], conflicts=["4.OA.1"])
    assert conflict["code_checks"] == {alias["code"]: "conflict", "X.4.1": "other"}
    assert "code_checks" not in classroom_coverage("OH", "4", "Math", [row], course="Course")
    for tier in ("national", "custom"):
        assert "code_checks" not in classroom_coverage("OH", "4", "Math", [dict(row, tier=tier)])


def test_only_one_exact_public_wording_can_resolve_a_duplicate(monkeypatch):
    from dataclasses import replace
    from src.lms_agents.tools.standards_coverage import publication_choice
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest

    src = PUBLICATIONS["oh-math-2017"]
    one = _row(state_code="OH", grade_level="4", subject="Math", code="4.OA.1", description="Compare 2.5.")
    two = dict(one, standard_id="s2", description="Compare 25.")
    monkeypatch.setitem(PUBLICATIONS, "oh-math-2017",
                        replace(src, wording={"4": {one["code"]: wording_digest(one["description"])}}))
    def choose(*rows):
        return publication_choice("OH", "4", "Math", rows)
    assert choose(two, one) == choose(one, two) == one
    assert choose(two, one, dict(one, standard_id="duplicate")) is None
    for changes in ({"state_code": "IL"}, {"grade_level": "4-5"}, {"code": "CCSS.Math.Content.4.OA.1"},
                    {"subject": "Science"}, {"tier": "custom"}, {"framework_id": "another"},
                    {"uploaded_by": "owner"}, {"description": "Compare 2.5!"}):
        assert choose(two, dict(one, **changes)) is None
    report = audit.inventory([two, one], {})
    cell = next(c for c in report["cells"] if c["key"] == "OH/4/Math")
    assert cell["status"] == "unverified" and cell["source_matches"] == ["4.OA.1"]
    assert cell["publication"]["matching_wording"] == 1


def test_fixture_activation_is_independent_of_the_review_receipt(monkeypatch):
    # Isolate the human review rule from new publications added to the index.
    monkeypatch.delitem(audit.REFERENCE, ("AL", "3", "Science"), raising=False)
    record = dict(source_url="https://agency.example.org/science", edition="2025",
                  reviewed_at="2025-02-15", reviewer="Fixture")
    receipts = {"AL/3/Science": record}
    record["digest"] = audit._analyze("AL", "3", "Science", [_row()], receipts)["digest"]
    # catalog_rows scopes active and candidate queries in SQL, omitting the flag in either case.
    assert _cell(audit.inventory([_row()], receipts))["status"] == "verified"
    assert _cell(audit.inventory([_row(is_active=True)], receipts))["status"] == "verified"
    for flag in (False, None, "false"):
        assert _cell(audit.inventory([_row(is_active=flag)], receipts))["status"] == "unavailable"


def test_inactive_rows_do_not_mask_fallback_or_create_conflicts():
    national = _row(tier="national", state_code=None, framework_id="national")
    old = _row(is_active=False, framework_id="old")
    assert _cell(audit.inventory([national, old], {}))["status"] == "national_fallback"
    assert _cell(audit.inventory([{**national, "is_active": False}, old], {}))["catalog"] == "unavailable"
    active = _cell(audit.inventory([old, _row(is_active=True)], {}))
    assert active["status"] == "unverified" and active["raw"] == 1


@pytest.mark.parametrize("label", ["K-HS", "K-VocationalTraining", "k–HigherEducation", "k",
                                   "1-K", "1-Pre-K", "1—K", "5-Arbitrary", "8-9-10", "12-13", "8-6"])
def test_unrecognized_kindergarten_labels_stay_in_the_review_queue(label):
    report = audit.inventory([_row(grade_level=label)], {})
    assert report["summary"] == {"unavailable": 2652}
    assert report["other_subjects_or_course_labels"] == [
        {"state": "AL", "subject": "Science", "grade_labels": {label: 1}}
    ]


@pytest.mark.parametrize(("label", "grades"), [
    (" K ", ["K"]), ("k–2", ["K", "1", "2"]), ("K—1", ["K", "1"]),
    ("9-VocationalTraining", ["9", "10", "11", "12"]), ("HS", ["9", "10", "11", "12"]),
])
def test_recognized_classroom_labels_still_match(label, grades):
    report = audit.inventory([_row(grade_level=label)], {})
    assert report["other_subjects_or_course_labels"] == []
    assert [r["grade"] for r in report["cells"] if r["count"]] == grades


def test_grade_filters_agree_in_the_database_and_the_classroom():
    from contextlib import closing
    from src.lms_agents.tools.curriculum_units import grade_fits
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.grade_levels import grade_overlap_named, grade_overlap_sql, secondary_sql

    labels = ["1-K", "1-Pre-K", "K-Pre-K", "10-K", "11-Pre-K", "12-14", "1-3-extra",
              "99999999999999-99999999999999", "1-999999999999999", "1-2", "K-2", "K", "1",
              "6-8", "8-11", "9-12", "10", "10-11", "11-12", "11", "12", "HS", "High School (9-12)",
              "9-VocationalTraining", "10-HigherEducation", "11-Undergraduate-LowerDivision"]
    with closing(get_connection()) as db, db.cursor() as cur:
        for grade in audit.GRADES:
            expected = {label for label in labels if grade in audit._catalog_grades(label)}
            assert {label for label in labels if grade_fits(label, grade)} == expected
            sql, params = grade_overlap_sql("label", grade)
            cur.execute(f"SELECT label FROM unnest(%s::text[]) t(label) WHERE {sql}", [labels, *params])
            assert {r[0] for r in cur.fetchall()} == expected
            sql, named = grade_overlap_named("label", grade, key="requested")
            cur.execute(f"SELECT label FROM unnest(%(labels)s::text[]) t(label) WHERE {sql}", dict(named, labels=labels))
            assert {r[0] for r in cur.fetchall()} == expected
        sql, params = grade_overlap_sql("label", "9")
        cur.execute(f"SELECT label FROM unnest(%s::text[]) t(label) WHERE {sql} OR {secondary_sql('label')}",
                    [labels, *params])
        assert {r[0] for r in cur.fetchall()} == {
            label for label in labels if set(audit._catalog_grades(label)) & {"9", "10", "11", "12"}
        }
