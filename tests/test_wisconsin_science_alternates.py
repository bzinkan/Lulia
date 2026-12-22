"""Wisconsin's alternate levels must stay distinct in saved and typed requests."""

from copy import deepcopy
from dataclasses import replace
import hashlib
from unittest.mock import Mock, patch

import pytest

from src.lms_agents.tools import curriculum_units, wisconsin_science_scope as wi
from src.lms_agents.tools.standards_coverage import coverage_for, state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_public_outlines import child, row


def _fixture(monkeypatch, code="EE.5-PS1-2"):
    topic, _ = wi._LEVELS[code]
    idea = topic.split(".")[0]
    band = {"5": "1-5", "MS": "6-8", "HS": "9-12"}[code.split("-")[0][3:]]
    domain = {"PS": "Physical", "LS": "Life"}[idea[:-1]]
    root = row("Domain", domain, domain=domain, state_code="WI", grade_level=band,
               framework_name="Wisconsin Learning Standards")
    strand = child(root, idea, "A core idea.")
    heading = child(strand, topic, "A topic.")
    # Exercise the same digest rule without republishing any agency material.
    statements = ["Initial Level: Observe.", "Precursor Level: Compare.", "Target Level: Explain."]
    digest = hashlib.sha256("\n".join(statements).encode()).hexdigest()
    monkeypatch.setitem(wi._LEVELS, code, (topic, digest))
    return [root, strand, heading, *[child(heading, code, text) for text in statements]]


@pytest.mark.parametrize("grade,code", [
    ("1", "EE.5-PS1-2"), ("5", "EE.5-PS1-2"), ("6", "EE.MS-PS1-2"),
    ("8", "EE.MS-PS1-2"), ("9", "EE.HS-LS4-3"), ("12", "EE.HS-LS4-3"),
])
def test_project_only_exact_whole_ladders_in_their_import_band(monkeypatch, grade, code):
    rows = _fixture(monkeypatch, code)
    rows[-1]["description"] = "Target Level:\nExplain."
    rows.reverse()
    original = deepcopy(rows)
    counts = {}
    projected = wi.core_rows(grade, rows, counts)
    assert rows == original
    assert projected[:3] == [dict(r, code="") for r in rows[:3]]
    assert projected[3:] == rows[3:]
    assert counts == {"alternate_ladders": 1, "alternate_ladder_keys": [code]}


@pytest.mark.parametrize("change", [
    dict(description="Target Level: Other."), dict(description="Explain."),
    dict(description="Precursor Level: Compare."), dict(description="Target Level: Explain!"),
    dict(code="EE.5-PS1-3"), dict(code="ee.5-ps1-2"), dict(grade_level="5"),
    dict(domain="Earth and Space"), dict(subject="Health Science"), dict(tier="custom"),
    dict(uploaded_by="teacher"), dict(course_id="saved"), dict(parent_id="unknown"),
    dict(state_code="IA"), dict(framework_id="other"), dict(framework_name="Unknown"),
])
def test_wrong_statement_or_context_is_never_counted(monkeypatch, change):
    rows = _fixture(monkeypatch)
    rows[-1].update(change)
    counts = {}
    assert wi.core_rows("5", rows, counts) == rows
    assert not counts


def test_require_complete_single_parent_and_no_unaccounted_variants(monkeypatch):
    rows = _fixture(monkeypatch)
    extra = child(rows[2], rows[-1]["code"], "Explain.")
    for broken in (rows[1:], rows[:-1], rows + [extra], rows + [rows[-1]],
                   rows + [child(rows[-1], "i", "Detail.")],
                   [dict(rows[0], code="[0]"), *rows[1:]],
                   [rows[0], dict(rows[1], code="PS2"), *rows[2:]],
                   [*rows[:2], dict(rows[2], code="PS1.B"), *rows[3:]]):
        assert wi.core_rows("5", broken) == broken
    assert wi.core_rows("6", rows) == rows
    name = REFERENCE["WI", "5", "Science"]
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], edition="later"))
    assert wi.core_rows("5", rows) == rows


def test_review_counts_and_planning_do_not_promote_a_topic_or_certify_missing_core(monkeypatch):
    rows = _fixture(monkeypatch)
    core = dict(rows[0], standard_id="core", code="SCI.LS1.C.5", description="Existing wording.")
    connection = Mock()
    monkeypatch.setattr(curriculum_units, "get_connection", lambda: connection)
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args: [core, *rows])
    with patch.object(wi, "core_rows", lambda grade, rows, counts: rows):
        previous = curriculum_units.load_state_units("WI", "5", "Science")
    plan = curriculum_units.load_state_units("WI", "5", "Science")
    assert plan["standards"] == previous["standards"]
    assert "core" in {r["standard_id"] for r in plan["standards"]}
    assert "Alternate assessment" in plan["note"] and not plan["is_fallback"]
    check = coverage_for("WI", "5", "Science", plan["standards"], receipts={})
    assert check["status"] == "unverified" and check["publication"]["missing"]
    # A missing level on another key must not be hidden as a side effect.
    incomplete = _fixture(monkeypatch, "EE.5-PS1-3")[:-1]
    counts = {}
    selected, blocked, matches = state_selection("WI", "5", "Science", [*rows, *incomplete], counts=counts)
    assert counts["alternate_ladder_keys"] == ["EE.5-PS1-2"]
    assert blocked == ["EE.5-PS1-3"] and not matches
    assert any(r["code"] == "EE.5-PS1-3" for r in selected)


def test_direct_level_selections_survive_without_an_automatic_default(monkeypatch):
    rows = _fixture(monkeypatch)
    code = rows[-1]["code"]
    for level in rows[-3:]:
        found = curriculum_units.standard_details([code], "WI", "5", "Science", course={"standards": [level]})
        assert found[code]["standard_id"] == level["standard_id"]
    assert not curriculum_units.standard_details([code], "WI", "5", "Science", course={"standards": rows[-3:]})
    cur = Mock()
    options = [*rows[-3:], dict(rows[-1], tier="national", state_code=None, framework_id="n")]
    cur.fetchall.return_value = [dict(r, code_key=code, short_key=code) for r in options]
    for lookup in (resolve_standard_rows, find_typed):
        assert not lookup(cur, [code], state_code="WI", subject="Science", grade="5", teacher_id="owner")
