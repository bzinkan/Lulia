"""A class's materials as lessons (Phase 154).

Brian's Materials tab listed every sheet by the day it was made with a one-letter badge, so a warm-up (U, titled with
the lesson before) read as yesterday's worksheet (W), and a two-day lesson was two lines with the same name.

Run: docker compose exec api pytest tests/test_class_materials.py -v
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime

import httpx
from psycopg2.extras import Json

from src.lms_agents.tools.class_materials import kind_of, label_of, lessons, plain_topic
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

CLS, OTHER = "class-5", "class-6"
MON, TUE, WED, THU = date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


def _row(aid, title, kind="worksheet", *, day=None, source=None, version=1, made=1, cls=CLS, status="complete", **work):
    return {"assignment_id": aid, "source_assignment_id": source, "title": title, "output_template_id": kind,
            "status": status, "class_id": cls, "assigned_date": day, "version": version,
            "created_at": datetime(2026, 11, made, 9), "delivery": work.get("delivery"), "job": work.get("job"),
            "game": work.get("game", False), "topic": work.get("topic")}


def _cards(rows, **kw):
    return lessons(rows, class_id=CLS, printed=kw.pop("printed", {}), papers=kw.pop("papers", {}), **kw)


def test_every_kind_is_named_in_words():
    assert (kind_of("warm_up"), kind_of("worksheet")) == ("warm_up", "worksheet")
    assert (label_of("warm_up"), label_of("worksheet")) == ("Warm-up", "Worksheet")
    assert kind_of("worksheet", "student_slides") == "student_slides"
    assert kind_of("worksheet", None, "reteach") == "reteach" and label_of("reteach") == "Reteach"
    assert kind_of("worksheet", None, "something") == "worksheet"
    assert kind_of("slide_deck") == "slides" and kind_of("teacher_guide") == "teacher_guide"
    assert kind_of("task_cards", game=True) == "game" and kind_of("task_cards") == "task_cards"
    assert kind_of("label_diagram") == "activity" and kind_of("quiz") == "quiz_test"
    assert (kind_of("mystery_thing"), label_of("other", "mystery_thing")) == ("other", "Mystery thing")


def test_a_topic_loses_the_writers_notes():
    assert plain_topic("Adding fractions. Learning objective: I can add", None) == "Adding fractions"
    assert plain_topic("Fractions (a Chromebook slides activity: students answer every question", None) == "Fractions"
    assert plain_topic("Fractions (a quick class game: the teacher reads", None) == "Fractions"
    assert plain_topic(None, "Adding Fractions Warm-Up") == "Adding Fractions"
    assert plain_topic("", "Exit Ticket: Adding Fractions") == "Adding Fractions"


def test_a_day_is_one_card_titled_by_its_lesson_and_a_warm_up_is_with_its_day():
    rows = [
        _row("w1", "Adding Fractions with Unlike Denominators", day=WED, topic="Adding fractions with unlike denominators"),
        _row("u2", "Adding Fractions Warm-Up", "warm_up", day=THU, topic="Adding fractions with unlike denominators"),
        _row("w2", "Subtracting Fractions", day=THU),
        _row("g2", "Teacher Guide: Subtracting", "teacher_guide", day=THU),
        _row("e2", "Exit Ticket: Subtracting Fractions", "exit_ticket", day=THU),
    ]
    thursday, wednesday = _cards(rows, calendar={THU.isoformat(): "Subtracting Fractions with Unlike Denominators"})
    assert (thursday["title"], thursday["days"], thursday["from_calendar"]) == (
        "Subtracting Fractions with Unlike Denominators", ["2026-12-03"], True)
    assert [(m["kind"], m["label"]) for m in thursday["materials"]] == [
        ("warm_up", "Warm-up"), ("teacher_guide", "Teacher guide"), ("worksheet", "Worksheet"), ("exit_ticket", "Exit ticket")]
    warm = thursday["materials"][0]
    assert (warm["reviews"], warm["reviews_day"]) == ("Adding fractions with unlike denominators", "2026-12-02")
    assert wednesday["title"] == "Adding Fractions with Unlike Denominators" and not wednesday["from_calendar"]
    assert [m["printable"] for m in thursday["materials"]] == [True, False, True, True]


def test_a_lesson_on_days_in_a_row_is_one_card_with_its_days_numbered():
    rows = [_row("w1", "Adding Fractions", day=MON),
            _row("e1", "Exit Ticket: Adding Fractions", "exit_ticket", day=MON),
            _row("e2", "Exit Ticket: Adding Fractions", "exit_ticket", day=TUE),
            _row("w3", "Subtracting Fractions", day=WED)]
    title = "Adding Fractions with Unlike Denominators"
    wednesday, two = _cards(rows, calendar={MON.isoformat(): title, TUE.isoformat(): title})
    assert (two["title"], two["days"], two["day"]) == (title, ["2026-11-30", "2026-12-01"], "2026-11-30")
    assert [(m["assignment_id"], m["day_number"]) for m in two["materials"]] == [("w1", 1), ("e1", 1), ("e2", 2)]
    assert wednesday["days"] == ["2026-12-02"] and wednesday["materials"][0]["day_number"] is None
    # Friday and the Monday after are days in a row; the same lesson a week apart is two cards.
    later = _cards([_row("a", "Ratios", day=date(2026, 12, 4)), _row("b", "Ratios", day=date(2026, 12, 7)),
                    _row("c", "Ratios", day=date(2026, 12, 14))])
    assert [c["days"] for c in later] == [["2026-12-14"], ["2026-12-04", "2026-12-07"]]


def test_a_day_with_only_a_warm_up_has_no_name_of_its_own_and_a_deck_does_not_name_a_day():
    (only,) = _cards([_row("u", "Adding Fractions Warm-Up", "warm_up", day=THU)])
    assert only["title"] is None
    (day,) = _cards([_row("d", "Slides", "slide_deck", day=THU), _row("w", "Ratios and Rates", day=THU)])
    assert day["title"] == "Ratios and Rates"


def test_each_material_once_at_its_newest_version_and_what_was_made_from_a_sheet_is_on_its_day():
    rows = [
        _row("w1", "Ratios", day=THU, made=20),
        _row("w2", "Ratios", source="w1", version=2, cls=None, made=21),            # edited, no date of its own
        _row("w3", "Ratios", source="w2", version=3, cls=None, made=22, status="discarded"),
        _row("d1", "Ratios", "slide_deck", source="w1", version=2, cls=None),       # slides made from the sheet
        _row("s1", "Ratios", source="w1", version=2, cls=None, delivery="student_slides"),
        _row("s2", "Ratios", source="s1", version=3, cls=None, made=23),            # a version of the student slides
    ]
    (card,) = _cards(rows)
    got = {m["kind"]: (m["assignment_id"], m["versions"], m["edited"]) for m in card["materials"]}
    assert got == {"worksheet": ("w2", 2, "2026-11-21"), "slides": ("d1", 1, None),
                   "student_slides": ("s2", 2, "2026-11-23")}
    assert {m["kind"]: m["day"] for m in card["materials"]} == dict.fromkeys(got, "2026-12-03")


def test_a_sheet_with_a_job_and_a_game_are_named_for_it():
    rows = [_row("w", "Ratios", day=THU), _row("r", "Reteach: Ratios", day=THU, job="reteach"),
            _row("r2", "Reteach: Ratios", source="r", version=2, cls=None, made=5),     # its version keeps the job
            _row("g", "Ratio Game", "task_cards", game=True)]
    labels = sorted(m["label"] for c in _cards(rows) for m in c["materials"])
    assert labels == ["Game questions", "Reteach", "Worksheet"]


def test_only_this_classes_materials():
    rows = [_row("here", "Ratios", day=THU),
            _row("there", "Ratios", day=THU, cls=OTHER),
            _row("tray", "Unfiled sheet", cls=None),                         # in the Classes page's tray, not here
            _row("lent", "Printed for us", cls=OTHER),                       # filed elsewhere, printed for this class
            _row("old", "An old master", cls=None),                          # printed for no class
            _row("draft", "Prepared", status="prepared")]
    cards = lessons(rows, class_id=CLS, printed={"lent": datetime(2026, 12, 1), "old": datetime(2026, 12, 1)},
                    printed_here={"lent"}, papers={})
    assert sorted(m["assignment_id"] for c in cards for m in c["materials"]) == ["here", "lent"]


def test_what_happened_to_any_version_is_the_materials():
    rows = [_row("w1", "Ratios", day=THU), _row("w2", "Ratios", source="w1", version=2, cls=None, made=9)]
    (card,) = _cards(rows, printed={"w1": datetime(2026, 12, 2, 7)}, papers={"w1": (20, 18), "w2": (2, 0)})
    (m,) = card["materials"]
    assert (m["assignment_id"], m["printed_at"], m["papers"], m["approved"]) == ("w2", "2026-12-02", 22, 18)


def test_what_has_no_day_is_grouped_by_topic_and_newest_first():
    rows = [_row("w", "Volume of Prisms", made=10), _row("e", "Exit Ticket: Volume of Prisms", "exit_ticket", made=11),
            _row("own", "My Spelling List", "own_sheet", made=12), _row("t", "Ratios", day=THU, made=1)]
    dated, own, volume = _cards(rows)
    assert dated["day"] == "2026-12-03"
    assert (own["title"], own["days"], own["day"]) == ("My Spelling List", [], None)
    assert volume["title"] == "Volume of Prisms" and [m["kind"] for m in volume["materials"]] == ["worksheet", "exit_ticket"]


def test_the_route_reads_one_class_of_the_teachers_own_with_its_planned_lessons():
    a, b = _register("lessons"), _register("lessonsb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Ortiz")])
    sheet, warm = str(uuid.uuid4()), str(uuid.uuid4())
    plan = {"daily_plans": [{"day": "Thursday", "title": "Subtracting Fractions with Unlike Denominators"}]}
    _sql("INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'week', %s, 'approved', %s) RETURNING 1",
         str(uuid.uuid4()), cid, a["teacher_id"], MON, Json(plan))
    for aid, title, template in ((sheet, "Subtracting Fractions", "worksheet"), (warm, "Adding Fractions Warm-Up", "warm_up")):
        _sql("INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, "
             "questions, answer_key, status, version, assigned_date, work_order) VALUES (%s::uuid, %s::uuid, %s::uuid, "
             "%s, %s, 'print', %s, %s, 'complete', 1, %s, %s) RETURNING 1",
             aid, a["teacher_id"], cid, title, template, json.dumps([]), json.dumps({}), THU,
             Json({"topic": "Adding fractions"}))
    _sql("INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, class_id, student_id) "
         "VALUES (%s, %s::uuid, %s::uuid, 1, %s::uuid, %s::uuid) RETURNING 1", uuid.uuid4().hex[:10].upper(),
         a["teacher_id"], sheet, cid, kids[1])
    url = f"{API}/api/v1/class-folders/{cid}/lessons"
    assert httpx.get(url, headers=_auth(b), timeout=15).status_code == 403
    body = httpx.get(url, headers=_auth(a), timeout=15).json()
    assert body["roster"] == 2
    (card,) = body["lessons"]
    assert (card["title"], card["days"]) == ("Subtracting Fractions with Unlike Denominators", ["2026-12-03"])
    assert [(m["label"], bool(m["printed_at"])) for m in card["materials"]] == [("Warm-up", False), ("Worksheet", True)]
