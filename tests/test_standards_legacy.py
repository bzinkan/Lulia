"""Read-only projections of archived list markers and public grade headings."""
from contextlib import closing
from uuid import uuid4

import pytest
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows
from src.lms_agents.tools.standards_scope import excluded_reason
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_curriculum_tabs import _room, _url, lists
from tests.test_publication_aliases import _publish
from tests.test_public_outlines import row, child


def test_legacy_letters_require_complete_grade_evidence_and_distinct_parents(monkeypatch):
    scope = "DE", "5", "Science"
    a = row("5-LS1-1", "Observe.", grade_level="5", state_code="DE")
    b = row("5-LS2-1", "Compare.", grade_level="5", state_code="DE")
    headings = [row("[1]", name, grade_level="5", state_code="DE") for name in ("Air", "Weather")]
    first, second = [child(p, "A.", "Measure " + p["description"]) for p in headings]
    _publish(monkeypatch, *scope, {a["code"]: a["description"], b["code"]: b["description"]})
    raw = [a, b, *headings, first, second]
    counts = {}
    cleaned, conflicts, matches = state_selection(*scope, raw, counts=counts)
    assert [v["code"] for v in cleaned] == ["5-LS1-1", "5-LS2-1"]
    assert not conflicts and not matches and counts["legacy_labels"] == 1
    assert first["code"] == "A."
    for bad in (raw[1:], raw[:-1] + [dict(second, parent_id=first["parent_id"])],
                raw[:-1] + [dict(second, parent_id=None)], raw[:-1] + [dict(second, tier="custom")],
                raw[:-1] + [dict(second, framework_id="other")],
                raw[:-1] + [dict(second, uploaded_by="teacher")]):
        assert state_selection(*scope, bad)[1] == ["A."]
    _publish(monkeypatch, *scope, {"A.": "Unknown."})
    assert state_selection(*scope, raw)[1] == ["A."]


@pytest.mark.parametrize("state,code,domain", [
    ("VT", "H&SS5-6:9", "History"), ("MD", "3.DA.S.01", "Data Analysis"),
    ("MD", "C", "Impacts of Computing"), ("MD", "AP", "Algorithms and Programming"),
    ("WA", "1B-A-2-1", "Algorithms and Programming")])
def test_subject_specific_labels_do_not_filter_teacher_or_cross_subject_copies(state, code, domain):
    s = row(code, state_code=state, domain=domain)
    assert excluded_reason(s) == "other_subject_rows"
    for change in (dict(subject="Social Studies"), dict(tier="custom"), dict(uploaded_by="teacher"),
                   dict(state_code="CT"), dict(domain="Matter and energy")):
        assert excluded_reason(dict(s, **change)) is None


def test_excluding_misfiled_children_does_not_expose_the_heading():
    parent = row("AP", "Section", state_code="MD", domain="Old headings")
    item = dict(child(parent, "3.AP.PD.01", "Write a program."), domain="Algorithms and Programming")
    assert state_selection("MD", "4", "Science", [parent, item])[0] == []


@pytest.mark.parametrize("state,subject,grade,label,parent,code,alias", [
    ("NC", "ELA", "3", "3", "RL.3", "RL.3.3", "CCSS.ELA-Literacy.RL.3.3"),
    ("OR", "Science", "9", "9-12", "HS.ESS3", "HS.ESS3.4", "HS-ESS3-4")])
def test_numbered_children_need_both_public_scope_and_source_identity(
        monkeypatch, state, subject, grade, label, parent, code, alias):
    scope = state, grade, subject
    heading = row(parent, "Shared heading", grade_level=label, state_code=state, subject=subject)
    correct = child(heading, code, "Explain.")
    other = dict(correct, parent_id=None, code=alias, standard_id="other", description="Other task.")
    _publish(monkeypatch, *scope, {code: "Explain."})
    result, blocked, matches = state_selection(*scope, [heading, correct, other])
    assert [x["standard_id"] for x in result] == [correct["standard_id"]]
    assert not blocked and matches
    for changed in (dict(tier="custom"), dict(framework_id="mismatch"), dict(description="Learning progression")):
        assert state_selection(*scope, [dict(heading, **changed), correct, other])[2] == []
    _publish(monkeypatch, *scope, {parent: "Parent.", code: "Explain."})
    assert not state_selection(*scope, [heading, correct, other])[2]


