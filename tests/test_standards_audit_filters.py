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


@pytest.mark.parametrize("label", ["K-HS", "K-VocationalTraining", "k–HigherEducation", "k"])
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
