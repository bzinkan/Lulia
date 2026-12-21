"""One literal statement may win a lookup collision, never an inferred edition or crosswalk."""
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

from psycopg2.extras import RealDictCursor
import pytest

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_coverage import publication_choice, state_selection
from src.lms_agents.tools.standards_match import code_key, resolve_standard_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest
from src.lms_agents.tools.topic_standards import find_typed
from tests.test_curriculum_tabs import _room, _url, lists


def _publish(monkeypatch, state, grade, subject, wording):
    name = REFERENCE[state, grade, subject]
    pub = PUBLICATIONS[name]
    monkeypatch.setitem(PUBLICATIONS, name, replace(
        pub, codes={grade: frozenset(wording)},
        wording={grade: {c: wording_digest(t) for c, t in wording.items()}}))


@pytest.mark.parametrize("state,subject,code,alias", [
    ("NC", "ELA", "RL.3.1", "CCSS.ELA-Literacy.RL.3.1"),
    ("MA", "Math", "3.OA.A.1", "CCSS.Math.Content.3.OA.A.1"),
    ("OK", "Science", "3.LS1.1", "3-LS1-1"),
])
def test_only_one_literal_code_in_the_same_public_list_can_win(monkeypatch, state, subject, code, alias):
    row = dict(standard_id="right", framework_id="one", state_code=state, grade_level="3",
               tier="state", subject=subject, code=code, description="Use two examples.")
    second = dict(row, standard_id="other", code=alias, description="Use three examples.")
    scope = state, "3", subject
    _publish(monkeypatch, *scope, {code: row["description"]})
    for rows in ([row, second], [second, row]):
        picked, conflicts, matches = state_selection(*scope, rows)
        assert [r["standard_id"] for r in picked] == ["right"]
        assert not conflicts and matches == [code_key(code)]
    assert publication_choice(*scope, [dict(row, description="Wrong"), dict(second, description=row["description"])]) is None
    for change in [dict(subject="Music"), dict(grade_level="3-5"), dict(state_code="IA"),
                   dict(tier="custom"), dict(uploaded_by="another"), dict(framework_id="another"),
                   dict(code="RL.3.9"), dict(code="CCSS.Math." + code)]:
        assert publication_choice(*scope, [row, dict(second, **change)]) is None
    _publish(monkeypatch, *scope, {code: row["description"], alias.upper(): "Another objective."})
    assert publication_choice(*scope, [row, second]) is None


def test_lookups_keep_the_source_spelling_and_do_not_relabel_an_explicit_alias(lists, monkeypatch):
    teacher, cid, client, sql = _room("aliasreview", grade="3", state="NC", subject="ELA")
    code = "RL.3." + str(uuid4().int % 100000000)
    alias = "CCSS.ELA-Literacy." + code
    text = "Use two details from the story."
    _publish(monkeypatch, "NC", "3", "ELA", {code: text})
    fid = lists("state", [(code, text, "3", "ELA", "Literature"), (alias, "Different text.", "3", "ELA", "Literature"),
                           (code, "Use five details.", "3", "ELA", "Literature")], state="NC")
    scope = dict(state_code="NC", grade="3", subject="ELA", teacher_id=teacher["teacher_id"])
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for lookup in (resolve_standard_rows, find_typed):
            results = lookup(cur, [alias, code], **scope)
            assert list(results) == [code] and results[code]["description"] == text
        review = client.get(_url(cid, "/state-standards")).json()
        assert [r["code"] for u in review["units"] for r in u["standards"] if code_key(r["code"]) == code] == [code]
        # The clean catalog can drop a standard under a noninstructional parent.
        sql("""WITH h AS (INSERT INTO standards (framework_id, code, description, grade_level, subject)
               VALUES (%s, '[1]', 'Learning Progression', '3', 'ELA') RETURNING standard_id)
               UPDATE standards SET parent_id = h.standard_id FROM h WHERE framework_id=%s AND description=%s""",
            fid, fid, text)
        assert not resolve_standard_rows(cur, [code], **scope)


