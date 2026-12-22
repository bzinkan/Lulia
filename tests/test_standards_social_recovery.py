"""The same public row is available under its proved subject and exact grade only."""
import asyncio
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg2.extras import RealDictCursor

from scripts import audit_standards as audit
from src.lms_agents.tools.create_catalog import browse_rows, reference
from src.lms_agents.tools.standards_match import resolve_standard_rows, rank_topic_candidates
from src.lms_agents.tools.standards_recovery import social_copy
from src.lms_agents.tools.standards_sources import SOURCE_HOLDS


def social(state="OR", **changes):
    code, text = {
        "OR": ("1.C.DP.4", "Define important concepts and values of civic life."),
        "IL": ("SS.1.EC.1", "Explain and give examples of when choices are made that something else is given up."),
        "CA": ("1.1", "Students describe the rights and individual responsibilities of citizenship."),
    }[state]
    return {"state_code": state, "subject": "Science", "grade_level": "1",
            "code": code, "tier": "state", "domain": {"OR": "Civics", "IL": "Economics", "CA": "A Child's Place in Time and Space"}[state],
            "description": text, "standard_id": str(uuid4()), "framework_id": str(uuid4()),
            "framework_name": "Historical import", **changes}


@pytest.mark.parametrize("state", ["IL", "OR"])
def test_checked_subject_scope_is_strict_and_never_mutates_public_rows(state, monkeypatch):
    row = social(state)
    assert social_copy(row) == dict(row, subject="Social Studies")
    assert row["subject"] == "Science"
    for change in ({"state_code": "UT"}, {"tier": "custom"}, {"tier": "national"}, {"course_id": "other"},
                   {"grade_level": "1-2"}, {"grade_level": "1-K"}, {"grade_level": "6"},
                   {"description": "Different."}, {"code": "1.C.DP.5"}, {"framework_id": None},
                   {"standard_id": None}, {"uploaded_by": "other"}, {"subject": "Math"}):
        assert social_copy(dict(row, **change)) is None
    if state == "OR":
        assert social_copy(dict(row, domain="Earth Science")) is None
    source = {"IL": "il-social-2025", "OR": "or-social-2024"}[state]
    monkeypatch.setitem(SOURCE_HOLDS, source, {row["code"]})
    assert social_copy(row) is None


def test_state_aliases_are_scoped_and_source_holds_apply_to_both_identifiers(monkeypatch):
    from src.lms_agents.tools.standards_scope import excluded_reason

    ca = social("CA")
    ma = social(state_code="MA", code="K.T1.2", grade_level="K",
                domain="Kindergarten: Many Roles in Living Learning and Working Together",
                description="Take on responsibilities and follow through on them, being helpful to and respectful "
                            "of others (e.g., volunteer for and carry out tasks in the classroom and at home).")
    for row, edition, printed in [(ca, "ca-history", "HSS-1.1"), (ma, "ma-social-2018", "HSS.K.T1.02")]:
        assert social_copy(row) == dict(row, subject="Social Studies")
        assert excluded_reason(row) == "other_subject_rows"
        assert excluded_reason(dict(row, domain="Physical Science")) is None
        assert not social_copy(dict(row, grade_level="2"))
        assert not social_copy(dict(row, description="Changed."))
        assert not social_copy(dict(row, tier="custom"))
        report = [c for c in audit.inventory([row], {})["cells"] if c["count"]]
        assert [(c["subject"], c["status"]) for c in report] == [("Social Studies", "unverified")]
        monkeypatch.setitem(SOURCE_HOLDS, edition, {printed})
        assert social_copy(row) is None


def test_california_does_not_guess_the_course_or_use_the_elective_grade():
    ca = social("CA", domain="Principles of American Democracy and Economics", grade_level="12", code="12.7",
                description="Students analyze and compare the powers and procedures of the national, state, "
                            "tribal, and local governments.")
    assert social_copy(ca) == dict(ca, subject="Social Studies")
    assert not social_copy(dict(ca, grade_level="9"))
    assert not social_copy(dict(ca, code="12.1"))


