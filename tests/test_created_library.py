"""Saved work is read from its original records and removed at the source."""
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg2.extras import Json

from src.lms_agents.main import app
from src.lms_agents.tools import auth, storage
from src.lms_agents.tools.db import get_connection
from tests.test_print_for_class import _sql
from tests.test_scan_batches import _new_assignment


def test_library_reads_existing_work_and_removes_the_same_records(monkeypatch):
    owner, other, classroom, second, foreign = [str(uuid4()) for _ in range(5)]
    current_teacher = owner
    monkeypatch.setitem(app.dependency_overrides, auth.require_teacher, lambda: current_teacher)
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for teacher in (owner, other):
                cur.execute("INSERT INTO teachers (teacher_id, email, name) VALUES (%s, %s, 'Test teacher')",
                            (teacher, f"{teacher}@example.test"))
            for class_id, teacher in ((classroom, owner), (second, owner), (foreign, other)):
                cur.execute("INSERT INTO classes (class_id, teacher_id, name, grade_level, subject, school_year) "
                            "VALUES (%s, %s, 'Test class', '5', 'Math', '2026-2027')", (class_id, teacher))
        conn.commit()
    finally:
        conn.close()

    aid = _new_assignment(owner, classroom)
    unfiled = _new_assignment(owner, None)
    separate = _new_assignment(owner, second)
    activity = _new_assignment(owner, classroom, template="label_diagram")
    activity_id = str(uuid4())
    removed_objects = []
    monkeypatch.setattr(storage, "delete", lambda bucket, key: removed_objects.append(key))
    _sql("UPDATE assignments SET output_format = 'interactive' WHERE assignment_id = %s", activity)
    _sql("INSERT INTO interactive_activities (activity_id, assignment_id, teacher_id, class_id, status) "
         "VALUES (%s, %s, %s, %s, 'live')", activity_id, activity, owner, classroom)
    game, plan, legacy = (str(uuid4()) for _ in range(3))
    entry = {"assignment_id": aid, "status": "complete", "day": "mon"}
    progress = {"materials": [entry], "assignments": [entry], "total": 1, "completed": 1}
    _sql("INSERT INTO class_games (game_id, class_id, teacher_id, title, way, status) "
         "VALUES (%s, %s, %s, 'Quiz board', 'laptop', 'ready')", game, classroom, owner)
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, status, week_start_date, plan_data) "
         "VALUES (%s, %s, %s, 'week', 'complete', '2026-11-23', %s)",
         plan, classroom, owner, Json({"generation_progress": progress}))
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, status, week_start_date, plan_data) "
         "VALUES (%s, %s, %s, 'week', 'complete', '2026-11-23', %s)",
         legacy, classroom, owner, Json({"generation_progress": {"assignments": [entry], "total": 1, "completed": 1}}))
    _sql("UPDATE assignments SET plan_id = %s WHERE assignment_id = %s", plan, aid)
    _sql("INSERT INTO generation_history (teacher_id, assignment_id, content_fingerprint) VALUES (%s, %s, 'test')",
         owner, aid)
    paper = str(uuid4())
    _sql("INSERT INTO submissions (submission_id, assignment_id, class_id) VALUES (%s, %s, %s)", paper, aid, classroom)
    _sql("INSERT INTO grades (submission_id, question_number) VALUES (%s, 1)", paper)

    client = TestClient(app)
    library = "/api/v1/library/work"

    def items(class_id=None):
        response = client.get(library, params={"class_id": class_id} if class_id else {})
        assert response.status_code == 200, response.text
        return {item["id"]: item for item in response.json()["items"]}

    assert client.get(library, params={"class_id": foreign}).status_code in (403, 404)
    saved = items(classroom)
    assert set(saved) == {aid, game, plan, legacy, activity}
    assert saved[aid]["has_student_work"] is True
    assert saved[activity]["category"] == "activities"
    assert set(items()) == {unfiled}
    assert set(items(second)) == {separate}

    current_teacher = other
    assert client.delete(f"/api/v1/assignments/{aid}").status_code in (403, 404)
    assert client.delete(f"{library}/plans/{plan}").status_code == 404
    current_teacher = owner
    chosen = client.get("/api/v1/next-week/latest", params={"class_id": classroom, "plan_id": plan}).json()
    assert chosen["plan"]["plan_id"] == plan
    _sql("UPDATE lesson_plans SET status = 'generating' WHERE plan_id = %s", plan)
    assert client.delete(f"/api/v1/assignments/{aid}").status_code == 409
    _sql("UPDATE lesson_plans SET status = 'complete' WHERE plan_id = %s", plan)
    assert client.delete(f"/api/v1/assignments/{aid}").status_code == 200
    # A missing row and a private row have the same response. Verify deletion
    # independently so a denied read alone can never satisfy this check.
    assert _sql("SELECT assignment_id FROM assignments WHERE assignment_id=%s", aid) == []
    assert client.get(f"/api/v1/assignments/{aid}").status_code in (403, 404)
    pack = client.get(f"/api/v1/next-week/{plan}").json()
    assert pack["assignments"] == []
    assert pack["plan_data"]["generation_progress"]["total"] == 0
    assert client.get(f"/api/v1/next-week/{legacy}").json()["assignments"] == []
    assert _sql("SELECT grade_id FROM grades WHERE submission_id = %s", paper) == []
    assert _sql("SELECT assignment_id FROM generation_history WHERE teacher_id = %s", owner) == [(None,)]
    assert client.delete(f"/api/v1/assignments/{activity}").status_code == 200
    assert _sql("SELECT activity_id FROM interactive_activities WHERE activity_id = %s", activity_id) == []
    assert removed_objects == [f"activities/{activity_id}/index.html"]
    assert set(items(classroom)) == {game, plan, legacy}

    _sql("UPDATE assignments SET plan_id = %s WHERE assignment_id = %s", plan, separate)
    assert client.delete(f"{library}/plans/{plan}").status_code == 200
    assert client.get(f"/api/v1/next-week/{plan}").status_code == 404
    assert client.get(f"/api/v1/assignments/{separate}").status_code == 200
    assert client.delete(f"{library}/plans/{legacy}").status_code == 200
    assert client.delete(f"/api/v1/class-games/{game}").status_code == 200
    assert client.get(f"/api/v1/class-games/{game}").status_code == 404
    assert items(classroom) == {}
