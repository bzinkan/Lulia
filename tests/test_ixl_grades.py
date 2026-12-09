"""IXL skills in the gradebook (Phase 104): the class's rule, and the route that fills a column a skill.

Made-up students only. The pure tests need nothing; the API tests run against the stack:
docker compose exec api pytest tests/test_ixl_grades.py -v
"""
from __future__ import annotations

import httpx
import pytest

from src.lms_agents.tools import ixl_grades
from tests.test_print_for_class import _roster, _sql
from tests.test_scan_batches import API, _auth, _new_class, _register

BASE = f"{API}/api/v1/gradebook"
BRIAN = {"goal": 80, "questions": 100, "points": 10, "category": "classwork"}


def test_the_better_of_the_smartscore_and_the_questions_counts():
    assert ixl_grades.grade(85, 30, BRIAN) == (10.0, "Reached a SmartScore of 80")
    assert ixl_grades.grade(52, 110, BRIAN) == (10.0, "Answered 110 questions")
    assert ixl_grades.grade(60, 40, BRIAN) == (7.5, "SmartScore 60 of 80")
    assert ixl_grades.grade(20, 70, BRIAN) == (7.0, "70 of 100 questions")
    assert ixl_grades.grade(0, 0, BRIAN) == (0.0, "SmartScore 0 of 80")


def test_without_a_questions_goal_only_the_smartscore_counts():
    rule = {**BRIAN, "questions": None}
    assert ixl_grades.grade(52, 500, rule) == (6.5, "SmartScore 52 of 80")
    assert ixl_grades.grade(52, None, rule)[0] == 6.5     # an exported file has no question counts
    assert ixl_grades.grade(100, None, rule)[0] == 10.0


def test_points_round_half_up_to_a_tenth():
    rule = {"goal": 80, "questions": None, "points": 5, "category": "classwork"}
    assert ixl_grades.grade(58, None, rule)[0] == 3.6     # 3.625
    assert ixl_grades.grade(14, None, rule)[0] == 0.9     # 0.875


def test_a_rule_out_of_range_falls_back_to_the_default():
    assert ixl_grades.clean_rule(None) == ixl_grades.DEFAULT_RULE
    assert ixl_grades.clean_rule({"goal": 0, "questions": -4, "points": 5000, "category": "lunch"}) == ixl_grades.DEFAULT_RULE
    assert ixl_grades.clean_rule({"goal": "90", "questions": "100", "points": "20", "category": "homework"}) == \
        {"goal": 90, "questions": 100, "points": 20.0, "category": "homework"}


def test_a_column_is_named_for_the_skill():
    assert ixl_grades.column_title({"code": "5-A.2", "name": "Place value"}) == "IXL 5-A.2 Place value"
    assert len(ixl_grades.column_title({"code": "5-A.2", "name": "x" * 300})) == 120


def test_which_cells_a_reading_writes():
    """The same answers as ixlGrid.readingFills on the page (Phase 192)."""
    ixl = {"source": "ixl"}
    for keep in (False, True):
        assert ixl_grades.fills(None, keep)                                          # an empty cell is filled
        assert ixl_grades.fills({"status": "missing", "detail": ixl}, keep)          # IXL's own Missing
        assert not ixl_grades.fills({"status": "score", "detail": None}, keep)       # a score the teacher typed
        assert not ixl_grades.fills({"status": "excused", "detail": None}, keep)     # an excuse
    assert ixl_grades.fills({"status": "score", "detail": ixl}, False)               # updated...
    assert not ixl_grades.fills({"status": "score", "detail": ixl}, True)            # ...or kept, as the teacher chose
    assert not ixl_grades.fills({"status": "missing", "detail": None}, False)        # a Missing the teacher marked...
    assert ixl_grades.fills({"status": "missing", "detail": None}, True)             # ...is filled by Only fill


# ---------------------------------------------------------------------------
# The route, on the stack
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def book():
    try:
        a, b = _register("ixla"), _register("ixlb")
    except httpx.HTTPError:
        pytest.skip("the API is not running")
    cid = _new_class(a)
    ids = _roster(a, cid, [(1, "Jordan Reed"), (2, "Maya Flint"), (3, "Avery Stone"), (4, "Noah Vale")])
    return a, b, cid, ids


def _cells(ids):
    return [
        {"student_id": ids[1], "skill": "83P", "score": 85, "questions": 30, "seconds": 900},
        {"student_id": ids[2], "skill": "83P", "score": 52, "questions": 110, "seconds": 2700},
        {"student_id": ids[3], "skill": "83P", "score": 60, "questions": 40, "seconds": 1200},
        {"student_id": ids[1], "skill": "HU7", "score": 100, "questions": 18, "seconds": 600},
    ]


