"""Teacher review, class-wide practice and reusing a saved set through the Games API."""
from datetime import date, timedelta
from uuid import uuid4

import httpx
import pytest

from tests.test_class_games import _class, _game, _make, _page, _sheet, _sums
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _register


def _paper(sheet, classroom, student, misses, *, approved=True):
    """Question eight was answered correctly. The response, grade notes and name must never reach a game."""
    _sql(
        """WITH paper AS (
               INSERT INTO submissions (assignment_id, class_id, student_id, student_name, status, approved_at)
               VALUES (%s, %s, %s, 'Private student name', 'graded', CASE WHEN %s THEN NOW() END)
               RETURNING submission_id)
           INSERT INTO grades (submission_id, question_number, student_response, points_earned, points_possible, feedback)
           SELECT submission_id, n, 'Private answer', CASE WHEN n = 8 THEN 1 ELSE 0 END, 1, 'Private comment'
           FROM paper CROSS JOIN unnest(%s::int[]) AS n""",
        sheet, classroom, student, approved, [*misses, 8],
    )


@pytest.fixture(scope="module")
def classes():
    teacher, other = _register("reviewA"), _register("reviewB")
    first = _class(teacher, "First", "6", "Math")
    second = _class(teacher, "Second", "6", "Math")
    theirs = _class(other, "Other", "6", "Math")
    students = _roster(teacher, first, [(1, "Quincy Arbor"), (2, "Jade Arbor"), (3, "Ariel Arbor")])
    elsewhere = _roster(teacher, second, [(1, "Oliver Fern")])
    day = date.today() - timedelta(days=3)
    items = _sums(8) + [("What is shown in the drawing?", "18")]
    sheet = _sheet(teacher["teacher_id"], first, "Doubles", items, day=day)
    upcoming = _sheet(teacher["teacher_id"], first, "Next week", _sums(8, start=50), day=day + timedelta(days=7))
    # Two distinct students miss 1–4 and 9. Question 9 needs the page, so just 1–4 should be available.
    _paper(sheet, first, students[1], [5])                       # replaced by their newer approved work
    _paper(sheet, first, students[1], [1, 2, 3, 4, 6, 7, 9])
    _paper(sheet, first, students[2], [1, 2, 3, 4, 5, 9])
    _paper(sheet, first, students[3], [6], approved=False)       # still waiting for approval
    _paper(sheet, second, elsewhere[1], [7])                     # same material, different class
    for student in (students[1], students[2]):
        _paper(upcoming, first, student, [1, 2, 3, 4])
    return {
        "teacher": teacher, "other": other, "first": first, "second": second, "theirs": theirs,
        "students": students, "sheet": sheet,
        "reserve": _sheet(teacher["teacher_id"], first, "More doubles", _sums(5, start=20), day=day),
        "many": _sheet(teacher["teacher_id"], first, "Extra practice", _sums(12, start=30), day=day),
    }


def _save(teacher, game, state):
    response = httpx.put(f"{API}/api/v1/class-games/{game['game_id']}/state",
                         headers=_auth(teacher), json={"state": state}, timeout=20)
    response.raise_for_status()
    return response.json()["state"]


def _swap(teacher, game, question_id):
    return httpx.post(f"{API}/api/v1/class-games/{game['game_id']}/questions/{question_id}/swap",
                      headers=_auth(teacher), timeout=20)


def test_review_respects_a_teacher_setting_aside_a_paper():
    teacher = _register("aside")
    cid = _class(teacher, "Practice", "6", "Math")
    sheet = _sheet(teacher["teacher_id"], cid, "Practice", _sums(8), day=date.today() - timedelta(days=1))
    kids = _roster(teacher, cid, [(1, "Demo One"), (2, "Demo Two")])
    for student in kids.values():
        _paper(sheet, cid, student, [1, 2, 3, 4])
    assert _page(teacher, cid).json()["missed"]["count"] == 4
    _sql("""WITH col AS (
               INSERT INTO gradebook_columns (teacher_id, class_id, assignment_id)
               VALUES (%s, %s, %s) RETURNING column_id, teacher_id)
           INSERT INTO gradebook_marks (column_id, teacher_id, student_id, status)
           SELECT column_id, teacher_id, %s, 'excused' FROM col""", teacher["teacher_id"], cid, sheet, kids[1])
    assert _page(teacher, cid).json()["missed"]["count"] == 0


