"""A matching key cannot legitimize a changed observation. All model calls are stubbed."""
from copy import deepcopy

import pytest

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import assignment_refiner as refiner, lesson_downloads, lesson_tables, sheet_editor
from tests.test_qa_checker import _judge
from tests.test_sheet_editor import _as_is, _row


RECORD = [["Day", "Sightings"], ["Mon", 3], ["Tue", 5], ["Wed", 4]]
TABLE = {"record": RECORD, "caption": "Same garden spot for 10 minutes each morning."}
ORDER = {"package_mode": "unit", "lesson_collection": {"day": "mon", "version": "v2", **TABLE},
         "teacher_id": "", "subject": "Science", "grade_level": "5",
         "output_template_id": "worksheet", "topic": "Butterfly sightings", "question_count": 1}


def _visual(rows, headers=None):
    return {"type": "data_table", "headers": headers or RECORD[0], "rows": rows}


def _sheet(n):
    return {"title": "Butterfly sightings", "questions": [
        {"question_number": 1, "question_text": "How many sightings were there on Wednesday?",
         "visual": _visual([["Wednesday", n]]), "answer": str(n), "points": 1}]}


@pytest.mark.parametrize("visual", [
    _visual([["Wed", 4], ["Mon", "3.0"]]),
    _visual([{"Day": "Mon", "Sightings": 3}, {"Day": "Tue", "Sightings": "5"}]),
    _visual([["5 sightings", "Tuesday"]], ["Butterfly sightings", "Morning"]),
    _visual([["Mon", "↑ 3"], ["Tue", "↑ 5"], ["Wed", "4"]], ["Day", "↑ Sightings"]),
    _visual([["Mon", "___"], ["Tue", 5], ["Total", 8]]),
    _visual([["Monday", 10]], ["Day", "Minutes"]),
    _visual([["Tuesday", 8]], ["Day", "Total sightings so far"]),
    _visual([["Mon", 6]], ["Trial", "Count"]),
])
def test_subsets_reordered_columns_guide_pointers_blanks_and_unrelated_data(visual):
    assert lesson_tables.issue(ORDER, {"visual": visual}) is None


@pytest.mark.parametrize("visual", [
    _visual([["Wed", "8"]]),
    _visual([{"Day": "Wed", "Sightings": "2"}]),
    _visual([["Wednesday", 9]], ["Morning", "Butterfly sightings"]),
    _visual([["Mon", "↑ 9"]], ["Day", "↑ Sightings"]),
    _visual([["Tue", "5"], ["Thu", 6]]),
])
def test_rejects_invented_or_changed_counts_in_any_format(visual):
    nested = {"deck": {"teach": [{"visual": visual}]}}
    assert "lesson record" in lesson_tables.issue(ORDER, nested)
    assert lesson_tables.issue({"lesson_collection": TABLE}, nested) is None
    assert lesson_tables.issue({"package_mode": "unit"}, nested) is None


def test_sequence_allows_an_earlier_source_but_never_mixed_measurements():
    earlier = {"day": "mon", "record": [RECORD[0], ["Mon", 6], ["Tue", 2]]}
    order = {**ORDER, "unit_sequence": [earlier]}
    assert not lesson_tables.issue(order, _visual([["Monday", 6], ["Tuesday", 2]]))
    assert lesson_tables.issue(order, _visual([["Monday", 6], ["Tuesday", 5]]))


@pytest.mark.parametrize("marked", ["day", "other_day", "snapshot", "sequence"])
def test_private_dimensions_cannot_match_a_public_copy_even_when_values_are_identical(marked):
    from src.lms_agents.tools import lesson_collection
    days = [{"day": day, "learning_objectives": ["Measure"], "package_request": {"mode": "unit"},
             "lesson_connections": {**TABLE, "terms": ["PRIVATE"]}} for day in ("mon", "tue")]
    data = {"daily_plans": days}
    order = deepcopy(ORDER)
    order["unit_sequence"] = [{"day": "mon"}, {"day": "tue", **TABLE}]
    target = {"day": days[0]["lesson_connections"], "other_day": days[1]["lesson_connections"],
              "snapshot": order["lesson_collection"], "sequence": order["unit_sequence"][1]}[marked]
    assert lesson_tables.matches_plan(order, data, "mon", "homework_packet")
    target["teacher_only"] = True
    assert not lesson_tables.matches_plan(order, data, "mon", "homework_packet")
    if marked in ("snapshot", "sequence"):
        assert lesson_tables.issue(order, {})
        if marked == "snapshot":
            assert not lesson_collection.reference(order)
    else:
        private = days[0 if marked == "day" else 1]
        assert not lesson_collection.snapshot(private, order)
        steps = lesson_collection.unit_sequence(data, "mon", "homework_packet")
        assert not any(s.get("day") == private["day"] and s.get("record") for s in steps)


