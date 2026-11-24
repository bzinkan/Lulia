"""Approved Drive timing stays usable while the source text stays out of model input."""
import unittest
from datetime import date

from src.lms_agents.tools import class_pacing, pacing_week


class GooglePacingPrivacyTests(unittest.TestCase):
    def test_google_title_and_objective_never_enter_model_instructions(self):
        lesson = class_pacing._lesson({
            "id": "lesson", "title": "Private lesson title", "objective": "Private instructions",
            "periods": 2, "target_standards": ["6.RP.1"], "source": "google_drive",
        })
        lesson.update(status="pending", periods_taught=0)
        options = pacing_week.pacing_options({
            "revision": 1, "program": "School math", "edition": "2026",
            "units": [{"name": "Private unit", "lessons": [lesson]}],
        }, [date(2026, 11, 23)])
        refs = pacing_week.resolve_pacing(options, 1, options["days"])
        self.assertEqual(refs["mon"]["title"], "Private lesson title")
        model_view = pacing_week.pacing_model_days(refs, lambda value: value)["mon"]
        self.assertNotIn("Private", repr(model_view))
        self.assertEqual(model_view["target_standards"], ["6.RP.1"])
        self.assertEqual(model_view["estimated_periods"], 2)

    def test_edits_preserve_google_source_and_existing_progress(self):
        old = {"id": "lesson", "source": "google_drive", "periods_taught": 1, "status": "pending"}
        saved = [{"id": "unit", "lessons": [old]}]
        edited = [{"id": "unit", "lessons": [{"id": "lesson", "title": "Edited"}]}]
        lesson = class_pacing.reconcile_units(edited, saved)[0]["lessons"][0]
        self.assertEqual(lesson["source"], "google_drive")
        self.assertEqual(lesson["periods_taught"], 1)