def _body(ids, **extra):
    return {"rule": BRIAN, "start": "2026-11-23", "end": "2026-11-29",
            "skills": [{"skill": "83P", "code": "5-A.2", "name": "Place value", "grade": "5th"},
                       {"skill": "HU7", "code": "5-A.1", "name": "Convert between standard and expanded form", "grade": "5th"}],
            "cells": _cells(ids), "students": [ids[1], ids[2], ids[3]], **extra}


def test_reading_fills_one_column_a_skill_and_a_typed_score_stays(book):
    a, _, cid, ids = book
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=_body(ids), timeout=20)
    assert r.status_code == 200, r.text
    cols = {c["skill"]: c for c in r.json()["columns"]}
    assert cols["83P"]["title"] == "IXL 5-A.2 Place value" and cols["83P"]["new"]
    assert (cols["83P"]["filled"], cols["83P"]["missing"]) == (3, 0)
    assert (cols["HU7"]["filled"], cols["HU7"]["missing"]) == (1, 2)    # found in IXL, no practice on that skill

    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    col = next(c for c in grid["columns"] if c.get("source", {}).get("skill") == "83P")
    assert col["possible"] == 10 and col["source"]["code"] == "5-A.2" and col["source"]["end"] == "2026-11-29"
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert cells[ids[1]]["earned"] == 10 and cells[ids[1]]["ixl"]["smart_score"] == 85
    assert cells[ids[2]]["earned"] == 10 and cells[ids[2]]["ixl"]["why"] == "Answered 110 questions"
    assert cells[ids[3]]["earned"] == 7.5 and cells[ids[3]]["ixl"]["questions"] == 40
    assert cells[ids[4]]["state"] == "empty"                             # not on this IXL reading: nothing said

    # The teacher types over one cell; the same skill read again updates the rest and leaves theirs alone.
    typed = httpx.put(f"{BASE}/classes/{cid}/marks", headers=_auth(a), timeout=15,
                      json={"column": col["key"], "student_id": ids[3], "status": "score", "points": 9})
    assert typed.status_code == 200
    again = _body(ids)
    again["cells"][0]["score"] = 40
    again["cells"][0]["questions"] = 12
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=again, timeout=20)
    cols = {c["skill"]: c for c in r.json()["columns"]}
    assert not cols["83P"]["new"] and cols["83P"]["kept"] == 1 and cols["83P"]["key"] == col["key"]
    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert cells[ids[1]]["earned"] == 5 and cells[ids[3]]["earned"] == 9 and "ixl" not in cells[ids[3]]

    setup = httpx.get(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), timeout=15).json()
    assert setup["rule"] == {"goal": 80, "questions": 100, "points": 10.0, "category": "classwork"}
    assert {c["skill"] for c in setup["columns"]} == {"83P", "HU7"}


def test_only_the_teacher_and_only_their_class_students(book):
    a, b, cid, ids = book
    assert httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(b), json=_body(ids), timeout=15).status_code == 403
    assert httpx.get(f"{BASE}/classes/{cid}/ixl", headers=_auth(b), timeout=15).status_code == 403
    other = _new_class(b)
    stranger = _roster(b, other, [(1, "Ava Moss")])[1]
    body = _body(ids)
    body["cells"][0]["student_id"] = stranger
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=body, timeout=15)
    assert r.status_code == 404 and "not in this class" in r.text
    body = _body(ids)
    body["cells"][0]["skill"] = "ZZZ"
    assert httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=body, timeout=15).status_code == 422
    body = _body(ids)
    body["skills"][0]["skill"] = "83P'; DROP"
    assert httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=body, timeout=15).status_code == 422


def test_a_starred_skill_is_missing_only_for_the_students_it_was_starred_for(book):
    a, _, cid, ids = book
    body = {"rule": BRIAN, "start": "2026-11-23", "end": "2026-11-29",
            "skills": [{"skill": "GZR", "code": "5-E.9", "name": "Divide by 2-digit numbers", "students": [ids[1], ids[2]]}],
            "cells": [{"student_id": ids[3], "skill": "GZR", "score": 90, "questions": 20, "seconds": 600}],
            "students": [ids[1], ids[2], ids[3], ids[4]]}
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=body, timeout=20)
    assert r.status_code == 200, r.text
    col = r.json()["columns"][0]
    assert (col["filled"], col["missing"]) == (1, 2)          # starred for 1 and 2 (missing); 3 did it anyway (scored)
    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert cells[ids[1]]["state"] == "missing" and cells[ids[3]]["earned"] == 10 and cells[ids[4]]["state"] == "empty"

    # Read again with the star moved to student 4: the missing marks Lulia made for 1 and 2 go, 4 is now missing.
    body["skills"][0]["students"] = [ids[4]]
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=body, timeout=20)
    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    cells = {s["student_id"]: s["cells"][col["key"]] for s in grid["students"]}
    assert [cells[ids[n]]["state"] for n in (1, 2, 3, 4)] == ["empty", "empty", "typed", "missing"]


