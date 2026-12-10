"""The teacher says what to change in a pack that is already built (Phase 118)."""
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.lms_agents.tools import pack_changes, week_materials
from src.lms_agents.tools.pack_changes import PackProblem, change_pack, checked, undo_pack

MON, TUE, WED = "2031-03-03", "2031-03-04", "2031-03-05"
COUNTS = {"warm_up": 4, "worksheet": 10, "exit_ticket": 4, "quiz_test": 10, "student_slides": 8}


class Says:
    def __init__(self, answer):
        self.answer, self.prompts = answer, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.answer))], stop_reason="end_turn")


def _content(title, n=4):
    return {"title": title, "instructions": "", "questions": [
        {"question_number": i, "question_text": f"{i}/9 + 1/9 =", "answer": f"{i + 1}/9", "difficulty": "easy", "standard_code": "5.NF.1"}
        for i in range(1, n + 1)]}


@pytest.fixture()
def pack(monkeypatch):
    from psycopg2.extras import Json
    from fastapi.testclient import TestClient
    from src.lms_agents.inngest.client import inngest_client
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    sent = []

    async def _send(event):
        sent.append(event)

    monkeypatch.setattr(inngest_client, "send", _send)
    teacher, other = _register("pack-change"), _register("pack-change-other")
    class_id, tid, plan_id = _new_class(teacher), teacher["teacher_id"], str(uuid4())
    days = {"mon": ["worksheet", "exit_ticket"], "tue": ["worksheet", "exit_ticket"], "wed": ["exit_ticket"]}
    dates = {"mon": MON, "tue": TUE, "wed": WED}
    daily, entries, ids = [], [], {}
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', %s, 'complete', '{}')""", plan_id, class_id, tid, MON)
    for day, kinds in days.items():
        daily.append({"day": day, "date": dates[day], "title": f"Lesson {day}", "topic": f"Topic {day}", "standards": ["5.NF.1"],
                      "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Review."}],
                      "work_orders": [week_materials.order(k, ["5.NF.1"], COUNTS[k]) for k in kinds]})
        for kind in kinds:
            aid = ids[(day, kind)] = str(uuid4())
            _sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, plan_id, title, output_template_id, output_format, status,
                                             assigned_date, version, content_json, questions, answer_key, work_order, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'html', 'complete', %s, 1, %s, %s, '{}', %s, NOW() - INTERVAL '1 hour')""",
                 aid, class_id, tid, plan_id, f"{day} {kind}", kind, dates[day], Json(_content(f"{day} {kind}")),
                 Json(_content("x")["questions"]), Json({"subject": "Mathematics", "grade_level": "5", "topic": f"Topic {day}"}))
            entries.append({"day": day, "assignment_id": aid, "template": kind, "source": "generate"})
    data = {"daily_plans": daily, "grade_level": "5", "subject": "Mathematics", "day_shape": {"counts": COUNTS},
            "generation_progress": {"completed": 5, "total": 5, "materials": entries, "build_sig": "x",
                                    "assignments": [{**e, "status": "complete", "title": "t"} for e in entries]}}
    _sql("UPDATE lesson_plans SET plan_data = %s WHERE plan_id = %s", Json(data), plan_id)

    class Pack:
        pass

    p = Pack()
    p.id, p.tid, p.class_id, p.ids, p.sent, p.sql, p.data = plan_id, tid, class_id, ids, sent, _sql, data
    p.client, p.stranger = TestClient(app, headers=_auth(teacher)), TestClient(app, headers=_auth(other))
    p.now = lambda: _sql("SELECT plan_data, status FROM lesson_plans WHERE plan_id = %s", plan_id)[0]
    p.kinds = lambda: [(e["day"], e["template"]) for e in p.now()[0]["generation_progress"]["materials"]]
    p.status = lambda aid: _sql("SELECT status FROM assignments WHERE assignment_id = %s", aid)[0][0]
    p.say = lambda message, changes, answer="", lesson=False: change_pack(
        plan_id, tid, message, client=Says({"changes": changes, "answer": answer, "about_the_lesson": lesson}))

    def calendar():
        body = p.client.get("/api/v1/teacher-calendar/days", params={"class_id": class_id, "start": MON, "end": "2031-03-07"}).json()
        return {d["date"]: sorted(m["title"] for m in d["materials"]) for d in body["days"]}

    p.calendar = calendar
    return p


@pytest.fixture()
def refined(monkeypatch, pack):
    """Stands in for the refine: stores the next version of the sheet and says what it did."""
    from psycopg2.extras import Json
    asked = []

    def refine(source, teacher_id, message, **kw):
        asked.append((str(source["assignment_id"]), message))
        if "impossible" in message:
            return {"applied": False, "note": "the answers did not check out."}
        new = str(uuid4())
        pack.sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, plan_id, title, output_template_id, output_format, status,
                                             version, source_assignment_id, content_json, questions)
                    VALUES (%s, %s, %s, %s, 'New version', %s, 'html', 'complete', 2, %s, %s, '[]')""",
                 new, pack.class_id, pack.tid, pack.id, source["output_template_id"], str(source["assignment_id"]), Json(_content("n")))
        return {"applied": True, "assignment_id": new, "title": "New version", "template": source["output_template_id"], "summary": "Changed question 1."}

    from src.lms_agents.tools import assignment_refiner
    monkeypatch.setattr(assignment_refiner, "refine_assignment", refine)
    return asked


