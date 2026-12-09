"""A class list saved from the page: each student keeps their own record whatever number they are given.

A student is a row of ``students``; their papers, marks, mastery, scan codes and gradebook cells hang on its
``student_id``, never on the number. The class number is what a student bubbles on a master or spare copy and what
the lists are sorted by, so a teacher can close a gap or number the list A to Z without moving anyone's work.

The page sends ``keeps_ids``: every student it keeps carries their ``student_id``, and a row without one is a child
new to this list. Such a row takes back the record of a student who left the list under the same name (the rule
``google_integration_sync.copy_class_lists`` already follows), or of an unnamed number in a class that runs on
numbers; otherwise it is a new student. A student left off the list is retired, never deleted, so their work stays.

Without ``keeps_ids`` (a page from before this) a number keeps its student when only the name changes, as it always
did, and ``new_student`` gives the number to a different child.
"""
from __future__ import annotations

from typing import Any, Optional

MAX_NUMBER = 99
_PARKED = -1_000_000          # out of the way while numbers move: below every retired number


class ClassListError(ValueError):
    """What the teacher sent cannot be a class list (the message is for the teacher)."""


def name_key(name: Optional[str]) -> str:
    """The same name, however it was spaced or capitalised (``google_integration_sync._name_key``)."""
    return " ".join(str(name or "").split()).casefold()


def save(cur, class_id: str, rows: list[dict[str, Any]], keeps_ids: bool = False) -> None:
    """Make the class's active list ``rows``: ``{class_number, display_name, student_id?, new_student?}``.

    One transaction, the caller's. The class's students are locked first, so two saves cannot both take a number."""
    numbers = [int(r["class_number"]) for r in rows]
    if len(set(numbers)) != len(numbers):
        raise ClassListError("Two students have the same class number.")
    if any(n < 0 or n > MAX_NUMBER for n in numbers):
        raise ClassListError(f"Class numbers go from 0 to {MAX_NUMBER}.")
    # The class first, as a copy from Classroom does, so a save and a copy never run into each other.
    cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
    cur.execute(
        "SELECT student_id::text AS student_id, class_number, display_name, active FROM students "
        "WHERE class_id = %s::uuid FOR UPDATE",
        (class_id,),
    )
    everyone = {r["student_id"]: dict(r) for r in cur.fetchall()}
    holder = {s["class_number"]: sid for sid, s in everyone.items()}

    ids = [str(r["student_id"]) for r in rows if r.get("student_id")]
    if len(set(ids)) != len(ids):
        raise ClassListError("A student is on this list twice.")
    if any(sid not in everyone for sid in ids):
        raise ClassListError("A student on this list is not in this class. Load the class list again.")

    claimed: set[str] = set(ids)
    plan: list[tuple[Optional[str], int, Optional[str]]] = []     # (student kept or taken back, number, name)
    for r in rows:
        number = int(r["class_number"])
        name = (r.get("display_name") or "").strip() or None
        if r.get("student_id"):
            plan.append((str(r["student_id"]), number, name))
            continue
        back = None
        if r.get("new_student"):
            pass                                                   # a different child: never the old record
        elif keeps_ids:
            back = _taken_back(everyone, claimed, number, name, holder)
        else:
            sid = holder.get(number)                               # the old page: a number keeps its student
            back = sid if sid and sid not in claimed else None
        if back:
            claimed.add(back)
        plan.append((back, number, name))

    # Anyone holding a number the list gives to someone else steps aside first; a student who stays off the list
    # and is in the way is retired under a number below zero, as a replaced child always was.
    taken = {number: sid for sid, number, _ in plan}
    moving = [sid for sid, number, _ in plan if sid and everyone[sid]["class_number"] != number]
    in_the_way = [sid for sid, s in everyone.items()
                  if sid not in claimed and s["class_number"] in taken and taken[s["class_number"]] != sid]
    for i, sid in enumerate(moving + in_the_way):
        cur.execute("UPDATE students SET class_number = %s WHERE student_id = %s::uuid", (_PARKED - i, sid))
    kept_numbers = [s["class_number"] for sid, s in everyone.items() if sid not in in_the_way and sid not in moving]
    lowest = min([n for n in kept_numbers if n < 0] + [0])
    for i, sid in enumerate(in_the_way):
        cur.execute("UPDATE students SET class_number = %s, active = false WHERE student_id = %s::uuid",
                    (lowest - 1 - i, sid))

    for sid, number, name in plan:
        if sid:
            cur.execute(
                "UPDATE students SET class_number = %s, display_name = %s, active = true WHERE student_id = %s::uuid",
                (number, name, sid),
            )
        else:
            cur.execute(
                "INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s::uuid, %s, %s, true)",
                (class_id, number, name),
            )
    left = [sid for sid in everyone if sid not in claimed and sid not in in_the_way]
    if left:
        cur.execute("UPDATE students SET active = false WHERE student_id = ANY(%s::uuid[])", (left,))


