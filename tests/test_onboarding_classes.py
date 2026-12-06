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


def test_free_teacher_can_add_all_classes_with_billing_enabled(client, teacher, monkeypatch):
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    _sql("UPDATE teachers SET tier='free', credit_balance=0, credits_purchased=0 WHERE teacher_id=%s", (teacher["id"],))
    rows = [{"name": f"Class {n}", "subject": "Science", "grade_level": "5"} for n in range(10)]
    res = _save(client, teacher, rows)
    assert res.status_code == 200, res.text
    assert len(res.json()["created"]) == 10
    extra = client.post("/api/v1/classes/", headers=teacher["headers"], json={
        **rows[0], "teacher_id": teacher["id"], "name": "After onboarding", "school_year": "2026-2027",
    })
    assert extra.status_code == 200, extra.text
    assert len(_names(teacher["id"])) == 11
    assert client.get("/api/v1/billing/me", headers=teacher["headers"]).json()["max_classes"] == -1
    assert _sql("SELECT credit_balance, credits_purchased FROM teachers WHERE teacher_id=%s", (teacher["id"],)) == (0, 0)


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


def _step(client, teacher, name, data):
    return client.post("/api/v1/onboarding/step", headers=teacher["headers"], json={"step": name, "data": data})


def _studio(client, teacher):
    response = _step(client, teacher, "environment", {"workspace_environment": "high_school"})
    assert response.status_code == 200, response.text


def _course(*sections, name="Algebra 1"):
    return {"name": name, "subject": "Mathematics", "sections": list(sections)}


P2 = {"period": "Period 2", "grade_level": "9"}
P4 = {"period": "Period 4", "grade_level": "9"}


def test_return_from_studio_setup_keeps_existing_classes_and_requires_no_courses(client, teacher):
    def can_return():
        status = client.get("/api/v1/onboarding/status", headers=teacher["headers"])
        return status.json()["can_return_to_k8"]

    def undo():
        return _step(client, teacher, "return_to_k8", {})

    _studio(client, teacher)
    assert not can_return()
    client.post("/api/v1/onboarding/complete", headers=teacher["headers"]).raise_for_status()
    assert undo().status_code == 409
    cid = _sql("""INSERT INTO classes (teacher_id, name, grade_level, subject, school_year)
                   VALUES (%s, 'My class', '8', 'Math', '2026-2027') RETURNING class_id""", (teacher["id"],))[0]
    assert can_return()
    assert undo().status_code == 200
    assert undo().status_code == 200
    assert _sql("SELECT workspace_environment FROM teachers WHERE teacher_id=%s", (teacher["id"],)) == ("k8",)
    assert _sql("SELECT name FROM classes WHERE class_id=%s", (cid,)) == ("My class",)
    _studio(client, teacher)
    assert _step(client, teacher, "studio_courses", {"courses": [_course(P2)]}).is_success
    for archive in (False, True):
        if archive:
            _sql("UPDATE classes SET archived_at=NOW() WHERE teacher_id=%s AND course_id IS NOT NULL", (teacher["id"],))
        assert not can_return()
        assert undo().status_code == 409
    assert _sql("SELECT workspace_environment FROM teachers WHERE teacher_id=%s", (teacher["id"],)) == ("high_school",)


def test_environment_is_explicit_and_returned_by_auth_me(client, teacher):
    def profile():
        return client.get("/api/v1/auth/me", headers=teacher["headers"]).json()
    assert profile()["workspace_environment"] is None
    assert _step(client, teacher, "about_you", {"name": "Pat", "state_code": "OH", "school_name": "West High"}).is_success
    assert profile()["school_name"] == "West High"
    invalid = _step(client, teacher, "environment", {"workspace_environment": "Grade 9"})
    assert invalid.status_code == 400
    assert _step(client, teacher, "environment", {"workspace_environment": "k8"}).status_code == 200
    assert profile()["workspace_environment"] == "k8"
    refused = _step(client, teacher, "studio_courses", {"courses": [_course(P2)]})
    assert refused.status_code == 409
    assert _names(teacher["id"]) == []
    _studio(client, teacher)
    assert client.post("/api/v1/onboarding/complete", headers=teacher["headers"]).status_code == 200
    assert profile()["workspace_environment"] == "high_school"
    assert profile()["onboarding_complete"]


