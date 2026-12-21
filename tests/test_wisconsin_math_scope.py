"""Wisconsin's legacy grade folders. All descriptions and identities here are synthetic."""

from copy import deepcopy
import hashlib
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import wisconsin_math_scope as wi
from src.lms_agents.tools.curriculum_units import clean_standards
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_HOLDS, wording_digest


def _row(key, code, parent=None, text=None, grade="6", domain="The Number System"):
    return dict(standard_id=key, code=code, parent_id=parent, description=text or f"Description for {key}.",
                framework_id="public", grade_level=grade, subject="Math", domain=domain, state_code="WI",
                tier="state", framework_name="Wisconsin Learning Standards")


@pytest.fixture
def sixth(monkeypatch):
    rows = [
        _row("root", "[0]", text="The Number System"),
        _row("a", "M.6.NS.A", "root"), _row("one", "M.6.NS.A.1", "a"),
        _row("b", "M.6.NS.B", "root"), _row("two", "M.6.NS.B.2", "a"),
        _row("three", "M.6.NS.B.3", "b"), _row("four", "M.6.NS.B.4", "b"),
    ]
    # Pin synthetic labels instead of shipping any publication text.
    archived = "\n".join(r["description"] for r in rows[1:]).encode()
    monkeypatch.setattr(wi, "_NUMBER_SYSTEM", hashlib.sha256(archived).hexdigest())
    monkeypatch.setitem(PUBLICATIONS["wi-math-2021"].wording["6"], "M.6.NS.B.2", wording_digest(rows[4]["description"]))
    return rows


def test_sibling_repair_restores_only_a1_and_preserves_ids(sixth):
    sixth.extend([_row("alt", "6.NS", text="The Number System"),
                  _row("alta", "M.6.NS.A", "alt"), _row("ee", "M.EE.6.NS.1", "alta")])
    saved = deepcopy(sixth)
    counts = {}
    before = clean_standards(sixth, "Math")
    selected, conflicts, choices = state_selection("WI", "6", "Math", sixth, counts=counts)
    assert not conflicts and not choices and counts == {"wisconsin_math_parent_links": 1}
    assert [r for r in selected if r["standard_id"] != "one"] == before
    assert {r["standard_id"] for r in selected} == {"one", "two", "three", "four", "ee"}
    assert not ({"M.6.NS.A", "M.6.NS.B"} & {r["code"] for r in selected})
    assert sixth == saved
    repaired = wi.core_rows("6", list(reversed(sixth)))
    assert [r for r in repaired if r not in saved] == [dict(saved[4], parent_id="b")]
    assert wi.core_rows("6", repaired) is repaired


@pytest.mark.parametrize("edit", [
    {"uploaded_by": "teacher"}, {"tier": "custom"}, {"course_id": "chosen"}, {"framework_id": "other"},
    {"framework_name": "District"}, {"state_code": "IL"}, {"grade_level": "7"}, {"subject": "Science"},
    {"domain": "Ratios"}, {"parent_id": "other"}, {"code": "M.6.NS.B.02"}, {"description": "Changed."},
    {"standard_id": "one"},
])
def test_scope_and_literal_identifier_required(sixth, edit):
    sixth[4].update(edit)
    assert wi.core_rows("6", sixth) is sixth


def test_incomplete_duplicated_or_changed_siblings_stay_as_imported(sixth, monkeypatch):
    for rows in (sixth[:-1], sixth + [dict(sixth[-1], standard_id="other")],
                 sixth + [_row("extra", "M.6.NS.A.5", "a")],
                 sixth + [_row("sub", "part", "two")],
                 [*sixth[:-1], dict(sixth[-1], description="Other edition.")]):
        assert wi.core_rows("6", rows) is rows
    assert wi.core_rows("7", sixth) is sixth
    monkeypatch.setitem(SOURCE_HOLDS, "wi-math-2021", frozenset({"M.6.NS.B.2"}))
    assert wi.core_rows("6", sixth) is sixth