def test_the_message_decides_what_may_change(pack):
    edit = {"do": "edit", "sheet": "S3", "ask": "make it easier"}                        # Tuesday's worksheet
    assert [c["assignment_id"] for c in checked([edit], pack.data, "make Tuesday's worksheet easier")] == [pack.ids[("tue", "worksheet")]]
    assert checked([edit], pack.data, "make Monday's worksheet easier") == []              # not the day named
    assert checked([edit], pack.data, "make Tuesday's exit ticket easier") == []           # not the sheet named
    assert checked([{"do": "remove", "sheet": "S3"}], pack.data, "make Tuesday's worksheet easier") == []
    assert checked([{"do": "remove", "sheet": "S3"}], pack.data, "drop Tuesday's worksheet")[0]["do"] == "remove"
    assert checked([{"do": "edit", "sheet": "S99", "ask": "x"}, {"do": "edit", "sheet": "S3", "ask": ""}, {"do": "dance"}, "junk"], pack.data, "x") == []
    add = {"do": "add", "day": "wed", "kind": "warm_up", "questions": 9}
    assert checked([add, add], pack.data, "add a warm-up Wednesday") == [{"do": "add", "day": "wed", "kind": "warm_up", "about": "", "questions": 6}]
    assert checked([{**add, "day": "fri"}], pack.data, "add a warm-up Friday") == []       # no lesson that day
    everywhere = [{**add, "day": d} for d in ("mon", "tue", "wed")]
    assert [c["day"] for c in checked(everywhere, pack.data, "a warm-up every day, like Wednesday")] == ["mon", "tue", "wed"]
    assert len(checked([{"do": "edit", "sheet": f"S{i}", "ask": "easier"} for i in range(1, 6)], pack.data, "make it all easier")) == 5


def test_an_edit_is_a_new_version_in_the_same_place(pack, refined):
    out = pack.say("Make Tuesday's worksheet easier", [{"do": "edit", "sheet": "S3", "ask": "make it easier"}])
    assert refined == [(pack.ids[("tue", "worksheet")], "make it easier")] and out["events"] == []
    assert out["reply"] == "Tuesday's worksheet: Changed question 1."
    data, status = pack.now()
    assert status == "complete" and pack.kinds() == [("mon", "worksheet"), ("mon", "exit_ticket"), ("tue", "worksheet"), ("tue", "exit_ticket"), ("wed", "exit_ticket")]
    assert [e["assignment_id"] for e in data["generation_progress"]["materials"]][2] == out["changed"][0]
    assert pack.calendar()[TUE] == ["New version", "tue exit_ticket"] and pack.status(pack.ids[("tue", "worksheet")]) == "complete"


def test_one_edit_that_fails_does_not_stop_another_and_is_said(pack, refined):
    out = pack.say("Make Tuesday's worksheet easier and the exit ticket impossible", [
        {"do": "edit", "sheet": "S3", "ask": "easier"}, {"do": "edit", "sheet": "S4", "ask": "impossible"}])
    assert out["reply"] == ("Tuesday's worksheet: Changed question 1. "
                            "Tuesday's exit ticket is unchanged: the answers did not check out.") and len(out["changed"]) == 1


