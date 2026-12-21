"""Guards for transporting public catalogs without resetting existing classes."""
from copy import deepcopy
from uuid import UUID

import pytest

from scripts import prod_seed, standards_seed


def catalog():
    return {
        "version": standards_seed.VERSION,
        "profile": standards_seed.PROFILE,
        "states": prod_seed.parse_states("all"),
        "candidates": [str(UUID(int=42))],
        "tables": [
            {"table": name, "file": name + ".bin.gz", "columns": list(fields),
             "rows": 51, "sha256": "a" * 64}
            for name, fields in standards_seed.FIELDS.items()
        ],
    }


@pytest.mark.parametrize("extra", [
    ("OH", "different", "state", True, True, "Ohio alternate copy"),
    ("AK", "different", "state", True, True, "AK published standards (abc)"),
    ("OH", "personal", "custom", True, False, "Upload"),
    ("OH", "unrequested", "state", False, True, "Stale edition"),
])
def test_catalog_rejects_duplicate_private_or_pre_enabled_agency_batches(extra):
    from types import SimpleNamespace

    rows = [("OH", "existing", "state", True, True, "Legacy Ohio"), extra]
    cur = SimpleNamespace(execute=lambda _: None, fetchall=lambda: rows)
    with pytest.raises(prod_seed.SeedError):
        standards_seed._check_set(cur, "public_catalog", ["OH", "AK"] if extra[0] == "AK" else ["OH"], [])


def test_all_includes_dc_and_only_public_catalog_tables():
    manifest = catalog()
    assert len(manifest["states"]) == 51 and "DC" in manifest["states"]
    assert prod_seed.parse_states(" ALL ") == manifest["states"]
    assert [e["table"] for e in manifest["tables"]] == ["standards_frameworks", "standards"]
    prod_seed.validate_manifest(manifest)


@pytest.mark.parametrize("edit", [
    lambda m: m.update(states=["ZZ"]),
    lambda m: m.update(states=[]),
    lambda m: m.update(candidates=["not a UUID"]),
    lambda m: m.update(candidates=m["candidates"] * 2),
    lambda m: m.update(profile="bootstrap"),
    lambda m: m["tables"].reverse(),
    lambda m: m["tables"][1].update(columns=["teacher_id"]),
    lambda m: m["tables"][1].update(rows=0),
    lambda m: m["tables"][1].update(file="../standards.bin.gz"),
    lambda m: m["tables"][1].update(sha256="missing"),
])
def test_catalog_cannot_load_another_lane_or_omit_its_identity(edit):
    manifest = catalog()
    edit(manifest)
    with pytest.raises(prod_seed.SeedError):
        prod_seed.validate_manifest(manifest)


def test_existing_ohio_protects_old_references_across_a_different_set_of_uuids():
    source = [("3", "1", "M.1", "Estimate", "4", "Math"),
              ("1", None, "M", "Measurement", "4", "Math"),
              ("2", "1", "M.1", "Estimate", "4", "Math")]
    live = [("8", "7", *source[0][2:]), ("7", None, *source[1][2:]), ("2", "7", *source[2][2:])]
    snapshot = deepcopy(live)
    assert standards_seed.ohio_crosswalk(source, live) == {"1": "7", "2": "2", "3": "8"}
    assert standards_seed.ohio_crosswalk(source[::-1], live[::-1]) == {"1": "7", "2": "2", "3": "8"}
    assert live == snapshot


def test_ohio_duplicate_parents_match_descendants_before_uuid_order():
    # Identical container rows have grandchildren in opposite orders on the two sites.
    incoming = [("1", None, "[0]"), ("2", None, "[0]"),
                ("3", "1", "[1]"), ("4", "2", "[1]"),
                ("5", "3", "A"), ("6", "4", "B")]
    live = [("a", None, "[0]"), ("b", None, "[0]"),
            ("c", "a", "[1]"), ("d", "b", "[1]"),
            ("e", "c", "B"), ("f", "d", "A")]
    expected = {"1": "b", "2": "a", "3": "d", "4": "c", "5": "f", "6": "e"}
    assert standards_seed.ohio_crosswalk(incoming, live) == expected
    assert standards_seed.ohio_crosswalk(incoming[::-1], live[::-1]) == expected
    with pytest.raises(prod_seed.SeedError, match="Ohio"):
        standards_seed.ohio_crosswalk(incoming, [*live[:-1], ("f", "c", "A")])


def test_ohio_common_child_id_identifies_its_parent_in_duplicate_trees():
    incoming = [("1", None, "[0]"), ("2", None, "[0]"), ("3", "1", "A"), ("4", "2", "A")]
    live = [("a", None, "[0]"), ("b", None, "[0]"), ("3", "b", "A"), ("c", "a", "A")]
    assert standards_seed.ohio_crosswalk(incoming, live) == {"1": "b", "2": "a", "3": "3", "4": "c"}
    # Never treat two still-existing IDs as interchangeable when their child moved.
    with pytest.raises(prod_seed.SeedError, match="Ohio"):
        standards_seed.ohio_crosswalk(incoming, [("1", None, "[0]"), *live[1:3], ("c", "1", "A")])


@pytest.mark.parametrize("change", [
    lambda rows: rows.pop(),
    lambda rows: rows[0].__setitem__(2, "Different code"),
    lambda rows: rows[0].__setitem__(3, "Different wording"),
    lambda rows: rows[0].__setitem__(4, "5"),
    lambda rows: rows[0].__setitem__(5, "Science"),
    lambda rows: rows[1].__setitem__(1, None),
    lambda rows: rows[1].__setitem__(0, "one"),
])
def test_failed_ohio_crosswalk_stops_load(change):
    live = [["one", None, "M", "Units", "4", "Math"], ["two", "one", "M.1", "Estimate", "4", "Math"]]
    source = deepcopy(live)
    change(source)
    with pytest.raises(prod_seed.SeedError, match="Ohio"):
        standards_seed.ohio_crosswalk(source, live)


