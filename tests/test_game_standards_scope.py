"""The retained standards path never reads another class or dispatches unresolved codes."""

from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

from psycopg2.extras import Json
import pytest

from src.lms_agents.tools import credit_manager, db, game_session_manager as games


@pytest.fixture
def room(monkeypatch):
    teacher, other, mine, theirs, second = (str(uuid4()) for _ in range(5))
    with closing(db.get_connection()) as conn, conn.cursor() as cur:
        # Keep even intentionally inconsistent records inside this temporary session.
        cur.execute("""
            CREATE TEMP TABLE teachers (teacher_id uuid, state_code text) ON COMMIT DROP;
            CREATE TEMP TABLE classes (class_id uuid, teacher_id uuid, grade_level text, subject text, course_id uuid) ON COMMIT DROP;
            CREATE TEMP TABLE standards_frameworks ON COMMIT DROP AS SELECT * FROM public.standards_frameworks WITH NO DATA;
            CREATE TEMP TABLE standards ON COMMIT DROP AS SELECT * FROM public.standards WITH NO DATA;
            CREATE TEMP TABLE assignments ON COMMIT DROP AS SELECT * FROM public.assignments WITH NO DATA
        """)
        cur.executemany("INSERT INTO pg_temp.teachers VALUES (%s, 'OH')", [(teacher,), (other,)])
        cur.executemany("INSERT INTO pg_temp.classes VALUES (%s, %s, '4', 'Math', NULL)",
                        [(mine, teacher), (second, teacher), (theirs, other)])

        def add(code, text, *, tier="state", owner=None, active=True, state="OH", grade="4", subject="Math"):
            fid = str(uuid4())
            cur.execute("""INSERT INTO pg_temp.standards_frameworks
                           (framework_id, name, state_code, tier, is_active, uploaded_by)
                           VALUES (%s, 'Fixture', %s, %s, %s, %s)""", (fid, state, tier, active, owner))
            cur.execute("""INSERT INTO pg_temp.standards
                           (standard_id, framework_id, grade_level, subject, code, description)
                           VALUES (%s, %s, %s, %s, %s, %s)""", (str(uuid4()), fid, grade, subject, code, text))

        def session():
            return SimpleNamespace(cursor=conn.cursor, close=lambda: None)

        monkeypatch.setattr(games, "get_connection", session)
        monkeypatch.setattr(db, "get_connection", session)
        monkeypatch.setattr(credit_manager, "charge_credits", lambda *a, **kw: pytest.fail("Unexpected charge"))
        try:
            yield SimpleNamespace(teacher=teacher, other=other, mine=mine, second=second, theirs=theirs, add=add, cur=cur)
        finally:
            conn.rollback()


def test_shared_lookup_respects_class_identity_edition_and_original_order(room):
    scope = dict(teacher_id=room.teacher, class_id=room.mine)
    code = "4.NF.A.1"
    for wrong in (dict(active=False), dict(tier="custom", owner=room.other), dict(state="TX"),
                  dict(grade="6"), dict(subject="ELA")):
        room.add(code, "Wrong source", **wrong)
    assert games._fetch_standard_descriptions([code], **scope) == []
    room.add(code, "Fractions", grade="3-5")
    room.add("4.OA.A.2", "Products", tier="custom", owner=room.teacher)
    alias = "CCSS.Math.Content." + code
    codes = [alias, "4.OA.A.2", code]
    assert games._fetch_standard_descriptions(codes, **scope) == [
        {"code": alias, "description": "Fractions"},
        {"code": "4.OA.A.2", "description": "Products"},
        {"code": code, "description": "Fractions"},
    ]
    for wrong in (dict(class_id=None), dict(teacher_id=None), dict(class_id=room.theirs)):
        assert games._fetch_standard_descriptions(codes, **{**scope, **wrong}) == []
    room.add(code, "Competing edition")
    assert games._fetch_standard_descriptions(codes, **scope) == []


@pytest.mark.parametrize("source", ["standards", "curriculum"])
def test_unresolved_standards_stop_before_reuse_or_billing(room, source, monkeypatch):
    monkeypatch.setattr(games, "_load_from_standards", lambda *a: pytest.fail("Unexpected reuse"))
    room.add("4.M.1", "Active")
    room.add("4.M.2", "Retired", active=False)
    for class_id, codes in [(room.mine, ["4.M.1", "4.M.2"]), (room.theirs, ["4.M.1"]), (None, ["4.M.1"])]:
        result = games.create_game_session(room.teacher, class_id=class_id,
            question_source={"type": source, "standards": codes, "topic": "Measurement"})
        assert result["success"] is False


def test_reuse_stays_in_the_selected_class(room):
    for teacher, cid in ((room.teacher, room.mine), (room.teacher, room.second), (room.other, room.theirs)):
        room.cur.execute("""INSERT INTO pg_temp.assignments
                        (assignment_id, teacher_id, class_id, standards_ids, questions)
                        VALUES (%s, %s, %s, %s, %s)""", (str(uuid4()), teacher, cid, Json(["4.M.1"]),
                                                         Json([{"standard_code": "4.M.1", "question_text": cid}])))
    questions, matched = games._load_from_standards(room.teacher, room.mine, ["4.M.1"], 15)
    assert len(matched) == 1 and [q["question_text"] for q in questions] == [room.mine]
    assignment = matched[0]
    assert games._load_assignment(assignment, room.teacher, room.mine)[0] == questions
    assert games._load_assignment(assignment, room.teacher, None)[0] == questions
    assert games._load_assignment(assignment, room.teacher, room.second) == ([], "")
    assert games._load_assignment(assignment, room.other, None) == ([], "")
