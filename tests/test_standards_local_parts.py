"""Structural labels on two public legacy lists. No change to edition approvals."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units, standards_scope
from src.lms_agents.tools.standards_coverage import coverage_for, state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


def _row(identity, code, text, parent=None, domain="", state="CA", subject="Science"):
    return dict(standard_id=identity, code=code, description=text, parent_id=parent, domain=domain,
                framework_id="state-import", grade_level="6", subject=subject, tier="state", state_code=state)


def _ca():
    heading = ("Investigation and Experimentation: Scientific progress is made by asking meaningful questions and "
               "conducting careful investigations. As a basis for understanding this concept and addressing the "
               "content in the other three strands, students should develop their own questions and perform "
               "investigations. Students will:")
    yield _row("heading", "7.IE.0", heading, domain=heading[:255])
    for i in range(8):
        text = "Develop a hypothesis." if not i else f"Follow investigation step {i}."
        yield _row(f"part{i}", f"7.IE.{i}", text, "heading", heading[:255])


def _typed(monkeypatch, rows, code, subject, state, grade="6"):
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: rows)
    cursor = Mock()
    cursor.fetchall.return_value = [r for r in rows if r["code"] == code]
    return resolve_standard_rows(cursor, [code], teacher_id="fictional", state_code=state, grade=grade, subject=subject)


def test_california_keeps_the_first_objective_and_its_original_id(monkeypatch):
    items = list(_ca())
    original = [dict(item) for item in items]
    for rows in (items, items[::-1]):
        selected, blocked, matches = state_selection("CA", "6", "Science", rows)
        assert not blocked and not matches
        assert {r["standard_id"] for r in selected} == {f"part{i}" for i in range(8)}
        assert coverage_for("CA", "6", "Science", selected)["status"] == "unverified"
        typed = _typed(monkeypatch, rows, "7.IE.0", "Science", "CA")
        assert typed["7.IE.0"]["standard_id"] == "part0"
        assert typed["7.IE.0"]["description"] == "Develop a hypothesis."
        assert not _typed(monkeypatch, rows, "7.IE.0", "Science", "CA", grade=None)
    assert items == original


@pytest.mark.parametrize("changes", [
    {"parent_id": "other"}, {"grade_level": "7"}, {"description": "Different objective."},
    {"framework_id": "other"}, {"course_id": "biology"}, {"teacher_id": "private"},
    {"uploaded_by": "other"}, {"is_active": False}, {"domain": "Earth science"}, {"tier": "custom"},
])
def test_california_rejects_changed_or_out_of_scope_children(changes):
    items = list(_ca())
    items[1].update(changes)
    assert standards_scope.prepare_state_rows("CA", "6", "Science", items) == items


def test_california_requires_the_original_heading_and_complete_tree(monkeypatch):
    items = list(_ca())
    for broken in (items[:-1], items + [items[1]], [dict(items[0], description="Not the heading"), *items[1:]],
                   items + [dict(items[3], standard_id="other", parent_id="part0")]):
        assert standards_scope.prepare_state_rows("CA", "6", "Science", broken) == broken
        assert not _typed(monkeypatch, broken, "7.IE.0", "Science", "CA")
    assert standards_scope.prepare_state_rows("CA", "7", "Science", items) == items
    monkeypatch.setattr("src.lms_agents.tools.standards_sources.source_disagreement", lambda row: True)
    assert standards_scope.prepare_state_rows("CA", "6", "Science", items) == items


def _ma():
    for strand, domain, task in (
        ("SP", "Statistics and Probability", "Read and interpret circle graphs."),
        ("NS", "The Number System", "Apply number theory concepts, including prime factorization and "
         "relatively prime numbers, to the solution of problems."),
    ):
        def item(key, code, text, parent=None):
            return _row(key, code, text, parent, domain, "MA", "Math")
        yield item(strand, f"6.{strand}.4", f"Older {strand} objective.")
        yield item(strand + "a", "MA.4.a", task, strand)
        yield item(strand + "B", f"6.{strand}.B.4", f"Published {strand} objective.")
        if strand == "SP":
            yield item("SPBa", "6.SP.B.4.a", task, "SPB")


def test_massachusetts_suffix_requires_both_published_objectives(monkeypatch):
    rows = list(_ma())
    pub = PUBLICATIONS["ma-math-2017"]
    hashes = {"6.SP.B.4": wording_digest("Published SP objective. a. Read and interpret circle graphs."),
              "6.NS.B.4": wording_digest("Published NS objective.")}
    monkeypatch.setitem(pub.codes, "6", set(hashes))
    monkeypatch.setitem(pub.wording, "6", hashes)
    for candidates in (rows, rows[::-1]):
        selected, blocked, matches = state_selection("MA", "6", "Math", candidates)
        assert not blocked and not matches
        assert {r["code"] for r in selected} == set(hashes)
        assert not _typed(monkeypatch, candidates, "MA.4.a", "Math", "MA")
    for index, changes in [(1, {"course_id": "other"}), (1, {"parent_id": "NS"}), (2, {"description": "Changed"}),
                           (3, {"parent_id": "wrong"}), (5, {"description": "Other task."})]:
        changed = [dict(r, **changes) if i == index else r for i, r in enumerate(rows)]
        assert "MA.4.A" in state_selection("MA", "6", "Math", changed)[1]
    assert "MA.4.A" in state_selection("MA", "6", "Math", rows[:-1])[1]
