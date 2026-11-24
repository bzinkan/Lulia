"""Pacing decisions stay with the teacher, even when a model writes the plan."""

from copy import deepcopy
from datetime import date
from unittest import TestCase


def sample_map():
    return {
        "revision": 3, "program": "Pacing pilot", "edition": "2026",
        "units": [{
            "name": "Number operations",
            "lessons": [
                {"id": "earlier", "title": "Earlier lesson", "status": "completed",
                 "periods": 1, "periods_taught": 1},
                {"id": "investigation", "title": "Represent a quotient", "objective": "Explain a fraction model",
                 "hmh_url": "https://www.hmhco.com/ui/#/discover", "status": "pending",
                 "periods": 3, "periods_taught": 1, "target_standards": ["6.NS.1"],
                 "review_standards": ["5.NF.4"], "kind": "lesson"},
                {"id": "apply", "title": "Interpret a quotient in context", "objective": "Check the units",
                 "status": "pending", "periods": 1, "periods_taught": 0,
                 "target_standards": ["6.NS.1"], "kind": "assessment"},
            ],
        }],
    }


DATES = [date(2026, 11, d) for d in (24, 25, 26, 27)]


class TestPacedWeek(TestCase):
    def test_suggestions_use_actual_school_days_and_remaining_periods(self):
        from src.lms_agents.tools.pacing_week import pacing_options

        result = pacing_options(sample_map(), DATES)
        self.assertEqual(result["days"], [
            {"date": "2026-11-24", "lesson_id": "investigation"},
            {"date": "2026-11-25", "lesson_id": "investigation"},
            {"date": "2026-11-26", "lesson_id": "apply"},
            {"date": "2026-11-27", "lesson_id": None},
        ])

    def test_removed_school_day_and_stale_map_require_review(self):
        from src.lms_agents.tools.pacing_week import PacingConflict, pacing_options, resolve_pacing

        options = pacing_options(sample_map(), DATES)
        slot = [{"date": "2026-11-23", "lesson_id": "investigation"}]
        with self.assertRaises(PacingConflict):
            resolve_pacing(options, 3, slot)
        with self.assertRaises(PacingConflict):
            resolve_pacing(options, 2, options["days"][:1])

    def test_snapshot_stays_with_the_selected_lesson_after_map_edit(self):
        from src.lms_agents.tools.pacing_week import pacing_options, resolve_pacing

        pacing = sample_map()
        options = pacing_options(pacing, DATES)
        refs = resolve_pacing(options, 3, options["days"][:3])
        pacing["units"][0]["lessons"][1]["objective"] = "New goal"
        self.assertEqual(refs["tue"]["objective"], "Explain a fraction model")
        self.assertEqual(refs["tue"]["period_number"], 2)
        self.assertEqual(refs["wed"]["period_number"], 3)
        self.assertEqual(refs["thu"]["objective"], "Check the units")
        self.assertEqual(refs["thu"]["lesson_id"], "apply")

    def test_model_fields_leave_links_and_internal_ids_out(self):
        from src.lms_agents.tools.pacing_week import pacing_model_days, pacing_options, resolve_pacing

        options = pacing_options(sample_map(), DATES)
        refs = resolve_pacing(options, 3, options["days"][:1])
        model_days = pacing_model_days(refs, lambda text: text.replace("fraction model", "model"))
        self.assertEqual(model_days["tue"]["objective"], "Explain a model")
        self.assertEqual(model_days["tue"]["period_number"], 2)
        self.assertNotIn("hmh_url", model_days["tue"])
        self.assertNotIn("lesson_id", model_days["tue"])

    def test_day_binding_excludes_review_codes_and_uses_authoritative_date(self):
        from src.lms_agents.tools.pacing_week import bind_pacing_day, pacing_options, resolve_pacing

        options = pacing_options(sample_map(), DATES)
        refs = resolve_pacing(options, 3, options["days"][:1])
        authored = {
            "day": "tue", "date": "2026-11-23", "standards": ["5.NF.4"],
            "procedures": [{"standards_addressed": ["5.NF.4"]}],
            "work_orders": [{"output_template_id": "quiz_test", "variant": "quiz_test",
                             "standards_ids": ["5.NF.4"]}],
        }
        original = deepcopy(refs)
        bound = bind_pacing_day(authored, refs["tue"], {"title": "Represent a quotient",
                                                       "objective": "Explain a fraction model"})
        self.assertEqual(bound["date"], "2026-11-24")
        self.assertEqual(bound["standards"], ["6.NS.1"])
        self.assertEqual(bound["procedures"][0]["standards_addressed"], ["6.NS.1"])
        self.assertEqual(bound["work_orders"][0]["standards_ids"], ["6.NS.1"])
        self.assertEqual(bound["work_orders"][0]["output_template_id"], "exit_ticket")
        self.assertEqual(bound["work_orders"][0]["variant"], "exit_ticket")
        self.assertEqual(refs, original)
