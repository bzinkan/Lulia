"""Do not confuse grade outline labels or computing strands with science and math objectives."""
from unittest.mock import Mock

from src.lms_agents.tools import curriculum_units, standards_scope
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


def _row(identity, code, topic, **kw):
    return {**dict(standard_id=identity, framework_id="f", state_code="TN", tier="state", subject="Science",
                   grade_level="6", code=code, domain=topic, description=topic), **kw}


def test_nd_technology_needs_strand_code_and_grade():
    item = _row("tech", "11.C.1", "Create: Digital literacy.", state_code="ND", grade_level="11")
    assert standards_scope.excluded_reason(item) == "other_subject_rows"
    for opts in (dict(grade_level="9"), dict(course_id="biology"), dict(state_code="SD"), dict(subject="Computing"),
                 dict(uploaded_by="teacher"), dict(tier="custom"), dict(domain="Create a model"),
                 dict(code="11.RU.1"), dict(code="11.C.1a"), dict(code="11.1.1")):
        assert standards_scope.excluded_reason(dict(item, **opts)) is None
    cursor = Mock()
    cursor.fetchall.return_value = [item, dict(item, standard_id="national", tier="national", state_code=None)]
    assert resolve_standard_rows(cursor, ["11.C.1"], teacher_id="test", state_code="ND", grade="11", subject="Science") == {}


def test_mn_two_hierarchy_levels_are_not_benchmarks(monkeypatch):
    def node(identity, code, topic, parent=None):
        return _row(identity, code, topic, state_code="MN", subject="Math", parent_id=parent, grade_level="2")
    data = "Data Analysis"
    spatial = "Spatial Reasoning"
    group = [node("a", "1", data), node("b", "2", spatial), node("c", "2", data, "a"),
             node("d", "3", spatial, "b"), node("e", "4", spatial, "b"), node("f", "2.1.2.1", data, "c")]
    source = PUBLICATIONS["mn-math-2007"]
    monkeypatch.setitem(source.codes, "2", frozenset({"2.1.2.1"}))
    labels = standards_scope.repeated_labels
    assert labels("MN", "2", "Math", group, group) == {"2"}
    for opts in (dict(framework_id="other"), dict(uploaded_by="teacher"), dict(course_id="local"),
                 dict(grade_level="3"), dict(parent_id="wrong"), dict(code="99.1")):
        modified = [*group[:-1], dict(group[-1], **opts)]
        assert not labels("MN", "2", "Math", modified, modified)
    assert not labels("MN", "2", "Math", group, group[:-1])


def _tn():
    bio = "Biological Change: Unity and Diversity"
    for count in (1, 2, 7):
        domain = "Earth’s Systems" if count == 7 else bio
        yield _row(str(count), "6.LS4", domain)
        for n in range(1, count + 1):
            yield _row(f"{count}/{n}", f"6.LS4.{n}", domain, parent_id=str(count),
                       description=f"Evaluate the evidence for case {count} section {n}.")


def test_tn_projects_only_verified_complete_branch(monkeypatch):
    items = list(_tn())
    source = PUBLICATIONS["tn-science-2022"]
    monkeypatch.setitem(source.wording["6"], "6.LS4.1", wording_digest(items[1]["description"]))
    for rows in (items, items[::-1]):
        chosen, conflicts, _ = state_selection("TN", "6", "Science", rows)
        assert not conflicts
        assert [(r["code"], r["standard_id"]) for r in chosen] == [("6.LS4.1", "1/1")]
        monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: rows)
        cursor = Mock()
        cursor.fetchall.return_value = rows
        result = resolve_standard_rows(cursor, ["6.LS4", "6.LS4.1", "6.LS4.2"], teacher_id="test",
                                       state_code="TN", grade="6", subject="Science")
        assert list(result) == ["6.LS4.1"] and result["6.LS4.1"]["standard_id"] == "1/1"
    for opts in (dict(description="Changed"), dict(parent_id="unknown"), dict(uploaded_by="private"),
                 dict(framework_id="other"), dict(course_id="lab"), dict(grade_level="7"), dict(is_active=False)):
        broken = [items[0], dict(items[1], **opts), *items[2:]]
        assert standards_scope._tennessee_biodiversity(broken) is broken
    for broken in (items[:-1], items + [items[1]]):
        assert standards_scope._tennessee_biodiversity(broken) is broken
