"""A real, isolated PostgreSQL transition. No external calls or actual approvals."""
from dataclasses import replace
from contextlib import closing
from uuid import uuid4

import psycopg2
from psycopg2.extras import RealDictCursor
import pytest

from scripts import activate_reviewed_standards as activation, audit_standards as audit
from scripts import spot_check_standards as spot, stage_standards_editions as stage
from src.lms_agents.tools import course_standards, create_catalog, standards_sources as sources
from src.lms_agents.tools import standards_coverage as coverage, standards_match as match
from src.lms_agents.tools.db import _db_kwargs
from tests.test_standards_spot_checks import staged as staged  # noqa: F401


@pytest.fixture
def catalog(staged, monkeypatch):
    batch, _, _ = staged
    batch.state = "OH"
    for key in list(sources.REFERENCE):
        if key[0] == "OH":
            monkeypatch.delitem(sources.REFERENCE, key)
    for source in batch.publications:
        key = source["id"]
        monkeypatch.setitem(sources.PUBLICATIONS, key, replace(sources.PUBLICATIONS[key], state="OH"))
        for grade in source["grades"]:
            monkeypatch.setitem(sources.REFERENCE, ("OH", grade, source["subject"]), key)
    with closing(psycopg2.connect(**_db_kwargs())) as conn, conn.cursor() as cur:
        for table in ("standards_frameworks", "standards"):
            cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS)")
        cur.execute("""CREATE TEMP TABLE teachers (teacher_id uuid, state_code text, workspace_environment text);
            CREATE TEMP TABLE teacher_courses (course_id uuid, teacher_id uuid, name text, subject text);
            CREATE TEMP TABLE classes (class_id uuid, teacher_id uuid, course_id uuid, grade_level text);
            CREATE TEMP TABLE course_standard_selections (course_id uuid, state_code text, standard_ids uuid[]);
            CREATE TEMP TABLE class_standards_taught (class_id uuid, standard_code text, taught_at date)""")
        candidate = stage.insert_candidate(conn, batch)
        original = list(audit.catalog_rows(conn, candidate))
        rec = spot.pending_record(batch, candidate, original)
        rec.update(reviewer="Simulation", reviewed_at="2026-01-01")
        for sample in rec["samples"].values():
            sample["codes"] = dict.fromkeys(sample["codes"], True)
        receipts = {"state_batches": {"OH": rec}}
        monkeypatch.setattr(coverage, "reviews", lambda: receipts)
        monkeypatch.setattr(audit, "reviews", lambda: receipts)
        # Fake vectors on temporary tables only. The public database stays untouched.
        cur.execute("UPDATE pg_temp.standards SET embedding=%s::vector", ([1.0] * 1024,))
        old, owner, course, cls, selected = (str(uuid4()) for _ in range(5))
        cur.execute("""INSERT INTO pg_temp.standards_frameworks
            (framework_id, name, tier, state_code, is_active, priority)
            VALUES (%s, 'Existing Ohio', 'state', 'OH', TRUE, 2)""", (old,))
        for code, subject, grade, row_id in [
            ("12.SCIENCE.1", "Science", "12", selected),
            ("7.MATH.1", "Math", "6-8", str(uuid4())),
            ("ART.1", "Arts", "7", str(uuid4())),
        ]:
            cur.execute("""INSERT INTO pg_temp.standards
                (standard_id, framework_id, subject, grade_level, code, description)
                VALUES (%s,%s,%s,%s,%s,'An earlier edition of this skill.')""",
                        (row_id, old, subject, grade, code))
        cur.execute("""INSERT INTO pg_temp.teachers VALUES (%s,'OH','high_school');
            INSERT INTO pg_temp.teacher_courses VALUES (%s,%s,'Science','Science');
            INSERT INTO pg_temp.classes VALUES (%s,%s,%s,'12');
            INSERT INTO pg_temp.course_standard_selections VALUES (%s,'OH',ARRAY[%s::uuid]);
            INSERT INTO pg_temp.class_standards_taught VALUES (%s,'12.SCIENCE.1','2026-03-01')""",
                    (owner, course, owner, cls, owner, course, course, selected, cls))
        conn.commit()
        yield conn, old, candidate, owner, cls, selected, rec


