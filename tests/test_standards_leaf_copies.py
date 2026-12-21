"""Two exact printed copies require their complete, matching public hierarchies."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools import curriculum_units
from src.lms_agents.tools.standards_coverage import coverage_for, publication_choice, state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS, wording_digest
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_public_outlines import child, row


_TEXT = "Explain the evidence in the chart."
_WV = "WV", "10", "Math"
_TN = "TN", "11", "Social Studies"
_MN = "MN", "12", "Social Studies"


def _fixture(scope, monkeypatch):
    state, grade, subject = scope

    def root(name, marker="[0]", band="9-12"):
        return row(marker, name, state_code=state, grade_level=band, subject=subject, domain=name[:255])

    if state == "WV":
        code = "M.A2HS.1"

        def course(name, band, marker, text):
            title = root(name, band=band)
            topic = dict(child(title, "[1]", "The Number System"), domain="The Number System")
            cluster = child(topic, marker, "Describe the relationships.")
            return [title, topic, cluster, child(cluster, code, text)]

        rows = course("High School Algebra II", "9-11", "M.A2HS.A", "Earlier meaning.")
        for _ in range(2):
            rows += course("Algebra II – Mathematics III", "10-12", "A2.NS.1", _TEXT)
    elif state == "TN":
        code = "AH.11"
        old, full = root("Earlier history"), root("Ancient History")
        short = root("Regional Interactions: 1000-1500 AD: Students will " + "compare sources. " * 17)
        topic = child(full, "[1]", "Regional Interactions: 1000-1500 CE")
        rows = [old, child(old, code, "Earlier meaning."), short, child(short, code, _TEXT),
                full, topic, child(topic, code, _TEXT)]
    else:
        code = "9.5.23.1"
        rows = []
        for _ in range(2):
            topic = root("Ethnic Studies", "5")
            group = child(topic, code, "Identity: Investigate sources.")
            rows.extend([topic, group, child(group, code, _TEXT)])
    name = REFERENCE[scope]
    original = PUBLICATIONS[name]
    assert code in original.codes[grade]
    index = {**original.wording[grade], code: wording_digest(_TEXT)}
    monkeypatch.setitem(PUBLICATIONS, name, replace(original, wording={**original.wording, grade: index}))
    return rows, code


@pytest.mark.parametrize("scope", [_WV, _TN, _MN])
def test_full_paths_required_for_picker_and_typed_matches(monkeypatch, scope):
    rows, code = _fixture(scope, monkeypatch)
    original = deepcopy(rows)
    copies = [r for r in rows if r["description"] == _TEXT]
    preferred = rows[-1] if scope == _TN else min(copies, key=lambda r: r["standard_id"])
    assert publication_choice(*scope, [r for r in rows if r["code"] == code]) is None
    for order in (rows, rows[::-1]):
        items, conflicts, matches = state_selection(*scope, order)
        assert code not in conflicts and matches == [code]
        assert [r["standard_id"] for r in items if r["code"] == code] == [preferred["standard_id"]]
        review = coverage_for(*scope, items, source_matches=matches)
        assert review["status"] == "unverified"

    class Cursor:
        def execute(self, sql, params):
            self.keys = params[2] if " AS short_key" in sql else params[0]

        def fetchall(self):
            return [dict(r, code_key=code, short_key=code) for r in rows if r["code"] in self.keys]

    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    args = dict(state_code=scope[0], grade=scope[1], subject=scope[2], teacher_id="owner")
    for lookup in (resolve_standard_rows, find_typed):
        assert lookup(Cursor(), [code], **args)[code]["standard_id"] == preferred["standard_id"]
        detached = rows[-1].pop("parent_id")
        assert not lookup(Cursor(), [code], **args)
        rows[-1]["parent_id"] = detached
    assert rows == original
    saved = next(r for r in copies if r != preferred)
    assert curriculum_units.standard_details([code], *scope, course={"standards": [saved]})[code] == saved
    monkeypatch.setitem(SOURCE_HOLDS, REFERENCE[scope], {code})
    assert not state_selection(*scope, rows)[2]


@pytest.mark.parametrize("scope", [_WV, _TN, _MN])
@pytest.mark.parametrize("change", [
    {"tier": "custom"}, {"framework_id": "wrong"}, {"course_id": "another"}, {"subject": "Music"},
    {"uploaded_by": "other"}, {"state_code": "CA"}, {"grade_level": "4"}, {"parent_id": "missing"},
    {"description": "Unrelated topic."}, {"domain": "Another strand"},
])
def test_incomplete_or_conflicting_parent_cannot_resolve_a_tie(monkeypatch, scope, change):
    rows, code = _fixture(scope, monkeypatch)
    rows[-2].update(change)
    assert code not in state_selection(*scope, rows)[2]


@pytest.mark.parametrize("scope", [_WV, _TN, _MN])
def test_reject_unexpected_descendants_changed_files_and_extra_copies(monkeypatch, scope):
    rows, code = _fixture(scope, monkeypatch)
    for addition in (child(rows[-1], code + ".a", "Another subpart."), dict(rows[-1], standard_id="new")):
        assert code not in state_selection(*scope, [*rows, addition])[2]
    name = REFERENCE[scope]
    publication = PUBLICATIONS[name]
    for changed in (replace(publication, edition="future"), replace(publication, sha256="changed")):
        monkeypatch.setitem(PUBLICATIONS, name, changed)
        assert not state_selection(*scope, rows)[2]
