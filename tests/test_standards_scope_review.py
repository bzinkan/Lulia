"""Subject literacy is valid for explicit use, separate from automatic core ELA units."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools.curriculum_units import standard_details
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_scope import prepare_state_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_DISAGREEMENTS
from tests.test_public_outlines import child, row
from tests.test_publication_aliases import _publish
from tests.test_standards_scope import LocalCursor


def _pair(state="IA", grade="6", strand="RH"):
    writing = strand == "WHST"
    band = "9-10" if grade == "9" else "6-8"
    code = f"{strand}.{band}.1"
    cfg = dict(subject="ELA", state_code=state, grade_level=grade)
    printed = row(f"RL.{grade}.1", "Read the story.", **cfg)
    title = "Text Types and Purposes" if writing else "Key Ideas and Details"
    full = {"RH": "Reading Standards for Literacy in History/Social Studies",
            "RST": "Reading Standards for Literacy in Science and Technical Subjects",
            "WHST": "Writing Standards for History/Social Studies, Science, and Technical Subjects"}[strand]
    if state in {"RI", "NJ"}:
        full += " 6—12"
    if state == "RI":
        cfg["grade_level"] = band
    first = row("[1]", title, domain=full, **cfg)
    alt = {"IA": title, "RI": title + ":", "NJ": "Progress Indicators Reading Science and Technical Subjects",
           "MS": "Writing in History/Social Studies, Science, and Technical Subjects (WHST)"}[state]
    if state != "NJ":
        cfg["grade_level"] = band
    second = row("[0]" if state in {"IA", "RI"} else "[1]", title + (":" if state == "RI" else ""),
                 domain=alt, **cfg)
    a = child(first, ("CCSS.ELA-Literacy." if state in {"RI", "NJ"} else "") + code, "First statement.")
    b = child(second, ("CCSS.ELA-LITERACY." if state == "RI" else "") + code, "Different statement.")
    return [printed, first, second, a, b]


@pytest.mark.parametrize("state,grade,strand", [
    ("IA", "6", "RH"), ("MS", "6", "WHST"), ("NJ", "6", "RST"), ("RI", "9", "RH"),
])
def test_automatic_core_list_only_separates_the_supported_pair(monkeypatch, state, grade, strand):
    scope = state, grade, "ELA"
    raw = _pair(state, grade, strand)
    if strand == "WHST":
        raw.append(child(raw[-1], "WHST.6-8.1.a", "Support the claim."))
    original = deepcopy(raw)
    _publish(monkeypatch, *scope, {raw[0]["code"]: raw[0]["description"]})
    counts = {}
    result, blocked, chosen = state_selection(*scope, raw, counts=counts)
    assert [v["standard_id"] for v in result] == [raw[0]["standard_id"]]
    assert not blocked and not chosen and counts["other_subject_rows"] == 1
    assert raw == original
    # Specific course choices and the catalog records retain their identity.
    selected = raw[4]
    assert standard_details([selected["code"]], *scope, course={"standards": [selected]})[selected["code"]] == selected


def test_incomplete_or_unfamiliar_structure_never_hides_a_collision(monkeypatch):
    scope = "IA", "6", "ELA"
    raw = _pair()
    _publish(monkeypatch, *scope, {"RL.6.1": "Read the story."})
    for index, changes in [
        (4, dict(domain="Reading new texts")), (4, dict(grade_level="7")),
        (3, dict(parent_id=raw[2]["standard_id"])), (2, dict(code="[1]")),
        (2, dict(description="Another heading")), (1, dict(framework_id="other")),
        (1, dict(subject="History")), (4, dict(state_code="OH")), (4, dict(tier="custom")),
        (4, dict(uploaded_by="teacher")), (4, dict(course_id="elective")), (4, dict(description="")),
    ]:
        test = deepcopy(raw)
        test[index].update(changes)
        assert prepare_state_rows(*scope, test) == test
    extra = child(raw[2], "RH.6-8.1", "Different course.")
    assert state_selection(*scope, [*raw, extra])[1] == ["RH.6-8.1"]
    assert state_selection(*scope, raw[1:])[1] == ["RH.6-8.1"]
    _publish(monkeypatch, *scope, {"RL.6.1": "Read the story.", "RH.6-8.1": "A core requirement."})
    assert state_selection(*scope, raw)[1] == ["RH.6-8.1"]
    _publish(monkeypatch, *scope, {"RL.6.1": "Read the story."})
    name = REFERENCE[scope]
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], wording=None))
    assert state_selection(*scope, raw)[1] == ["RH.6-8.1"]


def test_grade_edition_and_published_disagreements_remain_scoped(monkeypatch):
    scope = "IA", "6", "ELA"
    raw = _pair()
    _publish(monkeypatch, *scope, {"RL.6.1": "Read the story."})
    name = REFERENCE[scope]
    source = PUBLICATIONS[name]
    for fields in (dict(state="NJ"), dict(subject="History"), dict(edition="2030")):
        monkeypatch.setitem(PUBLICATIONS, name, replace(source, **fields))
        assert state_selection(*scope, raw)[1] == ["RH.6-8.1"]
    monkeypatch.setitem(PUBLICATIONS, name, source)
    monkeypatch.setitem(SOURCE_DISAGREEMENTS, name, {"RH.6-8.1"})
    assert state_selection(*scope, raw)[1] == ["RH.6-8.1"]
    monkeypatch.setitem(REFERENCE, scope, "later-edition")
    monkeypatch.setitem(PUBLICATIONS, "later-edition", PUBLICATIONS[name])
    assert state_selection(*scope, raw)[1] == ["RH.6-8.1"]
    assert prepare_state_rows("IA", "5", "ELA", raw) == raw


def test_typed_disciplinary_lookup_keeps_scope_and_never_falls_through_to_national():
    cur = LocalCursor()
    try:
        cur.conn.execute("INSERT INTO standards_frameworks VALUES ('I','Public','state','IA',1,NULL,NULL)")
        code = "RH.6-8.1"

        def typed():
            return resolve_standard_rows(cur, [code], teacher_id="teacher", state_code="IA", grade="6", subject="ELA")

        cur.add("N", "National.", "6", "ELA", code)
        cur.add("I", "State.", "6-8", "ELA", code)
        assert typed()[code]["description"] == "State."
        cur.add("I", "Competing statement.", "6", "ELA", code)
        assert not typed()
        cur.add("private", "Teacher choice.", "6", "ELA", code)
        assert typed()[code]["description"] == "Teacher choice."
    finally:
        cur.conn.close()
