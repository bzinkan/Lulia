"""Protect science objectives when a public catalog combines several subjects."""
from copy import deepcopy

import pytest

from src.lms_agents.tools.curriculum_units import standard_details
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_scope import excluded_reason
from src.lms_agents.tools.standards_match import resolve_standard_rows
from tests.test_public_outlines import child, row
from tests.test_publication_aliases import _publish
from tests.test_standards_scope import LocalCursor


@pytest.mark.parametrize("state,grade,code,domain", [
    ("OK", "K", "K.NI", "Networks & The Internet"),
    ("OK", "2", "2.AP", "Algorithms & Programming (AP)"),
    ("OK", "3", "3.DA", "Data Analysis (DA)"),
    ("OK", "9-10", "L1.AP.PD.02", "Program Development"),
    ("OK", "11-12", "L2.NI.CY.01", "Network & the internet"),
    ("AR", "9-12", "CSL3.1.3", "Computational Thinking and Problem Solving"),
    ("AR", "9-12", "CSL3.1.5", "Students will analyze problem-solving strategies."),
    ("MI", "9-12", "1", "Career Ready Skills"),
])
def test_mixed_course_science_import(state, grade, code, domain):
    cfg = dict(grade_level=grade, state_code=state)
    science = row("HS-LS1-1", "Analyze data to evaluate an explanation.", domain=domain, **cfg)
    first = row(code, "First statement.", domain=domain, **cfg)
    second = row(code + "\u00a0", "Different edition.", domain=domain, **cfg)
    raw = [first, second, science]
    original = deepcopy(raw)
    grade_scope = state, grade.split("-")[0], "Science"
    counts = {}
    kept, conflicts, matches = state_selection(*grade_scope, raw, counts=counts)
    assert [item["standard_id"] for item in kept] == [science["standard_id"]]
    assert not conflicts and not matches and counts["other_subject_rows"] == 2
    assert standard_details([code], *grade_scope, course={"standards": [first]})[code] == first
    assert raw == original
    for changes in [
        dict(tier="custom"), dict(uploaded_by="teacher"), dict(grade_level="unknown"),
        dict(subject="Computer Science"), dict(domain="Earth Science"), dict(state_code="UT"),
        dict(code=code + "xyz"),
    ]:
        assert excluded_reason({**first, **changes}) is None


@pytest.mark.parametrize("state,grade,code,domain", [
    ("OK", "1", "2.NI", "Networks & The Internet"),
    ("OK", "9-12", "L1.DA", "Data Analysis"),
    ("OK", "3", "3.AP", "Data Analysis"),
    ("OK", "9-10", "L1.AP.A.01", "Program Development"),
    ("OK", "7", "7.AP.PD.6T", "Algorithms & Programming"),
    ("OK", "7", "7.DA.PD.01", "Data Analysis"),
    ("AR", "9-12", "CSL3.5.1", "Data and Information"),
    ("MI", "9-12", "13", "Career Ready Skills"),
])
def test_full_strand_and_code_must_agree(state, grade, code, domain):
    assert excluded_reason(row(code, grade_level=grade, state_code=state, domain=domain)) is None


@pytest.mark.parametrize("code,marker,domain", [
    ("7.AP.PD", "7.AP.PD.5T", "Algorithms & Programming"),
    ("7.DA.S", "7.DA.S.1T", "Data Analysis"),
    ("7.DAT", "7.DA.CVTT", "Data Analysis"),
])
def test_grade_seven_other_course_child_is_never_promoted(code, marker, domain):
    parent = row(code, state_code="OK", grade_level="7", domain=domain)
    part = child(parent, marker, "Interpret the data.")
    own = row("7-LS1-1", "Use data to explain.", state_code="OK", grade_level="7")
    kept, conflicts, _ = state_selection("OK", "7", "Science", [part, own, parent])
    assert not conflicts and [item["code"] for item in kept] == ["7-LS1-1"]


