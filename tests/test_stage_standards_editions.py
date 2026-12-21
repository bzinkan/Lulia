"""Official state batches are complete, reversible and hidden from classroom queries."""
from contextlib import closing
from hashlib import sha256
from uuid import uuid4

import pytest

from scripts import stage_standards_editions as stage
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, Publication, wording_digest


@pytest.fixture
def agency(tmp_path, monkeypatch):
    # Use two fictional publications with one statement reused throughout a band.
    from scripts import standards_editions

    for key in list(REFERENCE):
        if key[0] == "AK":
            monkeypatch.delitem(REFERENCE, key)
    data = {}
    for subject, grades in [("Math", ["1"]), ("Science", ["K", "1", "2"])]:
        name = f"example-{subject}"
        body = name.encode()
        (tmp_path / f"{name}.pdf").write_bytes(body)
        code = "1.OA.1" if subject == "Math" else "K-2-ETS1-1"
        text = f"Explain the reasoning for this {subject} model using examples."
        data[body] = {grade: {code: text} for grade in grades}
        pub = Publication("AK", subject, "2026", f"https://example.org/{name}", sha256(body).hexdigest(),
                          None, {g: frozenset({code}) for g in grades},
                          wording={g: {code: wording_digest(text)} for g in grades})
        monkeypatch.setitem(PUBLICATIONS, name, pub)
        for grade in grades:
            monkeypatch.setitem(REFERENCE, ("AK", grade, subject), name)
    monkeypatch.setattr(standards_editions, "statements", lambda state, subject, url, body: data[body])
    return tmp_path


def test_candidate_identity_tracks_grade_scope_and_content_even_when_files_are_unchanged(agency):
    batch = stage.prepare(agency, "AK")
    original = batch.title
    batch.publications.reverse()
    batch.rows.reverse()
    assert batch.title == original
    batch.publications[0]["grades"]["10"] = 1
    assert batch.title != original
    del batch.publications[0]["grades"]["10"]
    assert batch.title == original
    batch.rows[0]["description"] += " Check the next line."
    assert batch.title != original


def test_preview_and_failed_file_checks_never_open_database(agency, monkeypatch, capsys):
    import json
    monkeypatch.setattr(stage, "get_connection", lambda: pytest.fail("unexpected database call"))
    args = [str(agency), "--state", "AK"]
    stage.main(args)
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "preview" and result["grade_lists"] == 4 and result["records"] == 2
    assert len(result["publications"]) == 2 and "Explain the reasoning" not in str(result)
    file = agency / "example-Science.pdf"
    file.write_bytes(b"replaced")
    with pytest.raises(SystemExit):
        stage.main(args + ["--stage-inactive"])
    file.unlink()
    with pytest.raises(SystemExit):
        stage.main(args + ["--stage-inactive"])


@pytest.fixture
def db():
    with closing(get_connection()) as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE standards_frameworks (LIKE public.standards_frameworks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE standards (LIKE public.standards INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("""INSERT INTO pg_temp.standards_frameworks (framework_id, name, tier, state_code, is_active, priority)
                       VALUES (%s, 'Legacy', 'state', 'AK', true, 2)""", (str(uuid4()),))
        yield conn
        conn.rollback()


def test_one_inactive_framework_keeps_prior_ids_and_rejects_duplicates(agency, db):
    batch = stage.prepare(agency, "AK")
    with db.cursor() as cur:
        cur.execute("SELECT framework_id FROM standards_frameworks WHERE is_active")
        active = cur.fetchone()[0]
        candidate = stage.insert_candidate(db, batch)
        cur.execute("SELECT framework_id FROM standards_frameworks WHERE is_active")
        assert cur.fetchall() == [(active,)]
        cur.execute("""SELECT subject, grade_level, embedding IS NULL FROM standards
                        WHERE framework_id=%s ORDER BY subject""", (candidate,))
        assert cur.fetchall() == [("Math", "1", True), ("Science", "K-2", True)]
        with pytest.raises(ValueError, match="exists"):
            stage.insert_candidate(db, batch)
        cur.execute("SELECT COUNT(*) FROM standards_frameworks")
        assert cur.fetchone()[0] == 2


@pytest.mark.parametrize("fault", ["wording", "grade", "partial", "duplicate"])
def test_readback_stops_corrupt_batch(agency, db, monkeypatch, fault):
    batch = stage.prepare(agency, "AK")
    original = stage.catalog_rows

    def changed(conn, candidate):
        rows = list(original(conn, candidate))
        if fault == "wording":
            rows[0]["description"] += " Unapproved."
        elif fault == "grade":
            rows[0]["grade_level"] = "4"
        elif fault == "partial":
            rows.pop()
        else:
            rows.append(rows[-1])
        return rows

    monkeypatch.setattr(stage, "catalog_rows", changed)
    with pytest.raises(ValueError, match="readback"):
        stage.insert_candidate(db, batch)
