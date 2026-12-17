"""No credentials, database or model required. Covers the catalog and exact teacher intent."""
from copy import deepcopy
from unittest import TestCase

from scripts.assessment_benchmark import cases, check_cases
from src.lms_agents.tools import assessment_flow, assessment_plan as plan, assessment_quality as quality, sheet_level
from src.lms_agents.tools.template_renderer import passage_words, shape_brief


class AssessmentPlanning(TestCase):
    def test_writer_and_reviewer_check_evidence_and_code_traces(self):
        catalog = list(cases())
        science = next(c["work_order"] for c in catalog if c["id"] == "1 | Science | unit_test")
        goals = {s["code"]: s["name"] for s in science["assessment_plan"]["skills"]}
        self.assertIn("need light to be seen", goals["1-PS4-2"])
        java = next(c["work_order"] for c in catalog if c["id"].startswith("AP Computer Science A (Java)"))
        self.assertIn("each visited index", plan.writer_block(java))
        self.assertIn("exact output", plan.rubric_block(java))
        self.assertIn("independently of the key", quality.judge_block(java))

    def test_catalog_and_named_courses(self):
        catalog = list(cases())
        self.assertEqual(len({case["id"].rsplit(" | ", 1)[0] for case in catalog}), 108)
        self.assertEqual(check_cases(catalog), {
            "plan_and_prompt_cases": 216,
            "by_grade_band": {"k2": 36, "g35": 32, "g68": 32, "g912": 116},
            "by_family": {"math": 30, "ela": 30, "science": 34, "social": 44, "music": 14, "drama": 2,
                          "arts": 14, "languages": 8, "computing": 6, "health": 12, "pe": 12, "business": 10},
        })
        for grade in range(13):
            expected = "k2" if grade <= 2 else "g35" if grade <= 5 else "g68" if grade <= 8 else "g912"
            self.assertEqual(plan.grade_band(f"Grade {grade}"), expected)
        self.assertEqual(plan.grade_band("9th Grade"), "g912")
        self.assertEqual(plan.grade_band("Grades 6 to 8"), "g68")
        self.assertEqual(plan.grade_band("K–2"), "k2")
        self.assertEqual(plan.grade_band(""), "g35")

    def test_request_boundaries(self):
        for bad in ({"teacher_id": "x"}, {"purpose": "anything"}, {"skills": [{"name": "child@example.org"}]},
                    {"skills": [{"name": "<script>"}]}, {"skills": [{"name": "Skill", "student": "x"}]},
                    {"question_count": 51}, {"minutes": 0}, {"total_points": 501}, {"minutes": True},
                    {"question_count": 8, "total_points": 7}, {"formats": ["not-a-format"]},
                    {"formats": ["performance"], "format_counts": {"short_answer": 2}},
                    {"skills": [{"name": "Reason", "question_count": 3, "points": 2}]},
                    {"skills": [{"name": "reason"}, {"name": "Reason"}]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan.AssessmentPlanRequest.model_validate(bad)

    def test_teacher_formats_and_minutes_survive(self):
        order = {"grade_level": "Grade 7", "topic": "Compare unit prices", "subject": "Math",
                 "original_prompt": "Sensitive marker. A 25-minute unit test with 8 multiple choice and 2 "
                                    "explanations, 14 points", "level": "challenge",
                 "question_count": 15, "assessment_count_explicit": False}
        settled = plan.make_plan(order)
        self.assertEqual((settled["purpose"], settled["question_count"], settled["minutes"], settled["total_points"]),
                         ("unit_test", 10, 25, 14))
        self.assertEqual(settled["format_counts"], {"multiple_choice": 8, "open_response": 2})
        self.assertEqual(settled["level"], "challenge")
        order["assessment_plan"] = settled
        for stage in (plan.writer_block, plan.rubric_block, quality.judge_block):
            self.assertNotIn("Sensitive marker", stage(order))
            self.assertEqual(stage({"output_template_id": "worksheet"}), "")
        self.assertIn("misconceptions", plan.writer_block(order))
        self.assertEqual(plan.make_plan(order), settled)

    def test_purpose_and_explicit_lengths(self):
        for prompt in ("50-question final exam", "a midterm", "a cumulative test", "final assessment"):
            self.assertEqual(plan.purpose_from_text(prompt), "exam")
        self.assertEqual(plan.purpose_from_text("a chapter assessment"), "unit_test")
        self.assertEqual(plan.purpose_from_text("quiz on test tubes"), "quiz")
        self.assertIsNone(plan.purpose_from_text("check the final answer"))
        self.assertIsNone(plan.purpose_from_text("draw a test tube"))
        for grade in ("K", "2", "5", "8", "9th Grade", "12"):
            order = {"grade_level": grade, "original_prompt": "50-question cumulative exam"}
            out = plan.make_plan(order)
            self.assertEqual(out["question_count"], 50)
            self.assertEqual(out["total_points"], 100)
            self.assertIn("sessions", " ".join(out["notes"]))
            order.update(question_count=17, original_prompt="multiple choice only quiz")
            self.assertEqual(plan.make_plan(order)["question_count"], 17)
            self.assertEqual(plan.make_plan(order)["formats"], ["multiple_choice"])

    def test_allocations_and_selected_standards(self):
        order = {"topic": "Mixtures", "subject": "Science", "grade_level": "5", "standards_ids": ["m1", "m2"],
                 "assessment_plan": {"purpose": "unit_test", "question_count": 8, "total_points": 14, "skills": [
                     {"name": "Observe", "code": "m1", "question_count": 3, "points": 4},
                     {"name": "Compare", "code": "m2", "question_count": 3}, {"name": "Model"}]}}
        original = deepcopy(order)
        result = plan.make_plan(order)
        self.assertEqual(order, original)
        self.assertEqual([s["question_count"] for s in result["skills"]], [3, 3, 2])
        self.assertEqual([s["points"] for s in result["skills"]], [4, 6, 4])
        with self.assertRaises(ValueError):
            plan.make_plan(order, {"standards": [{"code": "m1"}]})
        order["assessment_plan"]["skills"][-1]["question_count"] = 1
        with self.assertRaises(ValueError):
            plan.make_plan(order)
        order.pop("assessment_plan")
        self.assertEqual([s["code"] for s in plan.make_plan(order)["skills"]], order["standards_ids"])
        order["standards_origin"] = "matched"
        self.assertNotIn("code", plan.make_plan(order)["skills"][0])

    def test_defaults_and_scope(self):
        for grade, defaults in (("K", [5, 10, 15]), ("4", [6, 12, 20]), ("6", [7, 16, 25]), ("11", [8, 20, 30])):
            for purpose, count in zip(("quiz", "unit_test", "exam"), defaults):
                out = plan.make_plan({"grade_level": grade, "assessment_plan": {"purpose": purpose}})
                self.assertEqual(out["question_count"], count)
                self.assertTrue(any("No standard" in n for n in out["notes"]))
        out = plan.make_plan({"grade_level": "K", "assessment_plan": {"minutes": 5, "question_count": 10,
                              "formats": ["performance"]}})
        self.assertTrue(any("30 minutes" in note for note in out["notes"]))

    def test_numeric_grade_and_per_question_wording_do_not_change_total(self):
        order = {"grade_level": "7", "question_count": 12, "original_prompt":
                 "Grade 7 multiple-choice quiz on ratios, one point each."}
        out = plan.make_plan(order)
        self.assertEqual((out["question_count"], out["total_points"]), (12, 12))
        self.assertEqual(out["format_counts"], {"multiple_choice": 12})
        order["original_prompt"] = "Quiz with eight selected responses and two explanations"
        out = plan.make_plan(order)
        self.assertEqual(out["question_count"], 10)
        self.assertEqual(out["format_counts"], {"multiple_choice": 8, "open_response": 2})

    def test_including_a_format_preserves_the_full_length(self):
        for grade, purpose, count in (("K", "quiz", 5), ("4", "unit test", 12),
                                      ("6", "unit test", 16), ("12", "exam", 30)):
            order = {"grade_level": grade, "output_template_id": "quiz_test",
                     "original_prompt": f"A {purpose} on patterns including two explanations"}
            assessment_flow.settle(order)
            self.assertEqual(order["question_count"], count)
            self.assertEqual(order["assessment_plan"]["format_counts"], {"open_response": 2})
            self.assertEqual(sum(order["difficulty_distribution"].values()), count)
            snapshot = deepcopy(order)
            assessment_flow.settle(order)
            self.assertEqual(order, snapshot)
        for words, length in (("unit test with at least 2 short answers", 16),
                              ("unit test including 18 multiple choice", 18),
                              ("12-question unit test including 2 explanations", 12),
                              ("quiz with 5 multiple choice", 5),
                              ("quiz with 5 multiple choice including one on factors", 5)):
            self.assertEqual(plan.make_plan({"grade_level": 6, "original_prompt": words})["question_count"],
                             length, words)

    def test_easier_assessment_preserves_independent_work(self):
        order = {"output_template_id": "quiz_test", "grade_level": "6", "topic": "Ratios",
                 "assessment_plan": {"purpose": "unit_test", "level": "easier", "formats": ["short_answer"]}}
        assessment_flow.settle(order)
        self.assertEqual(order["difficulty_distribution"]["hard"], 0)
        self.assertEqual(order["assessment_plan"]["format_counts"], {"short_answer": 16})
        directions = sheet_level.writer_block(order)
        self.assertIn("response formats", directions)
        self.assertNotIn("word bank", directions)
        self.assertNotIn("worked_example", directions)
        self.assertIn("worked_example", sheet_level.writer_block({"output_template_id": "worksheet", "level": "easier"}))
        self.assertIn("harder thinking", plan.writer_block(order))

    def test_quiz_and_unit_reading_demands(self):
        self.assertEqual(passage_words("Grade 1"), "50-90")
        self.assertEqual(passage_words("Grades 6 to 8"), "500-800")
        self.assertEqual(passage_words("English 12"), "800-1200")
        common = dict(grade="Grade 7", subject="ELA", codes=["RI.7.1", "L.7.2"])
        check = shape_brief("quiz_test", 7, assessment={"purpose": "quiz", "minutes": 7}, **common)
        unit = shape_brief("quiz_test", 16, assessment={"purpose": "unit_test", "minutes": 40}, **common)
        self.assertIn("180-300 words", check)
        self.assertIn("600-900 words", unit)
        self.assertIn("other selected skills", unit)
        self.assertEqual(shape_brief("quiz_test", 10, shown=True, assessment={"purpose": "quiz"}, **common), "")

    def test_course_demands_and_age_fit(self):
        quick = {"purpose": "quiz"}
        for subject in ("Computer Science", "AP Computer Science A", "Music", "Physical Education"):
            self.assertNotIn("EVIDENCE SHAPE", shape_brief("quiz_test", 6, assessment=quick, subject=subject))
        science = shape_brief("quiz_test", 6, assessment=quick, subject="Science", grade="1")
        self.assertIn("spoken", science)
        self.assertNotIn("cer_frame", science)
        self.assertIn("cer_frame", shape_brief("worksheet", 8, subject="Science", grade="5"))
        for course, subject, term in [("AP Computer Science A (Java)", "Computer Science", "Java semantics"),
                                      ("AP Computer Science Principles", "Computer Science", "pseudocode"),
                                      ("Level 2 (Novice High)", "World Languages", "Level 2")]:
            guidance = plan.writer_block({"assessment_plan": quick, "grade_level": course, "subject": subject})
            self.assertIn(term, guidance)


class AssessmentEvidence(TestCase):
    def setUp(self):
        self.plan = plan.make_plan({"assessment_plan": {"purpose": "unit_test", "question_count": 2, "total_points": 3,
                                   "format_counts": {"multiple_choice": 1, "open_response": 1}, "skills": [
                                   {"name": "Add", "points": 1}, {"name": "Explain", "points": 2}]}})
        self.content = {"questions": [
            {"question_number": 1, "question_type": "multiple_choice", "skill": "Add", "reasoning": "apply",
             "question_text": "2/3 + 1/6 = ? A. 3/9 B. 5/6 C. 1/2", "answer": "5/6",
             "misconceptions": ["Added denominators.", "", "Subtracted one sixth."]},
            {"question_number": 2, "question_type": "open_response", "skill": "Explain", "reasoning": "reason",
             "question_text": "Explain how to add thirds and halves.", "criteria": ["Find sixths.", "Add the numerators."],
             "points": 2}]}

    def test_evidence_counts_match_the_key(self):
        good = quality.assess(self.content, self.plan)
        self.assertEqual(good["issues"] + good["advisories"], [])
        self.assertEqual(good["coverage"][1]["questions"], [2])
        rerubric = {"answer_key": [{"question_number": 1, "points": 2}, {"question_number": 2, "points": 1}]}
        problems = quality.assess(self.content, self.plan, rerubric)["issues"]
        self.assertTrue(any("Explain" in issue for issue in problems))
        self.content["questions"][1]["skill"] = "Add"
        self.assertTrue(any("Explain" in issue for issue in quality.assess(self.content, self.plan)["issues"]))

    def test_equivalent_options_and_intentional_form_tasks(self):
        item = self.content["questions"][0]
        item["question_text"] = "2/3 + 1/6 = ? A. 3/6 B. 5/6 C. 1/2"
        self.assertIn("equivalent", quality.assess(self.content, self.plan)["issues"][0])
        item["scoring_rules"] = {"required_form": "simplest"}
        result = quality.assess(self.content, self.plan)
        self.assertEqual(result["issues"], [])
        self.assertIn("equivalent", result["advisories"][0])

    def test_numeric_order_checks_the_effective_key_only_on_direct_comparisons(self):
        item = self.content["questions"][0]
        item.update(question_text="Which number is greatest?", answer="0.507",
                    visual={"type": "picture_choice", "words": True, "options": ["0.507", "0.57", "0.075"]})
        self.assertIn("wrong number", quality.assess(self.content, self.plan)["issues"][0])
        key = {"answer_key": [{"question_number": 1, "correct_answer": "0.57", "points": 1}]}
        self.assertEqual(quality.assess(self.content, self.plan, key)["issues"], [])
        item.pop("visual")
        item.update(question_text="Which value is the least? A. −1/4 B. −30% C. .01", answer="A")
        self.assertIn("wrong number", quality.assess(self.content, self.plan)["issues"][0])
        item["answer"] = "B"
        self.assertEqual(quality.assess(self.content, self.plan)["issues"], [])
        for prompt, answer in (("Which number is greatest below 5? A. 4 B. 5 C. 6", "4"),
                               ("Which value is greatest? A. 1 m B. 3 cm C. 4 mm", "1 m"),
                               ("Which number is greatest? A. 3 B. x C. 4", "3")):
            item.update(question_text=prompt, answer=answer)
            self.assertEqual(quality.assess(self.content, self.plan)["issues"], [])

    def test_pattern_is_not_a_blocker(self):
        q = self.content["questions"][0]
        questions = [{**q, "question_number": n, "question_text": f"What is the sum of {n} + 1?",
                      "visual": {"type": "picture_choice", "words": True,
                                 "options": [str(n), str(n + 1), str(n + 2)]},
                      "answer": str(n + 1), "reasoning": "recall"} for n in range(1, 6)]
        expected = plan.make_plan({"topic": "Add", "question_count": 5, "assessment_plan": {"formats": ["multiple_choice"]}})
        report = quality.assess({"questions": questions}, expected)
        self.assertEqual(report["issues"], [])
        self.assertTrue(any("position" in a for a in report["advisories"]))
        self.assertEqual(sum("closely repeats" in a for a in report["advisories"]), 1)
        for q in questions:
            q["visual"]["words"] = False
        art = quality.assess({"questions": questions}, expected)
        self.assertFalse(any("closely repeats" in a for a in art["advisories"]))
        for q in questions:
            q["visual"]["words"] = True
            q["teacher_cue"] = f"Read set {q['question_number']} aloud."
        spoken = quality.assess({"questions": questions}, expected)
        self.assertFalse(any("closely repeats" in a for a in spoken["advisories"]))

    def test_missing_evidence_and_criteria(self):
        item = self.content["questions"][1]
        item.pop("criteria")
        item["question_type"] = "performance"
        report = quality.assess(self.content, self.plan)
        self.assertTrue(any("scoring criteria" in issue for issue in report["issues"]))
        self.assertTrue(any("open response" in issue for issue in report["issues"]))

    def test_printed_choice_must_match_the_key(self):
        q = self.content["questions"][0]
        for incorrect in ("D", "B. 1/2", "4/6"):
            q["answer"] = incorrect
            self.assertIn("matching the printed choices", quality.assess(self.content, self.plan)["issues"][0])
        q.update(question_type="multi_select", question_text="Select two numbers: A. 1 B. 2 C. 3",
                 misconceptions=["", "Chose the even number", ""], answer="1; 3")
        self.plan["format_counts"] = {"multi_select": 1, "open_response": 1}
        self.assertEqual(quality.assess(self.content, self.plan)["issues"], [])

    def test_required_reading_or_writing_frame_is_present(self):
        self.plan["skills"][1]["code"] = "RI.5.1"
        self.content["questions"][1].update(standard_code="RI.5.1", question_text="Use the frame below.")
        issues = " ".join(quality.assess(self.content, self.plan)["issues"])
        self.assertIn("passage", issues)
        self.assertIn("missing response frame", issues)
        self.content.update(passage={"text": "A student survey."}, scaffolds={"cer_frame": {"claim_starter": "I claim"}})
        self.assertEqual(quality.assess(self.content, self.plan)["issues"], [])