def test_only_approved_misses_from_two_students_in_this_class_appear(classes):
    t, cid = classes["teacher"], classes["first"]
    summary = _page(t, cid)
    assert summary.json()["missed"] == {"count": 4, "squares": 4}
    made = _make(t, cid, game="board", source="missed", count=12)
    assert made.status_code == 200, made.text
    game = made.json()
    assert (game["from"], game["status"], game["count"]) == ("missed", "ready", 4)
    assert {(q["text"], q["answer"]) for q in game["questions"]} == set(_sums(4))
    assert {q["sheet"] for q in game["questions"]} == {classes["sheet"]}
    for r in (summary, made, _game(t, game["game_id"])):
        for private in ("Arbor", "Private", "student_id", "student_response", *classes["students"].values()):
            assert private not in r.text
    assert _make(t, cid, game="bingo", source="missed").status_code == 422
    assert _make(t, cid, game="board", source="missed", topup=True).status_code == 422
    assert _page(t, classes["second"]).json()["missed"]["count"] == 0
    assert _make(t, classes["second"], game="board", source="missed").status_code == 422
    assert _make(classes["other"], cid, game="board", source="missed").status_code == 403


def test_reuse_keeps_only_reviewed_questions_and_never_moves_the_scores(classes):
    t, cid = classes["teacher"], classes["first"]
    original = _make(t, cid, game="board", source="sheets", assignment_ids=[classes["many"]], count=9).json()
    gid = original["game_id"]
    removed = original["questions"][-1]["id"]
    reviewed = httpx.delete(f"{API}/api/v1/class-games/{gid}/questions/{removed}", headers=_auth(t), timeout=20)
    reviewed.raise_for_status()
    ids = {q["id"] for q in reviewed.json()["questions"]}
    assert len(ids) == 8 and removed not in ids
    state = _save(t, original, {"teams": ["Rubies", "Sapphires"], "log": [{"q": next(iter(ids)), "teams": [0]}]})
    for kind in ("four", "board"):
        copy = _make(t, cid, game=kind, source="reuse", reuse_id=gid)
        assert copy.status_code == 200, copy.text
        assert "Rubies" not in copy.text and "Sapphires" not in copy.text
        game = copy.json()
        assert game["game_id"] != gid and game["from"] == "reuse"
        assert {q["id"] for q in game["questions"]} == ids
        assert not game["can_swap"], "spare questions from the original cannot travel with a copy"
        assert not (game["state"] or {}).get("log")
    assert _game(t, gid).json()["state"] == state

    for owner, target, source in [(t, classes["second"], gid), (classes["other"], classes["theirs"], gid),
                                  (t, cid, str(uuid4())), (t, cid, None)]:
        denied = _make(owner, target, game="board", source="reuse", reuse_id=source)
        assert denied.status_code == 422
        assert denied.json()["detail"] == "Choose a saved game from this class."
    assert _make(t, cid, game="board", source="reuse", reuse_id=gid, topup=True).status_code == 422


def test_only_an_unplayed_tile_can_be_swapped_and_only_in_the_selected_game(classes):
    t, cid, aid = classes["teacher"], classes["first"], classes["reserve"]
    first = _make(t, cid, game="board", source="sheets", assignment_ids=[aid], count=4).json()
    second = _make(t, cid, game="board", source="sheets", assignment_ids=[aid], count=4).json()
    before = first["questions"]
    played, unplayed = before[0]["id"], before[1]["id"]
    state = _save(t, first, {"teams": ["Red", "Blue"], "log": [{"q": played, "teams": [1]}, {"team": 0, "by": 50}]})
    assert _game(t, first["game_id"]).json()["can_swap"]
    assert _swap(classes["other"], first, unplayed).status_code == 404
    assert _swap(t, first, "unknown").status_code == 404
    assert _swap(t, first, played).status_code == 409
    response = _swap(t, first, unplayed)
    assert response.status_code == 200, response.text
    changed = response.json()
    after = changed["questions"]
    assert after[:1] + after[2:] == before[:1] + before[2:]
    assert after[1]["points"] == before[1]["points"] and after[1]["sheet"] == aid
    assert after[1]["id"] not in {q["id"] for q in before}
    assert changed["state"] == state and not changed["can_swap"]
    assert _swap(t, first, after[1]["id"]).status_code == 409
    assert _game(t, first["game_id"]).json()["questions"] == after
    assert _game(t, second["game_id"]).json()["questions"] == second["questions"]
    stored = _sql("SELECT questions FROM assignments WHERE assignment_id = %s", aid)[0][0]
    assert [(q["question_text"], q["answer"]) for q in stored] == _sums(5, start=20)


def test_clock_questions_stay_locked_while_paused(classes):
    t = classes["teacher"]
    game = _make(t, classes["first"], game="clock", source="sheets", assignment_ids=[classes["reserve"]], count=4).json()
    assert game["can_swap"]
    _save(t, game, {"remaining_ms": 275000, "log": []})
    assert _swap(t, game, game["questions"][0]["id"]).status_code == 409
