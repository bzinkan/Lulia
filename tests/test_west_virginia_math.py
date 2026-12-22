"""West Virginia grade nine permits a printed wording choice, never a course substitution."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools import curriculum_units
from src.lms_agents.tools.standards_coverage import publication_choice, state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_HOLDS, wording_digest
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_public_outlines import child, row


_NAME = "wv-math-2024"
_SCOPE = ("WV", "9", "Math")


def _fixture(monkeypatch, course="A1HS"):
    title, legacy, cluster = {
        "A1HS": ("Algebra I", "Algebra I", "A1.EE.1"),
        "A2HS": ("Algebra II – Mathematics III", "High School Algebra II", "A2.SP.4"),
        "GHS": ("Geometry", "High School Geometry", "G.SP.1"),
    }[course]
    code = f"M.{course}.1"

    def tree(grade, name, marker, text):
        root = row("[0]", name, domain=name, state_code="WV", subject="Math", grade_level=grade)
        strand = dict(child(root, "[1]", "Topic"), domain="Topic")
        group = child(strand, marker, "Tasks.")
        return [root, strand, group, child(group, code, text)]

    rows = tree("9-11", legacy, f"M.{course}.A", "Older version.")
    rows += tree("9", title, cluster, "Describe the pattern.")
    source = PUBLICATIONS[_NAME]
    index = {**source.wording["9"], code: wording_digest(rows[-1]["description"])}
    monkeypatch.setitem(PUBLICATIONS, _NAME, replace(source, wording={**source.wording, "9": index}))
    return rows


@pytest.mark.parametrize("course", ["A1HS", "A2HS", "GHS"])
def test_same_printed_course_in_either_order(monkeypatch, course):
    rows = _fixture(monkeypatch, course)
    original = deepcopy(rows)
    code = rows[-1]["code"]
    for order in (rows, rows[::-1]):
        kept, unresolved, matches = state_selection(*_SCOPE, order)
        assert not unresolved and matches == [code]
        assert [r["standard_id"] for r in kept if r["code"] == code] == [rows[-1]["standard_id"]]
    assert rows == original
    # The teacher's precise older selection remains authoritative.
    saved = curriculum_units.standard_details([code], *_SCOPE, course={"standards": [rows[3]]})
    assert saved[code] == rows[3]


@pytest.mark.parametrize("change", [
    {"code": "M.A2HS.1"}, {"code": "m.a1hs.1"}, {"code": "M.A1HS.1 "}, {"subject": "Science"},
    {"grade_level": "9-12"}, {"tier": "national"}, {"tier": "custom"}, {"uploaded_by": "owner"},
    {"course_id": "picked"}, {"framework_id": "other"}, {"state_code": "VA"}, {"description": ""},
    {"description": "Describe the pattern."},
])
def test_weak_or_competing_evidence_cannot_select_a_version(monkeypatch, change):
    rows = _fixture(monkeypatch)
    assert not publication_choice(*_SCOPE, [dict(rows[3], **change), rows[-1]])


def test_only_unique_grade_nine_match_in_pinned_edition(monkeypatch):
    rows = _fixture(monkeypatch)
    current, old = rows[-1], rows[3]
    pair = [old, current]
    assert publication_choice(*_SCOPE, pair) == current
    assert not publication_choice(*_SCOPE, [*pair, dict(old, standard_id="second")])
    assert not publication_choice(*_SCOPE, [old, dict(current, description="Describe the pattern!")])
    assert not publication_choice(*_SCOPE, [dict(current, grade_level="9-11"), dict(old, grade_level="9")])
    for grade in ("10", "11", "12", None):
        assert not publication_choice("WV", grade, "Math", pair)
    source = PUBLICATIONS[_NAME]
    for change in (dict(sha256="later"), dict(edition="later"), dict(codes={})):
        monkeypatch.setitem(PUBLICATIONS, _NAME, replace(source, **change))
        assert not publication_choice(*_SCOPE, pair)
    monkeypatch.setitem(PUBLICATIONS, _NAME, source)
    monkeypatch.setitem(SOURCE_HOLDS, _NAME, {current["code"]})
    assert not publication_choice(*_SCOPE, pair)


@pytest.mark.parametrize("index,change", [
    (0, {"domain": None}), (0, {"description": "Geometry"}), (4, {"description": "Geometry", "domain": "Geometry"}),
    (5, {"tier": "custom"}), (1, {"grade_level": "10-12"}), (2, {"code": "M.A2HS.A"}),
    (3, {"parent_id": None}), (6, {"code": "G.SP.2"}), (7, {"course_id": "chosen"}),
])
def test_require_both_complete_matching_course_trees(monkeypatch, index, change):
    rows = _fixture(monkeypatch)
    rows[index].update(change)
    _, conflicts, matches = state_selection(*_SCOPE, rows)
    assert conflicts == ["M.A1HS.1"] and not matches


def test_typed_lookup_checks_whole_tree_and_never_borrows_another_level(monkeypatch):
    rows = _fixture(monkeypatch)
    code = rows[-1]["code"]
    candidates = [rows[3], rows[-1], dict(rows[3], standard_id="n", tier="national", state_code=None)]

    class Cursor:
        def execute(self, sql, params):
            self.keys = params[2] if " AS short_key" in sql else params[0]

        def fetchall(self):
            return [dict(r, code_key=code, short_key=code) for r in candidates if r["code"] in self.keys]

    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    scope = dict(state_code="WV", grade="9", subject="Math", teacher_id="owner")
    for lookup in (resolve_standard_rows, find_typed):
        assert lookup(Cursor(), [code], **scope)[code]["standard_id"] == rows[-1]["standard_id"]
        for index in (3, 7):
            rows.append(child(rows[index], code + ".a", "Retain this detail."))
            assert not lookup(Cursor(), [code], **scope)
            assert state_selection(*_SCOPE, rows)[1] == [code]
            rows.pop()
        candidates.append(dict(rows[3], standard_id="own", framework_id="personal", tier="custom"))
        assert lookup(Cursor(), [code], **scope)[code]["standard_id"] == "own"
        candidates.pop()