def test_audit_uses_both_sets_of_rows_and_keeps_real_conflicts():
    row = social()
    first = audit.inventory([row], {})
    assert [(x["key"], x["status"]) for x in first["cells"] if x["count"]] == [
        ("OR/1/Social Studies", "unverified")]
    native = dict(row, subject="Social Studies", description="Another meaning.", standard_id=str(uuid4()),
                  framework_id=str(uuid4()))
    other = dict(native, code="1.C.DP.7", standard_id=str(uuid4()))
    cell = next(c for c in audit.inventory([row, native, other], {})["cells"] if c["key"] == "OR/1/Social Studies")
    assert cell["status"] == "ambiguous" and cell["conflicting_codes"] == [row["code"]]
    assert cell["raw"] == 3
    assert not any(c["count"] for c in audit.inventory([dict(row, is_active=False)], {})["cells"])


@pytest.mark.parametrize("state,topic", [("IL", "choices"), ("OR", "civic"), ("CA", "citizenship")])
def test_teacher_selection_and_crew_revalidate_published_subject(state, topic, monkeypatch):
    from src.lms_agents.routers.standards import query_standards
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools.db import get_connection

    good = social(state)
    teacher = str(uuid4())
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("CREATE TEMP TABLE teachers (teacher_id uuid, state_code text) ON COMMIT DROP")
        cur.execute("INSERT INTO teachers VALUES (%s::uuid, %s)", (teacher, state))
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
            VALUES (%(framework_id)s, %(framework_name)s, %(tier)s, %(state_code)s, true, 2)""", good)
        for row in (good, dict(good, description="Changed statement.", standard_id=str(uuid4()))):
            cur.execute("""INSERT INTO standards (standard_id, framework_id, code, description, grade_level, subject, domain)
                VALUES (%(standard_id)s, %(framework_id)s, %(code)s, %(description)s, %(grade_level)s, %(subject)s, %(domain)s)""", row)
        for view in (False, True):
            result = asyncio.run(query_standards(
                state_code=state, grade="1", subject="Social Studies", tier="state", curriculum_view=view,
                framework_id=None, code=None, search=None, limit=1, offset=0, teacher_id=teacher, conn=conn))
            assert result["total"] == 1
            projected, = result["standards"]
            assert str(projected["standard_id"]) == good["standard_id"] and projected["subject"] == "Social Studies"
        assert not browse_rows(cur, state, "1", "Science")[-1]
        assert not browse_rows(cur, state, "2", "Social Studies")[-1]
        assert not browse_rows(cur, "UT", "1", "Social Studies")[-1]
        scope = dict(teacher_id=teacher, state_code=state, grade="1", subject="Social Studies")
        _, hits = rank_topic_candidates(cur, topic, **scope)
        assert [str(hit["standard_id"]) for hit in hits] == [good["standard_id"]]
        typed = resolve_standard_rows(cur, [good["code"]], **scope)
        assert typed[good["code"]]["standard_id"] == good["standard_id"]
        assert not resolve_standard_rows(cur, [good["code"]], **dict(scope, subject="Science"))
        monkeypatch.setattr(crew, "get_connection", lambda: SimpleNamespace(cursor=conn.cursor, close=lambda: None))
        order = dict(teacher_id=teacher, subject="Social Studies", grade_level="1",
                     browser_material={"video": True}, standards_origin="catalog", catalog_standards=[reference(projected)])
        answer, = crew.run_curriculum_agent(None, order)["standards"]
        assert answer["subject"] == "Social Studies" and answer["description"] == good["description"]
        cur.execute("SELECT DISTINCT subject FROM standards")
        assert cur.fetchall() == [{"subject": "Science"}]
        cur.execute("UPDATE standards SET description = 'Changed.'")
        with pytest.raises(ValueError, match="no longer available"):
            crew.run_curriculum_agent(None, order)


def test_oregon_kindergarten_uses_only_matching_non_disputed_public_rows():
    from src.lms_agents.tools.standards_coverage import classroom_coverage

    row = social(grade_level="K", code="K.C.PI.1", description="Explain the goals and purpose of public school.")
    recovered = social_copy(row)
    assert recovered == dict(row, subject="Social Studies")
    for change in ({"grade_level": "1"}, {"description": "Other."}, {"tier": "custom"}):
        assert social_copy(dict(row, **change)) is None
    for task in ("Create a representation of where you live, work, and play.",
                 "Use terms related to location, direction, and distance."):
        assert social_copy(dict(row, domain="Geography", code="K.G.GR.2", description=task)) is None
    review = classroom_coverage("OR", "K", "Social Studies", [recovered])
    assert review["count"] == 1 and review["status"] == "unverified"
    assert review["publication"]["source_review"] == ["K.G.GR.2"]
    assert review["publication"]["guidance_url"].endswith("#page=12")