def test_a_sheet_is_added_in_its_place_in_the_lesson_and_sent_to_be_made(pack):
    answer = pack.client.post(f"/api/v1/next-week/{pack.id}/pack/change", json={"message": "x"})
    assert answer.status_code == 409                                                       # no model is set up in the tests
    out = pack.say("Add a 4 question warm-up on Wednesday", [{"do": "add", "day": "wed", "kind": "warm_up", "questions": 4}])
    assert out["reply"] == "Adding a warm-up with 4 questions to Wednesday. It's being made now."
    (event,), data = out["events"], pack.now()[0]
    work_order = event["work_order"]
    assert (work_order["output_template_id"], work_order["question_count"], work_order["topic"]) == ("warm_up", 4, "Topic tue")
    assert pack.kinds()[4:] == [("wed", "warm_up"), ("wed", "exit_ticket")] and pack.now()[1] == "generating"
    wed = data["daily_plans"][2]
    assert [o["output_template_id"] for o in wed["work_orders"]] == ["warm_up", "exit_ticket"] and wed["asked_materials"]["add"] == ["warm_up"]
    row = pack.sql("SELECT status, assigned_date::text, plan_id::text FROM assignments WHERE assignment_id = %s", event["assignment_id"])
    assert row == [("generating", WED, pack.id)] and data["generation_progress"]["total"] == 6
    # Building this plan again (a retry of the job) pairs every row with its own sheet and makes no second one.
    from src.lms_agents.crews.planning_crew import prepare_plan_materials
    again = prepare_plan_materials(pack.id)["materials"]
    assert [m["assignment_id"] for m in again] == [e["assignment_id"] for e in data["generation_progress"]["materials"]]
    assert [m["template"] for m in again] == [k for _, k in pack.kinds()]
    with pytest.raises(PackProblem, match="still being built"):
        pack.say("Add a quiz Monday", [])


def test_a_sheet_is_taken_out_with_its_versions_unless_it_was_used(pack, refined):
    pack.say("Make Tuesday's worksheet easier", [{"do": "edit", "sheet": "S3", "ask": "easier"}])
    newer = pack.now()[0]["generation_progress"]["materials"][2]["assignment_id"]
    pack.sql("INSERT INTO assignment_events (assignment_id, teacher_id, kind) VALUES (%s, %s, 'pdf')", pack.ids[("mon", "exit_ticket")], pack.tid)
    out = pack.say("Drop Tuesday's worksheet and Monday's exit ticket", [{"do": "remove", "sheet": "S3"}, {"do": "remove", "sheet": "S2"}])
    assert out["reply"] == "Took Tuesday's worksheet out of the pack. Monday's exit ticket stays, because you downloaded it."
    assert (pack.status(newer), pack.status(pack.ids[("tue", "worksheet")]), pack.status(pack.ids[("mon", "exit_ticket")])) == ("discarded", "discarded", "complete")
    assert pack.kinds() == [("mon", "worksheet"), ("mon", "exit_ticket"), ("tue", "exit_ticket"), ("wed", "exit_ticket")]
    assert pack.calendar()[TUE] == ["tue exit_ticket"]
    tue = pack.now()[0]["daily_plans"][1]
    assert [o["output_template_id"] for o in tue["work_orders"]] == ["exit_ticket"] and tue["asked_materials"]["drop"] == ["worksheet"]


def test_undo_puts_the_pack_back(pack, refined):
    start = pack.now()[0]
    pack.say("Make Tuesday's worksheet easier", [{"do": "edit", "sheet": "S3", "ask": "easier"}])
    pack.say("Drop Wednesday's exit ticket", [{"do": "remove", "sheet": "S5"}])
    assert pack.calendar()[WED] == [] and undo_pack(pack.id, pack.tid).startswith("The pack is back")
    assert pack.calendar()[WED] == ["wed exit_ticket"] and pack.calendar()[TUE] == ["New version", "tue exit_ticket"]
    undo_pack(pack.id, pack.tid)
    now = pack.now()[0]
    assert pack.calendar()[TUE] == ["tue exit_ticket", "tue worksheet"] and now["daily_plans"] == start["daily_plans"]
    assert [e["assignment_id"] for e in now["generation_progress"]["materials"]] == [e["assignment_id"] for e in start["generation_progress"]["materials"]]
    with pytest.raises(PackProblem, match="no change to undo"):
        undo_pack(pack.id, pack.tid)