def test_south_carolina_indicators_need_a_complete_printed_set_in_one_grade():
    from src.lms_agents.tools.standards_scope import is_outline_label, prepare_state_rows

    scope = ("SC", "6", "Math")
    parent = dict(standard_id="p", framework_id="f", state_code="SC", tier="state",
                  grade_level="6", subject="Math", code="6.DPSR.1", description="Group.")
    kids = [dict(parent, standard_id=str(i), parent_id="p", code=f"6.DPSR.1.{i}", description=f"Task {i}.")
            for i in range(1, 5)]
    full = [parent, *kids]
    assert prepare_state_rows(*scope, full) == [dict(parent, code=""), *kids]
    assert is_outline_label("SC", "Math", "6.DPSR.1")
    assert not is_outline_label("SC", "Math", "7.DPSR.1")
    assert parent["code"] == "6.DPSR.1"
    for rows in (full[:-1], [*full, dict(kids[0], standard_id="duplicate")],
                 [dict(parent, grade_level="6-8"), *kids],
                 [dict(parent, tier="custom", uploaded_by="teacher"), *kids],
                 [parent, dict(kids[0], framework_id="elsewhere"), *kids[1:]],
                 [parent, dict(kids[0], course_id="compacted"), *kids[1:]]):
        assert prepare_state_rows(*scope, rows) == rows


@pytest.mark.parametrize("marker,domain,title", [
    ("[1]", "Grade Level Standards", "Historical Thinking"),
    ("[0]", "Geography—Eastern Hemisphere", "Geography—Eastern Hemisphere"),
])
def test_oregon_science_requires_matching_social_outline(marker, domain, title):
    cfg = dict(state_code="OR", grade_level="7")
    heading = row(marker, title, domain=domain, **cfg)
    history = child(heading, "7.1", "Locate a historical landmark.")
    science = row("7.1", "Compare organisms.", **cfg)
    raw = [science, heading, history]
    scope = "OR", "7", "Science"
    kept, disputes, _ = state_selection(*scope, raw)
    assert not disputes and [item["standard_id"] for item in kept] == [science["standard_id"]]
    assert standard_details(["7.1"], *scope, course={"standards": [history]})["7.1"] == history
    for changes in [dict(parent_id=None), dict(domain="Life Science"), dict(course_id="mine"),
                    dict(uploaded_by="teacher"), dict(tier="custom"), dict(framework_id="wrong")]:
        assert not excluded_reason(dict(history, **changes))
        assert state_selection(*scope, [science, heading, dict(history, **changes)])[1] == ["7.1"]
    assert state_selection(*scope, [science, dict(heading, description="Earth"), history])[1] == ["7.1"]
    assert state_selection(*scope, [*raw, row("7.1", "Other science.", **cfg)])[1] == ["7.1"]


def test_maine_heading_and_lowercase_parts_need_complete_published_coverage(monkeypatch):
    cfg = dict(state_code="ME", grade_level="6-8")
    scope = "ME", "6", "Science"
    heading = row("A.", "Unifying Themes", **cfg)
    topic = child(heading, "A1", "Systems.")
    a, b = (child(topic, "[2]", title) for title in ("Weather", "Energy"))
    first = child(a, "a.", "Measure rain.")
    second = child(b, "a.", "Use a thermometer.")
    printed = row("MS-PS1-1", "Measure.", **cfg)
    raw = [printed, heading, topic, a, b, first, second]
    _publish(monkeypatch, *scope, {printed["code"]: "Measure."})
    kept, disputes, _ = state_selection(*scope, raw)
    assert not disputes and "A." not in {r["code"].upper() for r in kept}
    assert state_selection(*scope, raw[1:])[1] == ["A."]
    for changes in [dict(parent_id=None), dict(code="A."), dict(course_id="mine"),
                    dict(uploaded_by="teacher"), dict(tier="custom"), dict(framework_id="other")]:
        assert state_selection(*scope, [*raw[:-1], dict(second, **changes)])[1] == ["A."]


@pytest.mark.parametrize("state,grade,code", [("OR", "7", "7.1"), ("ME", "6", "A.")])
def test_typed_outline_does_not_fall_through_to_national(monkeypatch, state, grade, code):
    cur = LocalCursor()
    try:
        cur.conn.execute("INSERT INTO standards_frameworks VALUES ('I','Public','state',?,1,NULL,NULL)", (state,))
        cur.add("N", "National.", grade, "Science", code)
        cur.add("I", "Imported.", grade, "Science", code)
        monkeypatch.setattr("src.lms_agents.tools.curriculum_units._fetch_rows", lambda *args: [])

        def typed():
            return resolve_standard_rows(cur, [code], teacher_id="teacher", state_code=state,
                                         grade=grade, subject="Science")
        assert not typed()
        cur.add("private", "Teacher selection.", grade, "Science", code)
        assert typed()[code]["description"] == "Teacher selection."
    finally:
        cur.conn.close()
