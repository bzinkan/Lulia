"""Indiana high school science references never determine grade placement or select standards."""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from scripts.standards_indiana_science import read_pages, verify
from src.lms_agents.tools import course_standards
from src.lms_agents.tools import indiana_course_evidence as evidence
from src.lms_agents.tools.standards_sources import wording_digest


def _page(topic, code, words):
    return (f"2023 Indiana Academic Standards: {topic} {code} Topic "
            f"Students who demonstrate understanding can: {code} {words} Science and Engineering Practices 6")


def test_essential_and_ngss_are_metadata_and_clarifications_are_part_of_wording():
    text = "Interpret the model. [Clarification Statement: Use two examples.]"
    topic = "Integrated Chemistry and Physics"
    page = _page(topic, "HS-ICP1-1", "Essential " + text + " Reference: NGSS HS-PS1-1")
    assert read_pages(topic, [page]) == {
        "HS-ICP1-1": {"page": 6, "digest": wording_digest(text), "essential": True},
    }
    for bad in (page.replace("2023", "2022"), page.replace("]", ""), page.replace("ICP1", "PS1", 1),
                page.replace("HS-ICP1-1 Essential", "HS-ICP1-1 Essential HS-ICP1-2 Students who demonstrate understanding can:")):
        with pytest.raises(ValueError):
            read_pages(topic, [bad])


def test_two_expectations_in_one_table_and_repeat_guard():
    page = _page("Physics I", "HS-PS1-2", "First.")[:-1]
    tail = " HS-PS2-2 Next Students who demonstrate understanding can: HS-PS2-2 Essential Second. Science and Engineering Practices 6"
    result = read_pages("Physics I", [page + tail])
    assert result["HS-PS2-2"]["essential"] and not result["HS-PS1-2"]["essential"]
    with pytest.raises(ValueError):
        read_pages("Physics I", [page + tail.replace("HS-PS2-2", "HS-PS1-2")])


def test_course_inventory_and_tamper_guard(tmp_path):
    registry = evidence.science_registry()
    assert sum(len(c["statements"]) for c in registry["courses"].values()) == 77
    (tmp_path / "biology.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed publication"):
        verify(tmp_path, registry)


def row(identity, text, **changes):
    return {**dict(standard_id=identity, code="HS-LS1-4", description=text, grade_level="9-12", tier="state",
                   subject="Science", state_code="IN", uploaded_by=None, framework_id="f", domain="Biology",
                   parent_id=None, framework_name="Fictional science"), **changes}


def catalog(name, rows, ids=None, edit=True):
    db = Mock()
    db.fetchone.side_effect = [dict(name=name, course_id="test", state_code="IN", subject="Science", grade_level="10"),
                               {"ids": ids} if ids is not None else None]
    db.fetchall.return_value = rows
    return course_standards.course_catalog(db, "teacher", "period", include_available=edit)


def test_scope_replacement_and_manual_choice(monkeypatch):
    sample = deepcopy(evidence.science_registry())
    words = "Interpret the model. [Clarification: Use both diagrams.]"
    course = sample["courses"]["Biology"]
    course["wording"]["HS-LS1-4"] = wording_digest(words)
    monkeypatch.setattr(evidence, "science_registry", lambda: sample)
    first = row("old", "Interpret the model.")
    exact = row("exact", words)
    result = catalog("Biology", [first, exact])
    assert result["standards"] == [] and result["suggested_standard_ids"] == ["exact"]
    assert result["course_evidence"]["pages"] == {"exact": 9}
    assert result["course_evidence"]["course_codes"]["HS-LS1-4"]["essential"]
    for rows in ([first, exact], [exact, first]):
        prior = catalog("Biology", rows, ["old"])
        assert prior["standards"][0]["standard_id"] == "old" and prior["suggested_standard_ids"] == []
        assert prior["course_evidence"]["updates"]["old"]["standard_id"] == "exact"
    assert "course_evidence" not in catalog("Biology", [exact], edit=False)
    for rows in ([first], [row("x", words, grade_level="8-12")], [exact, row("x", words, framework_id="two")]):
        assert not catalog("Biology", rows)["suggested_standard_ids"]
    for patch in ({"tier": "custom"}, {"uploaded_by": "other"}, {"subject": "Math"}, {"state_code": "OH"}):
        assert not evidence.review("Biology", [row("x", words, **patch)], subject="Science")["pages"]
    for name in ("AP Biology", "Biology Lab", "Environmental Science"):
        result = catalog(name, [row("x", words, domain=name)])
        assert "course_evidence" not in result and not result["suggested_standard_ids"]


def test_shared_codes_retain_the_course_specific_essential_marker(monkeypatch):
    sample = deepcopy(evidence.science_registry())
    monkeypatch.setattr(evidence, "science_registry", lambda: sample)
    for course, flag in (("Chemistry", False), ("Physics I", True)):
        sample["courses"][course]["wording"]["HS-PS3-2"] = wording_digest("Measure.")
        result = catalog(course, [row("shared", "Measure.", code="HS-PS3-2")])
        record = result["course_evidence"]["course_codes"]["HS-PS3-2"]
        assert record["essential"] is flag and record["shared"]
        assert not result["suggested_standard_ids"]
    for spelling in ("Integrated Chemistry & Physics", "Integrated Chemistry and Physics"):
        assert len(evidence.review(spelling, [], subject="Science")["course_codes"]) == 12