def test_undo_refuses_what_it_cannot_put_back(pack, refined):
    out = pack.say("Make Tuesday's worksheet easier", [{"do": "edit", "sheet": "S3", "ask": "easier"}])
    new = out["changed"][0]
    pack.sql("INSERT INTO sheet_codes (code, assignment_id, teacher_id, class_id) VALUES (%s, %s, %s, %s)", uuid4().hex[:10], new, pack.tid, pack.class_id)
    with pytest.raises(PackProblem, match="because you printed it"):
        undo_pack(pack.id, pack.tid)
    pack.sql("DELETE FROM sheet_codes WHERE assignment_id = %s", new)
    from src.lms_agents.crews.planning_crew import replace_plan_progress_assignment
    replace_plan_progress_assignment(pack.id, new, pack.ids[("mon", "worksheet")], "refine")     # changed another way since
    pack.sql("UPDATE lesson_plans SET status = 'complete' WHERE plan_id = %s", pack.id)
    with pytest.raises(PackProblem, match="changed in another way"):
        undo_pack(pack.id, pack.tid)


def test_a_question_or_a_request_about_the_lesson_changes_nothing(pack):
    before = pack.now()[0]["generation_progress"]
    assert pack.say("Why is there no worksheet on Wednesday?", [], "It is day 2 of one lesson.")["reply"] == "It is day 2 of one lesson."
    # A lesson changes a day at a time (Phase 197): with no day named, Lulia asks which.
    assert pack.say("Make the lessons more hands-on", [], "Which sheet?", lesson=True)["reply"].startswith("Which day's lesson?")
    assert "couldn't tell what to change" in pack.say("Change the worksheet", [])["reply"]
    data, status = pack.now()
    assert status == "complete" and data["generation_progress"]["materials"] == before["materials"] and not data.get("pack_changes")
    assert [m["role"] for m in data["pack_chat"]] == ["teacher", "lulia"] * 3


def test_student_names_never_reach_the_model(pack):
    pack.sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 3, 'Marisol Quintero', true)", pack.class_id)
    model = Says({"changes": [], "answer": "Which sheet for STUDENT_X?"})
    change_pack(pack.id, pack.tid, "Make it easier for Marisol Quintero", client=model)
    assert "Marisol" not in model.prompts[0] and "Quintero" not in model.prompts[0]
    assert pack.now()[0]["pack_chat"][0]["text"] == "Make it easier for Marisol Quintero"          # the teacher's own words, for the teacher


def test_the_route_is_the_teachers_own_and_returns_the_pack(pack, refined, monkeypatch):
    monkeypatch.setattr(pack_changes, "llm_api_key", lambda: "test")
    monkeypatch.setattr(pack_changes, "get_client", lambda api_key=None: Says({"changes": [
        {"do": "add", "day": "mon", "kind": "warm_up"}, {"do": "edit", "sheet": "S1", "ask": "easier"}]}))
    url = f"/api/v1/next-week/{pack.id}/pack/change"
    assert pack.stranger.post(url, json={"message": "Add a warm-up Monday"}).status_code == 403
    body = pack.client.post(url, json={"message": "Add a warm-up Monday and make the worksheet easier"}).json()
    assert "Adding a warm-up with 4 questions to Monday" in body["reply"] and len(pack.sent) == 1 and body["pack"]["status"] == "generating"
    assert body["pack"]["can_undo_pack"] and [m["role"] for m in body["pack"]["pack_chat"]] == ["teacher", "lulia"]
    assert "pack_changes" not in json.dumps(body["pack"]["plan_data"])
    latest = pack.client.get("/api/v1/next-week/latest", params={"class_id": pack.class_id, "week_start": MON}).json()
    assert "pack_changes" not in json.dumps(latest) and latest["pack"]["can_undo_pack"] is True
    assert pack.client.post(f"/api/v1/next-week/{pack.id}/pack/undo").status_code == 409            # a sheet is still being made
    pack.sql("UPDATE assignments SET status = 'complete' WHERE plan_id = %s AND status = 'generating'", pack.id)
    assert pack.client.get(f"/api/v1/next-week/{pack.id}").json()["status"] == "complete"
    undone = pack.client.post(f"/api/v1/next-week/{pack.id}/pack/undo").json()
    assert len(undone["pack"]["assignments"]) == 5 and undone["pack"]["can_undo_pack"] is False