def add_name(cur, class_id: str, name: Optional[str]) -> dict[str, Any]:
    """Put one student on the class's list by name, the way Update from Google Classroom does
    (``google_integration_sync.copy_class_lists``), for a paper graded from Classroom whose student is not on the
    list yet (2026-12-09). A student on the list under that name is that student; one who left the list under it comes
    back with their own record, on their own number while it is theirs, else on the next free one; anyone else is new
    on the next free number. Nothing else on the list moves. One transaction, the caller's.

    Returns ``{student_id, class_id, class_number, display_name, added}``; ``added`` is False when they were there."""
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise ClassListError("This paper has no name to put on the class list. Choose whose it is.")
    cur.execute("SELECT 1 FROM classes WHERE class_id = %s::uuid FOR UPDATE", (class_id,))
    cur.execute(
        "SELECT student_id::text AS student_id, class_id::text AS class_id, class_number, display_name, active "
        "FROM students WHERE class_id = %s::uuid FOR UPDATE",
        (class_id,),
    )
    everyone = [dict(r) for r in cur.fetchall()]
    same = [s for s in everyone if name_key(s["display_name"]) == name_key(name)]
    listed = [s for s in same if s["active"]]
    if len(listed) > 1:
        raise ClassListError("Two students on this class list have that name. Choose which one it is.")
    if listed:
        return {**_student(listed[0]), "added": False}
    left = [s for s in same if not s["active"]]
    back = left[0] if len(left) == 1 else None
    if back and back["class_number"] > 0:            # their number is still theirs
        cur.execute("UPDATE students SET active = true WHERE student_id = %s::uuid", (back["student_id"],))
        return {**_student(back), "added": True}
    numbers = free_numbers({s["class_number"] for s in everyone}, 1)
    if not numbers:
        raise ClassListError(f"This class list is full: class numbers go up to {MAX_NUMBER}.")
    if back:                                         # retired below zero: their number went to another child
        cur.execute("UPDATE students SET class_number = %s, active = true WHERE student_id = %s::uuid",
                    (numbers[0], back["student_id"]))
        return {**_student(back), "class_number": numbers[0], "added": True}
    cur.execute(
        "INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s::uuid, %s, %s, true) "
        "RETURNING student_id::text AS student_id",
        (class_id, numbers[0], name),
    )
    row = cur.fetchone()
    student_id = row["student_id"] if isinstance(row, dict) else row[0]
    return {"student_id": student_id, "class_id": class_id, "class_number": numbers[0], "display_name": name,
            "added": True}


def free_numbers(used: set[int], count: int) -> list[int]:
    """The next unused class numbers: after the highest in use, then any gap below it
    (``google_integration_sync._free_numbers``, which a copy from Classroom uses)."""
    top = max([number for number in used if number > 0], default=0)
    after = [n for n in range(top + 1, MAX_NUMBER + 1) if n not in used]
    gaps = [n for n in range(1, top) if n not in used]
    return (after + gaps)[:count]


def _student(row: dict) -> dict[str, Any]:
    return {key: row[key] for key in ("student_id", "class_id", "class_number", "display_name")}


def _taken_back(everyone: dict, claimed: set[str], number: int, name: Optional[str], holder: dict) -> Optional[str]:
    """The record a new row takes back: the one unclaimed student of the class with this name, or, for a row with
    no name, the unnamed student who held this number. None for a child new to the class."""
    if name:
        same = [sid for sid, s in everyone.items() if sid not in claimed and name_key(s["display_name"]) == name_key(name)]
        return same[0] if len(same) == 1 else None
    sid = holder.get(number)
    if sid and sid not in claimed and not (everyone[sid]["display_name"] or "").strip():
        return sid
    return None
