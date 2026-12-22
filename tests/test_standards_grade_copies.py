"""Printed grade copies remain scoped to a single complete public outline."""
from copy import deepcopy
from dataclasses import replace

import pytest

from src.lms_agents.tools.standards_coverage import coverage_for, same_public_prose, state_selection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, SOURCE_HOLDS, wording_digest
from tests.test_public_outlines import child, row


@pytest.mark.parametrize(("code", "grade", "state", "subject", "a", "b"), [
    ("1.ESS1", "1", "TN", "Science", "Earth’s Place in the Universe", "Earth's Place in the Universe"),
    ("1.G.A.2", "1", "RI", "Math", "Two quarter- circles.", "Two quarter-circles."),
    ("1.1", "1", "FL", "Social Studies", "Locate the globes .", "Locate the globes."),
    ("LS1-4-2", "4", "ID", "Science", "Respond in differentways.", "Respond in different ways."),
    ("8.G.A", "8", "ID", "Math", "Use trans- parencies.", "Use transparencies."),
    ("K.NBT.A", "K", "LA", "Math", "Use numbers 11—19 to count.", "Use numbers 11–19 to count."),
    ("M06.A-N.3.1.2", "6", "PA", "Math", "Try – ( – 3) = 3; compare.", "Try –(–3) = 3; compare."),
])
def test_bounded_prose(code, grade, state, subject, a, b):
    one = row(code, a, state_code=state, subject=subject, grade_level=grade)
    two = dict(one, standard_id="second", description=b)
    assert same_public_prose([one, two]) and same_public_prose([two, one])
    alias = dict(one, code="CCSS.Math.Content." + code)
    assert same_public_prose([alias, two]) == (subject == "Math")
    assert same_public_prose([two, alias]) == (subject == "Math")
    for change in [dict(grade_level="K-12"), dict(tier="custom"), dict(uploaded_by="t"), dict(course_id="c"),
                   dict(domain="Other"), dict(framework_id="x"), dict(description=b + "!"), dict(code="alt")]:
        assert not same_public_prose([one, dict(two, **change)])


@pytest.mark.parametrize(("a", "b"), [
    ("Measure 5' in feet.", "Measure 5’ in feet."), ("Area x2", "Area x²"), ("Round 1.25", "Round 125"),
    ("No more", "Nomore"), ("This is a line segment 1–20.", "This is a line segment 1—20."),
])
def test_operators_stay_exact(a, b):
    one = row("4.1", a)
    assert not same_public_prose([one, dict(one, standard_id="second", description=b)])


def test_agreeing_ohio_science_leaf_with_second_printed_copy(monkeypatch):
    scope = ("OH", "1", "Science")
    code, text = "1.ESS.2", "Water on Earth is present in many forms."
    def root(marker):
        return row(marker, "Earth and Space Science", state_code="OH", grade_level="1",
                   domain="Earth and Space Science")
    strand, repeated, old = root("[0]"), root("[0]"), root("ESS")
    chosen = child(strand, code, text)
    copy = child(repeated, code, text.replace(" is", "\nis"))
    topic = child(old, "[1]", "Sun, Energy and Weather")
    rows = [strand, chosen, repeated, copy, child(copy, "[2]", "Extra guidance."),
            old, topic, child(topic, code, "Earlier wording.")]
    saved = deepcopy(rows)
    for entries in (rows, rows[::-1]):
        selected, blocked, matches = state_selection(*scope, entries)
        assert not blocked and matches == [code]
        assert [r["standard_id"] for r in selected if r["code"] == code] == [chosen["standard_id"]]
        assert coverage_for(*scope, selected, source_matches=matches)["status"] == "unverified"
    assert rows == saved
    for index, change in [(2, {"description": "Wrong heading"}), (4, {"parent_id": "x", "code": code}),
                          (1, {"course_id": "other"}), (1, {"uploaded_by": "teacher"}),
                          (0, {"parent_id": strand["standard_id"]}), (2, {"framework_id": "other"}),
                          (1, {"description": text + " Not the same."})]:
        damaged = deepcopy(rows)
        damaged[index].update(change)
        assert code not in state_selection(*scope, damaged)[2]
    name = REFERENCE[scope]
    with monkeypatch.context() as m:
        m.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], edition="future"))
        assert not state_selection(*scope, rows)[2]
    monkeypatch.setitem(SOURCE_HOLDS, name, {code})
    assert not state_selection(*scope, rows)[2]


@pytest.mark.parametrize(("state", "grade", "subject", "code"), [
    ("IN", "3", "Math", "3.G.1"),
    ("KS", "9", "ELA", "RI.9-10.2"),
    ("LA", "2", "ELA", "RI.2.2"),
    ("TN", "5", "Math", "5.G.A.2"),
])
def test_parallel_strands_only_confirm_a_printed_leaf(monkeypatch, state, grade, subject, code):
    from src.lms_agents.tools.standards_leaf_copies import repeated_leaf_choices
    label = "9-10" if state == "KS" else grade
    scope = state, grade, subject
    name = REFERENCE[scope]
    pub = PUBLICATIONS[name]
    text = "Identify the key relationship."
    assert code in pub.wording[grade]
    monkeypatch.setitem(PUBLICATIONS, name, replace(pub, wording={grade: {code: wording_digest(text)}}))
    rows = []
    group = []

    def path(title, levels, *, marker=code, words=text, top="[0]"):
        item = row(top, title, state_code=state, subject=subject, grade_level=label, domain=title)
        rows.append(item)
        for token, heading in levels:
            item = child(item, token, heading)
            rows.append(item)
        leaf = child(item, marker, words)
        rows.append(leaf)
        group.append(leaf)
        return leaf

    if state == "IN":
        element = path("Geometry", [], top="G")
        rows.append(child(element, code + "a", "Additional guidance"))
        path("Geometry", [("3.G", "Analyze figures")])
        preferred = element
        path("Geometry", [], words="Previous text")
        path("Geometry", [], words="Previous text")
    elif state == "KS":
        path("Reading: Informational", [("[1]", "Key ideas")])
        preferred = path("Grades 9-10", [("[1]", "Reading: Informational"), ("[2]", "Key ideas")])
        path("Earlier edition", [], words="Previous text")
    elif state == "LA":
        path("Reading Standards for Informational Text", [("[1]", "Key Ideas")])
        preferred = path("Reading: Informational Text - Key Ideas", [("RI.2", "Central ideas")])
        path("Reading", [], marker="CCSS.ELA-Literacy." + code, words="Previous text")
    else:
        path("Geometry", [("5.G.A", "Graph points")])
        preferred = path("Grade 5", [("[1]", "Geometry"), ("5.G.A", "Graph points")])
        path("Geometry", [], marker="CCSS.Math.Content." + code, words="Previous text")

    def check():
        return repeated_leaf_choices(*scope, rows, {code: group})

    assert check() == {preferred["standard_id"]: code}
    if state == "IN":
        assert state_selection(*scope, rows)[2] == [code]
        rows[2]["code"] = code + ".9"
        assert not check()
        rows[2]["code"] = code + "a"
    group.reverse()
    assert check() == {preferred["standard_id"]: code}
    preferred["parent_id"] = "missing"
    assert not check()
