"""Lesson matches read only parts that belong to the selected standard."""

from contextlib import closing
from uuid import uuid4

from psycopg2.extras import RealDictCursor
import pytest

from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.lesson_standards import _with_parts


@pytest.fixture
def scoped_catalog():
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        # Temporary tables allow malformed historical imports without changing any catalog.
        cur.execute("""CREATE TEMP TABLE standards_frameworks ON COMMIT DROP AS
                       SELECT framework_id, tier, state_code, uploaded_by, is_active, superseded_by
                       FROM public.standards_frameworks WITH NO DATA""")
        cur.execute("""CREATE TEMP TABLE standards ON COMMIT DROP AS
                       SELECT standard_id, parent_id, framework_id, code, subject, grade_level, description
                       FROM public.standards WITH NO DATA""")

        def framework(tier="state", state="OH", *, owner=None, active=True):
            fid = str(uuid4())
            cur.execute("INSERT INTO pg_temp.standards_frameworks VALUES (%s, %s, %s, %s, %s)",
                        (fid, tier, state, owner, active))
            return fid

        def entry(fid, text, *, parent=None, code="5.NF.1", grade="5", subject="Math", tier="state"):
            sid = str(uuid4())
            cur.execute("INSERT INTO pg_temp.standards VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (sid, parent, fid, code, subject, grade, text))
            return dict(standard_id=sid, framework_id=fid, grade=grade, tier=tier,
                        code=code, subject=subject, description=" ".join(text.split()))

        def full(*rows, state="OH", subject="Mathematics"):
            found = _with_parts(cur, dict(state_code=state, subject=subject, standards=list(rows)))
            return [s["full"] for s in found["standards"]]

        try:
            yield framework, entry, full
        finally:
            conn.rollback()


def test_selects_children_by_parent_framework_subject_and_grade(scoped_catalog):
    framework, entry, full = scoped_catalog
    public = framework()
    selected = entry(public, "Add   fractions.")
    parent = selected["standard_id"]
    entry(public, "Explain.", parent=parent, code="5.NF.1.b")
    entry(public, "Use   a model.", parent=parent, code="5.NF.1.a")
    entry(public, "Use a model.", parent=parent, code="5.NF.1.a")
    entry(public, "No parent.", code="5.NF.1.c")
    entry(public, "Wrong grade.", grade="6", code="5.NF.1.c", parent=parent)
    entry(public, "Wrong subject.", subject="ELA", code="5.NF.1.c", parent=parent)
    entry(public, "Wrong code.", code="5.NF.2.c", parent=parent)
    entry(public, "Not a letter.", code="5.NF.1.1", parent=parent)
    entry(public, "Conflicting A.", code="5.NF.1.d", parent=parent)
    entry(public, "Conflicting B.", code="5.NF.1.d", parent=parent)
    for fid in (public, framework(), framework("national", None), framework("custom", owner=str(uuid4()))):
        other = entry(fid, "Long unrelated explanation that must never replace the selected description.")
        entry(fid, "Wrong parent.", code="5.NF.1.e", parent=other["standard_id"])
        if fid != public:
            entry(fid, "Wrong framework.", code="5.NF.1.f", parent=parent)
    assert full(selected) == ["Add fractions. Use a model. Explain."]
    assert "full" not in selected and selected["description"] == "Add fractions."


def test_parent_identity_and_wording_must_still_match(scoped_catalog):
    framework, entry, full = scoped_catalog
    fid = framework()
    selected = entry(fid, "Use one.")
    entry(fid, "Show how.", code="5.NF.1.a", parent=selected["standard_id"])
    for changes in (dict(framework_id=str(uuid4())), dict(grade="6"), dict(code="5.NF.2"),
                    dict(subject="ELA"), dict(tier="national"), dict(description="Teacher edit.")):
        altered = {**selected, **changes}
        assert full(altered) == [altered["description"]]
    assert full(selected, state="MI") == ["Use one."]
    assert full(selected, subject="Science") == ["Use one."]


def test_unavailable_and_private_frameworks_cannot_supply_children(scoped_catalog):
    framework, entry, full = scoped_catalog
    for fid in (framework(active=False), framework(owner=str(uuid4())), framework("custom", owner=str(uuid4()))):
        row = entry(fid, "Original.")
        entry(fid, "Private.", code="5.NF.1.c", parent=row["standard_id"])
        assert full(row) == ["Original."]


def test_state_and_national_selections_with_same_code_remain_independent(scoped_catalog):
    framework, entry, full = scoped_catalog
    rows = []
    for tier, state in (("national", None), ("state", "OH")):
        fid = framework(tier, state)
        row = entry(fid, "Use one.", tier=tier)
        entry(fid, tier, code="5.NF.1.c", parent=row["standard_id"])
        rows.append(row)
    assert full(*rows) == ["Use one. national", "Use one. state"]


def test_legacy_and_custom_rows_never_guess_using_code():
    original = dict(code="5.NF.1", description="Original.", subject="Math", grade="5",
                    tier="state", framework_id=str(uuid4()), standard_id=str(uuid4()))
    for changes in (dict(tier="custom"), dict(standard_id=None), dict(standard_id="from-import"),
                    dict(framework_id=None), dict(subject=None), dict(grade=None)):
        result = _with_parts(None, dict(subject="Math", state_code="OH", standards=[{**original, **changes}]))
        assert result["standards"][0]["full"] == "Original."
