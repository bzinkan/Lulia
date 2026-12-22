"""Only the printed Arkansas elective identifiers in intact public trees leave the core picker."""
from dataclasses import replace

import pytest

from src.lms_agents.tools import arkansas_ela_scope as ar
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


def _fixture(monkeypatch, grade="9", code="W.2.CW.9", domain="Writing", heading="2."):
    core = f"{grade}.RC.1"
    item = dict(standard_id="core", code=core, description="Explain a claim.", framework_id="one",
                grade_level=grade, subject="ELA", tier="state", state_code="AR", domain="Reading")
    course = dict(item, grade_level="6-8" if grade in "678" else "9-12", domain=domain)
    source = PUBLICATIONS["ar-ela-2023"]
    monkeypatch.setitem(PUBLICATIONS, "ar-ela-2023", replace(
        source, codes={grade: frozenset([core])}, wording={grade: {core: wording_digest(item["description"])}}))
    return [item, dict(course, standard_id="root", code="[0]", description=domain),
            dict(course, standard_id="strand", code=heading, parent_id="root"),
            dict(course, standard_id="entry", code=code, parent_id="strand")]


@pytest.mark.parametrize("grade,code,domain,heading", [
    ("6", "CS.2.SR.10", "Comprehension Strategies", "2."),
    ("8", "ER.1.SR.8", "Engaging the Reader", "1."),
    ("9", "R.1.CW.1", "Reading", "1."), ("10", "SL.3.CW.4", "Speaking & Listening", "Standard 3."),
    ("11", "DE.1.DL.11", "Dramatic Elements", "1."),
    *(("12", f"W.5.{course}.13", "Writing", "5.") for course in ("JI", "JII", "JIII", "JIV")),
])
def test_only_public_course_leaves_separated(monkeypatch, grade, code, domain, heading):
    rows = _fixture(monkeypatch, grade, code, domain, heading)
    rows.append(dict(rows[-1], standard_id="other", description="Different edition."))
    counts = {}
    filtered = ar.core_rows(grade, rows, counts)
    assert filtered[:3] == rows[:3]
    assert all(not r["code"] for r in filtered[3:])
    assert counts["other_course_rows"] == 2
    assert rows[-1]["code"] == code and ar.is_course_code(code)


@pytest.mark.parametrize("change", [
    {"tier": "custom"}, {"uploaded_by": "teacher"}, {"framework_id": "second"},
    {"state_code": "OH"}, {"course_id": "explicit"}, {"subject": "Science"},
    {"parent_id": None}, {"domain": "Drama"}, {"grade_level": "9"}, {"code": "W.2.CW.11"},
])
def test_uncertain_variant_preserves_the_group(monkeypatch, change):
    rows = _fixture(monkeypatch)
    rows.append(dict(rows[-1], standard_id="extra", **change))
    if "code" in change:
        assert ar.core_rows("9", rows)[-1] == rows[-1]
    else:
        assert ar.core_rows("9", rows) == rows


def test_complete_grade_and_verified_ancestry_required(monkeypatch):
    rows = _fixture(monkeypatch)
    assert len(ar._CODES) == 212
    assert ar.core_rows("9", rows[1:]) == rows[1:]
    assert ar.core_rows("10", rows) == rows
    assert ar.core_rows("9", rows + [dict(rows[-1], standard_id="child", parent_id="entry")])[-2] == rows[-1]
    rows[1]["description"] = "Other heading"
    assert ar.core_rows("9", rows) == rows
    rows[1]["description"] = "Writing"
    source = PUBLICATIONS["ar-ela-2023"]
    monkeypatch.setitem(PUBLICATIONS, "ar-ela-2023", replace(
        source, codes={"9": frozenset([rows[0]["code"], rows[-1]["code"]])},
        wording={"9": {r["code"]: wording_digest(r["description"]) for r in (rows[0], rows[-1])}}))
    assert ar.core_rows("9", rows) == rows


def test_new_core_lookups_skip_verified_course_trees_without_changing_saved_choices(monkeypatch):
    from src.lms_agents.tools import curriculum_units, standards_match
    from src.lms_agents.tools.standards_coverage import state_selection
    from src.lms_agents.tools.topic_standards import find_typed

    rows = _fixture(monkeypatch)
    code = rows[-1]["code"]
    original = [dict(r) for r in rows]
    national = dict(rows[-1], tier="national", state_code=None, framework_id="national", standard_id="fallback")

    class Cursor:
        def execute(self, sql, params):
            self.keys = params[2] if " AS short_key" in sql else params[0]

        def fetchall(self):
            return [dict(r, code_key=r["code"], short_key=r["code"]) for r in [*rows, national]
                    if r["code"] in self.keys]

    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    counts = {}
    kept, conflicts, _ = state_selection("AR", "9", "ELA", rows, counts=counts)
    assert [v["code"] for v in kept] == ["9.RC.1"]
    assert not conflicts and counts["other_course_rows"] == 1
    scope = dict(state_code="AR", grade="9", subject="ELA", teacher_id="teacher")
    for lookup in (standards_match.resolve_standard_rows, find_typed):
        assert not lookup(Cursor(), [code], **scope)
        assert not lookup(Cursor(), [code], **dict(scope, grade=None))
        assert not lookup(Cursor(), [code], **dict(scope, subject=None))
        assert lookup(Cursor(), ["9.RC.1"], **scope)["9.RC.1"]["standard_id"] == "core"
    assert rows == original
    rows.append(dict(rows[-1], tier="custom", framework_id="own", standard_id="teacher-choice"))
    assert standards_match.resolve_standard_rows(Cursor(), [code], **scope)[code]["standard_id"] == "teacher-choice"


@pytest.mark.parametrize("state,subject,code", [
    ("AR", "ELA", "ER.1.SR.8"), ("OR", "Science", "6.12"), ("ME", "Science", "a."),
])
def test_search_without_grade_cannot_skip_parent_checks(state, subject, code):
    from src.lms_agents.tools.standards_scope import needs_grade_context

    row = dict(tier="state", state_code=state, subject=subject, code=code)
    assert needs_grade_context(row)
    for change in (dict(uploaded_by="teacher"), dict(tier="custom"), dict(tier="national"),
                   dict(state_code="OH"), dict(course_id="specified")):
        assert not needs_grade_context({**row, **change})
