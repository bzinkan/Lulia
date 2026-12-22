"""Isolated regressions. Identifiers and standards are fictional, and never touch a live catalog."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from scripts import audit_standards as audit, import_standards as importer
from src.lms_agents.tools import standards_match as sm, standards_coverage as coverage
from src.lms_agents.tools.curriculum_units import clean_standards


class LocalCursor:
    """Run the production ownership and tier joins against a disposable in-memory catalog."""
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.create_function("code_key", 1, sm.code_key)
        self.conn.create_function("btrim", 1, str.strip)
        self.conn.row_factory = lambda cur, row: dict(zip([c[0] for c in cur.description], row))
        self.conn.executescript("""
            CREATE TABLE teachers(teacher_id, state_code);
            INSERT INTO teachers VALUES ('teacher', 'OH'), ('other', 'TX');
            CREATE TABLE classes(class_id, teacher_id, grade_level, subject, course_id);
            INSERT INTO classes VALUES ('mine','teacher','4','Mathematics',NULL),('theirs','other','4','Math',NULL);
            CREATE TABLE standards_frameworks(framework_id, name, tier, state_code, is_active, uploaded_by);
            INSERT INTO standards_frameworks VALUES ('OH-1','One','state','OH',1,NULL),
                ('TX-1','Two','state','TX',1,NULL), ('N','Common','national',NULL,1,NULL),
                ('private','Mine','custom',NULL,1,'teacher'), ('foreign','Other','custom',NULL,1,'other'),
                ('obsolete','Inactive','custom',NULL,0,'teacher');
            ALTER TABLE standards_frameworks ADD COLUMN superseded_by;
            CREATE TABLE standards(standard_id INTEGER PRIMARY KEY, framework_id, code, description,
                                   grade_level, subject, domain, catalog_grades);
        """)

    def add(self, framework, desc, grade="4", subject="Math", code="4.NF.A.1"):
        self.conn.execute("INSERT INTO standards VALUES (NULL, ?, ?, ?, ?, ?, NULL, NULL)",
                          (framework, code, desc, grade, subject))

    def execute(self, sql, params):
        sql = sql.replace(sm.CODE_KEY_SQL, "code_key(s.code)").replace("::text", "").replace("::uuid", "")
        if "ANY(%s)" in sql:
            sql = sql.replace("= ANY(%s)", "IN (" + ",".join("?" for _ in params[0]) + ")")
            params = (*params[0], *params[1:])
        self.cursor = self.conn.execute(sql.replace("%s", "?"), params)

    def fetchall(self):
        return self.cursor.fetchall()

    def fetchone(self):
        return self.cursor.fetchone()


@pytest.fixture
def catalog():
    cur = LocalCursor()
    try:
        yield cur
    finally:
        cur.conn.close()


def test_owners_and_editions_are_scoped_in_the_actual_query(catalog):
    def resolve(**kwargs):
        return sm.lookup_standard_descriptions(catalog, ["CCSS.Math.Content.4.NF.A.1"], **kwargs)

    here = dict(teacher_id="teacher", class_id="mine")
    for framework in ["TX-1", "foreign", "obsolete"]:
        catalog.add(framework, "Wrong")
    catalog.add("OH-1", "Wrong grade", grade="5")
    catalog.add("OH-1", "Wrong subject", subject="Science")
    assert resolve(**here) == {}
    assert resolve(teacher_id="teacher", class_id="theirs") == {}
    catalog.add("N", "National")
    assert list(resolve(**here).values()) == ["National"]
    catalog.add("OH-1", "Correct state, correct grade", grade="3-5")
    assert list(resolve(**here).values()) == ["Correct state, correct grade"]
    catalog.add("private", "A much longer and more specific teacher standard.")
    assert list(resolve(**here).values()) == ["A much longer and more specific teacher standard."]
    assert list(resolve().values()) == ["National"]
    catalog.add("private", "A conflict")
    assert resolve(**here) == {}


@pytest.mark.parametrize("grade,subject,code,prefix", [
    ("2", "ELA", "W.2.2", "CCSS.ELA-Literacy."),
    ("1", "Math", "1.G.A.3", "CCSS.Math.Content."),
])
def test_typed_state_hold_cannot_use_a_prefixed_alias(catalog, grade, subject, code, prefix):
    catalog.conn.execute("INSERT INTO standards_frameworks VALUES ('NV','Nevada','state','NV',1,NULL,NULL)")
    args = dict(teacher_id="teacher", state_code="NV", grade=grade, subject=subject)
    catalog.add("N", "National version", grade, subject, prefix + code)
    assert sm.resolve_standard_rows(catalog, [code], **args)[code]["tier"] == "national"
    catalog.add("NV", "Imported version", grade, subject, prefix + code)
    disputed = set()
    found = sm.resolve_standard_rows(catalog, [code, prefix + code], disputed=disputed, **args)
    assert disputed == {code}
    assert list(found) == [prefix + code]
    assert found[prefix + code]["description"] == "Imported version"
    catalog.add("private", "Personal version", grade, subject, code)
    assert sm.resolve_standard_rows(catalog, [code], **args)[code]["tier"] == "custom"


def test_invalid_public_band_cannot_supply_a_borrowed_standard(catalog):
    catalog.add("OH-1", "Reversed legacy grade", grade="1-Pre-K")
    params = dict(teacher_id="teacher", state_code="OH", grade="9", subject="Math", allow_other_grade=True)
    assert sm.resolve_standard_rows(catalog, ["4.NF.A.1"], **params) == {}
    catalog.add("OH-1", "A real adjacent grade", grade="8")
    assert sm.resolve_standard_rows(catalog, ["4.NF.A.1"], **params)["4.NF.A.1"]["grade_level"] == "8"


def test_saved_course_selection_beats_state_and_an_empty_choice_stays_empty(catalog, monkeypatch):
    from src.lms_agents.tools import course_standards

    catalog.conn.execute("UPDATE classes SET course_id='studio' WHERE class_id='mine'")
    catalog.add("OH-1", "State")
    course = {"standards": [{"code": "4.NF.A.1", "description": "Explicit national standard"}]}
    monkeypatch.setattr(course_standards, "course_catalog", lambda *a: course)
    scope = dict(teacher_id="teacher", class_id="mine")
    assert sm.lookup_standard_descriptions(catalog, ["4.NF.A.1"], **scope) == {"4.NF.A.1": "Explicit national standard"}
    course["standards"].clear()
    assert sm.lookup_standard_descriptions(catalog, ["4.NF.A.1"], **scope) == {}


def test_legacy_selected_code_cannot_escape_to_another_teacher_or_state(catalog, monkeypatch):
    from src.lms_agents.crews import assignment_crew as crew

    catalog.add("TX-1", "Other state")
    catalog.add("foreign", "Private upload")
    catalog.close = lambda: None
    monkeypatch.setattr(crew, "get_connection", lambda: SimpleNamespace(cursor=lambda **kw: catalog, close=lambda: None))
    order = dict(teacher_id="teacher", subject="Math", grade_level="4", standards_ids=["4.NF.A.1"])
    with pytest.raises(ValueError, match="unavailable or ambiguous"):
        crew.run_curriculum_agent(None, order)
    order["standards_origin"] = "matched"
    assert crew.run_curriculum_agent(None, order)["standards"] == []
    assert order["standards_ids"] == [] and order["standards_note"]


def row(**changes):
    return {"standard_id": "1", "framework_id": "OH-1", "framework_name": "Test",
            "grade_level": "K-2", "subject": "Math", "domain": "Numbers", "tier": "state",
            "code": "K.N.1", "state_code": "OH", "embedded": True,
            "description": "Count a set of objects.", **changes}


def test_all_jurisdictions_and_grades_and_no_extrapolation():
    data = [row(tier="custom", description="Never report this"),
            row(tier="national", state_code=None, grade_level="9-12", code="HS.1", subject="ELA"),
            row(grade_level="Band", subject="Music"), row()]
    report = audit.inventory(data)
    cells = {r["key"]: r for r in report["cells"]}
    assert len(cells) == report["total"] == 2652
    assert report["summary"] == {"unverified": 3, "national_fallback": 204, "unavailable": 2445}
    assert cells["OH/1/Math"]["status"] == "unverified"
    assert cells["OH/3/Math"]["status"] == "unavailable"
    assert cells["DC/12/ELA"]["status"] == "national_fallback"
    assert cells["DC/K/Math"]["status"] == "unavailable"
    assert report["other_subjects_or_course_labels"] == [{"state": "OH", "subject": "Music", "grade_labels": {"Band": 1}}]
    assert "Never report this" not in json.dumps(report)


@pytest.fixture
def fictional_science(monkeypatch):
    """Bind positive receipts to the same synthetic code and wording as the test catalog."""
    from src.lms_agents.tools.standards_sources import Publication, wording_digest

    code = row()["code"]
    example = Publication("OH", "Science", "2025", "https://education.example.org/standards",
                          "a" * 64, None, {"1": frozenset([code])},
                          wording={"1": {code: wording_digest(row()["description"])}})
    monkeypatch.setitem(coverage.PUBLICATIONS, "fixture", example)
    monkeypatch.setitem(coverage.REFERENCE, ("OH", "1", "Science"), "fixture")


def test_review_is_bound_to_edition_source_and_exact_content(fictional_science):
    record = dict(source_url="https://education.example.org/standards", edition="2025",
                  reviewer="Fixture Reviewer", reviewed_at="2025-02-15")
    review = {"OH/1/Science": record}
    def status(*rows):
        return audit._analyze("OH", "1", "Science", [dict(r, subject="Science") for r in rows], review)
    first = status(row())
    assert first["status"] == "unverified"
    record["digest"] = first["digest"]
    assert status(row())["status"] == "verified"
    for invalid in (True, 1, ["name"], "   "):
        record["reviewer"] = invalid
        assert status(row())["status"] == "unverified"
    record["reviewer"] = "Fixture Reviewer"
    assert status(row(description="Changed"))["status"] == "unverified"
    assert status(row(), row(standard_id="2", framework_id="OH-2"))["status"] == "ambiguous"
    assert status(row(embedded=False))["missing_embeddings"] == 1
    record["edition"] = "2026"
    assert status(row())["status"] == "unverified"
    record.update(edition="2025", source_url="http://example.org")
    record["digest"] = status(row())["digest"]
    assert status(row())["status"] == "unverified"
    assert coverage.coverage_for("OH", "1", "Math", clean_standards([row()], "Math"))["status"] == "unverified"


def test_cli_summary_and_strict_incomplete_exit(monkeypatch, capsys):
    monkeypatch.setattr(audit, "catalog", lambda candidate: iter([row()]))
    assert audit.main(["--database", "--summary", "--require-verified"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report == {"total": 2652, "summary": {"unavailable": 2649, "unverified": 3}}


def test_incomplete_or_duplicate_import_cannot_succeed(monkeypatch):
    monkeypatch.setattr(importer, "fetch_standard_set", lambda *args: {})
    with pytest.raises(ValueError, match="Empty standard set"):
        importer.load_standard_set(None, None, {"id": "source"}, "candidate", "Math", "1")
    monkeypatch.setattr(importer, "fetch_jurisdiction_detail",
                        lambda *a: {"standardSets": [{"id": "source"}, {"id": "source"}]})
    with pytest.raises(ValueError, match="Duplicate source"):
        importer.import_jurisdiction(None, None, "test", "Fake", "state", "OH", "State", 2)
    monkeypatch.setattr(importer, "fetch_jurisdictions", lambda *a: [{"title": "West Virginia", "type": "state"}])
    with pytest.raises(ValueError, match="one exact jurisdiction"):
        importer.import_state(None, None, "VA")
    cur = SimpleNamespace(execute=lambda *a: None, fetchall=lambda: [("one",), ("two",)])
    with pytest.raises(ValueError, match="Duplicate framework"):
        importer.upsert_framework(cur, "Fake", "state", "OH", None, ["Math"], "1", 2)


@pytest.mark.parametrize("tier", ["national", "state"])
def test_state_imports_are_inactive_and_insert_sql_has_no_missing_bindings(tier):
    calls = []
    def execute(sql, args):
        assert sql.count("%s") == len(args)
        calls.append((sql, args))
    cur = SimpleNamespace(execute=execute, fetchall=lambda: [], fetchone=lambda: None)
    importer.upsert_framework(cur, "Edition", tier, "OH" if tier == "state" else None, "Agency", ["Math"], "1", 2)
    sql, args = calls[-1]
    assert "INSERT INTO standards_frameworks" in sql and "is_active" in sql
    assert args[7] is (tier == "national")


def test_additive_review_requires_every_loaded_cell_and_never_replaces(monkeypatch, fictional_science):
    from contextlib import nullcontext
    from scripts import activate_reviewed_standards as rollout

    data = [row(grade_level="1", subject="Science")]
    receipt = dict(source_url="https://education.example.org/standards", edition="2025",
                   reviewer="Fixture Reviewer", reviewed_at="2025-02-15")
    receipts = {"OH/1/Science": receipt}
    receipt["digest"] = audit._analyze("OH", "1", "Science", data, receipts)["digest"]
    monkeypatch.setattr(audit, "reviews", lambda: receipts)
    monkeypatch.setattr(rollout, "catalog_rows", lambda conn, candidate: iter(data))

    def run(active=False, apply=False):
        sql = []
        replies = iter([("OH",), (1,) if active else None])
        cur = SimpleNamespace(execute=lambda statement, *args: sql.append(statement), rowcount=1,
                              fetchone=lambda: next(replies))
        conn = SimpleNamespace(cursor=lambda: nullcontext(cur))
        assert rollout.review(conn, "OH-1", apply=apply) == ("OH", 1)
        assert any("UPDATE " in statement for statement in sql) is apply
        assert not any("DELETE " in statement for statement in sql)
    run()
    run(apply=True)
    with pytest.raises(ValueError, match="already exists"):
        run(active=True, apply=True)
    data[0].update(embedded=False)
    with pytest.raises(ValueError, match="OH/1/Science"):
        run()
    data[0].update(embedded=True, description="Changed since review")
    with pytest.raises(ValueError, match="OH/1/Science"):
        run()
    data[0].update(subject="Art")
    with pytest.raises(ValueError, match="elective"):
        run()


def test_import_cannot_widen_grade_coverage_or_fold_electives_into_science():
    assert importer.normalize_subject("  computer science  ") == "computer science"
    assert importer.normalize_subject("Health Science") == "Health Science"
    assert importer.normalize_subject("History of Art") == "History of Art"
    assert importer.normalize_subject("english LANGUAGE arts") == "ELA"
    assert importer.normalize_grade(["00", "01", "02"]) == "K-2"
    assert importer.normalize_grade(["9", "10", "11", "12"]) == "9-12"
    for levels in (["13"], ["1", "3"], ["01", "Adult"]):
        report = audit.inventory([row(grade_level=importer.normalize_grade(levels))])
        assert report["summary"] == {"unavailable": 2652}
        assert report["other_subjects_or_course_labels"]


def test_individual_grade_overrides_the_source_set_band(monkeypatch):
    source = {"educationLevels": ["09", "10", "11", "12"], "standards": {"example": {
        "description": "A tenth grade example.", "educationLevels": ["10"], "statementNotation": "A.1"}}}
    monkeypatch.setattr(importer, "fetch_standard_set", lambda *args: source)
    rows = []
    monkeypatch.setattr(importer, "execute_values", lambda cur, sql, block: rows.extend(block))
    assert importer.load_standard_set(None, None, {"id": "set"}, "candidate", "Math", "9-12") == 1
    assert rows[0][5] == "10"


def test_embedding_batches_only_include_explicit_public_catalogs(monkeypatch):
    from scripts import embed_standards_parallel as embedder
    statements = []
    cur = SimpleNamespace(execute=lambda sql, args: statements.append((sql, args)), fetchone=lambda: (1,),
                          fetchall=lambda: [], close=lambda: None)
    monkeypatch.setattr(embedder, "get_connection", lambda: SimpleNamespace(cursor=lambda: cur, close=lambda: None))
    assert embedder.remaining_count() == 1
    assert embedder.fetch_batch(25, "candidate") == []
    assert [args for _, args in statements] == [(None, None), ("candidate", "candidate", 25)]
    for sql, args in statements:
        assert sql.count("%s") == len(args)
        assert "f.uploaded_by IS NULL" in sql and "f.tier IN ('state', 'national')" in sql
        assert "IS NULL AND f.is_active" in sql and "NOT f.is_active AND f.tier='state'" in sql


def test_serial_embeddings_only_process_active_public_rows(monkeypatch):
    from src.lms_agents.tools import standards_alignment as alignment
    calls = []
    cur = SimpleNamespace(execute=lambda sql, args: calls.append((sql, args)), fetchone=lambda: (0,), close=lambda: None)
    monkeypatch.setattr(alignment, "get_connection", lambda: SimpleNamespace(cursor=lambda: cur, close=lambda: None))
    assert alignment.embed_all_standards() == 0
    assert calls == [("SELECT COUNT(*) " + alignment.PUBLIC_PENDING, (None, None))]
