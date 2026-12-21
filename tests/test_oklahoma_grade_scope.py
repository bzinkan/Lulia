"""Oklahoma's single-grade identifiers inside the imported 6–12 ELA band."""
from dataclasses import replace
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import standards_scope
from src.lms_agents.tools.standards_coverage import publication_choice, state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, wording_digest


def _row(grade="6", **fields):
    return {
        "tier": "state", "framework_id": "one", "framework_name": "Oklahoma test publication",
        "state_code": "OK", "subject": "ELA", "domain": "Reading", "grade_level": "6-12",
        "code": f"{grade}.5.R.1", "standard_id": "band", "description": "Compare word choices.", **fields,
    }


def _publish(monkeypatch, grade, row, *, second_grade=None):
    name = "ok-ela-2021"
    source = PUBLICATIONS[name]
    code = row["code"]
    assert code in source.codes[grade]
    codes, wording = dict(source.codes), dict(source.wording)
    for g in [grade, second_grade] if second_grade else [grade]:
        codes[g] = codes[g] | {code}
        wording[g] = {**wording[g], code: wording_digest(row["description"])}
    monkeypatch.setitem(PUBLICATIONS, name, replace(source, codes=codes, wording=wording))


@pytest.mark.parametrize("grade", ["6", "7", "8", "9", "10", "11", "12"])
def test_only_the_printed_grade_can_use_a_broad_import(monkeypatch, grade):
    row = _row(grade)
    _publish(monkeypatch, grade, row)
    assert standards_scope.oklahoma_ela_grade(row) == grade
    picked, conflicts, matches = state_selection("OK", grade, "ELA", [row])
    assert [r["standard_id"] for r in picked] == ["band"]
    assert conflicts == matches == []
    wrong = "7" if grade != "7" else "10"
    assert state_selection("OK", wrong, "ELA", [row])[0] == []
    assert row["grade_level"] == "6-12"


@pytest.mark.parametrize("grade", ["6", "10", "12"])
def test_publication_winner_agrees_in_typed_lookup_and_planning(monkeypatch, grade):
    exact = _row(grade)
    old = dict(exact, grade_level=grade, standard_id="old", description="Compare sentences.")
    _publish(monkeypatch, grade, exact)
    code = exact["code"]
    rows = [old, exact]
    assert publication_choice("OK", grade, "ELA", rows) == exact
    picked, conflicts, matches = state_selection("OK", grade, "ELA", rows)
    assert [r["standard_id"] for r in picked] == ["band"]
    assert not conflicts and matches == [code]
    # Typed lookups must recheck the complete picker before using a competing row.
    cursor = Mock()
    cursor.fetchall.return_value = rows
    winners = {}
    found = resolve_standard_rows(cursor, [code], teacher_id="owner", state_code="OK",
                                  grade=grade, subject="ELA", publication_winners=winners)
    assert found[code]["standard_id"] == winners[code]["standard_id"] == "band"
    cursor.fetchall.return_value = [exact]
    assert not resolve_standard_rows(cursor, [code], teacher_id="owner", state_code="OK",
                                     grade="7", subject="ELA")


def test_mixed_grade_resolution_does_not_infer_an_alias_or_break_a_tie(monkeypatch):
    exact = _row()
    old = dict(exact, grade_level="6", standard_id="old", description="Earlier wording.")
    _publish(monkeypatch, "6", exact)

    def choose(*rows):
        return publication_choice("OK", "6", "ELA", rows)

    assert choose(exact, old, dict(exact, standard_id="copy")) is None
    assert choose(dict(exact, description="Compare word choices!"), old) is None
    for change in ({"framework_id": "another"}, {"uploaded_by": "owner"}, {"tier": "custom"},
                   {"subject": "Science"}, {"state_code": "AZ"}, {"grade_level": "6-8"},
                   {"code": "CCSS.ELA-Literacy.6.5.R.1"}):
        assert choose(dict(exact, **change), old) is None
    _publish(monkeypatch, "6", exact, second_grade="7")
    assert standards_scope.oklahoma_ela_grade(exact) is None
    assert choose(exact, old) is None


@pytest.mark.parametrize("change", [
    {"course_id": "course"}, {"grade_level": "6-8"}, {"grade_level": "6"}, {"code": "6-8.5.R.1"}, {"code": "6.5.R.999"},
    {"code": "CCSS.ELA-Literacy.6.5.R.1"}, {"tier": "custom"}, {"state_code": "AZ"},
    {"uploaded_by": "another"}, {"subject": "Science"},
])
def test_scope_is_limited_to_the_known_public_import(change):
    assert standards_scope.oklahoma_ela_grade(_row(**change)) is None


def test_removing_the_last_visible_child_does_not_promote_its_heading():
    parent = _row(standard_id="header", code="ELA.5", description="Reading skills")
    child = _row(parent_id="header")
    assert [r["standard_id"] for r in state_selection("OK", "6", "ELA", [parent, child])[0]] == ["band"]
    assert state_selection("OK", "7", "ELA", [parent, child])[0] == []
    assert child["code"] == "6.5.R.1"


def test_blocked_grade_cannot_silently_fall_through_to_national():
    row = _row()
    national = dict(row, tier="national", framework_id="national", state_code=None, standard_id="fallback")
    cursor = Mock()
    cursor.fetchall.return_value = [row, national]
    blocked = set()
    arguments = dict(teacher_id="owner", grade="8", subject="ELA", state_code="OK")
    assert resolve_standard_rows(cursor, [row["code"]], disputed=blocked, **arguments) == {}
    assert row["code"] in blocked
    own = dict(row, tier="custom", uploaded_by="owner", state_code=None, standard_id="own")
    cursor.fetchall.return_value.append(own)
    assert resolve_standard_rows(cursor, [row["code"]], **arguments)[row["code"]]["standard_id"] == "own"
