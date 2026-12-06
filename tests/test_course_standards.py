"""Every period of a Studio course shares its teacher's selected, state-specific catalog."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection


@pytest.fixture
def catalog():
    teacher, other, course, p2, p4, frame, algebra, matrices, grade7 = [str(uuid4()) for _ in range(9)]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for owner in (teacher, other):
                cur.execute("""INSERT INTO teachers (teacher_id, email, name, state_code, workspace_environment)
                               VALUES (%s, %s, 'Teacher', 'OH', 'high_school')""", (owner, owner+'@example.com'))
            cur.execute("INSERT INTO teacher_courses (course_id, teacher_id, name, subject) VALUES (%s,%s,'Algebra I','Mathematics')",
                        (course, teacher))
            for period, grade, section in [('2', '9', p2), ('4', '10', p4)]:
                cur.execute("""INSERT INTO classes (class_id, teacher_id, name, course_id, subject, period, grade_level, school_year)
                               VALUES (%s,%s,'Algebra I',%s,'Math',%s,%s,'2026-2027')""", (section, teacher, course, period, grade))
            cur.execute("""INSERT INTO standards_frameworks (framework_id, name, tier, state_code, priority)
                           VALUES (%s,'Test Ohio Math','state','OH',2)""", (frame,))
            for key, code, grade in [(algebra, 'A.REI.5', '9-12'), (matrices, '(+)A.REI.8', '11'), (grade7,'7.RP.2','7')]:
                cur.execute("""INSERT INTO standards (standard_id,framework_id,code,description,grade_level,subject,domain)
                               VALUES (%s,%s,%s,%s,%s,'Math','Equations')""", (key, frame, code, code+' test wording', grade))
        conn.commit()
        yield TestClient(app), (teacher, other), (p2, p4), (algebra, matrices, grade7)
    finally:
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM standards_frameworks WHERE framework_id=%s", (frame,))
            cur.execute("DELETE FROM classes WHERE teacher_id=%s", (teacher,))
            cur.execute("DELETE FROM teachers WHERE teacher_id IN (%s,%s)", (teacher, other))
        conn.commit()
        conn.close()


def test_edit_course_for_both_periods_and_keep_it_private(catalog):
    client, (owner, other), (p2, p4), (algebra, matrices, grade7) = catalog
    headers = {"Authorization": "Bearer " + make_token(owner, owner+'@example.com')}
    foreign = {"Authorization": "Bearer " + make_token(other, other+'@example.com')}
    def path(section):
        return f"/api/v1/classes/{section}/course-standards"

    def get(section):
        return client.get(path(section), headers=headers).json()

    def put(ids):
        return client.put(path(p2), headers=headers, json={"standard_ids": ids})

    defaults = get(p2)
    assert defaults["source"] == "recommended"
    assert "A.REI.5" in {s["code"] for s in defaults["standards"]}
    assert "(+)A.REI.8" not in {s["code"] for s in defaults["standards"]}
    assert "available_standards" not in defaults
    options = client.get(path(p2), params={"include_available": True}, headers=headers).json()
    # The state may contain additional fixtures on a loaded developer database.
    available = {s["code"]: s["standard_id"] for s in options["available_standards"]}
    assert "7.RP.2" not in available
    selected = available["(+)A.REI.8"]
    assert put([selected]).status_code == 200
    assert [s["standard_id"] for s in get(p4)["standards"]] == [selected]
    assert put([grade7]).status_code == 422
    assert client.get(path(p4), headers=foreign).status_code == 404
    assert client.put(path(p4), headers=foreign, json={"standard_ids":[]}).status_code == 404
    assert get(p4)["source"] == "teacher"
    assert put([]).status_code == 200
    assert get(p4)["standards"] == []  # saving an empty selection does not reinstate state defaults
