"""Local shorthand only ever gives way to an intact public outline."""
from unittest.mock import Mock

import pytest

from src.lms_agents.tools import curriculum_units
from src.lms_agents.tools.standards_coverage import coverage_for, state_selection
from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows


def _fixture(state):
    grade, subject = {"AL": ("9", "ELA"), "AZ": ("9-12", "Math"), "FL": ("8", "Science"),
                      "IA": ("9-12", "Social Studies"), "TX": ("7", "Social Studies")}[state]
    rows = []

    def add(code, description, parent=None):
        identity = str(len(rows))
        rows.append(dict(standard_id=identity, code=code, parent_id=parent, description=description, domain=domain,
                         framework_id="public", framework_name="Imported", tier="state", grade_level=grade,
                         subject=subject, state_code=state))
        return identity

    if state == "IA":
        domain = "9-12 Economics"
        parent = add("E", "Assess the Global\nEconomy")
        target = "SS-Econ.9-12.22."
        add(target, "Explain the role of specialization in trade.", parent)
        add(target, "Explain how globalization has impacted various aspects of economic growth, labor markets,\n"
            "and rights of citizens, the environment, and resource and income distribution in different nations.", parent)
    elif state == "TX":
        domain = None
        target = "SS.7.7"
        for code, strand in ((target, "History"), (target, "Culture"), ("SS.7.19", "Culture")):
            heading = ("how individuals, events, and issues shaped the history of Texas during the 20th and early "
                       "21st centuries" if strand == "History" else "the concept of diversity within unity in Texas")
            parent = add(code, f"{strand}. The student understands {heading}. The student is expected to:")
            for label in ("abcdef" if strand == "History" else "abcd"):
                add(code + label, f"Describe {strand} topic {label}.", parent)
    elif state == "AL":
        domain = "Language Standards"
        target = "a."
        for i, (skill, outcome) in enumerate((
            ("grammar and usage when writing or speaking.",
             "Apply rules of subject-verb agreement when the subject has compound parts joined by or with the second "
             "element as singular or plural."),
            ("capitalization, punctuation, and spelling when writing.", "Use commas correctly with non-essential appositives."),
        ), start=1):
            lead = "Demonstrate command of the conventions of standard English "
            code = f"L.9.{35+i}"
            add(target, outcome, add(f"L.9-10.{i}", lead + skill))
            add(code + ".a", outcome, add(code, lead.replace("standard", "Standard") + skill))
    elif state == "AZ":
        domain = "Using Probability to Make Decisions"
        target = "S.MD.3"
        a, b = (add("CCSS.Math.Content.HSS-MD.A", "Calculate expected values and use them to solve problems")
                for _ in range(2))
        for n, rule in ((3, "theoretical probabilities can be calculated"), (4, "probabilities are assigned empirically")):
            task = ("(+) Develop a probability distribution for a random variable defined for a sample space in which "
                    + rule + "; find the expected value.")
            add(target, task, a)
            add(f"S.MD.A.{n}", task, b)
    else:
        target = "SC.8.E.5.In.1"
        for domain, labels in (("Earth and Space Science", "11"), ("Earth in Space and Time", "am")):
            parent = add("[2]", "Independent")
            add("SC.8.E.5.In." + labels[0], "Compare the distances of the Moon, the Sun, and other stars from the Earth.", parent)
            word = "Florida’s" if labels == "11" else "Florida's"
            add("SC.8.E.5.In." + labels[1], f"Identify effects of space research and exploration on {word} economy.", parent)
    return subject, target, rows


@pytest.mark.parametrize("state,grade,expected", [
    ("AL", "9", {"L.9.36", "L.9.37"}),
    ("FL", "8", {"SC.8.E.5.In.a", "SC.8.E.5.In.m"}),
    ("TX", "7", {"SS.7.7", "SS.7.19"}),
    *(("AZ", str(n), {"S.MD.A.3", "S.MD.A.4"}) for n in range(9, 13)),
    *(("IA", str(n), {"SS-Econ.9-12.22."}) for n in range(9, 13)),
])
def test_distinct_objectives_and_typed_lookup(monkeypatch, state, grade, expected):
    subject, target, rows = _fixture(state)
    before = [dict(r) for r in rows]
    for group in (rows, rows[::-1]):
        cleaned, conflicts, matched = state_selection(state, grade, subject, group)
        assert not conflicts and not matched
        assert {r["code"] for r in cleaned} == expected
        assert coverage_for(state, grade, subject, cleaned)["status"] == "unverified"
        monkeypatch.setattr(curriculum_units, "_fetch_rows", lambda *args, **kwargs: group)
        cursor = Mock()
        cursor.fetchall.return_value = [r for r in group if r["code"] == target]
        result = resolve_standard_rows(cursor, [target], teacher_id="teacher", state_code=state, grade=grade, subject=subject)
        if target in expected:
            winner = next(r for r in cleaned if r["code"] == target)
            assert result[target]["standard_id"] == winner["standard_id"] == ("1" if state == "IA" else "0")
        else:
            assert target not in result
    assert rows == before


@pytest.mark.parametrize("state,grade", [("TX", "7"), ("IA", "9"), ("AL", "9"), ("AZ", "10"), ("FL", "8")])
def test_any_drift_preserves_the_ambiguity(state, grade):
    subject, target, rows = _fixture(state)
    second = [r for r in rows if r["code"] == target][1]
    for change in (dict(framework_id="another"), dict(tier="custom"), dict(teacher_id="private"),
                   dict(state_code="OH"), dict(grade_level="1"), dict(uploaded_by="teacher"), dict(is_active=False),
                   dict(domain="Other"), dict(description=second["description"] + " Changed."), dict(course_id="course"),
                   dict(parent_id="elsewhere")):
        altered = [dict(r, **change) if r is second else r for r in rows]
        assert code_key(target) in state_selection(state, grade, subject, altered)[1], change
    extra = dict(second, standard_id="extra", description="A different outcome.")
    assert code_key(target) in state_selection(state, grade, subject, rows + [extra])[1]
    if state == "IA":
        altered = rows + [dict(extra, code="SS-Econ.9-12.23.")]
    else:
        altered = rows[:-1]
    assert code_key(target) in state_selection(state, grade, subject, altered)[1]
