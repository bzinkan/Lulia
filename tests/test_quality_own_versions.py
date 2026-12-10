"""A sheet's own earlier versions are not a repeat (2026-12-07).

Brian's Monday warm-up showed "Quality failed 81: This appears to repeat recently generated
content." The launch quality check compared a sheet's question wording with the teacher's
recent sheets and left out only the sheet itself. An edit, a change by message or a new look
stores a new version whose questions are copied through word for word, and that version takes
the old one's place in the pack, so it "repeated" its own first version.
"""
import hashlib
import json
from uuid import uuid4

from psycopg2.extras import Json

from src.lms_agents.tools import content_quality_gate as gate

QUESTIONS = [
    {"question_number": 1, "question_text": "Find the distance from (2, 3) to (2, -4)."},
    {"question_number": 2, "question_text": "Find the distance from (-5, 1) to (3, 1)."},
    {"question_number": 3, "question_text": "A park is at (0, 6) and a school at (0, -2). How far apart are they?"},
]
KEY = {"answer_key": [{"question_number": 1, "correct_answer": "7"},
                      {"question_number": 2, "correct_answer": "8"},
                      {"question_number": 3, "correct_answer": "8 units"}]}
OLD_REPEAT = {"code": "duplicate_content", "severity": "blocker",
              "message": "This appears to repeat recently generated content."}


def _fingerprint(questions=QUESTIONS):
    texts = [q["question_text"] for q in questions]
    return hashlib.sha256(json.dumps(texts, sort_keys=True).encode()).hexdigest()[:32]


def _sheet(**over):
    return {"assignment_id": str(uuid4()), "class_id": str(uuid4()), "status": "complete",
            "output_template_id": "warm_up", "standards_ids": ["6.NS.C.8"], "questions": QUESTIONS,
            "answer_key": KEY, "file_paths": {"student_html": "x"}, **over}


# --- the score itself ------------------------------------------------------------------------

def test_a_repeat_says_which_sheet_it_repeats_and_under_which_rule():
    first = str(uuid4())
    score = gate.score_assignment_payload(
        _sheet(), history=[{"assignment_id": first, "content_fingerprint": _fingerprint()}])
    repeat = next(i for i in score["issues"] if i["code"] == "duplicate_content")
    assert score["status"] == "failed" and score["freshness_score"] == 20
    assert repeat["rule"] == gate.FRESHNESS_RULE and repeat["repeats"] == first
    assert repeat["message"] == OLD_REPEAT["message"]


def test_only_a_repeat_found_by_the_old_rule_is_scored_again():
    new_rule = {**OLD_REPEAT, "rule": gate.FRESHNESS_RULE, "repeats": None}
    assert gate.needs_rescore({"status": "failed", "issues_json": [OLD_REPEAT]})          # a stored row
    assert gate.needs_rescore({"status": "failed", "issues": [OLD_REPEAT]})               # a pack's summary
    assert not gate.needs_rescore({"status": "failed", "issues_json": [new_rule]})
    assert not gate.needs_rescore({"status": "failed", "issues_json": [
        {"code": "answer_key_missing", "severity": "blocker", "message": "No answer key is attached."}]})
    assert not gate.needs_rescore({"status": "passed", "issues_json": []})
    assert not gate.needs_rescore(None) and not gate.needs_rescore("failed")


# --- against the database --------------------------------------------------------------------

def _store(teacher_id, class_id, *, source=None, version=1, generated=True, title="Coordinate Plane Distance Warm-Up"):
    from tests.test_print_for_class import _sql

    aid = str(uuid4())
    _sql("""INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
                                     status, version, source_assignment_id, standards_ids, questions, answer_key, file_paths)
            VALUES (%s, %s, %s, %s, 'warm_up', 'html', 'complete', %s, %s, %s, %s, %s, %s)""",
         aid, class_id, teacher_id, title, version, source, Json(["6.NS.C.8"]), Json(QUESTIONS), Json(KEY),
         Json({"student_html": "<p>sheet</p>"}))
    if generated:       # only a freshly written sheet goes into the no-repeat history (record_made)
        _sql("""INSERT INTO generation_history (teacher_id, class_id, assignment_id, output_template_id, content_fingerprint)
                VALUES (%s, %s, %s, 'warm_up', %s)""", teacher_id, class_id, aid, _fingerprint())
    return aid


def _repeats(score):
    return [i for i in score["issues_json"] if i["code"] == "duplicate_content"]