def test_archive_requires_every_distinct_record_and_supports_a_shared_record_stored_once():
    days = [{"day": day, "package_request": {"mode": "unit"}, "lesson_connections": deepcopy(TABLE)}
            for day in ("mon", "tue")]
    data = {"daily_plans": days}
    order = {**ORDER, "unit_sequence": [{"day": "mon"}, {"day": "tue"}]}
    assert lesson_tables.matches_plan(order, data, "mon", "homework_packet")
    days[1]["lesson_connections"]["record"][1][1] = 7
    assert not lesson_tables.matches_plan(order, data, "mon", "homework_packet")
    order["unit_sequence"][1].update(days[1]["lesson_connections"])
    assert lesson_tables.matches_plan(order, data, "mon", "homework_packet")
    assert lesson_tables.matches_plan(ORDER, data, "mon", "warm_up")
    assert not lesson_tables.matches_plan(ORDER, data, "tue", "warm_up")


def test_qa_and_storage_reject_a_matching_key_for_the_wrong_table(monkeypatch):
    rubric = {"answer_key": [{"question_number": 1, "correct_answer": "7", "points": 1}], "total_points": 1}
    verdict, _ = _judge(monkeypatch, {"defects": []}, _sheet(7), ORDER, rubric=rubric)
    assert verdict["checks"]["structured_visual"]["pass"] is False
    assert not crew.qa_verdict_passes(verdict)
    with pytest.raises(ValueError, match="lesson record"):
        crew._store_assignment(ORDER, _sheet(7), rubric, {"approved": True}, {}, generated=True)


def test_refinement_and_manual_edit_keep_the_approved_record():
    intent = refiner.RefineIntent("Simplify the question.", "worksheet", 1)
    _, user = refiner.build_prompt(_sheet(4), intent, ORDER, constraints={})
    assert "Same garden spot" in user and '["Wed", 4]' in user
    _, _, errors = refiner.normalize_and_check(_sheet(4), _sheet(7), intent, work_order=ORDER)
    assert any("lesson record" in message for message in errors)
    row = _row(work_order=ORDER)
    row["content_json"]["questions"][2]["visual"] = _visual([["Mon", 9]])
    edit = _as_is(row)
    edit["title"] = "Read the record"
    with pytest.raises(sheet_editor.EditProblem, match="lesson record"):
        sheet_editor.edit_sheet(row, row["teacher_id"], edit)


def test_download_rechecks_approved_source_and_claimed_cells_even_on_support_copies():
    plan = {"teacher_id": "teacher", "class_id": "class", "plan_id": "plan"}
    order = {**ORDER, **plan, "week_version_profile": "ell_beginner", "source_assignment_id": "parent"}
    plan["plan_data"] = {"daily_plans": [{"day": "mon", "package_request": {"mode": "unit"},
                                           "lesson_connections": TABLE}]}
    row = {"status": "complete", "output_template_id": "worksheet", "has_key_view": True,
           "has_student_view": True, "work_order": order, "content_json": _sheet(7), "parent": "parent"}
    item = lesson_downloads.Material("mon", "worksheet", row, "ell_beginner")
    with pytest.raises(lesson_downloads.Unavailable, match="approved lesson"):
        lesson_downloads._check(item, plan)
    row["work_order"] = deepcopy(order)
    row["work_order"]["lesson_collection"]["record"][-1][-1] = 7
    with pytest.raises(lesson_downloads.Unavailable, match="approved lesson"):
        lesson_downloads._check(item, plan)
