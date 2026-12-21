"""A list label is meaningful inside its own objective, never a statewide identifier."""
from contextlib import closing
from uuid import uuid4

from psycopg2.extras import RealDictCursor
import pytest

from scripts.audit_standards import inventory
from src.lms_agents.tools.curriculum_units import load_state_units, standard_details
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_coverage import state_selection
from src.lms_agents.tools.standards_match import resolve_standard_rows, rank_topic_candidates
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_curriculum_tabs import _room, _url, lists


def row(code="4.1", text="Observe the minerals.", **scope):
    return dict(dict(standard_id=str(uuid4()), code=code, framework_id="public", state_code="CT",
                     subject="Science", grade_level="4", description=text,
                     framework_name="Public", tier="state", domain="Earth Science"), **scope)


def child(parent, marker, text):
    return dict(parent, standard_id=str(uuid4()), code=marker, description=text,
                parent_id=parent["standard_id"])


@pytest.mark.parametrize("state,subject,code,marker", [
    ("CT", "Science", "4.1", "1."), ("DC", "Science", "4.3.", "1."),
    ("TX", "Math", "(4.9)", "(A)"), ("VA", "Math", "4.6", "a)"),
])
def test_keep_each_objective_under_its_own_printed_code(state, subject, code, marker):
    first = row(code, state_code=state, subject=subject)
    second = row(code.replace(".", ".1", 1), "Explain a pattern.", state_code=state, subject=subject)
    parts = [child(first, marker, "Use a scale."), child(second, marker, "Make a sketch.")]
    raw = [*parts, second, first]
    for ordered in (raw, raw[::-1]):
        kept, conflicts, matches = state_selection(state, "4", subject, ordered)
        assert conflicts == matches == []
        assert {r["code"]: r["description"] for r in kept} == {
            code: f"Observe the minerals. {marker} Use a scale.",
            second["code"]: f"Explain a pattern. {marker} Make a sketch."}
        assert {r["standard_id"] for r in kept} == {first["standard_id"], second["standard_id"]}
        assert first["description"] == "Observe the minerals."


@pytest.mark.parametrize("change", [dict(grade_level="3-5"), dict(framework_id="other"), dict(subject="Math"),
                                    dict(tier="custom"), dict(uploaded_by="owner"), dict(state_code="MA"),
                                    dict(description=""), dict(code="4.1.a")])
def test_do_not_attach_an_incomplete_or_mixed_list(change):
    parent = row()
    raw = [parent, child(parent, "1.", "First."), dict(child(parent, "2.", "Other."), **change)]
    kept, _, _ = state_selection("CT", "4", "Science", raw)
    assert all(s["code"] != "4.1" for s in kept)


def test_ambiguous_legacy_parents_and_duplicate_labels_remain_open():
    first, second = row(), row()
    a, b = child(first, "1.", "Look."), child(second, "1.", "Listen.")
    for raw in ([first, second, a, b], [first, a, dict(b, parent_id=first["standard_id"])]):
        kept, conflicts, _ = state_selection("CT", "4", "Science", raw)
        assert conflicts == ["1."] and [s["code"] for s in kept] == ["1."]


def test_a_bullet_does_not_promote_its_heading_or_authorize_a_national_fallback():
    from scripts.audit_standards import review_html

    heading = row(text="Topics")
    records = [dict(heading, tier="national", state_code=None), heading, child(heading, "•", "A topic.")]
    report = inventory(records)
    cell = next(r for r in report["cells"] if r["key"] == "CT/4/Science")
    assert cell["count"] == 0 and cell["status"] == cell["catalog"] == "unavailable"
    assert '"uncoded_markers":1' in review_html(report, "database")


def test_audit_counts_unusable_markers_and_preserves_numeric_expectations():
    records = [row("•"), row("-"), row("4."), row("A."), row("4.2", domain="Earth Science")]
    cell = next(r for r in inventory(records)["cells"] if r["key"] == "CT/4/Science")
    assert cell["raw"] == 5 and cell["count"] == 3 and cell["uncoded_markers"] == 2


@pytest.mark.parametrize("state,other", [
    ("VA", "Virginia Studies"), ("IL", "4th Grade ILSSS"), ("AL", "Citizen of a Digital Culture"),
    ("OR", "Social Science Analysis"), ("MA", "High School World History II"),
    ("AZ", "Concept: Algorithms and Programming (AP)"), ("GA", "Digital Citizen"),
    ("CA", "Historical and Social Sciences Analysis Skills"),
])
def test_misfiled_science_records_do_not_conceal_real_disagreements(state, other):
    science = row(state_code=state)
    history = row(text="Study the election.", state_code=state, domain=other)
    kept, conflicts, _ = state_selection(state, "4", "Science", [history, science])
    assert not conflicts and [x["standard_id"] for x in kept] == [science["standard_id"]]
    competing = row(text="Describe erosion.", state_code=state, domain="Science in Personal and Social Perspectives")
    assert state_selection(state, "4", "Science", [science, history, competing])[1] == ["4.1"]
    assert state_selection(state, "4", "Science", [history])[0] == []


