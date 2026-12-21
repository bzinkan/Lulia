"""Grade-, owner- and parent-scoped checks using only fictional local standards."""
from copy import deepcopy

import pytest

from src.lms_agents.tools import curriculum_units, standards_match
from src.lms_agents.tools.new_jersey_math_scope import (
    cluster_lookup, is_projected_data_literacy, project_clusters, requires_context,
)
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_scope import prepare_state_rows
from src.lms_agents.tools.standards_sources import REFERENCE
from src.lms_agents.tools.topic_standards import find_typed


def _tree(strand="DL"):
    domain = "Data Literacy" if strand == "DL" else "Measurement"
    root = dict(standard_id="root", code=f"K.{strand}", tier="state", framework_id="one",
                state_code="NJ", domain=domain, description=domain, grade_level="K", subject="Math")
    cluster = dict(root, standard_id="list", parent_id="root", code=root["code"] + ".A",
                   description="Practice grouping objects.")
    first = dict(cluster, standard_id="first", parent_id="list", code=cluster["code"] + ".1",
                 description="Sort the blue and red counters.")
    if strand == "DL":
        return [root, cluster, first]
    return [root, cluster, first, dict(first, code="K.M.A.2", standard_id="second", description="Compare sizes.")]


@pytest.mark.parametrize("strand", ["DL", "M"])
def test_domain_cluster_and_numbered_siblings_keep_original_ids(strand):
    raw = _tree(strand)
    snapshot = deepcopy(raw)
    for rows in (raw, raw[::-1]):
        keep, issues, matches = state_selection("NJ", "K", "Math", rows)
        assert not issues and not matches
        assert {r["code"]: r["standard_id"] for r in keep} == {r["code"]: r["standard_id"] for r in raw[2:]}
    assert raw == snapshot


@pytest.mark.parametrize("change", [
    dict(grade_level="1"), dict(grade_level="K-2"), dict(framework_id="other"),
    dict(tier="custom"), dict(tier="national"), dict(uploaded_by="teacher"), dict(course_id="course"),
    dict(state_code="OH"), dict(domain="Reading Literacy"), dict(subject="ELA"),
    dict(code="K.DL.A.2"), dict(standard_id="list"), dict(parent_id="unknown"),
    dict(description=""), dict(description="Learning progression A"),
])
def test_mixed_or_incomplete_branches_have_no_exception(change):
    rows = _tree()
    rows[-1].update(change)
    assert project_clusters("K", rows) == rows


def test_no_number_inference_or_blanket_literacy_exemption(monkeypatch):
    branch = _tree("M")
    assert project_clusters("K", branch[:-1]) == branch[:-1]
    branch[3]["code"] = "K.M.A.1"
    assert project_clusters("K", branch) == branch
    rows = _tree()
    assert not is_projected_data_literacy(dict(rows[2], _nj_math=True))
    assert not curriculum_units.clean_standards(rows, "Math")
    assert is_projected_data_literacy(prepare_state_rows("NJ", "K", "Math", rows)[2])
    monkeypatch.delitem(REFERENCE, ("NJ", "K", "Math"))
    assert not cluster_lookup("K", "K.DL.A")
    assert project_clusters("K", rows) == rows


def test_lookup_guard_only_applies_to_new_state_matches():
    _, heading, objective = _tree()
    assert cluster_lookup("K", "CCSS.Math.Content.K.CC.A")
    assert cluster_lookup("K", "K.M.A.1")
    assert requires_context(heading) and requires_context(objective)
    assert not requires_context(dict(heading, tier="custom"))
    assert not requires_context(dict(heading, state_code="RI"))
    assert not cluster_lookup("K", "K.CC.A.1")
    assert not cluster_lookup("6", "K.CC.A")
    # Prior explicit selections are not re-resolved against the projected catalog.
    found = curriculum_units.standard_details(
        [heading["code"]], "NJ", "K", "Math", course={"standards": [heading]},
    )
    assert found[heading["code"]]["standard_id"] == heading["standard_id"]


def test_typed_lookup_needs_complete_grade_evidence_and_keeps_conflicts(monkeypatch):
    rows = _tree()
    current = rows[-1]
    code = current["code"]
    national = dict(current, tier="national", state_code=None, framework_id="national",
                    standard_id="fallback", description="National text.")

    class Cursor:
        def execute(self, sql, params):
            self.keys = params[2] if " AS short_key" in sql else params[0]

        def fetchall(self):
            return [dict(r, code_key=r["code"], short_key=r["code"]) for r in [*rows, national]
                    if r["code"] in self.keys]

    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *_: rows)
    scope = dict(state_code="NJ", grade="K", subject="Math", teacher_id="teacher")
    for lookup in (standards_match.resolve_standard_rows, find_typed):
        assert lookup(Cursor(), [code], **scope)[code]["standard_id"] == "first"
        assert not lookup(Cursor(), ["K.DL.A"], **scope)
        assert not lookup(Cursor(), [code], **dict(scope, grade=None))
        assert not lookup(Cursor(), [code], **dict(scope, subject=None))
    assert not find_typed(Cursor(), [code], **dict(scope, grade="1"))
    rows.append(dict(current, standard_id="other", description="Competing expectation."))
    for lookup in (standards_match.resolve_standard_rows, find_typed):
        assert not lookup(Cursor(), [code], **scope)
    rows.append(dict(current, tier="custom", framework_id="mine", standard_id="mine", description="Teacher choice."))
    assert standards_match.resolve_standard_rows(Cursor(), [code], **scope)[code]["standard_id"] == "mine"


def test_keyword_search_with_no_grade_cannot_dispatch_cluster_or_child():
    class Cursor:
        def execute(self, sql, params):
            pass

        def fetchall(self):
            return [dict(row, hits=1) for row in _tree()]

    _, candidates = standards_match.rank_topic_candidates(
        Cursor(), "counters", state_code="NJ", grade=None, subject="Math", teacher_id="teacher",
    )
    assert not candidates


def test_malformed_legacy_numbers_are_not_renumbered():
    root, cluster, item, second = _tree("M")
    malformed = dict(second, code="K.M.A2")
    raw = [root, cluster, item, malformed]
    assert project_clusters("K", raw) == raw
    assert all(r["code"] != "K.M.A.2" for r in state_selection("NJ", "K", "Math", raw)[0])