def test_compare_only_a_current_conflict_in_an_owned_class(lists, monkeypatch):
    teacher, cid, client, sql = _room("compareentries", grade="3", state="NC", subject="ELA")
    _, other, foreign, _ = _room("otherentries", grade="3", state="NC", subject="ELA")
    code = "RL.3." + str(uuid4().int % 100000000)
    one = (code, "Compare two stories.", "3", "ELA", "Literature")
    two = (code, "Explain the setting.", "3", "ELA", "Literature")
    unique = code + "9"
    _publish(monkeypatch, "NC", "3", "ELA", {code: one[1]})
    lists("state", [one, one, (unique, "Other task.", "3", "ELA", "Other"),
                    (code, "Wrong grade", "4", "ELA", "Literature"),
                    (code, "Wrong subject", "3", "Math", "Numbers")], state="NC", name="First")
    lists("state", [two], state="NC", name="Second")
    hidden = [(code, "Do not expose", "3", "ELA", "Literature")]
    lists("state", hidden, state="WA")
    lists("custom", hidden, owner=teacher["teacher_id"])
    inactive = lists("state", hidden, state="NC")
    sql("UPDATE standards_frameworks SET is_active=false WHERE framework_id=%s", inactive)
    url = _url(cid, "/state-standards")
    params = dict(compare_code=code, state_code="nc")
    assert foreign.get(url, params=params).status_code == 403
    assert client.get(_url(other, "/state-standards"), params=params).status_code == 403
    assert client.get(url, params=dict(params, state_code="bad")).status_code == 422
    assert client.get(url, params=dict(params, state_code="WA")).status_code == 404
    assert client.get(url, params=dict(params, compare_code=unique)).status_code == 404
    assert client.get(url, params=dict(params, compare_code="CCSS.ELA-Literacy." + code)).status_code == 404
    response = client.get(url, params=params)
    assert response.status_code == 200
    data = response.json()
    assert data == client.get(url, params={"compare_code": code}).json()
    assert data["total"] == 2 and data["code"] == code and data["state_code"] == "NC"
    assert data["variants"] == [
        dict(code=code, description=one[1], framework_name="First", grade_level="3", count=2, wording="matched"),
        dict(code=code, description=two[1], framework_name="Second", grade_level="3", count=1, wording="changed"),
    ]
    assert client.get(url).json()["coverage"]["code_checks"][code] == "conflict"


@pytest.mark.parametrize("state,subject,code,alias", [
    ("NC", "ELA", "RL.3.42", "CCSS.ELA-Literacy.RL.3.42"),
    ("OK", "Science", "3.LS1.42", "3-LS1-42"),
])
def test_keyword_search_prefers_published_wording_and_blocks_alias_fallback(lists, monkeypatch, state, subject, code, alias):
    from src.lms_agents.tools.standards_match import match_topic, rank_topic_candidates

    text = "Identify a habitat."
    _publish(monkeypatch, state, "3", subject, {code: text})
    lists("state", [(code, text, "3", subject, "Topic"),
                    (alias, "Compare habitat and migration.", "3", subject, "Topic"),
                    (code, "Explain migration.", "4", subject, "Topic")], state=state)
    lists("national", [(code, "Describe migration.", "3", subject, "Topic")])
    scope = dict(state_code=state, grade="3", subject=subject)
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        _, rows = rank_topic_candidates(cur, "habitat migration", **scope)
        assert [(r["code"], r["description"], r["hits"]) for r in rows if code_key(r["code"]) == code_key(code)] == [
            (code, text, 1)]
        matches = match_topic(cur, "migration", use_haiku=False, **scope)["matches"]
        assert not any(code_key(r["code"]) == code_key(code) for r in matches)
        with conn.cursor() as plain:
            assert resolve_standard_rows(plain, [code], teacher_id=None, **scope)[code]["description"] == text


def test_compare_unindexed_elective(lists):
    _, cid, client, _ = _room("compareelective", grade="3", state="NC", subject="Music")
    code = "MU.3." + str(uuid4().int % 100000000)
    lists("state", [(code, text, "3", "Music", "Perform") for text in ("Perform a song.", "Sing in unison.")],
          state="NC")
    url = _url(cid, "/state-standards")
    assert client.get(url).json()["coverage"]["code_checks"][code] == "conflict"
    response = client.get(url, params={"compare_code": code}).json()
    assert [r["wording"] for r in response["variants"]] == ["unindexed", "unindexed"]


def test_topic_matching_omits_math_cluster_but_keeps_numbered_items(lists):
    from src.lms_agents.tools.standards_match import rank_topic_candidates

    teacher, cid, client, sql = _room("mathheading", grade="3", state="MA", subject="Math")
    fid = lists("state", [("3.OA.A", "Multiply quantities.", "3", "Math", "Operations"),
                          ("3.OA.A.1", "Multiply using an array.", "3", "Math", "Operations")], state="MA")
    sql("""UPDATE standards SET parent_id=(SELECT standard_id FROM standards WHERE framework_id=%s AND code='3.OA.A')
           WHERE framework_id=%s AND code='3.OA.A.1'""", fid, fid)
    data = client.get(_url(cid, "/state-standards")).json()
    assert [s["code"] for u in data["units"] for s in u["standards"] if s["code"].startswith("3.OA.A")] == ["3.OA.A.1"]
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        _, rows = rank_topic_candidates(cur, "multiply", state_code="MA", grade="3", subject="Math",
                                        teacher_id=teacher["teacher_id"])
        assert [r["code"] for r in rows if r["code"].startswith("3.OA.A")] == ["3.OA.A.1"]
