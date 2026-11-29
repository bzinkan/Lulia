"""Coming back to Next Week reopens the class's newest week, and student slides open as slides (Phase 105)."""
from uuid import uuid4


def test_next_week_reopens_the_newest_week_for_its_own_teacher():
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("reopen-week")
    other = _register("reopen-week-other")
    class_id = _new_class(teacher)
    client = TestClient(app, headers=_auth(teacher))

    def latest(**params):
        return client.get("/api/v1/next-week/latest", params={"class_id": class_id, **params})

    assert latest(from_week="2026-11-23").json() == {"plan": None, "pack": None}
    assert latest().status_code == 400                                   # it must say which week

    def plan(week, status, data, minutes_ago):
        plan_id = str(uuid4())
        _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date,
                                          status, plan_data, created_at)
                VALUES (%s, %s, %s, 'week', %s, %s, %s, %s, NOW() - make_interval(mins => %s))""",
             plan_id, class_id, teacher["teacher_id"], Json(["mon"]), week, status, Json(data), minutes_ago)
        return plan_id

    earlier = plan("2026-11-16", "complete", {"daily_plans": []}, 1)        # an earlier week, built most recently
    plan("2026-11-30", "suggested", {"daily_plans": [{"day": "Monday"}], "revision": 1}, 30)
    newest = plan("2026-11-30", "suggested", {
        "daily_plans": [{"day": "Monday"}, {"day": "Tuesday"}], "revision": 3, "undo": [{"day": "Monday"}],
        "chat": [{"role": "teacher", "text": "Make Tuesday hands-on"}, {"role": "lulia", "text": "Done."}],
        "practice": [{"day": "tue", "site": "ixl", "site_name": "IXL", "what": "Fractions"}],
    }, 5)

    got = latest(from_week="2026-11-23").json()
    shown = got["plan"]
    assert got["pack"] is None
    assert (shown["plan_id"], shown["status"], shown["week_start_date"]) == (newest, "suggested", "2026-11-30")
    assert [day["day"] for day in shown["daily_plans"]] == ["Monday", "Tuesday"] and shown["revision"] == 3
    assert shown["can_undo"] is True and "undo" not in shown                # the undo copy stays on the server
    assert shown["chat"][0]["text"] == "Make Tuesday hands-on" and shown["practice"][0]["what"] == "Fractions"
    assert latest(week_start="2026-11-16").json()["plan"]["plan_id"] == earlier

    # Once approved, the week comes back with its pack.
    _sql("UPDATE lesson_plans SET status = 'complete', plan_data = plan_data || %s WHERE plan_id = %s",
         Json({"generation_progress": {"completed": 0, "total": 0, "assignments": []}}), newest)
    got = latest(from_week="2026-11-23").json()
    assert got["plan"]["status"] == "complete"
    assert got["pack"]["plan_id"] == newest and got["pack"]["status"] == "complete" and got["pack"]["assignments"] == []

    # Another teacher sees nothing of it, even with the class's id.
    assert TestClient(app, headers=_auth(other)).get(
        "/api/v1/next-week/latest", params={"class_id": class_id, "from_week": "2026-11-23"}).json() == {
        "plan": None, "pack": None}