def test_switch_keeps_ohio_history_exact_and_uncovered_grades(catalog):
    conn, old, candidate, owner, cls, selected, rec = catalog
    assert activation.review(conn, candidate, replace=old) == ("OH", 5)
    conn.rollback()

    def pick(cur, grade, subject):
        return create_catalog.browse_rows(cur, "OH", grade, subject)[-1]

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        assert pick(cur, "7", "Math")[0]["framework_id"] == old
        assert activation.review(conn, candidate, replace=old, apply=True) == ("OH", 5)
        cur.execute("SELECT framework_id FROM pg_temp.standards_frameworks WHERE is_active")
        assert cur.fetchall() == [{"framework_id": candidate}]
        choices = pick(cur, "7", "Math")
        assert len(choices) == 8 and all(r["framework_id"] == candidate for r in choices)
        assert coverage.classroom_coverage("OH", "7", "Math", choices, cursor=cur)["status"] == "spot_checked"
        for grade in ("6", "7", "8"):
            expected = candidate if grade == "7" else old
            assert pick(cur, grade, "Math")[0]["framework_id"] == expected
            found = match.resolve_standard_rows(cur, ["7.MATH.1"], teacher_id=owner,
                                                state_code="OH", grade=grade, subject="Math")
            assert found["7.MATH.1"]["framework_id"] == expected
        current = course_standards.course_catalog(cur, owner, cls, include_available=True)
        assert [r["standard_id"] for r in current["standards"]] == [selected]
        assert current["standards"][0]["description"] == "An earlier edition of this skill."
        assert selected in {r["standard_id"] for r in current["available_standards"]}
        assert selected not in current["suggested_standard_ids"]
        assert any(r["framework_id"] == candidate for r in current["available_standards"])
        cur.execute("SELECT * FROM pg_temp.class_standards_taught")
        mark = cur.fetchone()
        assert (mark["class_id"], mark["standard_code"], str(mark["taught_at"])) == (cls, "12.SCIENCE.1", "2026-03-01")
        cur.execute("SELECT catalog_grades FROM pg_temp.standards WHERE subject='Arts'")
        assert cur.fetchone()["catalog_grades"] is None
        report = audit.inventory(audit.catalog_rows(conn, None))
        assert report["summary"]["spot_checked"] == 5
        assert report["summary"]["unverified"] == 2
        cur.execute("DELETE FROM pg_temp.course_standard_selections")
        current = course_standards.course_catalog(cur, owner, cls, include_available=True)
        assert selected not in {r["standard_id"] for r in current["available_standards"]}
        conn.rollback()
        assert pick(cur, "7", "Math")[0]["framework_id"] == old


@pytest.mark.parametrize("issue", ["missing vector", "drift", "wrong import", "no replace", "failure", "multiple"])
def test_switch_refuses_unsafe_or_implicit_replacement(catalog, issue):
    conn, old, candidate, _, _, _, record = catalog
    with conn.cursor() as cur:
        if issue == "missing vector":
            cur.execute("UPDATE pg_temp.standards SET embedding=NULL WHERE subject='ELA'")
        if issue == "drift":
            cur.execute("UPDATE pg_temp.standards SET description='Unexpected' WHERE subject='ELA'")
        if issue == "multiple":
            cur.execute("""INSERT INTO pg_temp.standards_frameworks (name, tier, state_code, priority)
                            VALUES ('Other', 'state', 'OH', 2)""")
        if issue == "failure":
            codes = next(iter(record["samples"].values()))["codes"]
            codes[next(iter(codes))] = False
        current = str(uuid4()) if issue == "wrong import" else (None if issue == "no replace" else old)
        with pytest.raises(ValueError):
            activation.review(conn, candidate, replace=current, apply=True, keep_unreviewed=issue == "failure")
        cur.execute("SELECT is_active FROM pg_temp.standards_frameworks WHERE framework_id=%s", (candidate,))
        assert cur.fetchone() == (False,)
        cur.execute("SELECT count(*) FROM pg_temp.standards WHERE catalog_grades IS NOT NULL")
        assert cur.fetchone() == (0,)


def test_partial_batch_keeps_held_list_imported(catalog, monkeypatch):
    conn, old, candidate, *_ = catalog
    monkeypatch.setitem(sources.SOURCE_REVIEW, "example-Math", {"7.MATH.1"})
    with pytest.raises(ValueError, match="OH/7/Math"):
        activation.review(conn, candidate, replace=old, apply=True)
    assert activation.review(conn, candidate, replace=old, apply=True, keep_unreviewed=True) == ("OH", 4)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        rows = create_catalog.browse_rows(cur, "OH", "7", "Math")[-1]
        assert len(rows) == 1 and rows[0]["framework_id"] == old
        assert {r["framework_id"] for r in create_catalog.browse_rows(cur, "OH", "7", "Science")[-1]} == {candidate}