# ---------------------------------------------------------------------------
# A day's lesson in a week that is already built (Phase 197)
# ---------------------------------------------------------------------------
REVIEW = {"day": "tue", "title": "Review: adding fractions", "topic": "Review of adding fractions", "standards": ["5.NF.1"],
          "learning_objectives": ["I can add fractions with like denominators."],
          "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Stations that review adding fractions."}]}


def _teach(pack, message, days, reply="", changes=()):
    """A message about a lesson: the same stand-in answers the reading of the message and the writing of the lesson."""
    model = Says({"changes": list(changes), "answer": "", "about_the_lesson": True, "reply": reply, "days": days})
    return change_pack(pack.id, pack.tid, message, client=model), model


def _finish(pack):
    pack.sql("UPDATE assignments SET status = 'complete', title = 'Made again' WHERE plan_id = %s AND status = 'generating'", pack.id)
    pack.sql("UPDATE lesson_plans SET status = 'complete' WHERE plan_id = %s", pack.id)


def _lessons(pack):
    body = pack.client.get("/api/v1/teacher-calendar/days", params={"class_id": pack.class_id, "start": MON, "end": "2031-03-07"}).json()
    return {d["date"]: (d["lesson"] or {}).get("title") for d in body["days"]}


def test_one_days_lesson_changes_and_the_days_after_it_stay(pack):
    pack.say("Add a 4 question warm-up on Wednesday", [{"do": "add", "day": "wed", "kind": "warm_up", "questions": 4}])
    _finish(pack)
    before = pack.now()[0]
    old = {(e["day"], e["template"]): e["assignment_id"] for e in before["generation_progress"]["materials"]}
    out, model = _teach(pack, "On Tuesday, make the lesson a review of adding fractions", [REVIEW], "Tuesday is now a review day.")
    assert out["reply"] == ("Tuesday is now a review day. Making Tuesday's worksheet and exit ticket again to match. "
                            "Wednesday's warm-up reviews Tuesday's lesson, so it is being made again too.")
    assert out["applied"] and out["changed_days"] == ["tue"] and len(out["events"]) == 3 and len(model.prompts) == 2
    data, status = pack.now()
    mon, tue, wed = data["daily_plans"]
    assert status == "generating" and mon == before["daily_plans"][0]                         # Monday byte for byte
    assert (tue["title"], tue["topic"], tue["learning_objectives"]) == (
        "Review: adding fractions", "Review of adding fractions", ["I can add fractions with like denominators."])
    assert wed["warm_up_review"]["topic"] == "Review of adding fractions" and wed["title"] == "Lesson wed"
    # The pack keeps its order; only Tuesday's two sheets and Wednesday's warm-up are new.
    now = {(e["day"], e["template"]): e["assignment_id"] for e in data["generation_progress"]["materials"]}
    assert list(now) == list(old)
    changed = {key for key in now if now[key] != old[key]}
    assert changed == {("tue", "worksheet"), ("tue", "exit_ticket"), ("wed", "warm_up")}
    assert {pack.status(old[key]) for key in changed} == {"discarded"} and {pack.status(now[key]) for key in changed} == {"generating"}
    topics = {event["work_order"]["output_template_id"]: event["work_order"]["topic"] for event in out["events"]}
    assert topics == {"worksheet": "Review of adding fractions", "exit_ticket": "Review of adding fractions",
                      "warm_up": "Review of adding fractions"}
    rows = pack.sql("SELECT assigned_date::text FROM assignments WHERE assignment_id = ANY(%s::uuid[]) ORDER BY assigned_date",
                    [now[key] for key in sorted(changed)])
    assert [r[0] for r in rows] == [TUE, TUE, WED]
    assert _lessons(pack)[TUE] == "Review: adding fractions" and _lessons(pack)[WED] == "Lesson wed"   # the Calendar follows
    # A retry of the week's job pairs every row with its own sheet and makes no second one.
    from src.lms_agents.crews.planning_crew import prepare_plan_materials
    again = prepare_plan_materials(pack.id)["materials"]
    assert [m["assignment_id"] for m in again] == [e["assignment_id"] for e in data["generation_progress"]["materials"]]
    # Undo puts the lesson back with the sheets it had.
    _finish(pack)
    assert undo_pack(pack.id, pack.tid).startswith("The lesson and its sheets are back")
    after = pack.now()[0]
    assert after["daily_plans"] == before["daily_plans"] and _lessons(pack)[TUE] == "Lesson tue"
    assert [e["assignment_id"] for e in after["generation_progress"]["materials"]] == list(old.values())
    assert {pack.status(aid) for aid in old.values()} == {"complete"} and {pack.status(now[key]) for key in changed} == {"discarded"}


