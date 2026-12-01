"""How many questions a planned sheet has is decided by code (Phase 109)."""
from uuid import uuid4

from src.lms_agents.tools import day_shape, sheet_counts


def _order(template="worksheet", **extra):
    return {"output_template_id": template, "variant": template, **extra}


def _day(orders, kind="lesson"):
    return {"day": "mon", "date": "2026-11-30", "topic": "Adding fractions", "standards": ["5.NF.1"], "procedures": [],
            "pacing_lesson": {"lesson_id": "L1", "kind": kind}, "work_orders": orders}


def test_what_counts_as_a_count():
    assert sheet_counts.whole(10) == 10 and sheet_counts.whole("12") == 12 and sheet_counts.whole(8.0) == 8
    for value in (0, -3, True, None, "10-12", "ten", 2.5, []):
        assert sheet_counts.whole(value) is None


def test_whatever_the_planner_writes_the_sheets_have_the_classs_counts():
    counts = sheet_counts.clean_counts({"worksheet": 12}, "5", "Mathematics")
    for planner in (2, 0, "10-12", None, 40):
        week = day_shape.settle_days([_day([_order(question_count=planner, config={"question_count": planner}),
                                            _order("exit_ticket", question_count=1)])], 50, ["worksheet", "quiz_test"],
                                     by_lesson=True, counts=counts)
        assert [(o["output_template_id"], o["question_count"], o["config"]["question_count"]) for o in week[0]["work_orders"]] == [
            ("worksheet", 12, 12), ("exit_ticket", 4, 4)], planner
    test_day = day_shape.settle_days([_day([_order("quiz_test", question_count=25)], kind="assessment")], 50,
                                     ["quiz_test"], by_lesson=True, counts=counts)
    assert [(o["output_template_id"], o["question_count"]) for o in test_day[0]["work_orders"]] == [("quiz_test", 10)]


def test_the_grade_decides_the_defaults_and_the_ceiling():
    assert sheet_counts.clean_counts(None, "5", "Mathematics") == {
        "warm_up": 4, "worksheet": 10, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8, "reteach": 6, "challenge": 4, "fluency": 12}
    young = sheet_counts.clean_counts({"worksheet": 20}, "1", "Mathematics")
    assert young == {"warm_up": 3, "worksheet": 8, "exit_ticket": 3, "quiz_test": 8, "student_slides": 6, "reteach": 5, "challenge": 3, "fluency": 8}
    assert sheet_counts.clean_counts({"worksheet": 24}, "5", "Math")["worksheet"] == 16         # the grade band's ceiling
    assert sheet_counts.clean_counts({"worksheet": "lots", "exit_ticket": 99}, "6", "Math")["exit_ticket"] == 5
    assert max(sheet_counts.choices("1", "Math")["worksheet"]) == 8 and max(sheet_counts.choices("6", "Math")["worksheet"]) == 24
    assert all(options for options in sheet_counts.choices("K", "Math").values())


def test_a_number_the_teacher_asked_for_stays():
    asked = _order(question_count=6, config={"question_count": 6, "count_from": "teacher"})
    assert sheet_counts.settle(asked, {"worksheet": 12})["question_count"] == 6
    assert sheet_counts.settle(_order(config={"question_count": 6}), {"worksheet": 12})["question_count"] == 12
    for message in ("Make Monday's worksheet 6 questions", "fewer problems on Tuesday", "make the quiz shorter"):
        assert sheet_counts.asks_about_count(message), message
    for message in ("make Tuesday more hands-on", "use stations on Wednesday", "no homework on Friday"):
        assert not sheet_counts.asks_about_count(message), message


def test_a_change_to_a_preview_moves_a_count_only_when_the_teacher_asked():
    from src.lms_agents.tools.plan_reviser import _checked_work_orders
    original = [_order(question_count=10, config={"question_count": 10})]
    model_says = [{"output_template_id": "worksheet", "question_count": 2, "config": {"question_count": 2, "note": "stations"}}]
    kept = _checked_work_orders(model_says, original, count_asked=False)[0]
    assert kept["question_count"] == 10 and kept["config"]["question_count"] == 10 and kept["config"]["note"] == "stations"
    moved = _checked_work_orders(model_says, original, count_asked=True)[0]
    assert moved["question_count"] == 2 and moved["config"] == {"question_count": 2, "note": "stations", "count_from": "teacher"}
    # Asked about, but unchanged: the sheet keeps following the class's count.
    same = _checked_work_orders([{"output_template_id": "worksheet", "question_count": 10, "config": {}}], original, count_asked=True)[0]
    assert "count_from" not in same["config"]
    # A new format takes its own count, and a model cannot mark a number as the teacher's.
    swapped = _checked_work_orders([{"output_template_id": "exit_ticket", "question_count": 10,
                                     "config": {"count_from": "teacher", "question_count": 10}}], original, count_asked=False)[0]
    assert swapped["question_count"] == 4 and swapped["config"] == {"question_count": 4}
    assert sheet_counts.settle(swapped, {"exit_ticket": 3})["question_count"] == 3