def _seventh():
    rows = []
    for domain, strand, clusters in [
        ("The Expressions and Equations", "EE", [("B", "3", "4")]),
        ("Statistics and Probability", "SP", [("B", "4", "3"), ("C", "8", "567")]),
    ]:
        def item(key, code, parent=None, text=None):
            return _row(key, code, parent, text, grade="7", domain=domain)

        rows.append(item(strand, "7." + strand, text=domain))
        for letter, slot, goals in clusters:
            cluster = f"{strand}.{letter}"
            rows.append(item(cluster, "M.7." + cluster, strand))
            suffix = " See M.EE.SP.ID.4." if slot == "4" else ""
            rows.append(item(slot, slot, cluster, "Not applicable." + suffix))
            for goal in goals:
                rows.append(item(cluster + goal, f"M.EE.7.{strand}.{goal}", cluster))
    return rows


def test_only_proven_placeholder_leaves_are_omitted_from_new_choices():
    rows = _seventh()
    saved = deepcopy(rows)
    counts = {}
    selected, conflicts, choices = state_selection("WI", "7", "Math", rows, counts=counts)
    assert counts == {"wisconsin_math_placeholders": 3}
    assert not conflicts and not choices
    assert {r["standard_id"] for r in selected} == {"EE.B4", "SP.B3", "SP.C5", "SP.C6", "SP.C7"}
    assert selected == [r for r in clean_standards(rows, "Math") if r["code"].startswith("M.EE.")]
    projected = wi.core_rows("7", rows)
    assert [r["standard_id"] for r in projected] == [r["standard_id"] for r in rows]
    assert rows == saved
    cur = Mock()
    cur.fetchall.return_value = [rows[2]]
    resolved = resolve_standard_rows(cur, ["3"], teacher_id="t", state_code="WI", grade="7", subject="Math")
    assert resolved["3"]["standard_id"] == "3"


def test_partial_sets_changed_wording_or_new_objectives_never_hide_a_numeric_code(monkeypatch):
    rows = _seventh()
    for candidate in (rows[:-1], rows + [_row("real", "3", grade="7")],
                      rows + [_row("child", "a", parent="3", grade="7")],
                      [dict(r, description="Not applicable. Read a graph.") if r["code"] == "4" else r for r in rows],
                      [dict(r, uploaded_by="teacher") if r["code"] == "3" else r for r in rows]):
        assert wi.core_rows("7", candidate) is candidate
    monkeypatch.setitem(SOURCE_HOLDS, "wi-math-2021", frozenset({"4"}))
    assert wi.core_rows("7", rows) is rows


@pytest.mark.parametrize("grade, notice, retained", [
    ("6", "M.6.NS.A.1 and M.6.NS.B.2", {"M.6.NS.A.1", "M.6.NS.B.2", "M.6.NS.B.3", "M.6.NS.B.4"}),
    ("7", "Not applicable", {"M.EE.7.EE.4", "M.EE.7.SP.3", "M.EE.7.SP.5", "M.EE.7.SP.6", "M.EE.7.SP.7"}),
])
def test_new_plan_and_shelf_explain_public_math_projection(monkeypatch, sixth, grade, notice, retained):
    from src.lms_agents.tools import curriculum_units as units

    rows = sixth if grade == "6" else _seventh()
    saved = deepcopy(rows)
    monkeypatch.setattr(units, "get_connection", Mock())
    monkeypatch.setattr(units, "_fetch_rows", Mock(return_value=rows))
    for review in (False, True):
        view = units.load_state_units("WI", grade, "Mathematics", for_review=review)
        assert notice in view["note"]
        assert not view["is_fallback"] and not view["source_matches"] and not view["conflicting_codes"]
        assert {r["code"] for r in view["standards"]} == retained
        assert {r["standard_id"] for r in view["standards"]} == {
            r["standard_id"] for r in saved if r["code"] in retained}
    assert rows == saved
