"""What the bookmark reads stays in the class it belongs in (Phase 114): 5th grade math is never 5th grade science."""
import json
from pathlib import Path

import pytest

from src.lms_agents.tools import class_fit, class_textbook as ct

CASES = json.loads((Path(__file__).parent / "fixtures" / "class_fit_cases.json").read_text(encoding="utf-8"))
MATH5 = {"kind": "lulia-hmh-reading", "publisher": "hmh", "program": {"id": "IM_NL20_G5", "name": "Into Math: Grade 5"},
         "lessons": [{"unit_label": "Module 6", "unit_name": "Fractions", "label": "Lesson 1",
                      "title": "Represent Fraction Sums and Differences", "ref": "C" * 32}]}


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['source']} in {c['cls']['name']}{' chosen' if c.get('chosen') else ''}")
def test_a_program_belongs_in_a_class_by_subject_and_grade(case):
    found = class_fit.misfit(case["source"], case["cls"], chosen=case.get("chosen", False))
    assert (found.reason if found else None) == case["reason"]


def test_the_refusal_says_what_it_was_and_that_nothing_was_saved():
    science = {"name": "5th Grade Science", "subject": "Science", "grade_level": "5"}
    assert class_fit.misfit("Into Math: Grade 5", science).message == \
        "Nothing was saved. That is Into Math: Grade 5, which is math, and 5th Grade Science is a science class."
    assert class_fit.skills_misfit("Math", "5", science, chosen=True).message == \
        "Nothing was added. These are math skills in IXL, and 5th Grade Science is a science class."
    math6 = {"name": "6th Grade Mathematics", "subject": "Mathematics", "grade_level": "6"}
    assert class_fit.skills_misfit("Math", "5", math6).message == \
        "Nothing was added. These are grade 5 skills in IXL, and 6th Grade Mathematics is grade 6."
    assert class_fit.skills_misfit("Math", "5", math6, chosen=True) is None and class_fit.skills_misfit(None, None, math6) is None


def _class(client, teacher, name, grade, subject):
    made = client.post("/api/v1/classes/", json={"teacher_id": teacher["teacher_id"], "name": name, "grade_level": grade,
                                                 "subject": subject, "school_year": "2026-2027"})
    assert made.status_code == 200, made.text
    return made.json()["class_id"]


def test_the_server_refuses_what_does_not_belong_and_saves_nothing():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _register

    teacher = _register("class-fit")
    client = TestClient(app, headers=_auth(teacher))
    math5 = _class(client, teacher, "5 Mathematics", "5", "Mathematics")
    math6 = _class(client, teacher, "6th Grade Mathematics", "6", "Mathematics")
    science5 = _class(client, teacher, "5th Grade Science", "5", "Science")

    def put(class_id, **extra):
        return client.put(f"/api/v1/textbook/classes/{class_id}/hmh", json={"reading": MATH5, **extra})

    for chosen in (False, True):                                   # another subject: never, whatever was chosen
        said = put(science5, chosen=chosen)
        assert said.status_code == 422 and "5th Grade Science is a science class" in said.json()["error"]
    assert client.get(f"/api/v1/textbook/classes/{science5}").json()["lessons"] == []
    other_grade = put(math6)
    assert other_grade.status_code == 422 and "6th Grade Mathematics is grade 6" in other_grade.json()["error"]
    assert put(math6, chosen=True).status_code == 200               # the teacher said so
    assert put(math5).status_code == 200
    level = {**MATH5, "program": {"id": "IM_ACC7", "name": "Into Math: Accelerated 7"}}
    assert client.put(f"/api/v1/textbook/classes/{math5}/hmh", json={"reading": level}).status_code == 422

    book = {"id": "G5_PSE", "title": "HMH-Into Math Grade 5 Student", "lessons": [
        {"unit_number": 6, "unit_name": "Fractions", "lesson_number": 1, "title": "Represent Fraction Sums", "first_page": 129, "last_page": 132}]}
    said = client.put(f"/api/v1/textbook/classes/{science5}/book", json={"book": book, "chosen": True})
    assert said.status_code == 422 and "which is math" in said.json()["error"]
    assert client.get(f"/api/v1/textbook/classes/{science5}").json()["book"] is None
    assert client.put(f"/api/v1/textbook/classes/{math5}/book", json={"book": book}).status_code == 200

    # A row of another subject kept before this rule is never shown or used.
    _sql("UPDATE classes SET subject = 'Science', name = 'Now science' WHERE class_id = %s::uuid", math5)
    shown = client.get(f"/api/v1/textbook/classes/{math5}").json()
    assert shown["lessons"] == [] and shown["book"] is None


def test_ixl_skills_of_another_subject_are_refused():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _roster
    from tests.test_scan_batches import _auth, _register

    teacher = _register("class-fit-ixl")
    client = TestClient(app, headers=_auth(teacher))
    science5 = _class(client, teacher, "5th Grade Science", "5", "Science")
    math6 = _class(client, teacher, "6th Grade Mathematics", "6", "Mathematics")
    for class_id, reason in ((science5, "5th Grade Science is a science class"), (math6, "6th Grade Mathematics is grade 6")):
        ids = _roster(teacher, class_id, [(1, "Jordan Reed")])
        body = {"rule": {"goal": 80, "questions": 100, "points": 10, "category": "classwork"}, "subject": "Math", "grade": "5",
                "skills": [{"skill": "83P", "code": "5-A.2", "name": "Place value", "grade": "5th"}],
                "cells": [{"student_id": ids[1], "skill": "83P", "score": 85}], "students": [ids[1]]}
        said = client.put(f"/api/v1/gradebook/classes/{class_id}/ixl", json=body)
        assert said.status_code == 422 and reason in said.json()["detail"]
        assert client.get(f"/api/v1/gradebook/classes/{class_id}/ixl").json()["columns"] == []
        again = client.put(f"/api/v1/gradebook/classes/{class_id}/ixl", json={**body, "chosen": True})
        assert again.status_code == (422 if class_id == science5 else 200), again.text


def test_a_stored_row_of_another_subject_is_a_conflict():
    assert class_fit.subject_conflict("Into Math: Grade 5", {"name": "5th Grade Science", "subject": "Science"})
    assert not class_fit.subject_conflict("Into Math: Grade 5", {"name": "6th Grade Mathematics", "subject": "Mathematics"})
    assert not class_fit.subject_conflict("Into Math: Grade 5", {"name": "5th Morning Work", "subject": "Other"})
    assert ct.MisfitProblem is class_fit.MisfitProblem