def test_a_plan_made_before_this_never_builds_a_sheet_of_one_or_two():
    from src.lms_agents.crews.planning_crew import _build_plan_work_orders

    def built(order, shape=None):
        data = {"daily_plans": [_day([order])], **({"day_shape": shape} if shape else {})}
        return _build_plan_work_orders(str(uuid4()), data, "class", "teacher", "Mathematics", "5")[0]["work_order"]["question_count"]

    assert built(_order(question_count=2, config={"question_count": 2})) == 10
    assert built(_order(question_count=10, config={"question_count": "10-12"})) == 10
    assert built(_order("exit_ticket", question_count=0)) == 4
    assert built(_order(question_count=15, config={"question_count": 15})) == 15                 # a real number is kept
    assert built(_order(question_count=2, config={"question_count": 2}, confirmed=True)) == 2      # the teacher refined it
    assert built(_order(question_count=2, config={"question_count": 2, "count_from": "teacher"})) == 2
    assert built(_order("exit_ticket", question_count=2, config={"question_count": 2}), {"counts": {"exit_ticket": 2}}) == 2


def test_the_planner_is_told_the_counts_and_the_writer_is_held_to_them():
    from src.lms_agents.crews.assignment_crew import hold_question_count
    text = day_shape.prompt_section(50, by_lesson=True, counts={"worksheet": 12, "exit_ticket": 3, "quiz_test": 15, "student_slides": 8})
    assert "a worksheet has 12 questions, an exit ticket 3, a quiz 15" in text and "QUESTION COUNTS" not in day_shape.prompt_section(50)
    sheet = {"questions": [{"question_number": n} for n in range(1, 13)]}
    assert hold_question_count(sheet, 10) == 2 and [q["question_number"] for q in sheet["questions"]] == list(range(1, 11))
    assert hold_question_count(sheet, 10) == 0 and hold_question_count({"questions": [{}]}, 10) == 0
    assert hold_question_count({"raw_content": "x"}, 10) == 0 and hold_question_count(sheet, "10") == 0


def test_the_class_keeps_its_counts_and_a_preview_takes_them(monkeypatch):
    from fastapi.testclient import TestClient
    from psycopg2.extras import Json
    from src.lms_agents.main import app
    from src.lms_agents.routers import next_week
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher, other = _register("sheet-counts"), _register("sheet-counts-other")
    class_id = _new_class(teacher)
    _sql("UPDATE classes SET grade_level = '5', subject = 'Math' WHERE class_id = %s::uuid", class_id)
    client = TestClient(app, headers=_auth(teacher))
    put = lambda body: client.put("/api/v1/next-week/class-settings", json={"class_id": class_id, **body})    # noqa: E731
    assert put({"question_counts": {"worksheet": 12}}).json()["question_counts"] == {"warm_up": 4,
        "worksheet": 12, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8, "reteach": 6, "challenge": 4, "fluency": 12}
    saved = put({"question_counts": {"exit_ticket": 3}}).json()
    assert saved["question_counts"]["worksheet"] == 12 and saved["question_counts"]["exit_ticket"] == 3      # one choice at a time
    assert put({"print_look": "ink_saver"}).json()["question_counts"]["worksheet"] == 12
    assert put({"question_counts": {"worksheet": 2}}).status_code == 422

    seen = {}
    monkeypatch.setattr(next_week, "run_planner", lambda **kwargs: seen.update(kwargs) or {"daily_plans": []})
    assert client.post("/api/v1/next-week/preview", json={"class_id": class_id, "week_start": "2026-11-30", "note": "Fractions"}).status_code == 200
    assert seen["question_counts"]["worksheet"] == 12 and seen["question_counts"]["exit_ticket"] == 3

    plan_id = str(uuid4())
    stored = {"revision": 4, "day_shape": {"by_lesson": True, "include": ["worksheet"], "counts": {"worksheet": 10}}, "daily_plans": [
        _day([_order(question_count=10, config={"question_count": 10}),
              _order("exit_ticket", question_count=2, config={"question_count": 2, "count_from": "teacher"})])]}
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, selected_days, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, '2026-11-30', 'suggested', %s)""", plan_id, class_id, teacher["teacher_id"], Json(["mon"]), Json(stored))
    path = f"/api/v1/next-week/{plan_id}/question-counts"
    assert TestClient(app, headers=_auth(other)).put(path).status_code == 403
    body = client.put(path).json()
    assert [o["question_count"] for o in body["daily_plans"][0]["work_orders"]] == [12, 2] and body["revision"] == 5
    _sql("UPDATE lesson_plans SET status = 'generating' WHERE plan_id = %s::uuid", plan_id)
    assert client.put(path).status_code == 409                                        # a week being built stays as approved