def test_a_lesson_taught_another_way_keeps_the_sheets_on_the_same_topic(pack):
    before = pack.now()[0]
    hands_on = {"day": "mon", "title": "Lesson mon", "topic": "Topic mon", "standards": ["5.NF.1"],
                "procedures": [{"phase": "Warm-up", "duration_minutes": 10, "description": "Fraction strips in pairs."}]}
    out, _ = _teach(pack, "Make Monday's lesson more hands-on", [hands_on], "Monday now uses fraction strips.")
    assert out["reply"] == "Monday now uses fraction strips. Monday's sheets stay as they are."
    assert out["events"] == [] and out["changed"] == [] and out["applied"] and out["changed_days"] == ["mon"]
    data, status = pack.now()
    assert status == "complete" and data["generation_progress"]["materials"] == before["generation_progress"]["materials"]
    assert data["daily_plans"][0]["procedures"][0]["description"] == "Fraction strips in pairs."
    assert data["daily_plans"][1:] == before["daily_plans"][1:] and data["lessons_changed"] == 1
    undo_pack(pack.id, pack.tid)
    assert pack.now()[0]["daily_plans"] == before["daily_plans"]


def test_a_sheet_the_teacher_used_stays_on_its_day_when_its_lesson_changes(pack):
    printed = pack.ids[("tue", "worksheet")]
    pack.sql("INSERT INTO sheet_codes (code, assignment_id, teacher_id, class_id) VALUES (%s, %s, %s, %s)", uuid4().hex[:10], printed, pack.tid, pack.class_id)
    out, _ = _teach(pack, "Tuesday should be a review day", [REVIEW])
    assert out["reply"] == ("I changed Tuesday's lesson. Making Tuesday's worksheet and exit ticket again to match. "
                            "The worksheet Tuesday had stays on your Calendar, because you printed it.")
    assert pack.status(printed) == "complete" and pack.status(pack.ids[("tue", "exit_ticket")]) == "discarded"
    assert printed not in [e["assignment_id"] for e in pack.now()[0]["generation_progress"]["materials"]]
    assert "tue worksheet" in pack.calendar()[TUE]


def test_a_sheet_dropped_with_the_lesson_leaves_and_one_added_is_made(pack):
    out, _ = _teach(pack, "On Tuesday make the lesson a review day with an easier worksheet, drop the exit ticket and add a warm-up", [REVIEW], "",
                    [{"do": "remove", "sheet": "S4"}, {"do": "add", "day": "tue", "kind": "warm_up"},
                     {"do": "edit", "sheet": "S3", "ask": "easier"}])
    assert out["reply"] == ("I changed Tuesday's lesson. Making Tuesday's worksheet again to match. Took the exit ticket off Tuesday. "
                            "Ask for changes to Tuesday's sheets once they are made. "
                            "Adding a warm-up with 4 questions to Tuesday. It's being made now.")
    assert pack.kinds() == [("mon", "worksheet"), ("mon", "exit_ticket"), ("tue", "warm_up"), ("tue", "worksheet"), ("wed", "exit_ticket")]
    tue = pack.now()[0]["daily_plans"][1]
    assert tue["asked_materials"] == {"add": ["warm_up"], "drop": ["exit_ticket"]} and len(out["events"]) == 2
    assert pack.status(pack.ids[("tue", "exit_ticket")]) == "discarded"


def test_a_lesson_changes_only_on_a_day_the_message_names_and_the_pack_has(pack):
    before = pack.now()[0]
    out, model = _teach(pack, "Make the lessons a review of adding fractions", [REVIEW])
    assert len(model.prompts) == 1                                                             # the lesson was never written
    assert out["reply"] == ("Which day's lesson? Name the day and say what to change, for example "
                            "\"On Wednesday, make the lesson a review day\".")
    assert _teach(pack, "Make Friday a review day", [{**REVIEW, "day": "fri"}])[0]["reply"] == "This pack has no lesson on Friday."
    # The writer answered for a day nobody named: code keeps the week as it was.
    out, _ = _teach(pack, "Make Monday's lesson a review day", [REVIEW])
    assert out["reply"] == "I couldn't make that change. Try saying it another way." and not out["applied"]
    pack.sql("UPDATE lesson_plans SET plan_data = plan_data || '{\"lessons_changed\": 12}' WHERE plan_id = %s", pack.id)
    assert "start the week over" in _teach(pack, "Tuesday should be a review day", [REVIEW])[0]["reply"]
    now = pack.now()[0]
    assert now["daily_plans"] == before["daily_plans"] and not now.get("pack_changes")
    assert now["generation_progress"]["materials"] == before["generation_progress"]["materials"]


