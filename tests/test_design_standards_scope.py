"""Design Studio never widens class scope to find a printed standard code."""

import asyncio
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from psycopg2.extras import RealDictCursor

from src.lms_agents.routers import design
from src.lms_agents.tools import design_standards as lookup
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def studio(monkeypatch):
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        for table in ("teachers", "classes", "standards", "standards_frameworks"):
            cur.execute(f"CREATE TEMP TABLE {table} ON COMMIT DROP AS SELECT * FROM public.{table} WITH NO DATA")
        owner, other, section = [str(uuid4()) for _ in range(3)]
        cur.execute("INSERT INTO pg_temp.teachers (teacher_id,state_code) VALUES (%s,'OH'),(%s,NULL)", (owner, other))
        cur.execute("""INSERT INTO pg_temp.classes (class_id,teacher_id,grade_level,subject)
                       VALUES (%s,%s,'5','Mathematics')""", (section, owner))

        def add(text, *, code="5.NF.1", grade="5", subject="Math", tier="state", state="OH", author=None, active=True):
            fid, sid = str(uuid4()), str(uuid4())
            cur.execute("""INSERT INTO pg_temp.standards_frameworks
                           (framework_id, name, tier, state_code, uploaded_by, is_active, priority)
                           VALUES (%s,'Test',%s,%s,%s,%s,2)""", (fid, tier, state, author, active))
            cur.execute("""INSERT INTO pg_temp.standards
                           (standard_id, framework_id, code, description, subject, grade_level)
                           VALUES (%s,%s,%s,%s,%s,%s)""", (sid, fid, code, text, subject, grade))
            return sid

        def request(*codes):
            return design.GenerateContentRequest(topic="equivalent fractions", grade="6", subject="Science",
                                                 class_id=section, standards=list(codes), teacher_id=other)

        monkeypatch.setattr("src.lms_agents.tools.topic_standards._pick",
                            lambda *args, **kwargs: pytest.fail("Unexpected model selection"))
        try:
            yield SimpleNamespace(conn=conn, cur=cur, owner=owner, other=other, section=section,
                                  add=add, request=request)
        finally:
            conn.rollback()


@pytest.mark.parametrize("suggest", [False, True])
def test_class_scope_and_edition(studio, suggest):
    s = studio
    good = s.add("Illustrate equivalent fractions.")
    for kwargs in (dict(tier="custom", author=s.other), dict(grade="6"), dict(subject="Science"),
                   dict(state="MA"), dict(active=False), dict(tier="national", state=None)):
        s.add("Unrelated equivalent fractions.", **kwargs)
    req = s.request() if suggest else s.request("5.NF.1", "5.NF.1", "%", "5.NF")
    rows = lookup.design_standards(req, s.owner, s.conn)
    assert [r["standard_id"] for r in rows] == [good]
    assert (req.grade, req.subject) == ("5", "Mathematics")
    if suggest:
        assert rows[0]["priority"] == 2
    mine = s.add("Use my equivalent fractions.", tier="custom", author=s.owner)
    assert [r["standard_id"] for r in lookup.design_standards(req, s.owner, s.conn)] == [mine]


def test_conflicts_and_unknown_codes_cannot_fall_through(studio, monkeypatch):
    s = studio
    s.add("Illustrate equivalent fractions.")
    s.add("Different expectation.")
    s.add("Equivalent fractions.", tier="national", state=None)
    s.add("Private.", tier="custom", author=s.other, code="SECRET")
    assert lookup.design_standards(s.request(), s.owner, s.conn) == []
    assert lookup.design_standards(s.request("5.NF.1", "SECRET"), s.owner, s.conn) == []
    monkeypatch.setattr(design, "llm_api_key", lambda provider: "fixture" if provider == "openai" else pytest.fail("Unexpected provider"))
    monkeypatch.setattr(design, "search_kb", lambda **kw: pytest.fail("Unresolved codes reached retrieval"))
    response = asyncio.run(design.generate_content(s.request("5.NF.1"), s.owner, s.conn))
    assert response.status_code == 422


def test_foreign_class_and_standalone_without_state(studio):
    s = studio
    req = s.request()
    with pytest.raises(HTTPException) as exc:
        lookup.design_standards(req, s.other, s.conn)
    assert exc.value.status_code == 404
    req.class_id, req.grade, req.subject = None, "5", "Math"
    s.add("Equivalent fractions.")
    assert lookup.design_standards(req, s.other, s.conn) == []


def test_course_selection_is_closed_even_when_empty(studio, monkeypatch):
    s = studio
    s.cur.execute("UPDATE pg_temp.classes SET course_id = %s", (str(uuid4()),))
    s.add("Equivalent fractions.")
    selected = dict(standard_id=str(uuid4()), framework_id=str(uuid4()), grade_level="9-12",
                    code="S.1", description="Equivalent fractions.", strand="Numbers")
    course = dict(source="teacher", standards=[selected], subject="Math")
    monkeypatch.setattr(lookup, "course_catalog", lambda cur, owner, section: course)
    for req in [s.request(), s.request("5.NF.1", "S.1")]:
        assert [r["standard_id"] for r in lookup.design_standards(req, s.owner, s.conn)] == [selected["standard_id"]]
    course.update(source="unmapped", standards=[])
    assert lookup.design_standards(s.request(), s.owner, s.conn) == []
    assert lookup.design_standards(s.request("5.NF.1"), s.owner, s.conn) == []


def test_generation_uses_resolved_scope_and_filters_unsupported_citations(studio, monkeypatch):
    s = studio
    sid = s.add("Equivalent fractions.")
    s.add("Private text.", tier="custom", author=s.other)
    calls = {}

    def retrieve(**kwargs):
        calls["rag"] = kwargs
        return []

    def write(**kwargs):
        calls["prompt"] = kwargs["messages"][0]["content"]
        return '{"questions":[{"standard_code":"5.nf.1"},{"standard_code":"4.NF.1"}]}'

    monkeypatch.setattr(design, "llm_api_key", lambda provider: "fixture" if provider == "openai" else pytest.fail("Unexpected provider"))
    monkeypatch.setattr(design, "search_kb", retrieve)
    monkeypatch.setattr(design, "get_client", lambda **kw: SimpleNamespace(messages=SimpleNamespace(create=write)))
    monkeypatch.setattr(design, "response_text", lambda result: result)
    result = asyncio.run(design.generate_content(s.request("5.NF.1"), s.owner, s.conn))
    assert result["standards_used"] == ["5.NF.1"]
    assert result["matched_standards"][0]["standard_id"] == sid
    assert calls["rag"]["teacher_id"] == s.owner and calls["rag"]["class_id"] == s.section
    assert calls["rag"]["grade"] == "5" and calls["rag"]["subject"] == "Mathematics"
    assert "5.NF.1: Equivalent fractions." in calls["prompt"]
    assert "Private text." not in calls["prompt"]
    assert [q["standard_code"] for q in result["content"]["questions"]] == ["5.NF.1", ""]