def test_public_filter_preserves_private_national_and_explicit_course_selections():
    from src.lms_agents.tools.standards_scope import prepare_state_rows

    history = row(state_code="VA", domain="Civics")
    protected = [dict(history, **change) for change in [
        dict(tier="custom"), dict(tier="national"), dict(uploaded_by="teacher"),
        dict(state_code="CT"), dict(subject="Social Studies"), dict(domain="History of Earth")]]
    assert prepare_state_rows("VA", "4", "Science", [history, *protected]) == protected
    assert standard_details(["4.1"], "VA", "4", "Science", course={"standards": [history]})["4.1"]["domain"] == "Civics"


def test_typed_keyword_and_shelf_share_scoped_text_without_fallback(lists):
    teacher, cid, client, sql = _room("scopecodes", state="VA", grade="4", subject="Science")
    prefix = "4." + str(uuid4().int % 100000)
    other = prefix + "1"
    code = prefix + "2"
    text = "Observe the graniteminerals."
    wrong = "Explain votingballots."
    lists("national", [(other, "A national entry.", "4", "Science", "Earth")])
    lists("state", [(code, text, "4", "Science", "Earth"), (code, wrong, "4", "Science", "Civics"),
                    (other, wrong, "4", "Science", "Civics")], state="VA")
    scope = dict(state_code="VA", grade="4", subject="Science", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for lookup in (resolve_standard_rows, find_typed):
            found = lookup(cur, [other, code], **scope)
            assert list(found) == [code] and found[code]["description"] == text
        _, ranked = rank_topic_candidates(cur, "votingballots", **scope, limit=5)
        assert not any(hit["description"] == wrong for hit in ranked)
    review = client.get(_url(cid, "/state-standards")).json()
    assert "another subject" in review["note"]
    assert [s["description"] for u in review["units"] for s in u["standards"] if s["code"] in {code, other}] == [text]
    from src.lms_agents.crews.assignment_crew import run_curriculum_agent
    fallback = run_curriculum_agent(None, dict(teacher_id=scope["teacher_id"], subject="Science", grade_level="4"))
    assert wrong not in [s["description"] for s in fallback["standards"]]
    assert other not in [s["code"] for s in fallback["standards"]]


def test_numbered_detail_available_to_planning_and_typed_lookup(lists):
    teacher, cid, client, sql = _room("scopeoutline", state="CT", grade="4", subject="Science")
    code = "4." + str(10000 + uuid4().int % 10000)
    fid = lists("state", [(code, "Compare rocks.", "4", "Science", "Earth")], state="CT")
    for marker in ("10.", "2."):
        sql("""INSERT INTO standards (framework_id, parent_id, code, description, grade_level, subject, domain)
               SELECT framework_id, standard_id, %s, %s, grade_level, subject, domain
               FROM standards WHERE framework_id=%s AND code=%s""", marker, "Task " + marker, fid, code)
    expected = "Compare rocks. 2. Task 2. 10. Task 10."
    scope = dict(state_code="CT", grade="4", subject="Science", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for lookup in (resolve_standard_rows, find_typed):
            found = lookup(cur, [code, "2."], **scope)
            assert list(found) == [code] and found[code]["description"] == expected
    selected = load_state_units("CT", "4", "Science")
    assert [s["description"] for s in selected["standards"] if s["code"] == code] == [expected]
    from src.lms_agents.crews.assignment_crew import run_curriculum_agent
    from src.lms_agents.tools.create_catalog import reference
    ref = reference(next(s for s in selected["standards"] if s["code"] == code))
    order = dict(teacher_id=teacher["teacher_id"], subject="Science", grade_level="4",
                 standards_ids=[code], catalog_standards=[ref])
    assert run_curriculum_agent(None, order)["standards"][0]["description"] == expected
    with pytest.raises(ValueError, match="no longer available"):
        run_curriculum_agent(None, {**order, "catalog_standards": [{**ref, "description": expected + " Edited."}]})
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        _, matches = rank_topic_candidates(cur, "Task", **scope)
        assert any(r["code"] == code and r["description"] == expected for r in matches)
    # A repeated child label makes the sibling set ambiguous. Do not
    # subsequently teach the heading or the other leftover list label.
    sql("""INSERT INTO standards (framework_id, parent_id, code, description, grade_level, subject, domain)
           SELECT framework_id, standard_id, '2.', 'Different.', grade_level, subject, domain
           FROM standards WHERE framework_id=%s AND code=%s""", fid, code)
    with pytest.raises(ValueError, match="no longer available"):
        run_curriculum_agent(None, order)
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for lookup in (resolve_standard_rows, find_typed):
            assert not lookup(cur, [code, "10.", "2."], **scope)