def test_late_work_fills_only_the_missing_and_keeps_every_score(book):
    """Phase 192 (Brian, 2026-12-09: students marked missing on 6-R.3 did it late)."""
    a, _, _, _ = book
    cid = _new_class(a)
    ids = _roster(a, cid, [(1, "Lena Park"), (2, "Omar Cole"), (3, "Ruby Tate"), (4, "Eli Ward"), (5, "Ivy Lane")])
    skill = {"skill": "R3G", "code": "6-R.3", "name": "Graph points on a coordinate plane", "grade": "6th"}
    first = {"rule": BRIAN, "start": "2026-11-30", "end": "2026-12-04", "skills": [skill],
             "cells": [{"student_id": ids[1], "skill": "R3G", "score": 85, "questions": 30, "seconds": 900},
                       {"student_id": ids[2], "skill": "R3G", "score": 52, "questions": 40, "seconds": 900}],
             "students": [ids[1], ids[2], ids[3], ids[4]]}
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=first, timeout=20)
    assert r.status_code == 200, r.text
    key = r.json()["columns"][0]["key"]
    # The teacher types over Omar's score and marks Ruby Missing themselves; Eli's Missing is IXL's.
    for mark in ({"student_id": ids[2], "status": "score", "points": 6}, {"student_id": ids[3], "status": "missing"}):
        assert httpx.put(f"{BASE}/classes/{cid}/marks", headers=_auth(a), json={"column": key, **mark},
                         timeout=15).status_code == 200

    setup = httpx.get(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), timeout=15).json()
    col = next(c for c in setup["columns"] if c["skill"] == "R3G")
    assert col["points"] == 10 and col["marks"][ids[1]] == {"status": "score", "points": 10.0, "typed": False}
    assert col["marks"][ids[2]]["typed"] and col["marks"][ids[3]] == {"status": "missing", "points": None, "typed": True}

    # A week later, read over a longer range with Only fill, a new rule of 20 points, and a second skill. Lena's score
    # fell and Omar's rose: both stay. Ruby and Eli did it late: filled, out of the column's 10. Ivy, found in IXL only
    # now, has no practice: Missing.
    late = {**first, "rule": {**BRIAN, "points": 20}, "end": "2026-12-09", "keep_scores": True,
            "skills": [skill, {"skill": "R7G", "code": "6-R.7", "name": "Distance between two points"}],
            "cells": [{"student_id": ids[1], "skill": "R3G", "score": 40, "questions": 50, "seconds": 900},
                      {"student_id": ids[2], "skill": "R3G", "score": 100, "questions": 60, "seconds": 900},
                      {"student_id": ids[3], "skill": "R3G", "score": 80, "questions": 25, "seconds": 900},
                      {"student_id": ids[4], "skill": "R3G", "score": 60, "questions": 20, "seconds": 900},
                      {"student_id": ids[1], "skill": "R7G", "score": 90, "questions": 20, "seconds": 900}],
            "students": [ids[1], ids[2], ids[3], ids[4], ids[5]]}
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=late, timeout=20)
    assert r.status_code == 200, r.text
    cols = {c["skill"]: c for c in r.json()["columns"]}
    assert {k: cols["R3G"][k] for k in ("new", "filled", "missing", "left", "kept", "kept_scores")} == \
        {"new": False, "filled": 2, "missing": 1, "left": 1, "kept": 1, "kept_scores": True}
    assert cols["R7G"]["new"] and not cols["R7G"]["kept_scores"] and cols["R7G"]["filled"] == 1   # a new skill fills all

    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    column = next(c for c in grid["columns"] if c["key"] == key)
    assert column["possible"] == 10 and column["source"]["end"] == "2026-12-04"          # the column as it was
    cells = {s["student_id"]: s["cells"][key] for s in grid["students"]}
    assert cells[ids[1]]["earned"] == 10 and cells[ids[1]]["ixl"]["smart_score"] == 85   # Lena's first reading
    assert cells[ids[2]]["earned"] == 6 and "ixl" not in cells[ids[2]]                   # Omar's typed score
    assert cells[ids[3]]["earned"] == 10 and cells[ids[3]]["ixl"]["smart_score"] == 80   # Ruby, late
    assert cells[ids[4]]["earned"] == 7.5 and cells[ids[4]]["ixl"]["read"] == "2026-12-09"   # Eli, late, of 10
    assert cells[ids[5]]["state"] == "missing"

    # Read again the same way: nothing new, nothing changed.
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json=late, timeout=20)
    again = next(c for c in r.json()["columns"] if c["skill"] == "R3G")
    assert (again["filled"], again["missing"], again["left"], again["kept"]) == (0, 1, 3, 1)

    # Update every score (the old way) still rewrites the column from the reading and leaves the typed one alone.
    r = httpx.put(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), json={**late, "keep_scores": False}, timeout=20)
    grid = httpx.get(f"{BASE}/classes/{cid}?term_id=all", headers=_auth(a), timeout=20).json()
    column = next(c for c in grid["columns"] if c["key"] == key)
    cells = {s["student_id"]: s["cells"][key] for s in grid["students"]}
    assert column["possible"] == 20 and cells[ids[1]]["earned"] == 10 and cells[ids[2]]["earned"] == 6


