"""Iowa's alternate assessment levels are distinct, selectable by ID, and never a default."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools import iowa_science_scope as ia
from src.lms_agents.tools.curriculum_units import standard_details
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_public_outlines import child, row


def _fixture(monkeypatch, grade="5", code="EE.5-ESS1-2"):
    label = {"5": "5", "6": "6-8", "7": "6-8", "8": "6-8", "11": "11"}[grade]
    core = row("5-LS1-1", "Investigate.", grade_level=grade, state_code="IA")
    domain = "Earth and Space"
    root = row("[0]", domain, domain=domain, grade_level=label, state_code="IA")
    idea = child(root, "ESS1", "Earth in the universe.")
    topic = child(idea, "ESS1.B", "Solar system.")
    parts = [child(topic, code, f"{level} Level: Observe {level.lower()} changes.")
             for level in ("Initial", "Precursor", "Target")]
    key = REFERENCE["IA", grade, "Science"]
    source = replace(PUBLICATIONS[key], codes={grade: frozenset([core["code"]])},
                     wording={grade: {core["code"]: wording_digest(core["description"])}})
    monkeypatch.setitem(PUBLICATIONS, key, source)
    return [core, root, idea, topic, *parts]


@pytest.mark.parametrize("grade,code", [
    ("5", "EE.5-ESS1-2"), ("6", "EE.MS-ESS1-1"), ("8", "EE.MS-ESS1-1"), ("11", "EE.HS-ESS1-4"),
])
def test_levels_separate_only_from_public_core_view(monkeypatch, grade, code):
    rows = _fixture(monkeypatch, grade, code)
    original = deepcopy(rows)
    counts = {}
    result = ia.core_rows(grade, rows, counts)
    assert counts == {"alternate_ladders": 1, "alternate_ladder_keys": [code]}
    assert result[:-3] == rows[:-3]
    assert [r["code"] for r in result[-3:]] == ["", "", ""]
    assert rows == original
    for order in (rows, rows[::-1]):
        kept, disputes, matched = state_selection("IA", grade, "Science", order)
        assert not disputes and not matched
        assert rows[0]["standard_id"] in {r["standard_id"] for r in kept}
        assert not any(r["code"] == code for r in kept)


@pytest.mark.parametrize("change", [
    {"state_code": "TX"}, {"tier": "custom"}, {"tier": "national"}, {"uploaded_by": "teacher"},
    {"course_id": "chosen"}, {"framework_id": "another"}, {"subject": "ELA"},
    {"parent_id": None}, {"grade_level": "6"}, {"domain": "Life"}, {"code": "ee.5-ESS1-2"},
    {"description": "Initial Level: Another level."}, {"description": "Target Level: "},
    {"description": "An unidentified item."},
])
def test_partial_or_mixed_groups_stay_visible(monkeypatch, change):
    rows = _fixture(monkeypatch)
    rows[-1].update(change)
    assert ia.core_rows("5", rows) == rows


def test_require_unique_ancestry_and_full_core_grade(monkeypatch):
    rows = _fixture(monkeypatch)
    for group in (rows[1:], rows[:-1], rows + [child(rows[-1], "a.", "Explain.")],
                  rows + [dict(rows[-1], standard_id="another")], rows[:2] + [dict(rows[2], code="ESS3")] + rows[3:]):
        assert ia.core_rows("5", group) == group
    assert ia.core_rows("6", rows) == rows
    key = REFERENCE["IA", "5", "Science"]
    monkeypatch.setitem(PUBLICATIONS, key, replace(PUBLICATIONS[key], edition="later"))
    assert ia.core_rows("5", rows) == rows


def test_only_exact_printed_initial_text_can_replace_missing_level_marker(monkeypatch):
    rows = _fixture(monkeypatch, "7", "EE.MS-ESS2-2")
    rows[2]["code"] = "ESS2"
    rows[3]["code"] = "ESS2.A"
    rows[-3]["description"] = "Identify differences in weather conditions from day to day."
    assert not ia.core_rows("7", rows)[-3]["code"]
    rows[-3]["description"] += " More."
    assert ia.core_rows("7", rows) == rows


def test_explicit_level_ids_and_direct_conflicts_survive_the_core_projection(monkeypatch):
    rows = _fixture(monkeypatch)
    code = rows[-1]["code"]
    core = ia.core_rows("5", rows)
    assert not core[-1]["code"]
    for selected in rows[-3:]:
        details = standard_details([code], "IA", "5", "Science", course={"standards": [selected]})
        assert details[code] == selected
    assert not standard_details([code], "IA", "5", "Science", course={"standards": rows[-3:]})

    national = dict(rows[-1], tier="national", state_code=None, framework_id="national",
                    standard_id="national", description="National fallback.")
    candidates = [*rows[-3:], national]

    class Cursor:
        def execute(self, sql, params):
            self.keys = params[2] if " AS short_key" in sql else params[0]

        def fetchall(self):
            return [dict(r, code_key=code, short_key=code) for r in candidates if r["code"] in self.keys]

    scope = dict(state_code="IA", grade="5", subject="Science", teacher_id="teacher")
    for lookup in (resolve_standard_rows, find_typed):
        assert not lookup(Cursor(), [code], **scope)
        candidates[:] = [rows[-1], national]
        assert lookup(Cursor(), [code], **scope)[code]["standard_id"] == rows[-1]["standard_id"]
        candidates[:] = [*rows[-3:], national, dict(rows[-2], tier="custom", framework_id="mine", standard_id="private")]
        assert lookup(Cursor(), [code], **scope)[code]["standard_id"] == "private"
        candidates[:] = [*rows[-3:], national]
