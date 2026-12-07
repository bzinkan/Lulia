"""Classroom writing has four achievement levels. AP U.S. History has seven points."""
import unittest

from src.lms_agents.tools.humanities_rubrics import build_rubric, score_rubric


class WritingRubricTests(unittest.TestCase):
    def test_the_rubric_belongs_only_to_writing_work(self):
        self.assertIsNone(build_rubric("close_reading"))
        rubrics = [build_rubric(kind) for kind in ("essay_planner", "classroom_dbq", "ap_us_history_dbq")]
        self.assertEqual([r["id"] for r in rubrics], ["essay_planner", "classroom_dbq", "ap_us_history_dbq"])
        for rubric in rubrics:
            self.assertEqual(rubric["total_points"], sum(c["max_points"] for c in rubric["criteria"]))
            for criterion in rubric["criteria"]:
                self.assertEqual(len(criterion["levels"]), criterion["max_points"] + 1)
                self.assertEqual(criterion["min_points"], 0)
        self.assertTrue(all(c["max_points"] == 4 for c in rubrics[0]["criteria"] + rubrics[1]["criteria"]))
        self.assertEqual(rubrics[-1]["total_points"], 7)
        self.assertEqual({c["id"] for c in rubrics[-1]["criteria"]},
                         {"claim", "context", "documents", "outside_evidence", "sourcing", "complexity"})

    def test_discipline_and_document_count_choose_attainable_criteria(self):
        def labels(kind, subject, count):
            return {row["label"] for row in build_rubric(kind, subject=subject, source_count=count)["criteria"]}
        self.assertIn("Commentary", labels("classroom_dbq", "English 10", 2))
        self.assertIn("Corroboration", labels("essay_planner", "Modern World History", 2))
        self.assertNotIn("Corroboration", labels("classroom_dbq", "History", 1))
        self.assertIn("Historical sourcing", labels("classroom_dbq", "Government", 1))
        self.assertNotIn("Historical sourcing", labels("essay_planner", "History", 0))
        self.assertIn("Supporting evidence", labels("essay_planner", "English", 0))

    def test_all_and_only_valid_criterion_marks_count(self):
        rubric = build_rubric("ap_us_history_dbq")
        marks = {c["id"]: c["max_points"] for c in rubric["criteria"]}
        marks["documents"] = 1
        self.assertEqual(score_rubric(rubric, marks), 6)
        for invalid in ({}, {**marks, "extra": 1}, {**marks, "documents": 3},
                        {**marks, "claim": False}, {**marks, "claim": 0.5}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                score_rubric(rubric, invalid)

    def test_the_essay_waits_for_the_criteria_even_with_an_exact_key_match(self):
        from src.lms_agents.tools.answer_rules import grading_key, score_answer
        rubric = {**build_rubric("classroom_dbq"), "question_number": 2}
        items = grading_key({"content_json": {"analytic_rubric": rubric, "questions": [
            {"question_number": 1, "answer": "1787"}, {"question_number": 2, "answer": "Example answer"}]}})
        self.assertNotIn("analytic_rubric", items[0])
        self.assertEqual(items[1]["points"], 20)
        for read in ("Example answer", "", "My argument"):
            result = score_answer(items[1]["question"], items[1], read)
            self.assertTrue(result["needs_review"])
            self.assertEqual(result["decided_by"], "none")

    def test_edited_descriptors_keep_the_point_scale_and_criterion_identity(self):
        from src.lms_agents.tools.humanities_rubrics import edited_rubric
        original = {**build_rubric("essay_planner"), "question_number": 3}
        rows = [{"id": c["id"], "label": c["label"], "levels": list(c["levels"])} for c in original["criteria"]]
        rows[0]["label"] = "Thesis"
        rows[0]["levels"][4] = "A specific thesis sets up the student's argument."
        changed = edited_rubric(original, rows)
        self.assertEqual(changed["criteria"][0]["label"], "Thesis")
        self.assertEqual(original["criteria"][0]["label"], "Claim")
        self.assertEqual(changed["total_points"], original["total_points"])
        rows[0]["levels"].pop()
        with self.assertRaises(ValueError):
            edited_rubric(original, rows)