def test_seed_cannot_flatten_or_undo_a_switched_state(catalog, tmp_path):
    from scripts import prod_seed, standards_seed
    conn, old, candidate, *_ = catalog
    prod_seed.export_bundle(conn, tmp_path / "before", ["OH"], candidates=[candidate])
    activation.review(conn, candidate, replace=old, apply=True)
    conn.commit()  # Only session-local pg_temp tables.
    for profile in (False, True):
        with pytest.raises(standards_seed.SeedError, match="OH already switched"):
            prod_seed.export_bundle(conn, tmp_path / f"after-{profile}", ["OH"], standards_only=profile)
        conn.rollback()
    with pytest.raises(standards_seed.SeedError, match="OH already switched"):
        prod_seed.load_bundle(conn, tmp_path / "before")
    with conn.cursor() as cur:
        cur.execute("SELECT framework_id FROM pg_temp.standards_frameworks WHERE is_active")
        assert cur.fetchall() == [(candidate,)]
        cur.execute("SELECT superseded_by FROM pg_temp.standards_frameworks WHERE framework_id=%s", (old,))
        assert cur.fetchone() == (candidate,)


def test_switch_preserves_saved_material_references_and_public_browser(catalog):
    import asyncio
    from src.lms_agents.routers import standards
    from src.lms_agents.tools.standards_switch import CURRENT_SQL
    conn, old, candidate, owner, _, selected, _ = catalog

    def browser(grade, subject):
        return asyncio.run(standards.query_standards(
            teacher_id=owner, conn=conn, state_code="OH", subject=subject, grade=grade,
            framework_id=None, code=None, search=None, tier="state", offset=0, limit=100))

    def exact():
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"""SELECT s.*, f.name AS framework_name, f.state_code, f.tier
                            FROM standards s JOIN standards_frameworks f USING (framework_id)
                            WHERE {CURRENT_SQL} AND f.tier='state' AND f.uploaded_by IS NULL
                              AND f.state_code='OH' AND s.standard_id=%s AND f.framework_id=%s""", (selected, old))
            return create_catalog.reference(cur.fetchone())

    saved = exact()
    assert browser("7", "Math")["total"] == 1
    activation.review(conn, candidate, replace=old, apply=True)
    assert exact() == saved
    assert browser("7", "Math")["total"] == 8
    assert browser("6", "Math")["total"] == 1
    assert {r["framework_id"] for r in browser("12", "Science")["standards"]} == {candidate}
    assert [r["framework_id"] for r in asyncio.run(standards.list_states(conn))["states"]] == [candidate]


def test_uncovered_elective_still_selectable_in_create_after_switch(catalog):
    import asyncio
    from src.lms_agents.routers import standards
    conn, old, candidate, owner, *_ = catalog
    activation.review(conn, candidate, replace=old, apply=True)
    listed = asyncio.run(standards.query_standards(
        teacher_id=owner, conn=conn, state_code="OH", subject="Arts", grade="7",
        framework_id=None, code=None, search=None, tier="state", offset=0, limit=100))
    assert listed["total"] == 1
    sid = listed["standards"][0]["standard_id"]
    ctx = {"studio_course": True, "subject": "Arts"}
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        found = create_catalog.selected_row(cur, owner, ctx, sid, "7")
        assert (found["framework_id"], found["code"]) == (old, "ART.1")
        assert not create_catalog.selected_row(cur, owner, ctx, sid, "8")
        assert not create_catalog.selected_row(cur, str(uuid4()), ctx, sid, "7")
        cur.execute("UPDATE pg_temp.standards SET catalog_grades=0 WHERE standard_id=%s", (sid,))
        assert not create_catalog.selected_row(cur, owner, ctx, sid, "7")


def test_next_week_uses_class_grade_and_declines_ambiguous_unscoped_codes(catalog, monkeypatch):
    from types import SimpleNamespace
    from src.lms_agents.crews.planning_crew import _get_standards_for_codes
    from src.lms_agents.tools import db

    conn, old, candidate, owner, cls, *_ = catalog
    activation.review(conn, candidate, replace=old, apply=True)
    shared = SimpleNamespace(cursor=conn.cursor, close=lambda: None)
    monkeypatch.setattr(db, "get_connection", lambda: shared)
    with conn.cursor() as cur:
        cur.execute("ALTER TABLE pg_temp.classes ADD COLUMN subject text")
        cur.execute("UPDATE pg_temp.classes SET course_id=NULL, subject='Math', grade_level='7'")
        assert _get_standards_for_codes(["7.MATH.1"], owner, cls) == [
            {"code": "7.MATH.1", "description": "Explain the Math idea for exercise 1 with evidence."}]
        cur.execute("UPDATE pg_temp.classes SET grade_level='6'")
        assert _get_standards_for_codes(["7.MATH.1"], owner, cls) == [
            {"code": "7.MATH.1", "description": "An earlier edition of this skill."}]
        assert not _get_standards_for_codes(["7.MATH.1"], owner)
        assert not _get_standards_for_codes(["7.MATH.1"], str(uuid4()), cls)
