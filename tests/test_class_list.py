"""A class list where a number can change and a student keeps their own record (Phase 163).

Run: docker compose exec api pytest tests/test_class_list.py -v
"""
from __future__ import annotations

import httpx
import pytest

from tests.test_print_for_class import _sql
from tests.test_scan_batches import API, _auth, _new_class, _register


@pytest.fixture(scope="module")
def teacher():
    return _register("classlist")


def _put(t, class_id, students, keeps_ids=True):
    return httpx.put(f"{API}/api/v1/classes/{class_id}/students", headers=_auth(t), timeout=15,
                     json={"students": students, "keeps_ids": keeps_ids})


def _list(t, class_id, students, keeps_ids=True):
    r = _put(t, class_id, students, keeps_ids)
    assert r.status_code == 200, r.text
    return {s["display_name"] or f"#{s['class_number']}": s for s in r.json()["students"]}


def _everyone(class_id):
    return {sid: (number, name, active) for sid, number, name, active in _sql(
        "SELECT student_id::text, class_number, display_name, active FROM students WHERE class_id = %s::uuid", class_id)}


def test_renumbering_moves_numbers_and_never_a_record(teacher):
    room = _new_class(teacher)
    start = _list(teacher, room, [{"class_number": 1, "display_name": "Ana Diaz"},
                                  {"class_number": 2, "display_name": "Ben Cole"},
                                  {"class_number": 3, "display_name": "Cara Ames"}], keeps_ids=False)
    ana, ben, cara = (start[n]["student_id"] for n in ("Ana Diaz", "Ben Cole", "Cara Ames"))
    # Ana leaves: the list is 2 and 3, and the teacher closes the gap.
    _list(teacher, room, [{"class_number": 2, "display_name": "Ben Cole", "student_id": ben},
                          {"class_number": 3, "display_name": "Cara Ames", "student_id": cara}])
    closed = _list(teacher, room, [{"class_number": 1, "display_name": "Ben Cole", "student_id": ben},
                                   {"class_number": 2, "display_name": "Cara Ames", "student_id": cara}])
    assert (closed["Ben Cole"]["student_id"], closed["Ben Cole"]["class_number"]) == (ben, 1)
    assert (closed["Cara Ames"]["student_id"], closed["Cara Ames"]["class_number"]) == (cara, 2)
    rows = _everyone(room)
    assert rows[ana][2] is False and rows[ana][0] < 0, "Ana's number went to Ben, so her record is parked below zero"
    # Two students swap numbers in one save.
    swapped = _list(teacher, room, [{"class_number": 2, "display_name": "Ben Cole", "student_id": ben},
                                    {"class_number": 1, "display_name": "Cara Ames", "student_id": cara}])
    assert swapped["Ben Cole"]["class_number"] == 2 and swapped["Cara Ames"]["class_number"] == 1
    assert swapped["Ben Cole"]["student_id"] == ben


def test_a_new_row_is_a_new_child_unless_the_name_is_one_who_left(teacher):
    room = _new_class(teacher)
    start = _list(teacher, room, [{"class_number": 1, "display_name": "Ana Diaz"},
                                  {"class_number": 2, "display_name": "Ben Cole"}], keeps_ids=False)
    ana, ben = start["Ana Diaz"]["student_id"], start["Ben Cole"]["student_id"]
    # Number 1 to a different child: Ana is not on the list, so Dev is new and Ana keeps her record off the list.
    after = _list(teacher, room, [{"class_number": 1, "display_name": "Dev Bose"},
                                  {"class_number": 2, "display_name": "Ben Cole", "student_id": ben}])
    assert after["Dev Bose"]["student_id"] not in (ana, ben)
    assert _everyone(room)[ana][1:] == ("Ana Diaz", False)
    # Remove everyone, then add them again by name: each takes back their own record, on whatever number.
    _list(teacher, room, [])
    assert not any(active for _, _, active in _everyone(room).values())
    back = _list(teacher, room, [{"class_number": 1, "display_name": "ben  cole"},
                                 {"class_number": 2, "display_name": "Ana Diaz"},
                                 {"class_number": 3, "display_name": "Dev Bose"}])
    assert back["ben  cole"]["student_id"] == ben and back["Ana Diaz"]["student_id"] == ana
    assert back["Dev Bose"]["student_id"] == after["Dev Bose"]["student_id"]


def test_a_class_of_numbers_gets_its_numbers_back(teacher):
    room = _new_class(teacher)
    start = _list(teacher, room, [{"class_number": n} for n in (1, 2, 3)], keeps_ids=False)
    ids = {s["class_number"]: s["student_id"] for s in start.values()}
    _list(teacher, room, [])
    again = _list(teacher, room, [{"class_number": n} for n in (1, 2, 3)])
    assert {s["class_number"]: s["student_id"] for s in again.values()} == ids


def test_the_old_page_still_renames_a_number(teacher):
    room = _new_class(teacher)
    first = _list(teacher, room, [{"class_number": 1, "display_name": "Al"}], keeps_ids=False)
    second = _list(teacher, room, [{"class_number": 1, "display_name": "Alan"}], keeps_ids=False)
    assert second["Alan"]["student_id"] == first["Al"]["student_id"]


def test_a_list_that_cannot_be_saved_says_why(teacher):
    room, other = _new_class(teacher), _new_class(teacher)
    mine = _list(teacher, room, [{"class_number": 1, "display_name": "Ana Diaz"}], keeps_ids=False)["Ana Diaz"]["student_id"]
    elsewhere = _list(teacher, other, [{"class_number": 1, "display_name": "Ben Cole"}], keeps_ids=False)["Ben Cole"]["student_id"]
    wrong = _put(teacher, room, [{"class_number": 1, "display_name": "Ben Cole", "student_id": elsewhere}])
    assert wrong.status_code == 422 and "not in this class" in wrong.json()["detail"]
    twice = _put(teacher, room, [{"class_number": 1, "student_id": mine}, {"class_number": 2, "student_id": mine}])
    assert twice.status_code == 422 and "twice" in twice.json()["detail"]
    same = _put(teacher, room, [{"class_number": 4}, {"class_number": 4}])
    assert same.status_code == 422
    assert _everyone(room)[mine] == (1, "Ana Diaz", True), "nothing was saved"
