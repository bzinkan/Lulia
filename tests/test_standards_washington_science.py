"""Hierarchical evidence can recover an imported leaf without verifying a draft."""
from dataclasses import replace
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units, standards_import_copies as copies
from src.lms_agents.tools.standards_coverage import coverage_for, state_selection
from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows
from src.lms_agents.tools.standards_sources import SOURCE_HOLDS

_SCOPE = ("WA", "3", "Science")
_KEY = "3.ESE.1-1"
_DOMAIN = "Environmental and Sustainability Education"


def _rows():
    def add(identity, parent, code, text):
        return dict(tier="state", state_code="WA", subject="Science", grade_level="3", domain=_DOMAIN,
                    framework_id="wa-import", code=code, standard_id=identity, parent_id=parent, description=text)

    return [
        add("root", None, "[0]", _DOMAIN),
        add("prompt", "root", "[1]", "How do we work together to ensure a healthy environment and sustainable\r\n"
            "economy for future generations?"),
        add("priority", "prompt", _KEY, "Through project-based learning, synthesize information from multiple sources "
            "about local ecological, social, and economic systems, collaborating with partners and tribes in ways that "
            "foster solutions to local environmental problems."),
        add("first", "priority", _KEY, "Cite multiple sources and perspectives in an analysis of and presentation about "
            "environmental sustainability in the community, considering values at the individual, community, and tribal level."),
        add("second", "priority", "3.ESE.1-2", "Design an investigation on school grounds to gather, analyze, and present "
            "data about how the built environment of the school improves or reduces environmental quality (e.g. impacts "
            "on/benefits to water quality, air quality, biodiversity, waste)."),
        add("third", "priority", "3.ESE.1-3", "Gather, analyze, and evaluate information, building the knowledge, attitudes, "
            "and understanding needed to demonstrate personal and civic responsibility for improved environmental "
            "sustainability at the local level."),
    ]


def _lookup(monkeypatch, rows, *, typed=_KEY, custom=False):
    monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *a, **kwargs: rows)
    cursor = Mock()
    candidates = [r for r in rows if code_key(r["code"]) == _KEY]
    other = dict(candidates[0], tier="national", state_code=None, framework_id="national", standard_id="national")
    cursor.fetchall.return_value = candidates + [other]
    if custom:
        cursor.fetchall.return_value.append(dict(other, tier="custom", framework_id="own", standard_id="private",
                                                 uploaded_by="teacher"))
    return resolve_standard_rows(cursor, [typed], teacher_id="teacher", state_code="WA", grade="3", subject="Science")


def test_existing_child_is_unverified_and_typing_uses_the_same_identity(monkeypatch):
    rows = _rows()
    before = [r.copy() for r in rows]
    for group in (rows, rows[::-1]):
        selected, conflicts, matches = state_selection(*_SCOPE, group)
        assert not conflicts and not matches
        assert {r["code"]: r["standard_id"] for r in selected} == {
            _KEY: "first", "3.ESE.1-2": "second", "3.ESE.1-3": "third",
        }
        assert coverage_for(*_SCOPE, selected, receipts={})["status"] == "unverified"
        result = _lookup(monkeypatch, group)[_KEY]
        assert result["standard_id"] == "first" and result["description"] == rows[3]["description"]
        assert _lookup(monkeypatch, group, custom=True)[_KEY]["standard_id"] == "private"
        assert not _lookup(monkeypatch, group, typed="CCSS." + _KEY)
    assert rows == before


def _declines(rows):
    assert not copies.import_choices(*_SCOPE, rows, [_KEY])


@pytest.mark.parametrize("index", range(6))
def test_exact_structure_and_scope_are_required(index):
    rows = _rows()
    for patch in (dict(description="Different wording."), dict(code="other"), dict(subject="Math"), dict(domain="Other"),
                  dict(grade_level="3-5"), dict(framework_id="other"), dict(state_code="OR"), dict(course_id="course"),
                  dict(tier="custom"), dict(teacher_id="teacher"), dict(uploaded_by="teacher"), dict(is_active=False),
                  dict(parent_id="other"), dict(standard_id="first" if index != 3 else "root")):
        changed = rows.copy()
        changed[index] = dict(rows[index], **patch)
        _declines(changed)
    _declines(rows[:index] + rows[index + 1:])
    _declines(rows + [dict(rows[index], standard_id="extra")])
    _declines(rows + [dict(rows[index], code="extra", standard_id="extra", parent_id=rows[index]["standard_id"])])


def test_a_restructured_outline_never_falls_through_to_a_national_copy(monkeypatch):
    rows = _rows()
    for altered in (rows[:-1], rows + [dict(rows[2], standard_id="new", code="WA.3.ESE.1")],
                    rows + [dict(rows[5], standard_id="new", code="CCSS.3.ESE.1-3", domain="Other")]):
        _declines(altered)
        assert _KEY in state_selection(*_SCOPE, altered)[1]
        assert not _lookup(monkeypatch, altered)


def test_no_resolution_if_the_edition_or_its_holds_change(monkeypatch):
    rows = _rows()
    name = copies.REFERENCE[_SCOPE]
    source = copies.PUBLICATIONS[name]
    for code in (_KEY, "3.ESE.1-2", "3.ESE.1-3"):
        with monkeypatch.context() as changed:
            changed.setitem(SOURCE_HOLDS, name, frozenset({code}))
            _declines(rows)
            assert _KEY in state_selection(*_SCOPE, rows)[1]
            assert not _lookup(changed, rows)
    for codes in ({_KEY}, {"WA.3.ESE.1"}, set()):
        with monkeypatch.context() as changed:
            changed.setitem(copies.PUBLICATIONS, name, replace(source, codes={**source.codes, "3": codes}))
            _declines(rows)
    monkeypatch.setitem(copies.REFERENCE, _SCOPE, "future-edition")
    _declines(rows)