def test_private_lookup_and_curriculum_do_not_promote_legacy_labels(lists, monkeypatch):
    teacher, cid, client, sql = _room("legacylabel", grade="5", state="DE", subject="Science")
    code = "5-PS1-" + str(uuid4().int % 100000000)
    _publish(monkeypatch, "DE", "5", "Science", {code: "Use data."})
    fid = lists("state", [(code, "Use data.", "5", "Science", "Matter"),
                          ("[1]", "Topic one", "5", "Science", "Old"),
                          ("[2]", "Topic two", "5", "Science", "Old")], state="DE")
    sql("""INSERT INTO standards (framework_id, parent_id, code, description, grade_level, subject, domain)
           SELECT framework_id, standard_id, 'A.', description, grade_level, subject, domain
           FROM standards WHERE framework_id=%s AND code IN ('[1]', '[2]')""", fid)
    report = client.get(_url(cid, "/state-standards")).json()
    assert "list labels" in report["note"]
    assert [s["code"] for u in report["units"] for s in u["standards"]] == [code]
    scope = dict(state_code="DE", grade="5", subject="Science", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for lookup in (resolve_standard_rows, find_typed):
            assert list(lookup(cur, [code, "A."], **scope)) == [code]


@pytest.mark.parametrize("subject, state, heading, code", [
    ("Science", "UT", "4.1", "4.1.1"),
    ("Social Studies", "UT", "4.2", "4.2.3"),
    ("Science", "NE", "SC.4.13", "SC.4.13.4"),
    ("ELA", "GA", "4.T.T", "4.T.T.1"),
    ("ELA", "GA", "4.P.AC", "4.P.AC.1"),
])
def test_published_children_retain_their_own_code_and_original_scope(monkeypatch, subject, state, heading, code):
    scope = state, "4", subject
    parent = row(heading, "Section", state_code=state, subject=subject)
    objective = child(parent, code, "Compare two examples.")
    _publish(monkeypatch, *scope, {code: objective["description"]})
    result, blocked, _ = state_selection(*scope, [parent, objective])
    assert not blocked and [r["standard_id"] for r in result] == [objective["standard_id"]]
    assert parent["code"] == heading
    for extra in [child(parent, heading + ".99", "Not in this publication."),
                  dict(objective, grade_level="5"), dict(objective, tier="custom", uploaded_by="teacher")]:
        kept, _, _ = state_selection(*scope, [parent, objective, extra])
        assert [r["code"] for r in kept] == [heading]
    _publish(monkeypatch, *scope, {code: objective["description"], heading: "Section"})
    assert [r["code"] for r in state_selection(*scope, [parent, objective])[0]] == [heading]


@pytest.mark.parametrize("state, grade, label, code, domain, span", [
    ("CA", "10", "LS1.A", "HS-LS1-1", "Disciplinary Core Ideas", "9-12"),
    ("UT", "3", "a.", "3.2.1", "Archived topics", "3"),
])
def test_only_repeated_support_labels_outside_a_complete_public_list_are_omitted(
        monkeypatch, state, grade, label, code, domain, span):
    scope = state, grade, "Science"
    item = row(code, "Use data.", state_code=state, grade_level=span)
    _publish(monkeypatch, *scope, {code: "Use data."})
    headings = [row("[1]", title, grade_level=span, state_code=state, domain=domain)
                for title in ("First", "Second")]
    a, b = [child(h, label, "Study " + h["description"]) for h in headings]
    records = [item, *headings, a, b]
    counts = {}
    actual = state_selection(*scope, records, counts=counts)
    assert not actual[1] and counts["legacy_label_keys"] == [label.upper()]
    assert [r["code"] for r in actual[0]] == [code]
    assert state_selection(*scope, records[1:])[1] == [label.upper()]
    if state == "CA":
        assert state_selection(*scope, records[:-1] + [dict(b, domain="Biology")])[1] == [label]


@pytest.mark.parametrize("code,domain", [
    ("3.AP.A.01", "ALGORITHMS & PROGRAMMING"), ("6-8.NI.NCO.01", "Networks & the Internet"),
    ("5.DA.S.01", "Data & Analysis")])
def test_missouri_programming_requires_both_computing_code_and_domain(code, domain):
    item = row(code, state_code="MO", domain=domain)
    assert excluded_reason(item) == "other_subject_rows"
    for fields in [dict(code="5.ESS2.B.1"), dict(domain="Weather"), dict(subject="Computer Science"),
                   dict(tier="custom"), dict(uploaded_by="teacher")]:
        assert excluded_reason(dict(item, **fields)) is None
