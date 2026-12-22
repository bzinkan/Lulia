"""Washington paired documents and Arizona page markers never authorize guessed alignment."""
from collections import Counter

import pytest

from scripts import check_standards_sources, standards_editions, standards_washington as wa
from src.lms_agents.tools import curriculum_units as units
from src.lms_agents.tools.standards_coverage import classroom_coverage
from src.lms_agents.tools.standards_sources import (
    ARIZONA_ELA, PUBLICATIONS, SOURCE_REVIEW, comparison, page_hold, source_disagreement,
)
from tests.test_standards_source_holds import _cursor, _lookup, _row


def test_workbook_keeps_literal_codes_and_refuses_bad_sections(monkeypatch):
    assert sum(wa._COUNTS.values()) == 264
    monkeypatch.setattr(wa, "_COUNTS", {"2": 1})
    good = ("M.2.Q.OA.1", 2, "Quantity", "  Count   red blocks. ")
    assert list(wa._rows([good])) == [(("2",), good[0], "Count red blocks.")]
    for rows in [[], [good, good], [(good[0], 1, *good[2:])], [(*good[:2], "Relationships", good[3])],
                 [("2.OA.1", *good[1:])], [("M.HS.Q.OA.1", *good[1:])], [(*good[:3], " ")]]:
        with pytest.raises(ValueError, match="Washington"):
            list(wa._rows(rows))


def test_washington_comparison_requires_both_documents(monkeypatch, tmp_path):
    name = "wa-math-2026"
    assert len(SOURCE_REVIEW[name]) == 26
    assert {k: len(v) for k, v in PUBLICATIONS[name].codes.items()} == wa._COUNTS
    check = comparison("WA", "8", "Math", ["M.8.SR.G.6", "M.8.G.B.6", "8.G.B.6"])
    assert check["expected"] == 32 and check["matched"] == 1
    assert "M.8.SR.G.6" in check["source_review"]
    assert check["unexpected"] == ["8.G.B.6", "M.8.G.B.6"]
    assert comparison("WA", "9", "Math", []) is None
    path = tmp_path / "wa-math-2026.xlsx"
    monkeypatch.setattr(check_standards_sources, "_read_pinned", lambda *_: b"workbook")
    monkeypatch.setattr(standards_editions, "statements", lambda *_: {})
    with pytest.raises(FileNotFoundError):
        check_standards_sources.checked_statements(name, path)
    path.with_suffix(".pdf").write_bytes(b"different edition")
    with pytest.raises(ValueError, match="PDF changed"):
        check_standards_sources.checked_statements(name, path)


def test_arizona_page_evidence_is_partial_and_grade_specific():
    assert Counter(m["kind"] for m in ARIZONA_ELA.values()) == {"not_applicable": 11, "deferred": 10}
    assert sum(len(m["grades"]) for m in ARIZONA_ELA.values()) == 23
    assert ARIZONA_ELA["3.W.9"]["related"].endswith("#page=4")
    for code, note in ARIZONA_ELA.items():
        assert note["url"].startswith("https://www.azed.gov/") and note["page"] > 0
        if note["kind"] == "deferred":
            assert int(note["starts_in"]) > max(int(g.replace("K", "0")) for g in note["grades"])
        row = _row(code, subject="ELA", state_code="AZ")
        assert page_hold(row) == note and source_disagreement(row)
        for override in [dict(subject="Math"), dict(state_code="CA"), dict(tier="custom"), dict(uploaded_by="mine")]:
            assert not page_hold({**row, **override})
    assert not page_hold(_row("4.W.9", subject="ELA", state_code="AZ"))


@pytest.mark.parametrize("state,grade,subject,code,page", [
    ("WA", "8", "Math", "M.8.SR.G.6", 59), ("WA", "8", "Math", "M.8.G.B.6", 59),
    ("AZ", "3", "ELA", "3.W.9", 9), ("AZ", "K", "ELA", "K.RL.8", 3),
])
def test_page_evidence_reaches_review_without_autoselecting(monkeypatch, state, grade, subject, code, page):
    held = _row(code, grade_level=grade, state_code=state, subject=subject)
    db = _cursor(held)
    db.cursor.return_value = db
    monkeypatch.setattr(units, "get_connection", lambda: db)
    scope = state, grade, subject
    plan = units.load_state_units(*scope)
    assert not plan["standards"] and not plan["is_fallback"] and not plan["units"]
    assert _lookup(db, code, grade=grade, state_code=state, subject=subject) == ({}, {code})
    shelf = units.load_state_units(*scope, for_review=True)
    details = classroom_coverage(*scope, shelf["standards"])
    assert details["code_checks"] == {code: "review"}
    assert details["review_pages"][code]["page"] == page
    assert details["review_pages"][code]["url"].startswith("https://")
    assert details["status"] == "unverified"
    if state == "AZ":
        assert "publication" not in details
