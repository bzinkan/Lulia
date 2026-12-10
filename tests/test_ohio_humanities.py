"""A state-published course or grade band supplies defaults from catalog rows only."""
import unittest
from unittest.mock import MagicMock, patch

from src.lms_agents.tools.ohio_humanities import ohio_humanities_defaults


class OhioHumanitiesTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"code": code} for code in ("9-12.AH.1", "9-12.AH.2", "AMH.9-12.1",
                     "9-12.AG.1", "9-12.MWH.4", "9-12.WG.1", "9-12.EFL.3", "RL.9-10.1",
                     "RI.9-10.2", "RL.9-10.2.lp.a", "RL.11-12.4", "RH.9-10.1", "W.11-12.1")]

    def codes(self, name, subject):
        return [s["code"] for s in ohio_humanities_defaults(name, subject, self.rows)]

    def catalog(self, *, pilot=False, editor=False, saved=None, receipt=None, wording="Use textual evidence.",
                course_name="English 9", code="RL.9-10.1", framework="Ohio ELA"):
        from src.lms_agents.tools import course_standards, ohio_humanities

        course = {"course_id": "english", "name": course_name, "subject": "English Language Arts",
                  "state_code": "OH", "grade_level": "9"}
        row = {"code": code, "description": wording, "standard_id": "one", "framework_name": framework, "tier": "state"}
        cur = MagicMock()
        cur.fetchone.side_effect = [course, saved]
        with patch.object(course_standards, "_fetch_rows", return_value=[]), \
             patch.object(course_standards, "clean_standards", return_value=[row]), \
             patch.object(course_standards, "group_units", return_value=[]), \
             patch.object(course_standards, "pilot_enabled", return_value=pilot), \
             patch.object(ohio_humanities, "_review_receipts", return_value=receipt or {}):
            return course_standards.course_catalog(cur, "teacher", "class", include_available=editor)

    def test_pending_presets_are_editor_previews_only_for_enrolled_teachers(self):
        for pilot, editor in ((False, False), (False, True), (True, False)):
            catalog = self.catalog(pilot=pilot, editor=editor)
            self.assertEqual(catalog["standards"], [])
            self.assertEqual(catalog["source"], "unmapped")
            self.assertNotIn("recommendation_candidates", catalog)
        preview = self.catalog(pilot=True, editor=True)
        self.assertEqual(preview["standards"], [])
        self.assertEqual(preview["recommendation_candidates"], ["one"])
        self.assertEqual(preview["recommendation_review_status"], "pending_human_review")
        # An unreviewed preset is never offered by "Select suggested standards" either.
        self.assertEqual(preview["suggested_standard_ids"], [])
        self.assertEqual(self.catalog(editor=True)["suggested_standard_ids"], [])

    def test_review_releases_only_the_inspected_preset_and_edition(self):
        preview = self.catalog(pilot=True, editor=True)
        key = preview["recommendation_preset"]
        receipt = {key: {"digest": preview["recommendation_digest"], "reviewer": "Test reviewer",
                         "reviewed_at": "2026-01-02"}}
        reviewed = self.catalog(receipt=receipt)
        self.assertEqual(reviewed["source"], "recommended")
        self.assertEqual(reviewed["recommendation_review_status"], "reviewed")
        self.assertEqual([s["standard_id"] for s in reviewed["standards"]], ["one"])
        self.assertEqual(self.catalog(receipt=receipt, editor=True)["suggested_standard_ids"], ["one"])
        self.assertEqual(self.catalog(receipt=receipt, course_name="Honors English I")["source"], "recommended")
        for changed in ({"wording": "Revised wording."}, {"code": "RI.9-10.2"},
                        {"framework": "Ohio ELA, new edition"}, {"course_name": "English III", "code": "RL.11-12.1"}):
            self.assertEqual(self.catalog(receipt=receipt, **changed)["standards"], [])
        for missing in ("digest", "reviewer", "reviewed_at"):
            incomplete = {key: {k: v for k, v in receipt[key].items() if k != missing}}
            self.assertEqual(self.catalog(receipt=incomplete)["standards"], [])

    def test_saved_course_including_empty_always_takes_precedence(self):
        for ids in ([], ["one"]):
            catalog = self.catalog(pilot=True, editor=True, saved={"ids": ids})
            self.assertEqual(catalog["source"], "teacher")
            self.assertEqual([s["standard_id"] for s in catalog["standards"]], ids)
            self.assertNotIn("recommendation_candidates", catalog)
            self.assertNotIn("recommendation_review_status", catalog)

    def test_course_specific_and_grade_band_rows(self):
        self.assertEqual(self.codes("U.S. History", "Social Studies"), ["9-12.AH.1", "9-12.AH.2"])
        self.assertEqual(self.codes("American Government", "Social Studies"), ["9-12.AG.1"])
        self.assertEqual(self.codes("Modern World History", "Social Studies"), ["9-12.MWH.4"])
        self.assertEqual(self.codes("English 9", "ELA"), ["RL.9-10.1", "RI.9-10.2"])
        self.assertEqual(self.codes("English IV", "ELA"), ["RL.11-12.4", "W.11-12.1"])
        self.assertEqual(self.codes("AP U.S. History", "Social Studies"), [])
        self.assertEqual(self.codes("AP English Language", "ELA"), [])
        self.assertEqual(self.codes("Art History", "Social Studies"), [])
        self.assertEqual(self.codes("Economics", "Social Studies"), [])
        self.assertEqual(self.codes("English 9", "Social Studies"), [])
