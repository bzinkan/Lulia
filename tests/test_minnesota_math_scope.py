"""Fictional imports that follow the public Minnesota benchmark hierarchy."""
from copy import deepcopy

import pytest

from src.lms_agents.tools import curriculum_units, standards_match
from src.lms_agents.tools.minnesota_math_scope import benchmark_parents
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, source_disagreement, wording_digest
from src.lms_agents.tools.topic_standards import find_typed


def _tree(parent="1.1.2", size=3, domain="Number & Operation"):
    root = dict(standard_id="root", code="[0]", description=domain, domain=domain, tier="state",
                framework_id="one", grade_level=parent[0], subject="Math", state_code="MN")
    group = dict(root, standard_id="group", parent_id="root", code=parent, description="Use different models.")
    return [root, group, *(dict(group, standard_id=str(i), code=f"{parent}.{i}",
                                parent_id="group", description=f"Use model {i}.") for i in range(1, size + 1))]


@pytest.mark.parametrize("args", [("K.1.2", 2), ("1.1.2", 3), ("8.2.4", 9, "Algebra")])
def test_printed_benchmarks_retain_ids_without_changing_manual_choices(args):
    rows = _tree(*args)
    original = deepcopy(rows)
    assert benchmark_parents(rows) == {"group"}
    kept, conflicts, matches = state_selection("MN", args[0][0], "Math", rows[::-1])
    assert not conflicts and not matches
    assert {r["code"]: r["standard_id"] for r in kept} == {r["code"]: r["standard_id"] for r in rows[2:]}
    manual = curriculum_units.clean_standards(rows, "Math", include_parts=True)
    assert {r["code"] for r in manual} == {r["code"] for r in rows[1:]}
    assert rows == original


@pytest.mark.parametrize("change", [
    dict(tier="custom"), dict(tier="national"), dict(state_code="WI"), dict(subject="ELA"),
    dict(grade_level="2"), dict(grade_level="K-2"), dict(course_id="class"), dict(uploaded_by="owner"),
    dict(teacher_id="private"), dict(framework_id="other"), dict(is_active=False), dict(standard_id="group"), dict(parent_id="root"),
    dict(code="1.1.2.2"), dict(domain="Algebra"), dict(description=" "), dict(description="Complexity A"),
])
def test_mixed_or_incomplete_group_cannot_replace_the_parent(change):
    rows = _tree()
    rows[-1].update(change)
    assert not benchmark_parents(rows)


def test_only_complete_groups_at_the_reviewed_grade_and_edition(monkeypatch):
    rows = _tree()
    assert not benchmark_parents(rows[:-1])
    assert not benchmark_parents(rows[1:])
    for extra in (dict(rows[-1], code="1.1.2.4"), dict(rows[-1], parent_id="1"), rows[1]):
        assert not benchmark_parents([*rows, dict(extra, standard_id="extra")])
    for grade in ("9", "9-11"):
        assert not benchmark_parents([dict(r, grade_level=grade) for r in _tree("9.2.1", 9, "Algebra")])
    assert not benchmark_parents([dict(r, course_id="saved") for r in rows])
    monkeypatch.delitem(REFERENCE, ("MN", "1", "Math"))
    assert not benchmark_parents(rows)


class _Cursor:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params):
        self.keys = params[2] if " AS short_key" in sql else params[0]

    def fetchall(self):
        return [dict(r, code_key=r["code"], short_key=r["code"]) for r in self.rows if r["code"] in self.keys]


def test_edition_choice_requires_one_exact_match_and_leaves_saved_ids_alone(monkeypatch):
    rows = _tree()
    parent, current = rows[1:3]
    code = current["code"]
    other = dict(current, standard_id="other", parent_id=None, description="Different objective.")
    rows.insert(0, other)
    scope = dict(state_code="MN", grade="1", subject="Math", teacher_id="owner")
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    assert state_selection("MN", "1", "Math", rows)[1:] == ([code], [])
    assert not find_typed(_Cursor(rows), [code], **scope)
    monkeypatch.setitem(PUBLICATIONS["mn-math-2007"].wording["1"], code, wording_digest(current["description"]))
    assert state_selection("MN", "1", "Math", rows)[1:] == ([], [code])
    for lookup in (standards_match.resolve_standard_rows, find_typed):
        found = lookup(_Cursor(rows), [code, parent["code"]], **scope)
        assert found[code]["standard_id"] == "1"
        assert found[parent["code"]]["standard_id"] == "group"
        mine = dict(other, standard_id="mine", framework_id="private", tier="custom")
        assert lookup(_Cursor([*rows, mine]), [code], **scope)[code]["standard_id"] == "mine"
    saved = curriculum_units.standard_details([code], "MN", "1", "Math", course={"standards": [other]})
    assert saved[code]["standard_id"] == "other"
    rows.pop()
    assert not find_typed(_Cursor(rows), [code], **scope)


def test_grade_eight_source_hold_survives_projection_and_blocks_national_fallback(monkeypatch):
    rows = _tree("8.2.4", 9, "Algebra")
    code = "8.2.4.7"
    held = next(r for r in rows if r["code"] == code)
    monkeypatch.setitem(PUBLICATIONS["mn-math-2007"].wording["8"], code, wording_digest(held["description"]))
    kept, _, _ = state_selection("MN", "8", "Math", rows)
    assert source_disagreement(next(r for r in kept if r["code"] == code))
    rows.append(dict(held, standard_id="other", parent_id=None, description="Other text."))
    assert state_selection("MN", "8", "Math", rows)[1:] == ([code], [])
    national = dict(held, tier="national", state_code=None, framework_id="national", standard_id="fallback")
    assert not find_typed(_Cursor([*rows, national]), [code], state_code="MN", grade="8",
                          subject="Math", teacher_id="owner")
