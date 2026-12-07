"""Source contracts used by Create, QA, renderers and community sharing."""
from importlib.util import find_spec
import unittest


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(find_spec("src.lms_agents.tools.humanities_sources"))
        from src.lms_agents.tools import humanities_sources
        self.sources = humanities_sources
        self.source = {"id": "wind", "unit": "line", "label": "Text A", "origin": "teacher",
                       "reuse": "private", "title": "Wind", "text": "Leaves turn.\nShadows fold."}

    def test_source_text_beats_model_rewrite(self):
        order = {"humanities_sources": [self.source], "humanities_activity": "close_reading"}
        result = self.sources.bind_sources(order, {"passage": "invented", "sources": [{"id": "forged"}]})
        self.assertEqual(result["sources"][0]["units"], ["Leaves turn.", "Shadows fold."])
        self.assertNotIn("passage", result)
        self.assertFalse(self.sources.reuse_allowed(result))

    def test_reference_must_point_to_a_real_unit_and_quote(self):
        q = {"question_number": 1, "question_text": "How does the phrase “Shadows fold” work?",
             "evidence_refs": [{"source_id": "wind", "start": 2}]}
        content = {"humanities_activity": "close_reading", "sources": [self.source], "questions": [q]}
        self.assertEqual(self.sources.validate_evidence(content), [])
        q["evidence_refs"][0]["start"] = 1
        self.assertTrue(self.sources.validate_evidence(content))
        q["evidence_refs"][0]["start"] = 3
        self.assertTrue(self.sources.validate_evidence(content))
        content["sources"] = []
        self.assertTrue(self.sources.validate_evidence(content))

    def test_quoted_punctuation_and_line_breaks(self):
        doc = {**self.source, "text": "The room’s light\nreturns."}
        question = {"question_text": "Explain “The room’s light\nreturns.”", "evidence_refs": [
            {"source_id": doc["id"], "start": 1, "end": 2}]}
        content = {"humanities_activity": "close_reading", "sources": [doc], "questions": [question]}
        self.assertEqual(self.sources.validate_evidence(content), [])
        question["question_text"] = "Explain ‘a fabricated quotation’."
        self.assertTrue(self.sources.validate_evidence(content))
        # A straight apostrophe is the same quotation as the document's curly one; other words are not.
        question["question_text"] = "Explain “The room's light”."
        self.assertEqual(self.sources.validate_evidence(content), [])
        question["question_text"] = "Explain “The room's lamp”."
        self.assertTrue(self.sources.validate_evidence(content))

    def test_legacy_passage_remains_readable(self):
        source = self.sources.read_sources({"passage": {"title": "Story", "text": "One.\n\nTwo."}})[0]
        self.assertEqual(source["units"], ["One.", "Two."])
        self.assertEqual(source["unit"], "paragraph")

    def test_draft_catalog_is_hidden(self):
        published = self.sources.catalog_sets()
        self.assertTrue(all(entry["review_status"] == "reviewed" for entry in published))
        staged = self.sources.catalog_sets(include_drafts=True)
        self.assertEqual(sorted(len(s["sources"]) for s in staged), [2, 2, 2, 2, 7])
        self.assertTrue(all(src.get("provenance") and src.get("attribution") for s in staged for src in s["sources"]))
        self.assertEqual({s["id"] for s in published}, {s["id"] for s in staged if s["review_status"] == "reviewed"})

    def test_comparison_requires_the_correct_named_document(self):
        other = {**self.source, "id": "wave", "label": "Text B", "text": "A wave.\nHigh tide."}
        refs = [{"source_id": "wind", "start": 1}, {"source_id": "wave", "start": 2}]
        q = {"question_text": 'How does Text A, line 1, differ from Text B, line 2?', "evidence_refs": refs}
        sheet = {"humanities_activity": "paired_texts", "sources": [self.source, other], "questions": [q]}
        self.assertEqual(self.sources.validate_evidence(sheet), [])
        q["question_text"] = 'What does Text A mean by “High tide”?'
        self.assertTrue(self.sources.validate_evidence(sheet))
        q["question_text"] = "Compare Text A line 2 with Text B line 1."
        self.assertTrue(self.sources.validate_evidence(sheet))
        q["question_text"] = "Compare these texts."
        refs[0]["quote"] = "High tide"
        self.assertTrue(self.sources.validate_evidence(sheet))

    def test_one_document_classroom_dbq_and_poetry_spacing(self):
        doc = {**self.source, "text": "Cold.\n\n    Fire."}
        sheet = {"humanities_activity": "classroom_dbq", "sources": [doc], "questions": [
            {"question_text": "Explain line 2.", "evidence_refs": [{"source_id": "wind", "start": 2}]}]}
        self.assertEqual(self.sources.validate_evidence(sheet), [])
        poem = self.sources.read_sources(sheet)[0]
        self.assertEqual(poem["units"], ["Cold.", "    Fire."])
        self.assertEqual(poem["breaks_before"], [2])
        self.assertTrue(self.sources.preflight({"humanities_activity": "ap_us_history_dbq", "humanities_sources": [doc]}))

    def test_ap_set_is_reserved_for_high_school_history_classes(self):
        from unittest.mock import patch
        ap = next(s for s in self.sources.catalog_sets(include_drafts=True) if s["activity"] == "ap_us_history_dbq")
        order = {"humanities_activity": ap["activity"], "humanities_sources": ap["sources"], "source_set_id": ap["id"]}
        with patch.object(self.sources, "resolve_set", return_value=ap):
            for subject in ("American History", "APUSH", "Social Studies"):
                self.assertEqual(self.sources.preflight({**order, "grade_level": "10", "subject": subject}), [])
            for grade, subject in (("10", "English"), ("8", "History"), ("", "")):
                self.assertIn("Choose a high-school history class for the AP U.S. History DBQ.",
                              self.sources.preflight({**order, "grade_level": grade, "subject": subject}))

    def test_teacher_cannot_select_another_teachers_paste(self):
        from unittest.mock import Mock
        cur = Mock()
        cur.fetchone.return_value = None
        with self.assertRaises(self.sources.SourceError):
            self.sources.select_sources(cur, "owner", ["0c000000-0000-0000-0000-000000000001"])
        self.assertIn("teacher_id=%s", cur.execute.call_args.args[0])
        self.assertEqual(cur.execute.call_args.args[1][1], "owner")

    def test_named_work_and_gating(self):
        self.assertEqual(self.sources.requested_activity("Make questions on Macbeth"), "close_reading")
        for prompt, title in (("Read Frankenstein", "Frankenstein"),
                              ("Reading questions on Lord of the Flies", "Lord of the Flies")):
            self.assertEqual(self.sources.requested_activity(prompt), "close_reading")
            self.assertIn(title, self.sources.named_source_error(prompt, [self.source]))
        self.assertFalse(self.sources.supported_class("4", "History"))
        self.assertFalse(self.sources.supported_class("8", "Mathematics"))
        self.assertTrue(self.sources.supported_class("11", "AP U.S. History"))



if __name__ == "__main__":
    unittest.main()
