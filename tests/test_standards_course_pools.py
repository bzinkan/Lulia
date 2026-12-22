"""Small multi-course catalogs must not be treated as a single school year."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_generator as planner
from src.lms_agents.tools import curriculum_units as units


def _catalog(monkeypatch, state, subject, *codes, grade="10", fallback=False):
    rows = [dict(code=code, subject=subject, grade_level=grade, state_code=None if fallback else state,
                 tier="national" if fallback else "state", framework_name="Sample", framework_id="public",
                 standard_id=str(n), parent_id=None, domain=f"Topic {n}", description=f"Task {n}.")
            for n, code in enumerate(codes)]
    monkeypatch.setattr(units, "get_connection", Mock())
    monkeypatch.setattr(units, "state_is_loaded", lambda *_: not fallback)
    monkeypatch.setattr(units, "_fetch_rows", lambda cur, g, s, sql, params:
                        rows if ("national" in sql) == fallback else [])
    return units.load_state_units(state, grade, subject)


@pytest.mark.parametrize("state,subject,first,second", [
    ("GA", "Science", "SB1", "SPS1"),
    ("GA", "Math", "A.FGR.2", "G.MM.1"),
    ("GA", "Social Studies", "SSPFR1", "SSPFL1"),
    ("WV", "Science", "S.B.1", "S.ESS.2"),
    ("WV", "Math", "M.A1HS.1", "M.GHS.1"),
    ("WV", "Social Studies", "SS.US.1", "SS.USC.1"),
])
def test_course_pools_leave_individual_units_available(monkeypatch, state, subject, first, second):
    result = _catalog(monkeypatch, state, subject, first, second)
    assert not result["full_year_available"]
    assert {s["code"] for unit in result["units"] for s in unit["standards"]} == {first, second}


def test_full_year_stops_before_planning_and_respects_an_explicit_course(monkeypatch):
    _catalog(monkeypatch, "GA", "Science", "SB1", "SPS1", grade="9-12")
    monkeypatch.setattr(planner, "_plan_full_year", Mock(side_effect=AssertionError("Unexpected planning")))
    result = planner.generate_curriculum_from_standards("9-12", "Science", "GA")
    assert not result["units"] and "one unit at a time" in result["error"]
    explicit = {"full_year_available": True, "source": "teacher"}
    monkeypatch.setattr(planner, "load_course_catalog", lambda *_: explicit)
    assert planner._available_units("class", "GA", "9-12", "Science") is explicit


@pytest.mark.parametrize("state,subject,first,second", [
    ("GA", "Social Studies", "SSPBC3", "SSPFR1"),
    ("GA", "Social Studies", "SSEPF2", "SSEMA1"),
    ("GA", "Math", "A.MM.1", "A.DSR.10"),
    ("WV", "Math", "M.A1HS.1", "M.A1HS.2"),
    ("TN", "Science", "SB1", "SPS1"),
])
def test_one_course_or_unrelated_publications_remain_eligible(monkeypatch, state, subject, first, second):
    assert _catalog(monkeypatch, state, subject, first, second)["full_year_available"]


def test_same_spellings_outside_the_state_high_school_pool(monkeypatch):
    args = monkeypatch, "GA", "Science", "SB1", "SPS1"
    assert _catalog(*args, grade="8")["full_year_available"]
    result = _catalog(*args, fallback=True)
    assert result["is_fallback"] and result["full_year_available"]
