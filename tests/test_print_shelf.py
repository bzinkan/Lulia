"""The sheets a class can print, as lessons (Phase 135).

Brian's list on Scan showed eleven titles for four lessons: an edited sheet beside the version it came from, a
worksheet and its exit ticket as unrelated lines, and nothing about the day or whether a sheet was printed.

Run: docker compose exec api pytest tests/test_print_shelf.py -v
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime

import httpx

from src.lms_agents.tools.print_shelf import can_print, shelf, topic_of
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

CLS, OTHER = "class-5", "class-6"


def _row(aid, title, kind="worksheet", *, day=None, source=None, version=1, made=1, cls=CLS, status="complete"):
    return {"assignment_id": aid, "source_assignment_id": source, "title": title, "output_template_id": kind,
            "status": status, "class_id": cls, "assigned_date": day, "version": version,
            "created_at": datetime(2026, 11, made, 9)}


def test_titles_lose_the_kind_in_front():
    assert topic_of("Exit Ticket: Adding Fractions") == "Adding Fractions"
    assert topic_of("Warm-Up - Fractions on a Line") == "Fractions on a Line"
    assert topic_of("Quiz: ") == "Quiz:"
    assert topic_of("Adding Fractions") == topic_of("Adding Fractions")


def test_a_material_on_a_day_prints_only_when_a_student_hands_it_in_on_paper():
    for kind in ("worksheet", "exit_ticket", "warm_up", "quiz_test", "homework_packet", "own_sheet"):
        assert can_print(kind) and can_print(kind, None)
    for kind in ("slide_deck", "teacher_guide", "label_diagram", "own_slides", "", None):
        assert not can_print(kind)
    assert not can_print("worksheet", "student_slides")          # a worksheet given as slides is opened, not printed


def test_a_lesson_is_one_line_with_each_sheet_once_at_its_newest_version():
    rows = [
        _row("w1", "Subtracting Fractions with Unlike Denominators", day=date(2026, 12, 2), made=28),
        _row("w2", "Subtracting Fractions with Unlike Denominators", source="w1", version=2, cls=None, made=29),   # edited
        _row("w3", "Subtracting Fractions with Unlike Denominators", source="w2", version=3, cls=None, made=30),   # new look
        _row("e1", "Exit Ticket: Subtracting Fractions with Unlike Denominators", "exit_ticket", day=date(2026, 12, 2), made=28),
        _row("d1", "Subtracting Fractions with Unlike Denominators", "slide_deck", source="w1", version=2),        # slides are not printed
    ]
    (lesson,) = shelf(rows, class_id=CLS, printed={}, papers={})
    assert lesson["title"] == "Subtracting Fractions with Unlike Denominators" and lesson["day"] == "2026-12-02"
    assert [(s["assignment_id"], s["label"], s["versions"]) for s in lesson["sheets"]] == [("w3", "Worksheet", 3),
                                                                                         ("e1", "Exit ticket", 1)]


def test_a_version_keeps_the_day_of_the_sheet_it_came_from_and_a_switched_kind_joins_the_lesson():
    rows = [_row("w1", "Adding Fractions", day=date(2026, 12, 1)),
            _row("q1", "Adding Fractions", "quiz_test", source="w1", version=2, cls=None)]
    (lesson,) = shelf(rows, class_id=CLS, printed={}, papers={})
    assert lesson["day"] == "2026-12-01" and [s["kind"] for s in lesson["sheets"]] == ["worksheet", "quiz_test"]


def test_the_same_topic_on_two_days_is_two_lessons_and_two_copies_on_one_day_are_both_kept():
    rows = [_row("a", "Adding Fractions", day=date(2026, 12, 1)), _row("b", "Adding Fractions", day=date(2026, 12, 8)),
            _row("c", "Exit Ticket: Adding Fractions", "exit_ticket", day=date(2026, 12, 1), made=2),
            _row("d", "Exit Ticket: Adding Fractions", "exit_ticket", day=date(2026, 12, 1), made=3)]
    lessons = shelf(rows, class_id=CLS, printed={}, papers={})
    assert [l["day"] for l in lessons] == ["2026-12-08", "2026-12-01"]
    assert [s["assignment_id"] for s in lessons[1]["sheets"]] == ["a", "c", "d"]


def test_only_this_classes_sheets_and_only_finished_printable_ones():
    rows = [_row("mine", "Mine"), _row("theirs", "Theirs", cls=OTHER), _row("free", "In no class", cls=None),
            _row("printed-elsewhere", "Printed for 6th", cls=None), _row("printed-here", "Filed in 6th, printed for 5th", cls=OTHER),
            _row("draft", "Draft", status="prepared"), _row("guide", "Guide", "teacher_guide")]
    printed = {"printed-elsewhere": {"other": True}, "printed-here": datetime(2026, 12, 1)}
    titles = sorted(l["title"] for l in shelf(rows, class_id=CLS, printed=printed, papers={}))
    assert titles == ["Filed in 6th, printed for 5th", "In no class", "Mine"]


def test_each_sheet_carries_what_happened_to_it_here():
    rows = [_row("w", "Adding"), _row("e", "Exit Ticket: Adding", "exit_ticket")]
    (lesson,) = shelf(rows, class_id=CLS, printed={"w": datetime(2026, 12, 1, 8), "e": None}, papers={"w": (20, 12)})
    by = {s["assignment_id"]: s for s in lesson["sheets"]}
    assert (by["w"]["printed_at"], by["w"]["papers"], by["w"]["approved"]) == ("2026-12-01", 20, 12)
    assert (by["e"]["printed_at"], by["e"]["papers"]) == (None, 0)
    assert lesson["day"] is None and lesson["made"] == "2026-11-01"


def test_a_sheet_printed_and_scanned_then_edited_is_still_printed_and_scanned():
    rows = [_row("w1", "Adding", day=date(2026, 12, 1)), _row("w2", "Adding", source="w1", version=2, cls=None, made=3)]
    (lesson,) = shelf(rows, class_id=CLS, printed={"w1": datetime(2026, 11, 30, 8), "w2": datetime(2026, 12, 2, 8)},
                      papers={"w1": (18, 4), "w2": (2, 0)})
    (sheet,) = lesson["sheets"]
    assert (sheet["assignment_id"], sheet["printed_at"], sheet["papers"], sheet["approved"]) == ("w2", "2026-11-30", 20, 4)


def test_the_route_reads_one_class_of_the_teachers_own():
    a, b = _register("shelf"), _register("shelfb")
    cid = _new_class(a)
    kids = _roster(a, cid, [(1, "Ava Stone"), (2, "Ben Ortiz")])
    first, edited = str(uuid.uuid4()), str(uuid.uuid4())
    for aid, source, version, day in ((first, None, 1, "2026-12-02"), (edited, first, 2, None)):
        _sql("INSERT INTO assignments (assignment_id, teacher_id, class_id, title, output_template_id, output_format, "
             "questions, answer_key, status, version, source_assignment_id, assigned_date) VALUES (%s::uuid, %s::uuid, "
             "%s::uuid, 'Subtracting Fractions', 'worksheet', 'print', %s, %s, 'complete', %s, %s::uuid, %s) RETURNING 1",
             aid, a["teacher_id"], cid, json.dumps([]), json.dumps({}), version, source, day)
    _sql("INSERT INTO sheet_codes (code, teacher_id, assignment_id, version, class_id, student_id) "
         "VALUES (%s, %s::uuid, %s::uuid, 2, %s::uuid, %s::uuid) RETURNING 1", uuid.uuid4().hex[:10].upper(), a["teacher_id"],
         edited, cid, kids[1])
    _sql("INSERT INTO submissions (assignment_id, student_id, class_id, status, submission_method, approved_at) "
         "VALUES (%s::uuid, %s::uuid, %s::uuid, 'graded', 'scan_batch', NOW()) RETURNING 1", edited, kids[1], cid)
    url = f"{API}/api/v1/class-folders/{cid}/printable"
    assert httpx.get(url, headers=_auth(b), timeout=15).status_code == 403
    body = httpx.get(url, headers=_auth(a), timeout=15).json()
    assert body["roster"] == 2
    (lesson,) = body["lessons"]
    (sheet,) = lesson["sheets"]
    assert (lesson["day"], sheet["assignment_id"], sheet["versions"]) == ("2026-12-02", edited, 2)
    assert (sheet["papers"], sheet["approved"]) == (1, 1) and sheet["printed_at"]