def test_next_week_ixl_lines_for_the_dates_read(book):
    a, b, cid, ids = book
    teacher = a["teacher_id"]
    plan = {"practice": [{"day": "tue", "site": "ixl", "site_name": "IXL", "what": "IXL A.2 Place value"},
                         {"day": "thu", "site": "quill", "site_name": "Quill", "what": "Commas"},
                         {"day": "fri", "site": "ixl", "site_name": "IXL", "what": "Expanded form", "ref": "5-A.1"}]}
    import json
    _sql("INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data) "
         "VALUES (%s, %s, 'week', '2026-11-23', 'approved', %s::jsonb)", cid, teacher, json.dumps(plan))
    _sql("INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data) "
         "VALUES (%s, %s, 'week', '2026-11-30', 'draft', %s::jsonb)", cid, teacher, json.dumps(plan))
    d = httpx.get(f"{BASE}/classes/{cid}/ixl?start=2026-11-23&end=2026-11-26", headers=_auth(a), timeout=15).json()
    assert d["planned"] == [{"what": "IXL A.2 Place value", "ref": None, "date": "2026-11-24"}]   # Friday is after the dates
    d = httpx.get(f"{BASE}/classes/{cid}/ixl?start=2026-11-23&end=2026-12-04", headers=_auth(a), timeout=15).json()
    assert [p["date"] for p in d["planned"]] == ["2026-11-24", "2026-11-27"]                     # a draft week does not count
    assert httpx.get(f"{BASE}/classes/{cid}/ixl", headers=_auth(a), timeout=15).json()["planned"] == []


def test_this_unit_comes_from_next_week_then_the_pacing_then_the_current_unit(book):
    import json
    a, _, cid, _ = book
    teacher = a["teacher_id"]

    def unit(query=""):
        r = httpx.get(f"{BASE}/classes/{cid}/ixl{query}", headers=_auth(a), timeout=15)
        assert r.status_code == 200, r.text
        return r.json()["unit"]

    assert unit("?start=2026-10-12&end=2026-10-16") is None                      # no curriculum, no planned week
    _sql("INSERT INTO curriculum_calendar (class_id, week_start_date, unit_name, standards_scheduled, sort_order) "
         "VALUES (%s, '2026-10-05', 'Decimals', %s::jsonb, 1)", cid, json.dumps(["5.NBT.3", "5.NBT.4"]))
    _sql("INSERT INTO curriculum_calendar (class_id, week_start_date, unit_name, standards_scheduled, sort_order) "
         "VALUES (%s, '2026-10-12', 'Fractions', %s::jsonb, 2)", cid, json.dumps([{"code": "5.NF.1"}]))
    _sql("INSERT INTO class_intelligence (class_id, has_curriculum) VALUES (%s, true) "
         "ON CONFLICT (class_id) DO UPDATE SET has_curriculum = true", cid)
    assert unit("?start=2026-10-12&end=2026-10-16") == {"source": "pacing", "names": ["Fractions"], "codes": ["5.NF.1"]}
    assert unit("?start=2026-10-05&end=2026-10-16")["codes"] == ["5.NBT.3", "5.NBT.4", "5.NF.1"]

    # The standards a Next Week plan was set to cover in those weeks win over the pacing.
    plan = {"focus": {"unit_name": "Fractions, part 2", "standards": [{"code": "5.NF.2"}]}}
    _sql("INSERT INTO lesson_plans (class_id, teacher_id, duration_type, week_start_date, status, plan_data) "
         "VALUES (%s, %s, 'week', '2026-10-12', 'complete', %s::jsonb)", cid, teacher, json.dumps(plan))
    assert unit("?start=2026-10-12&end=2026-10-16") == {"source": "next_week", "names": ["Fractions, part 2"], "codes": ["5.NF.2"]}

    # No dates (an exported file): the class's current unit.
    current = unit()
    assert current["source"] == "current" and current["names"] == ["Decimals"] and current["codes"] == ["5.NBT.3", "5.NBT.4"]