def test_a_changed_lesson_gives_up_the_weeks_figures_chosen_for_the_old_one(pack):
    figures = {"version": 1, "items": [{"letter": "A", "caption": "A fraction strip", "days": ["mon", "tue"]},
                                       {"letter": "B", "caption": "A number line", "days": ["wed"]}]}
    pack.sql("UPDATE lesson_plans SET plan_data = plan_data || %s::jsonb WHERE plan_id = %s", json.dumps({"figures": figures}), pack.id)
    _teach(pack, "Tuesday should be a review day", [REVIEW])
    assert [f["days"] for f in pack.now()[0]["figures"]["items"]] == [["mon"], ["wed"]]
    _finish(pack)
    undo_pack(pack.id, pack.tid)
    assert pack.now()[0]["figures"] == figures


def test_a_changed_lessons_sheets_take_its_new_standards(pack):
    from src.lms_agents.tools import plan_reviser
    days = pack.now()[0]["daily_plans"]
    moved = {**REVIEW, "standards": ["5.NF.2"]}
    out = plan_reviser.revise_lessons(pack.now()[0], pack.tid, "Tuesday should be on 5.NF.2", {"tue"}, client=Says({"reply": "Done.", "days": [moved]}))
    assert out["changed"] == ["tue"] and out["reply"] == "Done." and out["days"][0] == days[0] and out["days"][2] == days[2]
    assert [o["standards_ids"] for o in out["days"][1]["work_orders"]] == [["5.NF.2"], ["5.NF.2"]]
    assert all(o["config"]["teacher_changed"] for o in out["days"][1]["work_orders"])
    # Sheets are code's: a list of them inside a day is never read, and neither is a day nobody named.
    sneaky = {**REVIEW, "work_orders": [{"output_template_id": "quiz_test", "question_count": 30}]}
    out = plan_reviser.revise_lessons(pack.now()[0], pack.tid, "Tuesday should be a review day", {"tue"},
                                      client=Says({"reply": "", "days": [sneaky, {**REVIEW, "day": "mon"}]}))
    assert out["changed"] == ["tue"] and [o["output_template_id"] for o in out["days"][1]["work_orders"]] == ["worksheet", "exit_ticket"]
    assert out["days"][0] == days[0]


def test_student_names_never_reach_the_lessons_writer(pack):
    pack.sql("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, 3, 'Marisol Quintero', true)", pack.class_id)
    out, model = _teach(pack, "On Tuesday make the lesson easier for Marisol Quintero", [REVIEW], "Tuesday is easier for Marisol Quintero.")
    assert len(model.prompts) == 2 and not any("Marisol" in prompt or "Quintero" in prompt for prompt in model.prompts)
    assert "Marisol" not in json.dumps(pack.now()[0]["daily_plans"])


def test_the_route_changes_a_lesson_and_says_which_day(pack, monkeypatch):
    from src.lms_agents.tools import plan_reviser
    model = Says({"changes": [], "about_the_lesson": True, "reply": "Tuesday is now a review day.", "days": [REVIEW]})
    for module in (pack_changes, plan_reviser):
        monkeypatch.setattr(module, "llm_api_key", lambda: "test")
        monkeypatch.setattr(module, "get_client", lambda api_key=None: model)
    body = pack.client.post(f"/api/v1/next-week/{pack.id}/pack/change", json={"message": "On Tuesday, make the lesson a review day"}).json()
    assert body["changed_days"] == ["tue"] and body["applied"] and len(pack.sent) == 2 and body["pack"]["status"] == "generating"
    assert body["pack"]["plan_data"]["daily_plans"][1]["title"] == "Review: adding fractions" and body["pack"]["can_undo_pack"]
    assert [a["status"] for a in body["pack"]["assignments"]] == ["complete", "complete", "generating", "generating", "complete"]
