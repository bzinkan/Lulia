"""The welcome steps add every class a teacher has on one screen (Phase 167)."""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.lms_agents.main import app
from src.lms_agents.routers import onboarding
from src.lms_agents.tools import account_access
from src.lms_agents.tools.auth import make_token
from src.lms_agents.tools.db import get_connection


def _sql(sql: str, params: tuple = (), fetch: str = "one"):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        out = None
        if cur.description:
            out = cur.fetchall() if fetch == "all" else cur.fetchone()
        conn.commit()
        return out
    finally:
        cur.close()
        conn.close()


@pytest.fixture()
def client():
    account_access.clear()
    yield TestClient(app)
    account_access.clear()


@pytest.fixture()
def teacher():
    teacher_id, email = str(uuid4()), f"welcome-{uuid4().hex[:10]}@example.com"
    _sql(
        """INSERT INTO teachers (teacher_id, email, name, auth_provider, state_code, onboarding_complete)
           VALUES (%s::uuid, %s, 'Pat Teacher', 'email', 'OH', false)""",
        (teacher_id, email),
    )
    yield {"id": teacher_id, "headers": {"Authorization": f"Bearer {make_token(teacher_id, email)}"}}
    _sql("DELETE FROM classes WHERE teacher_id = %s::uuid", (teacher_id,))
    _sql("DELETE FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))


def _names(teacher_id: str) -> list[str]:
    rows = _sql("SELECT name FROM classes WHERE teacher_id = %s::uuid AND archived_at IS NULL ORDER BY name",
                (teacher_id,), fetch="all")
    return [r[0] for r in rows]


def _save(client, teacher, classes):
    return client.post("/api/v1/onboarding/step", json={"step": "classes", "data": {"classes": classes}},
                       headers=teacher["headers"])


FOUR = [
    {"name": "5th Grade Mathematics", "subject": "Mathematics", "grade_level": "5"},
    {"name": "5th Grade Science", "subject": "Science", "grade_level": "5"},
    {"name": "6th Grade Mathematics", "subject": "Mathematics", "grade_level": "6"},
    {"name": "6th Grade Science", "subject": "Science", "grade_level": "6"},
]


# --- what is checked before anything is saved (no database) ---------------------------------------------------------

def test_names_are_tidied_and_the_grade_is_held_to_the_list():
    out = onboarding.clean_classes([{"name": "  Life   Science ", "subject": " Science ", "grade_level": "k"}])
    assert out == [{"name": "Life Science", "subject": "Science", "grade_level": "K"}]


@pytest.mark.parametrize("rows, words", [
    ([], "at least one class"),
    (None, "at least one class"),
    ([{"name": "A", "subject": "Science", "grade_level": "13"}], "grade and a subject"),
    ([{"name": "A", "subject": "", "grade_level": "5"}], "grade and a subject"),
    ([{"name": " ", "subject": "Science", "grade_level": "5"}], "needs a name"),
    ([{"name": "Science", "subject": "Science", "grade_level": "5"},
      {"name": "science", "subject": "Science", "grade_level": "6"}], "Two classes are named"),
    ([{"name": f"Class {n}", "subject": "Science", "grade_level": "5"} for n in range(9)], "up to 8"),
])
def test_a_list_that_cannot_be_saved_is_refused_in_plain_words(rows, words):
    with pytest.raises(HTTPException) as refused:
        onboarding.clean_classes(rows)
    assert refused.value.status_code == 400
    assert words in refused.value.detail


# --- through the API ---------------------------------------------------------------------------------------------------

def test_every_class_listed_is_added_at_once(client, teacher):
    res = _save(client, teacher, FOUR)
    assert res.status_code == 200, res.text
    assert len(res.json()["created"]) == 4 and res.json()["kept"] == []
    assert _names(teacher["id"]) == sorted(c["name"] for c in FOUR)
    rows = _sql("SELECT grade_level, subject, school_year FROM classes WHERE teacher_id = %s::uuid AND name = %s",
                (teacher["id"], "6th Grade Science"), fetch="all")
    assert rows == [("6", "Science", onboarding.SCHOOL_YEAR)]


def test_saving_the_step_again_never_makes_a_second_copy(client, teacher):
    assert _save(client, teacher, FOUR[:2]).status_code == 200
    again = _save(client, teacher, FOUR)
    assert again.status_code == 200, again.text
    assert len(again.json()["created"]) == 2
    assert sorted(again.json()["kept"]) == ["5th Grade Mathematics", "5th Grade Science"]
    assert len(_names(teacher["id"])) == 4


def test_a_list_with_one_bad_row_adds_nothing(client, teacher):
    res = _save(client, teacher, [FOUR[0], {"name": "", "subject": "Science", "grade_level": "5"}])
    assert res.status_code == 400
    assert _names(teacher["id"]) == []


def test_the_plan_limit_holds_once_billing_is_on(client, teacher, monkeypatch):
    monkeypatch.setattr(onboarding, "class_limit", lambda cur, teacher_id: 1)
    res = _save(client, teacher, FOUR[:2])
    assert res.status_code == 402
    assert "includes 1 class" in res.json()["detail"]
    assert _names(teacher["id"]) == []
    assert _save(client, teacher, FOUR[:1]).status_code == 200


def test_one_teacher_never_adds_a_class_to_another(client, teacher):
    other_id, other_email = str(uuid4()), f"welcome-{uuid4().hex[:10]}@example.com"
    _sql(
        """INSERT INTO teachers (teacher_id, email, name, auth_provider, state_code, onboarding_complete)
           VALUES (%s::uuid, %s, 'Other Teacher', 'email', 'OH', false)""",
        (other_id, other_email),
    )
    try:
        # A teacher id in the body is ignored: the signed-in teacher gets the class.
        res = client.post("/api/v1/onboarding/step", headers=teacher["headers"],
                          json={"step": "classes", "teacher_id": other_id, "data": {"classes": FOUR[:1]}})
        assert res.status_code == 200, res.text
        assert _names(other_id) == []
        assert _names(teacher["id"]) == ["5th Grade Mathematics"]
    finally:
        _sql("DELETE FROM teachers WHERE teacher_id = %s::uuid", (other_id,))


def test_the_one_class_step_older_pages_send_still_works(client, teacher):
    res = client.post("/api/v1/onboarding/step", headers=teacher["headers"],
                      json={"step": "first_class", "data": {"name": "4th Grade Art", "subject": "Art", "grade_level": "4"}})
    assert res.status_code == 200, res.text
    assert _names(teacher["id"]) == ["4th Grade Art"]