def test_crosswalk_cannot_skip_cycles():
    rows = [("one", "two", "M"), ("two", "one", "M")]
    with pytest.raises(prod_seed.SeedError, match="Ohio"):
        standards_seed.ohio_crosswalk(rows, rows)


@pytest.mark.parametrize("source,ok", [
    ([16, "UTF8", "0.8.2"], True),
    ([15, "UTF8", "0.8.6"], False),
    ([16, "UTF8", "0.7.9"], False),
    ([16, "LATIN1", "0.8.6"], False),
    (None, False),
])
def test_binary_snapshot_compatibility(source, ok):
    assert standards_seed._compatible([16, "UTF8", "0.8.6"], source) is ok


@pytest.fixture
def catalog_db():
    """Dedicated connection so the temporary tables survive the export rollback and no other test."""
    from contextlib import closing

    import psycopg2
    from src.lms_agents.tools.db import _db_kwargs

    with closing(psycopg2.connect(**_db_kwargs())) as conn:
        with conn.cursor() as cur:
            for table in ("standards_frameworks", "standards"):
                cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS)")
                cur.execute(f"ALTER TABLE pg_temp.{table} ADD PRIMARY KEY ({standards_seed.FIELDS[table][0]})")
            cur.execute("CREATE TEMP TABLE class_standards_taught (standard_code text, taught_at timestamp)")
            cur.execute("CREATE TEMP TABLE selections (standard_id uuid, standard_code text)")
        conn.commit()
        yield conn


def test_round_trip_preserves_local_ohio_selection_and_transfers_inactive_ids(catalog_db, tmp_path):
    from uuid import uuid4

    conn = catalog_db
    source, live, stale, custom, ak, agency = (str(uuid4()) for _ in range(6))
    old, saved, candidate = (str(uuid4()) for _ in range(3))
    with conn.cursor() as cur:
        for framework, state, active, teacher, row in (
            (source, "OH", True, None, old), (ak, "AK", True, None, str(uuid4())),
            (stale, "AK", False, None, str(uuid4())), (agency, "AK", False, None, candidate),
            (custom, "AK", True, str(uuid4()), str(uuid4())),
        ):
            cur.execute("""INSERT INTO pg_temp.standards_frameworks
                          (framework_id,name,tier,state_code,is_active,priority,uploaded_by)
                          VALUES (%s,'Catalog','state',%s,%s,2,%s)""", (framework, state, active, teacher))
            cur.execute("""INSERT INTO pg_temp.standards
                          (standard_id,framework_id,code,description,grade_level,subject,embedding)
                          VALUES (%s,%s,'4.G.1','Draw a line.','4','Math',%s::vector)""",
                        (row, framework, [1.0] * 1024))
    conn.commit()
    exported = prod_seed.export_bundle(conn, tmp_path, ["AK", "OH"], candidates=[agency])
    assert [e["rows"] for e in exported["tables"]] == [3, 3]
    with conn.cursor() as cur:
        cur.execute("TRUNCATE pg_temp.standards, pg_temp.standards_frameworks")
        cur.execute("""INSERT INTO pg_temp.standards_frameworks
                      (framework_id,name,tier,state_code,is_active,priority)
                      VALUES (%s, 'Current Ohio', 'state', 'OH', true, 2)""", (live,))
        cur.execute("""INSERT INTO pg_temp.standards
                      (standard_id,framework_id,code,description,grade_level,subject)
                      VALUES (%s,%s,'4.G.1','Review this difference.','4','Math')""", (saved, live))
        cur.execute("INSERT INTO pg_temp.class_standards_taught VALUES ('4.G.1', '2026-10-20')")
        cur.execute("INSERT INTO pg_temp.selections VALUES (%s,'4.G.1')", (saved,))
    conn.commit()
    with pytest.raises(prod_seed.SeedError, match="Ohio"):
        prod_seed.load_bundle(conn, tmp_path)
    with conn.cursor() as cur:
        cur.execute("SELECT framework_id FROM pg_temp.standards_frameworks")
        assert cur.fetchall() == [(live,)]
        cur.execute("UPDATE pg_temp.standards SET description='Draw a line.'")
    conn.commit()
    assert prod_seed.load_bundle(conn, tmp_path) == {"standards_frameworks": 2, "standards": 2, "ohio_preserved": 1}
    assert prod_seed.load_bundle(conn, tmp_path) == {"standards_frameworks": 0, "standards": 0, "ohio_preserved": 1}
    with conn.cursor() as cur:
        cur.execute("""SELECT framework_id,standard_id,t.standard_code FROM pg_temp.standards s
                       JOIN pg_temp.selections a USING (standard_id)
                       JOIN pg_temp.class_standards_taught t ON s.code=t.standard_code AND a.standard_code=t.standard_code
                       WHERE t.taught_at='2026-10-20'""")
        assert cur.fetchall() == [(live, saved, "4.G.1")]
        cur.execute("""SELECT s.standard_id,f.is_active,vector_dims(s.embedding)
                       FROM pg_temp.standards s JOIN pg_temp.standards_frameworks f USING(framework_id)
                       WHERE f.framework_id=%s""", (agency,))
        assert cur.fetchall() == [(candidate, False, 1024)]
