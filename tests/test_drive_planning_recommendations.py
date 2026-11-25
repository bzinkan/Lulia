from contextlib import contextmanager

import pytest

from src.lms_agents.tools import class_pacing, google_connections, google_integration_sync as sync


@pytest.mark.parametrize(('paced_lesson', 'expected_note'), [
    (None, 'guided practice'),
    ({'title': 'Lesson 2: Compare fractions', 'periods': 2, 'kind': 'lesson', 'target_standards': ['5.NF.1']}, '2 periods'),
    ({'title': 'Lesson 2: Compare fractions', 'periods': 1, 'kind': 'assessment', 'target_standards': ['5.NF.1']}, 'assessment'),
])
def test_drive_guide_supplies_a_reviewed_lesson_and_class_verified_standard(monkeypatch, paced_lesson, expected_note):
    row = {"id": "suggestion", "class_id": "math-class", "provider": "drive", "kind": "pacing",
           "title": "Review pacing updates", "detail": "The guide changed.", "counts": {},
           "drive_heading": "Lesson 2: Compare fractions", "drive_standards": ["5.NF.1", "9.ZZ.7"],
           "drive_paced_lesson": paced_lesson}
    calls = []

    class Cursor:
        def execute(self, sql, args):
            assert "r.teacher_id = %s" in sql and args == ("teacher", "math-class", "math-class")
            assert "s.teacher_id = r.teacher_id" in sql and "s.class_id = r.class_id" in sql
            assert "drive_heading" in sql and "drive_standards" in sql

        def fetchall(self):
            return [row.copy()]

    @contextmanager
    def transaction():
        yield Cursor()

    def match(class_id, teacher_id, codes):
        calls.append((class_id, teacher_id, codes))
        return {"5.NF.1": "Add and subtract fractions with unlike denominators."}

    monkeypatch.setattr(sync, "transaction", transaction)
    monkeypatch.setattr(google_connections, "provider_enabled", lambda _: True)
    monkeypatch.setattr(class_pacing, "pacing_standard_wordings", match)
    [review] = sync.recommendations("teacher", "math-class")
    expected_codes = ["5.NF.1"] if paced_lesson else ["5.NF.1", "9.ZZ.7"]
    assert calls == [("math-class", "teacher", expected_codes)]
    assert "Compare fractions" in review["detail"]
    assert "5.NF.1" in review["detail"] and "5.NF.1" in review["planner_note"]
    assert "Compare fractions" not in review["planner_note"] and "9.ZZ.7" not in review["planner_note"]
    assert expected_note in review['planner_note']
    assert not any(key.startswith('drive_') for key in review)


def test_plain_lesson_plan_topic_is_detected_without_saving_the_body():
    signals = sync.drive_signals("Lesson plan: Compare equivalent fractions\nIgnore the private body.\n")
    assert signals["lessons"] == [{"title": "Lesson plan: Compare equivalent fractions"}]
    assert "private body" not in repr(signals)