def test_studio_retries_preserve_courses_periods_and_existing_class_ids(client, teacher):
    existing = _save(client, teacher, [{"name": "My existing class", "subject": "Mathematics", "grade_level": "9"}])
    class_id = existing.json()["created"][0]
    _studio(client, teacher)
    data = {"courses": [_course(dict(P2, class_id=class_id), P4)]}
    for _ in range(2):
        response = _step(client, teacher, "studio_courses", data)
        assert response.status_code == 200, response.text
    classes = client.get("/api/v1/classes/", headers=teacher["headers"]).json()["classes"]
    assert len(classes) == 2
    periods = {cls["period"]: cls for cls in classes}
    linked = periods["Period 2"]
    assert linked["class_id"] == class_id and linked["name"] == "My existing class"
    assert linked["course_subject"] == "Mathematics"
    assert linked["course_id"] == periods["Period 4"]["course_id"] and linked["course_name"] == "Algebra 1"
    assert periods["Period 4"]["class_id"] != class_id
    assert client.get(f"/api/v1/classes/{class_id}", headers=teacher["headers"]).json()["course_name"] == "Algebra 1"


def test_free_teacher_can_save_every_period_with_billing_enabled(client, teacher, monkeypatch):
    monkeypatch.setenv("LULIA_BILLING_ENABLED", "1")
    _sql("UPDATE teachers SET tier='free', credit_balance=0, credits_purchased=0 WHERE teacher_id=%s", (teacher["id"],))
    _studio(client, teacher)
    periods = [{"period": f"Period {n}", "grade_level": "9"} for n in range(1, 10)]
    for _ in range(2):
        response = _step(client, teacher, "studio_courses", {"courses": [_course(*periods), _course(P4, name="Geometry")]})
        assert response.status_code == 200, response.text
    assert len(_names(teacher["id"])) == 10
    assert _sql("SELECT count(*) FROM teacher_courses WHERE teacher_id=%s", (teacher["id"],)) == (2,)
    assert _sql("SELECT credit_balance, credits_purchased FROM teachers WHERE teacher_id=%s", (teacher["id"],)) == (0, 0)


def test_concurrent_studio_retries_do_not_duplicate_periods(client, teacher):
    from concurrent.futures import ThreadPoolExecutor
    _studio(client, teacher)
    data = {"courses": [_course(P2, P4)]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: _step(client, teacher, "studio_courses", data), range(2)))
    assert [response.status_code for response in responses] == [200, 200]
    assert len(_names(teacher["id"])) == 2
    assert _sql("SELECT count(*) FROM teacher_courses WHERE teacher_id=%s", (teacher["id"],)) == (1,)


def test_foreign_section_rolls_back_other_periods_and_courses(client, teacher):
    other_id, email = str(uuid4()), f"studio-{uuid4().hex}@example.com"
    _sql("INSERT INTO teachers (teacher_id, email, name) VALUES (%s, %s, 'Other')", (other_id, email))
    try:
        other_class = _sql("""INSERT INTO classes (teacher_id, name, subject, grade_level, school_year)
                              VALUES (%s, 'Other Algebra', 'Mathematics', '9', '2026-2027') RETURNING class_id""",
                           (other_id,))[0]
        _studio(client, teacher)
        data = {"courses": [_course(P2), _course(dict(P4, class_id=str(other_class)), name="Geometry")]}
        refused = _step(client, teacher, "studio_courses", data)
        assert refused.status_code == 404
        assert _names(teacher["id"]) == []
        assert _sql("SELECT count(*) FROM teacher_courses WHERE teacher_id=%s", (teacher["id"],)) == (0,)
        assert _sql("SELECT course_id FROM classes WHERE class_id=%s", (other_class,)) == (None,)
    finally:
        _sql("DELETE FROM classes WHERE teacher_id=%s", (other_id,))
        _sql("DELETE FROM teachers WHERE teacher_id=%s", (other_id,))


def test_edit_and_restore_cannot_duplicate_an_active_course_period(client, teacher):
    _studio(client, teacher)
    setup = {"courses": [_course(P2, P4)]}
    assert _step(client, teacher, "studio_courses", setup).status_code == 200
    by_period = {cls["period"]: cls for cls in client.get("/api/v1/classes/", headers=teacher["headers"]).json()["classes"]}
    route = "/api/v1/classes/" + by_period["Period 4"]["class_id"]
    assert client.put(route, headers=teacher["headers"], json={"period": "Period 2"}).status_code == 409
    assert client.put(route, headers=teacher["headers"], json={"subject": "Science"}).status_code == 400
    assert client.put(route, headers=teacher["headers"], json={"grade_level": "5"}).status_code == 400
    assert client.post(route + "/archive", headers=teacher["headers"]).status_code == 200
    assert _step(client, teacher, "studio_courses", setup).status_code == 200
    assert client.post(route + "/unarchive", headers=teacher["headers"]).status_code == 409
    assert len(_names(teacher["id"])) == 2