def test_an_edited_version_is_not_a_repeat_of_the_sheet_it_came_from_but_a_copy_is():
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("quality-versions")
    tid, class_id = teacher["teacher_id"], _new_class(teacher)
    first = _store(tid, class_id)
    edited = _store(tid, class_id, source=first, version=2, generated=False)        # the editor or a refine
    look = _store(tid, class_id, source=edited, version=3, generated=False)         # then a new look
    for aid in (first, edited, look):
        score = gate.run_quality_for_assignment(aid, tid)
        assert not _repeats(score), aid

    # A sheet with the same questions that is not one of its versions is still a repeat.
    copy = _store(tid, class_id, title="Another warm-up", generated=False)
    repeat = _repeats(gate.run_quality_for_assignment(copy, tid))
    assert repeat and repeat[0]["rule"] == gate.FRESHNESS_RULE and repeat[0]["repeats"] == first

    # Another teacher's history never counts.
    other = _register("quality-versions-other")
    theirs = _store(other["teacher_id"], _new_class(other))
    assert not _repeats(gate.run_quality_for_assignment(theirs, other["teacher_id"]))


def test_a_repeat_stored_by_the_old_rule_is_scored_again_once():
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("quality-rescore")
    tid, class_id = teacher["teacher_id"], _new_class(teacher)
    first = _store(tid, class_id)
    edited = _store(tid, class_id, source=first, version=2, generated=False)
    _sql("""INSERT INTO content_quality_scores (assignment_id, teacher_id, class_id, overall_score, freshness_score,
                                                status, issues_json)
            VALUES (%s, %s, %s, 81, 20, 'failed', %s)""", edited, tid, class_id, Json([OLD_REPEAT]))

    healed = gate.current_quality(edited, tid)
    assert healed["status"] != "failed" and not _repeats(healed) and healed["freshness_score"] == 95
    again = gate.current_quality(edited, tid)
    assert str(again["score_id"]) == str(healed["score_id"])                       # scored once, then read
    count = _sql("SELECT COUNT(*) FROM content_quality_scores WHERE assignment_id = %s", edited)[0][0]
    assert count == 2


def test_next_week_shows_the_new_score_for_a_pack_sheet_marked_by_the_old_rule():
    from fastapi.testclient import TestClient
    from src.lms_agents.main import app
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("quality-pack")
    tid, class_id = teacher["teacher_id"], _new_class(teacher)
    first = _store(tid, class_id)
    edited = _store(tid, class_id, source=first, version=2, generated=False)
    # The old score is stored, and the pack keeps a summary of it (count_plan_terminal).
    _sql("""INSERT INTO content_quality_scores (assignment_id, teacher_id, class_id, overall_score, freshness_score,
                                                status, issues_json)
            VALUES (%s, %s, %s, 81, 20, 'failed', %s)""", edited, tid, class_id, Json([OLD_REPEAT]))
    stale = {"overall_score": 81, "status": "failed", "issues": [OLD_REPEAT]}
    entry = {"day": "monday", "assignment_id": edited, "template": "warm_up", "status": "complete",
             "title": "Coordinate Plane Distance Warm-Up", "source": "revision", "source_assignment_id": first,
             "quality": stale}
    plan_id = str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', '2031-03-03', 'complete', %s)""", plan_id, class_id, tid,
         Json({"generation_progress": {"completed": 1, "total": 1, "assignments": [entry], "materials": [entry]}}))

    pack = TestClient(app, headers=_auth(teacher)).get(f"/api/v1/next-week/{plan_id}")
    assert pack.status_code == 200, pack.text
    quality = pack.json()["assignments"][0]["quality"]
    assert quality["status"] != "failed" and not _repeats(quality)


def test_a_pack_being_built_scores_a_sheet_marked_by_the_old_rule_again():
    from src.lms_agents.crews.planning_crew import count_plan_terminal
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _new_class, _register

    teacher = _register("quality-poll")
    tid, class_id = teacher["teacher_id"], _new_class(teacher)
    first = _store(tid, class_id)
    edited = _store(tid, class_id, source=first, version=2, generated=False)
    entry = {"day": "monday", "assignment_id": edited, "template": "warm_up",
             "quality": {"overall_score": 81, "status": "failed", "issues": [OLD_REPEAT]}}
    plan_id = str(uuid4())
    _sql("""INSERT INTO lesson_plans (plan_id, class_id, teacher_id, duration_type, week_start_date, status, plan_data)
            VALUES (%s, %s, %s, 'week', '2031-03-10', 'generating', %s)""", plan_id, class_id, tid,
         Json({"generation_progress": {"completed": 0, "total": 1, "assignments": [entry], "materials": [entry]}}))

    assert count_plan_terminal(plan_id)["complete"] == 1
    stored = _sql("SELECT plan_data FROM lesson_plans WHERE plan_id = %s", plan_id)[0][0]
    quality = stored["generation_progress"]["materials"][0]["quality"]
    assert quality["status"] != "failed"
    assert not [i for i in quality["issues"] if i["code"] == "duplicate_content"]
