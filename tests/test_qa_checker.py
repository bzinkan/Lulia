"""The checker tells a sound sheet from one a teacher would send back (2026-11-11).

Two review runs made 32 fresh sheets and the QA judge approved none: it chose a
score by feel (14 of 32 landed on 72), audited every sheet against the whole
Pedagogy Brief (a mascot, teacher notes, scaffold names with no place on a
sheet) and against answer-key notes no template prints, and 30 sheets were
written twice. The judge now reports defects on the page as it prints; the
score, the checks and the decision are worked out here, in code.

No model is called: the judge's reply is stubbed.

Run: docker compose exec api pytest tests/test_qa_checker.py -v
"""
from __future__ import annotations

import copy
import json

from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import pedagogy_director as pd
from src.lms_agents.tools.visual_renderer import render_visual

WO = {"teacher_id": "", "subject": "Math", "grade_level": "1", "topic": "adding within 20",
      "output_template_id": "worksheet", "question_count": 3}
MATCHED = {"standards": [{"code": "1.OA.C.6", "description": "Add and subtract within 20."}],
           "standards_source": "topic_match:create"}
SELECTED = dict(MATCHED, standards_source="selected")


def _q(n: int, text: str, answer: str, **extra) -> dict:
    return {"question_number": n, "question_text": text, "answer": answer, **extra}


SHEET = {
    "title": "Adding Within 20",
    "instructions": "Add. Write the sum.",
    "questions": [
        _q(1, "Maya has 8 stars. Jamal gives her 7 more. How many stars now?", "15",
           visual={"type": "counting_objects", "groups": [8, 7], "icon": "star"}),
        _q(2, "9 + 6 = ?", "15", solution_work="9 + 1 = 10, 10 + 5 = 15", difficulty="medium"),
        _q(3, "Is 7 + 8 = 16? Show how you know.", "No, it is 15", explanation="7 + 7 = 14, one more is 15."),
    ],
}
RUBRIC = {"answer_key": [
    {"question_number": 1, "correct_answer": "15", "points": 1, "scoring_notes": "Accept fifteen.",
     "acceptable_alternatives": ["fifteen"]},
    {"question_number": 2, "correct_answer": "15", "points": 1},
    {"question_number": 3, "correct_answer": "No, 15", "points": 2},
], "total_points": 4, "grading_notes": "Total possible points: 5"}


def _defect(kind="wrong_answer", severity="blocking", question=2, what="The key says 14; 9 + 6 is 15.", **extra):
    return {"question": question, "kind": kind, "severity": severity, "what": what, "fix": "Print 15.", **extra}


def _judge(monkeypatch, verdict: dict | str, content=None, work_order=None, curriculum=None, brief=None, rubric=None):
    seen = {"calls": 0}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["calls"] += 1
        seen["system"], seen["user"] = system, user
        return verdict if isinstance(verdict, str) else json.dumps(verdict)

    monkeypatch.setattr(crew, "_call_claude", _call)
    result = crew.run_qa_agent(None, dict(work_order or WO), curriculum or MATCHED,
                               copy.deepcopy(content or SHEET), copy.deepcopy(rubric or RUBRIC), brief)
    return result, seen


# ---------------------------------------------------------------------------
# 1. The decision is arithmetic on defects, not a number the model picks
# ---------------------------------------------------------------------------
def test_a_defect_blocks_only_when_the_judge_says_so_and_the_kind_can():
    out = crew.normalize_defects([
        _defect(right_answer="15"),
        _defect(kind="polish", severity="blocking", what="The distractor is weak."),     # polish never blocks
        _defect(kind="mascot_missing", severity="blocking", what="No mascot."),          # nor a kind nobody defined
        _defect(kind="answer_given_away", severity="minor", what="The caption hints at it."),
        {"kind": "off_topic", "severity": "blocking", "what": "  "},                     # nothing said: dropped
        "junk",
    ])
    assert [d["severity"] for d in out] == ["blocking", "minor", "minor", "minor"]
    assert out[0]["question"] == 2 and "The key should read: 15" not in out[0]["fix"]    # the fix already says 15
    assert crew.normalize_defects(None) == [] and crew.normalize_defects({"x": 1}) == []


def test_a_wrong_answer_must_name_the_right_one():
    key = {2: "15"}
    no_answer = crew.normalize_defects([_defect()], key)
    same_as_key = crew.normalize_defects([_defect(right_answer=" 15. ")], key)
    real = crew.normalize_defects([_defect(right_answer="16", fix="Fix the key.")], key)
    assert no_answer[0]["severity"] == "minor" and same_as_key[0]["severity"] == "minor"
    assert real[0]["severity"] == "blocking" and real[0]["fix"].endswith("The key should read: 16")
    # a sign is part of the answer: 1/2 < 1/4 is not the key's 1/2 > 1/4
    flipped = crew.normalize_defects([_defect(right_answer="1/2 > 1/4")], {2: "1/2 < 1/4"})
    assert flipped[0]["severity"] == "blocking"


def test_a_defect_that_talks_itself_out_of_it_is_a_note():
    for what in ("Key orders the events 3, 4, 1. No error found here.",
                 "The chain order is unclear. The answer may be fine, but the diagram has no arrows.",
                 "The key lists 4 by 2 as perimeter 12, which is correct.",
                 "The order itself is correct, but the stem is confusing."):
        got = crew.normalize_defects([_defect(what=what, right_answer="x")], {2: "y"})
        assert got[0]["severity"] == "minor", what
    firm = crew.normalize_defects([_defect(what="The key says 14 but 9 + 6 is 15.", right_answer="15")], {2: "14"})
    assert firm[0]["severity"] == "blocking"


def test_wrong_nightly_count_overrides_clean_model_verdict(monkeypatch):
    content = dict(SHEET, instructions="Answer two questions each night.")
    order = dict(WO, output_template_id="homework_packet")
    result, _ = _judge(monkeypatch, {"defects": []}, content=content, work_order=order)
    assert result["checks"]["packet_schedule"]["pass"] is False
    assert not crew.qa_verdict_passes(result)
    content["instructions"] = "Answer one question each night."
    result, _ = _judge(monkeypatch, {"defects": []}, content=content, work_order=order)
    assert "packet_schedule" not in result["checks"]


def test_score_is_computed_and_one_blocking_defect_is_under_the_bar():
    block = {"severity": "blocking"}
    note = {"severity": "minor"}
    assert crew.score_from_defects([]) == 100
    assert crew.score_from_defects([note] * 3) == 94
    assert crew.score_from_defects([note] * 40) == 88                      # notes alone never sink a sheet
    assert crew.score_from_defects([block]) == 75 < crew.QA_APPROVE_SCORE
    assert crew.score_from_defects([block, block, note]) == 63
    assert crew.score_from_defects([block] * 20) == 30


def test_verdict_passes_on_notes_and_fails_on_a_blocking_defect_or_a_fixed_check():
    notes_only = {"score": 94, "defects": [{"severity": "minor"}], "checks": {}}
    assert crew.qa_verdict_passes(notes_only) and crew.qa_verdict_passes(notes_only, strict_standards=False)
    assert not crew.qa_verdict_passes({"score": 99, "defects": [{"severity": "blocking"}], "checks": {}})
    for name in crew.QA_FIXED_CHECKS:
        assert not crew.qa_verdict_passes({"score": 99, "defects": [], "checks": {name: {"pass": False}}}), name
    # picture_vocabulary is a note for the next round, never a rejection (Phase 41)
    assert crew.qa_verdict_passes({"score": 96, "defects": [], "checks": {"picture_vocabulary": {"pass": False}}})
    # a verdict in the older shape is still read by the older rule
    assert crew.qa_verdict_passes({"score": 82, "checks": {"visual_consistency": {"pass": False}}})
    assert not crew.qa_verdict_passes({"score": 90, "checks": {"factual_accuracy": {"pass": False}}})
    assert not crew.qa_verdict_passes({"score": 90, "checks": {"topic_range": {"pass": False}}})


def test_checks_are_filed_from_the_defects():
    defects = crew.normalize_defects([
        _defect(right_answer="15"),
        _defect(kind="off_topic", question=3, what="34 + 20 leaves within 20."),
        _defect(kind="picture_mismatch", severity="minor", question=1, what="Only 8 stars are drawn."),
    ])
    matched = crew.checks_from_defects(defects, strict_standards=False)
    assert matched["answer_key_correctness"]["pass"] is False and "Question 2" in matched["answer_key_correctness"]["notes"]
    assert matched["topic_fit"]["pass"] is False and "standards_alignment" not in matched
    assert matched["visual_consistency"]["pass"] is True and "Only 8 stars" in matched["visual_consistency"]["notes"]
    assert matched["factual_accuracy"] == {"pass": True, "notes": "Nothing found."}
    assert "pedagogy_compliance" not in matched and "difficulty_balance" not in matched
    selected = crew.checks_from_defects(defects, strict_standards=True)
    assert selected["standards_alignment"]["pass"] is False and "topic_fit" not in selected


# ---------------------------------------------------------------------------
# 2. The judge is shown the page, not the JSON, the rubric's notes or the brief
# ---------------------------------------------------------------------------
def test_printed_view_holds_what_reaches_the_page():
    content = copy.deepcopy(SHEET)
    content["questions"][1]["options"] = ["14", "15", "16"]
    content["passage"] = {"title": "Bees", "text": "Bees live in a hive.\n\nEach bee has a job.", "source": "Lulia"}
    content["scaffolds"] = {
        "worked_example": {"problem": "8 + 5", "steps": ["Make ten."], "answer": "13"},
        "sentence_starters": ["I know because"], "mascot": "Lulings", "teacher_read_aloud_script": "Say...",
        "cer_frame": {"question": "Why?", "claim_starter": "I think", "exemplar": "I think 15 because..."},
    }
    content["standards_glossary"] = {"1.OA.C.6": "Add within 20."}
    view = crew.printed_view(content, RUBRIC, "worksheet")
    text = json.dumps(view)
    for unprinted in ("solution_work", "difficulty", "options", "scoring_notes", "grading_notes",
                      "acceptable_alternatives", "sentence_starters", "mascot", "teacher_read_aloud_script",
                      "standards_glossary", "Total possible points"):
        assert unprinted not in text, unprinted
    q1, q2, q3 = view["questions"]
    assert q3["key_answer"] == "No, 15"                                   # the key prints the rubric's answer
    assert q3["key_explanation"].startswith("7 + 7") and "points" not in q3
    assert q1["visual"]["groups"] == [8, 7]
    assert view["passage"]["paragraphs"] == {"1": "Bees live in a hive.", "2": "Each bee has a job."}
    boxes = view["boxes_on_the_page"]
    assert set(boxes) == {"worked_example", "cer_frame"}
    assert "exemplar" not in boxes["cer_frame"] and boxes["cer_frame"]["exemplar_on_the_key_only"].startswith("I think 15")
    assert content["scaffolds"]["cer_frame"]["exemplar"]                  # the stored content is untouched

    quiz = crew.printed_view(content, RUBRIC, "quiz_test")
    assert quiz["questions"][2]["points"] == 2
    guide = crew.printed_view(dict(content, questions=[dict(content["questions"][0], standard_code="1.OA.C.6")]),
                              None, "study_guide")
    assert guide["section_headings"] == {"1.OA.C.6": "Add within 20."} and guide["questions"][0]["section"] == "1.OA.C.6"
    assert guide["questions"][0]["key_answer"] == "15"                    # no rubric: the writer's own answer
    assert crew.printed_view({}, None)["questions"] == [] and crew.printed_view(None, "x")["questions"] == []


BRIEF = {
    "_pack_id": "k2_math",
    "topic_scope": {"topic": "adding within 20", "includes": ["sums to 20"], "excludes": ["two-digit addends"]},
    "layout_directives": {"mascot_required": True, "min_font_size_pt": 22, "every_question_needs_image": True},
    "scaffolds_required": ["worked_example"],
    "content_rules": {"banned_terms": ["regrouping"], "subject_specific_requirements": ["at least 2 ten-frame items"]},
    "pedagogy_notes": "Teacher notes should recommend counters.",
}


def test_judge_prompt_is_the_page_and_the_topic_not_the_brief(monkeypatch):
    _, seen = _judge(monkeypatch, {"defects": []}, brief=BRIEF)
    user = seen["user"]
    assert "THE SHEET AS IT PRINTS" in user and '"key_answer": "No, 15"' in user
    assert "TOPIC SCOPE (written for this sheet" in user and '"two-digit addends"' in user
    for gone in ("PEDAGOGY BRIEF", "PEDAGOGY COMPLIANCE", "mascot_required", "min_font_size_pt", "SCAFFOLDS REQUIRED",
                 "at least 2 ten-frame items", "Teacher notes should recommend", "Difficulty Distribution",
                 "grading_notes", "Total possible points", "scoring_notes", "solution_work"):
        assert gone not in user, gone
    assert "is not missing them" in user                                   # the page has no mascot or teacher notes, by design
    assert "wrong_answer" in user and "answer_given_away" in user and '"severity": "blocking|minor"' in user
    assert "The Topic's own limits count, read literally" in user          # Phase 44 stays
    assert "experienced grade 1 Math teacher" in seen["system"]
    _, plain = _judge(monkeypatch, {"defects": []})
    assert "TOPIC SCOPE" not in plain["user"]


def test_brief_block_by_audience():
    full = pd.format_brief_for_prompt(BRIEF)
    writer = pd.format_brief_for_prompt(BRIEF, audience="writer")
    judge = pd.format_brief_for_prompt(BRIEF, audience="judge")
    assert "mascot_required" in full and "min_font_size_pt" in full        # the lesson and video crews still get it all
    assert "mascot_required" not in writer and "min_font_size_pt" not in writer
    assert '"every_question_needs_image": true' in writer and "SCAFFOLDS REQUIRED" in writer and "TOPIC SCOPE (" in writer
    assert judge.startswith("TOPIC SCOPE (written for this sheet") and "CONTENT RULES" not in judge
    assert pd.format_brief_for_prompt({"_pack_id": "k2_math", "content_rules": {}}, audience="judge") == ""


# ---------------------------------------------------------------------------
# 3. Pass or fail, with the model's reply stubbed
# ---------------------------------------------------------------------------
def test_a_clean_sheet_is_approved_on_the_first_pass(monkeypatch):
    result, seen = _judge(monkeypatch, {"my_answers": {"1": "15"}, "defects": [
        _defect(kind="polish", severity="minor", question=3, what="'Show how you know' could say where to write."),
    ], "summary": "A sound sheet."})
    assert seen["calls"] == 1
    assert result["approved"] is True and result["score"] == 98 and crew.qa_verdict_passes(result, strict_standards=False)
    assert result["revision_notes"] is None and "my_answers" not in result
    assert result["issues"] == ["Note: Question 3: 'Show how you know' could say where to write."]
    assert all(c["pass"] for c in result["checks"].values())

    spotless, _ = _judge(monkeypatch, {"defects": [], "summary": "Sound."})
    assert spotless["approved"] is True and spotless["score"] == 100 and spotless["issues"] == []


def test_a_sheet_with_a_real_defect_is_sent_back_with_the_question_named(monkeypatch):
    result, _ = _judge(monkeypatch, {"defects": [
        _defect(what="The key prints 14, but 9 + 6 is 15.", right_answer="15"),
        _defect(kind="polish", severity="minor", question=1, what="Stars could be bigger."),
    ]}, rubric={"answer_key": [{"question_number": 2, "correct_answer": "14", "points": 1}]})
    assert result["approved"] is False and result["score"] == 73
    assert not crew.qa_verdict_passes(result, strict_standards=False)
    assert result["checks"]["answer_key_correctness"]["pass"] is False
    notes = result["revision_notes"]
    assert "Question 2: The key prints 14, but 9 + 6 is 15." in notes and "change nothing else" in notes
    assert "Stars could be bigger" not in notes                            # a note never drives a rewrite
    assert crew.revision_targets(result) == {2}


def test_the_stored_flag_is_the_ship_rule_not_the_models_word(monkeypatch):
    # The old judge said approved: false whenever it listed anything.
    result, _ = _judge(monkeypatch, {"approved": False, "score": 12, "defects": []})
    assert result["approved"] is True and result["score"] == 100
    # An older-shape reply keeps the model's own score, and both must agree.
    legacy, _ = _judge(monkeypatch, {"approved": True, "score": 95, "checks": {}})
    assert legacy["approved"] is True and legacy["score"] == 95
    doubted, _ = _judge(monkeypatch, {"approved": False, "score": 95, "checks": {}})
    assert doubted["approved"] is False


def test_an_unreadable_reply_is_asked_for_again_then_fails_closed(monkeypatch):
    result, seen = _judge(monkeypatch, "I could not decide.")
    assert seen["calls"] == 2
    assert result["approved"] is False and result["score"] == 0 and not crew.qa_verdict_passes(result)


# ---------------------------------------------------------------------------
# 4. Fixed rules send a sheet back whatever the judge said
# ---------------------------------------------------------------------------
def test_question_count_is_counted_not_judged(monkeypatch):
    result, _ = _judge(monkeypatch, {"defects": []}, work_order=dict(WO, question_count=8))
    assert result["approved"] is False and result["score"] == 50
    assert result["checks"]["question_count"]["pass"] is False
    assert "Write exactly 8 questions (this sheet has 3)." in result["revision_notes"]
    assert crew.revision_targets(result) is None                           # a fixed check: the rewrite may touch anything


def test_a_drawing_that_shows_the_answer(monkeypatch):
    qs = [
        _q(1, "Zoe has 2 red cubes and 5 blue cubes. How many cubes in all?", "7",
           visual={"type": "counting_objects", "count": 7}),
        _q(2, "Zoe has 2 red cubes and 5 blue cubes. How many cubes in all?", "7",
           visual={"type": "counting_objects", "groups": [2, 5]}),
        _q(3, "Count the stars. How many?", "7", visual={"type": "counting_objects", "count": 7}),
        _q(4, "Ana ran 4.5 km, then 2.3 km more. How far in all?", "6.8 km",
           visual={"type": "number_line", "min": 4, "max": 7, "highlights": [4.5, 6.8]}),
        _q(5, "34 + 20 = ?", "54", visual={"type": "base_ten_blocks", "tens": 5, "ones": 4}),
        _q(6, "9 + 3 = ?", "12", visual={"type": "ten_frame", "value": 9}),
        _q(7, "What number is marked between 3 and 5?", "4", visual={"type": "number_line", "highlights": [4]}),
        _q(8, "12 - 5 = ?", "7", visual={"type": "ten_frame", "value": 7}),
        _q(9, "5 + 0 = ?", "5", visual={"type": "counting_objects", "count": 5}),
        _q(10, "7 + 6 = ?", "13", visual={"type": "number_bond", "whole": 13, "part1": 7, "part2": 6}),
        _q(11, "7 + 6 = ?", "13", visual={"type": "number_bond", "whole": "?", "part1": 7, "part2": 6}),
    ]
    assert crew._detect_result_drawn({"questions": qs}) == [
        "Question 1: the counting objects shows 7, the answer",
        "Question 4: the number line shows 6.8, the answer",
        "Question 5: the base ten blocks shows 54, the answer",
        "Question 8: the ten frame shows 7, the answer",
        "Question 10: the number bond shows 13, the answer",
    ]
    assert crew._detect_result_drawn({}) == [] and crew._detect_result_drawn({"questions": ["x", {}]}) == []
    sheet = dict(SHEET, questions=[qs[0], SHEET["questions"][1], SHEET["questions"][2]])
    result, _ = _judge(monkeypatch, {"defects": []}, content=sheet)
    assert result["approved"] is False and result["checks"]["result_drawn"]["pass"] is False
    assert '"groups": [4, 3]' in result["revision_notes"]


def test_banned_terms_come_from_the_pack_and_spare_the_topic(monkeypatch):
    assert "numerator" in pd.judge_rails("1", "Math")["banned_terms"]
    assert pd.judge_rails("1", "Math")["max_sentence_length_words"] == 10
    assert pd.judge_rails("", "Basket weaving")["banned_terms"] == []      # an unknown grade reads the 3-5 generalist pack
    sheet = copy.deepcopy(SHEET)
    sheet["questions"][0]["question_text"] = "Look at the numerator. Then add 8 and 7."
    sheet["questions"][1]["visual"] = {"type": "equation_box", "top": "9", "bottom": "6", "label": "Use regrouping"}
    sheet["questions"][2]["explanation"] = "No variable is needed."                  # the key is the teacher's
    found = crew._detect_banned_terms(WO, sheet)
    assert found == ["Question 2 uses 'regrouping'", "Question 1 uses 'numerator'"] or sorted(found) == [
        "Question 1 uses 'numerator'", "Question 2 uses 'regrouping'"]
    assert crew._detect_banned_terms(dict(WO, topic="adding with regrouping"), sheet) == ["Question 1 uses 'numerator'"]
    assert crew._detect_banned_terms(WO, SHEET) == []
    result, _ = _judge(monkeypatch, {"defects": []}, content=sheet)
    assert result["approved"] is False and result["checks"]["banned_terms"]["pass"] is False


def test_a_paragraph_that_is_not_there():
    content = {"passage": {"text": "One.\n\nTwo.\n\nThree."}, "questions": [
        _q(1, "Read paragraph 2. Who helps?", "Maya"),
        _q(2, "Read paragraphs 3 and 6. What changes?", "The tank"),
        _q(3, "What is the main idea of paragraph 14?", "Bees"),
    ]}
    assert crew._detect_bad_paragraph_refs(content) == [
        "Question 2 cites paragraph 6 but the passage has 3",
        "Question 3 cites paragraph 14 but the passage has 3",
    ]
    assert len(crew._detect_bad_paragraph_refs({"questions": content["questions"]})) == 3


def test_a_storys_own_chart_is_not_a_missing_picture():
    question = _q(9, "Why did Mateo make the chart at the end of the story?", "To track watering")
    assert crew._detect_missing_visuals({"questions": [question]}) != []
    story = {"passage": {"title": "Mateo's Garden", "text": "Mateo made a chart to remember."}, "questions": [question]}
    assert crew._detect_missing_visuals(story) == []
    still = {"passage": {"text": "Mateo waters the plants."}, "questions": [_q(1, "Look at the diagram. What is it?", "A leaf")]}
    assert len(crew._detect_missing_visuals(still)) == 1


def test_choices_that_would_not_print_are_moved_onto_the_page():
    content = {"questions": [
        dict(_q(1, "Was the kick a push or a pull?", "A push"), options=["A push", "A pull", "A spin"]),
        dict(_q(2, "Which floor is fastest?", "Tile", visual={"type": "data_table", "headers": ["Floor"], "rows": [["Tile"]]}),
             options=["Tile", "Carpet"]),
        dict(_q(3, "Circle one: cat or dog.", "cat"), options=["cat", "dog"]),                       # already in the stem
        dict(_q(4, "Which shape?", "circle", visual={"type": "picture_choice", "options": ["circle", "square"]}),
             options=["circle", "square"]),
        _q(5, "9 + 6 = ?", "15"),
    ]}
    changed = crew.fold_unprinted_options(content)
    q1, q2, q3, q4, q5 = content["questions"]
    assert q1["visual"] == {"type": "picture_choice", "options": ["A push", "A pull", "A spin"]}
    assert q2["question_text"].endswith("Choose one: Tile  |  Carpet") and q2["visual"]["type"] == "data_table"
    assert "visual" not in q3 and q4["visual"]["options"] == ["circle", "square"] and "visual" not in q5
    assert len(changed) == 2 and q1["options"] == ["A push", "A pull", "A spin"]      # the list stays for interactive use
    assert crew.fold_unprinted_options(content) == [] and crew.fold_unprinted_options({}) == []


def test_counting_objects_can_draw_two_groups():
    two = render_visual({"type": "counting_objects", "groups": [4, 3]})
    one = render_visual({"type": "counting_objects", "count": 7})
    assert two.count("<circle") == 7 and one.count("<circle") == 7
    width = lambda svg: int(svg.split('width="', 1)[1].split('"', 1)[0])  # noqa: E731
    assert width(two) > width(one)                                         # the gap between the groups
    rows = render_visual({"type": "counting_objects", "groups": [8, 8], "icon": "star"})
    assert rows.count("<polygon") == 16
    assert render_visual({"type": "counting_objects", "groups": [30, 5]}).count("<circle") == 20
    assert render_visual({"type": "counting_objects", "groups": ["x"], "count": 3}).count("<circle") == 3


# ---------------------------------------------------------------------------
# 5. The brief asks only for what a sheet can hold
# ---------------------------------------------------------------------------
def test_scaffolds_are_the_boxes_a_template_prints():
    k2 = ["word_bank", "sentence_starters", "visual_anchor_chart_reference",
          "model_example_first_item_completed", "color_coded_step_markers"]
    assert pd.normalize_scaffolds(k2) == ["vocabulary_box", "worked_example"]
    g35 = ["model_example_or_worked_problem", "graphic_organizer_for_multi_step_tasks",
           "vocabulary_callout_box_for_new_terms", "self_check_or_metacognition_prompt"]
    assert pd.normalize_scaffolds(g35) == ["worked_example", "graphic_organizer", "vocabulary_box", "self_check_prompt"]
    assert pd.normalize_scaffolds(["CER frame", "cer_frame", "mascot", None, ""]) == ["cer_frame"]
    assert pd.normalize_scaffolds(None) == []


def test_the_brief_is_cut_to_the_sheet_and_the_count_is_settled_first():
    assert pd.question_cap("K", "Math") == 8 and pd.question_cap("4", "Math") == 16
    assert pd.question_cap("", "Basket weaving") == 16                     # an unknown grade reads the 3-5 generalist pack
    brief = {"scaffolds_required": ["word_bank", "color_coded_step_markers"],
             "layout_directives": {"max_problems_per_page": 6, "mascot_required": True}}
    pd.fit_brief_to_sheet(brief, {"grade_level": "K", "subject": "Math", "question_count": 8})
    assert brief["scaffolds_required"] == ["vocabulary_box"]
    assert brief["layout_directives"]["max_problems_per_page"] == 8        # the pack's ceiling, never a lower one of the model's

    wo = {"grade_level": "K", "subject": "Math", "question_count": 10, "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3}}
    crew.cap_question_count(wo)
    assert wo["question_count"] == 8 and wo["difficulty_distribution"] == {"easy": 3, "medium": 3, "hard": 2}
    prompt = pd._build_user_prompt(wo, MATCHED, None, None)
    assert "- Question Count Requested: 8" in prompt                       # the brief is written for the sheet that will exist
    g4 = {"grade_level": "4", "subject": "Math", "question_count": 10}
    assert crew.cap_question_count(g4)["question_count"] == 10


def test_the_director_is_told_what_a_sheet_can_hold():
    text = pd._BRIEF_SYSTEM_TEMPLATE.format(pack_id="k2_math", subject="Math", grade_level="1", grade_band="K-2", pack_yaml="x: 1")
    assert "ASK ONLY FOR WHAT A SHEET CAN HOLD" in text
    assert "The writer cannot add a mascot" in text and "never set quotas" in text
    assert text.index("7. THE TEACHER'S TOPIC") < text.index("8. ASK ONLY FOR")
    assert "worked_example | vocabulary_box | graphic_organizer | self_check_prompt | cer_frame" in pd._BRIEF_SCHEMA


# ---------------------------------------------------------------------------
# 6. A rewrite repairs what was named and nothing else
# ---------------------------------------------------------------------------
def test_carry_through_keeps_everything_the_checker_did_not_name():
    prior = dict(copy.deepcopy(SHEET), passage={"text": "Old passage."}, scaffolds={"worked_example": {"problem": "8 + 5"}})
    new = {"title": "A New Title", "passage": {"text": "A different passage."},
           "questions": [_q(1, "Changed one", "1"), _q(2, "9 + 6 = ? (fixed)", "15"), _q(3, "Changed three", "3")]}
    out = crew.carry_through(prior, copy.deepcopy(new), {2})
    assert [q["question_text"] for q in out["questions"]] == [
        SHEET["questions"][0]["question_text"], "9 + 6 = ? (fixed)", SHEET["questions"][2]["question_text"]]
    assert out["passage"] == {"text": "Old passage."} and out["title"] == "Adding Within 20"
    assert out["scaffolds"] == {"worked_example": {"problem": "8 + 5"}} and out["instructions"] == "Add. Write the sum."
    free = crew.carry_through(prior, copy.deepcopy(new), None)             # a sheet-level defect: the rewrite is free
    assert free["title"] == "A New Title" and free["questions"][0]["question_text"] == "Changed one"
    fewer = crew.carry_through(prior, {"questions": new["questions"][:2]}, {2})
    assert len(fewer["questions"]) == 2 and fewer["questions"][0]["question_text"] == "Changed one"


def test_revision_targets():
    q2 = {"question": 2, "severity": "blocking"}
    assert crew.revision_targets({"defects": [q2, {"question": 1, "severity": "minor"}], "checks": {}}) == {2}
    assert crew.revision_targets({"defects": [q2, {"question": None, "severity": "blocking"}], "checks": {}}) is None
    assert crew.revision_targets({"defects": [q2], "checks": {"topic_range": {"pass": False}}}) is None
    assert crew.revision_targets({"defects": [], "checks": {}}) is None
    assert crew.revision_targets({"score": 70, "checks": {}}) is None and crew.revision_targets(None) is None


def test_the_rewrite_is_handed_the_whole_sheet_and_held_to_the_named_question(monkeypatch):
    prior = dict(copy.deepcopy(SHEET), passage={"title": "Bees", "text": "Bees live in a hive."})
    prior_qa = {"defects": [{"question": 2, "severity": "blocking", "kind": "wrong_answer", "what": "x"}], "checks": {}}
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["user"] = user
        rewritten = copy.deepcopy(prior)
        rewritten["questions"][0]["question_text"] = "The model rewrote question 1 too."
        rewritten["questions"][1]["answer"] = "15 (fixed)"
        rewritten["passage"] = {"text": "A brand new passage."}
        return json.dumps(rewritten)

    monkeypatch.setattr(crew, "_call_claude", _call)
    out = crew.run_content_agent(None, dict(WO), MATCHED, None, "Fix question 2.", prior_content=prior, prior_qa=prior_qa)
    assert '"text": "Bees live in a hive."' in seen["user"]                # the passage goes back with the questions
    assert "the passage, the instructions and the" in seen["user"]
    assert out["questions"][1]["answer"] == "15 (fixed)"
    assert out["questions"][0]["question_text"] == SHEET["questions"][0]["question_text"]
    assert out["passage"] == {"title": "Bees", "text": "Bees live in a hive."}


def test_the_writer_is_told_how_choices_and_groups_print(monkeypatch):
    seen = {}

    def _call(client, model, system, user, max_tokens=4096, cache_system=False):
        seen["user"] = user
        return json.dumps({"title": "T", "questions": [dict(_q(1, "Push or pull?", "A push"), options=["A push", "A pull"])]})

    monkeypatch.setattr(crew, "_call_claude", _call)
    out = crew.run_content_agent(None, dict(WO), MATCHED, dict(BRIEF))
    assert "separate `options` list on a question is NOT printed" in seen["user"]
    assert "A drawing shows the PROBLEM, never its result" in seen["user"]
    assert "mascot_required" not in seen["user"] and "every_question_needs_image" in seen["user"]
    assert out["questions"][0]["visual"]["type"] == "picture_choice"       # folded when the sheet is written
    assert '"groups": [4, 3] draws 4 things, a gap' in crew._CONTENT_STATIC_RULES


def test_the_attempt_that_passes_is_kept_over_a_higher_score_that_does_not():
    failing = {"qa": {"score": 88, "defects": [], "checks": {"topic_range": {"pass": False}}}, "content": "a"}
    passing = {"qa": {"score": 84, "defects": [{"severity": "minor"}] * 8, "checks": {}}, "content": "b"}
    assert crew.better_attempt(None, failing) is failing
    assert crew.better_attempt(failing, passing) is passing and crew.better_attempt(passing, failing) is passing
    low = {"qa": {"score": 63, "defects": [{"severity": "blocking"}], "checks": {}}}
    high = {"qa": {"score": 75, "defects": [{"severity": "blocking"}], "checks": {}}}
    assert crew.better_attempt(low, high) is high and crew.better_attempt(high, low) is high
    assert crew.better_attempt(high, dict(high)) is high                   # a tie keeps the earlier attempt


# ---------------------------------------------------------------------------
# 7. The loop: one write for a sound sheet, two for one with a defect
# ---------------------------------------------------------------------------
def _run_crew(monkeypatch, verdicts: list[dict]) -> tuple[dict, dict]:
    calls = {"content": 0, "judge": 0, "stored": None, "prior_qa": []}
    monkeypatch.setattr(crew, "_get_client", lambda: None)
    monkeypatch.setattr(crew, "run_curriculum_agent", lambda client, wo: MATCHED)
    monkeypatch.setattr(crew, "generate_brief", lambda **kw: None)
    for name in ("_fetch_kb_chunks_for_brief", "_fetch_class_intel_prompt", "_fetch_reference_exemplars",
                 "_fetch_textbook_grounding"):
        monkeypatch.setattr(crew, name, lambda *a, **kw: None)

    def _content(client, wo, curriculum, brief, revision_notes, teacher_style=None, prior_content=None, prior_qa=None):
        calls["content"] += 1
        calls["prior_qa"].append(prior_qa)
        sheet = copy.deepcopy(SHEET)
        sheet["title"] = f"Attempt {calls['content']}"
        return sheet

    def _judge_call(client, model, system, user, max_tokens=4096, cache_system=False):
        calls["judge"] += 1
        return json.dumps(verdicts[min(calls["judge"], len(verdicts)) - 1])

    def _store(wo, content, rubric, qa, fmt, assignment_id=None, pedagogy_brief=None, **kw):
        calls["stored"] = {"content": content, "qa": qa}
        return "stored-id"

    monkeypatch.setattr(crew, "run_content_agent", _content)
    monkeypatch.setattr(crew, "run_rubric_agent", lambda client, wo, content: copy.deepcopy(RUBRIC))
    monkeypatch.setattr(crew, "_call_claude", _judge_call)
    monkeypatch.setattr(crew, "run_format_agent", lambda *a, **kw: {"student_html": "", "answer_key_html": ""})
    monkeypatch.setattr(crew, "_store_assignment", _store)
    result = crew._run_assignment_crew_impl(dict(WO))
    return result, calls


BAD = {"defects": [_defect(what="The key prints 14, but 9 + 6 is 15.", right_answer="16")]}
GOOD = {"defects": [], "summary": "Sound."}


def test_loop_writes_a_sound_sheet_once(monkeypatch):
    result, calls = _run_crew(monkeypatch, [GOOD])
    assert calls["content"] == 1 and calls["judge"] == 1
    assert result["qa_approved"] is True and result["qa_score"] == 100 and result["title"] == "Attempt 1"


def test_loop_rewrites_once_for_a_real_defect_and_ships_the_repair(monkeypatch):
    result, calls = _run_crew(monkeypatch, [BAD, GOOD])
    assert calls["content"] == 2 and calls["judge"] == 2
    assert calls["prior_qa"][0] is None and crew.revision_targets(calls["prior_qa"][1]) == {2}
    assert result["qa_approved"] is True and result["title"] == "Attempt 2"
    assert calls["stored"]["qa"]["approved"] is True


def test_loop_stops_after_one_retry_and_says_it_was_not_approved(monkeypatch):
    result, calls = _run_crew(monkeypatch, [BAD, BAD])
    assert calls["content"] == 2 and calls["judge"] == 2 == crew.QA_MAX_RETRIES + 1
    assert result["qa_approved"] is False and result["qa_score"] == 75 and result["title"] == "Attempt 1"


def test_respiration_mass_balance_and_explicitly_valid_control():
    wrong = _defect(kind="false_statement", question=7,
                    what="3 mg CO₂ per mg glucose exceeds the complete respiration maximum.",
                    fix="Correct the mass and update the ratio in the key.")
    control = _defect(kind="false_statement", question=7,
                      what="1.4 mg is below the theoretical maximum, so it is fine.",
                      fix="No change needed to the number.")
    assert [d["severity"] for d in crew.normalize_defects([wrong, control])] == ["blocking", "minor"]


def test_malformed_punnett_blocks_a_clean_judge_verdict(monkeypatch):
    content = {"questions": [_q(1, "Model the cross.", "Aa",
                                visual={"type": "punnett_square", "parents": ["AA", "Bb"]})]}
    result, _ = _judge(monkeypatch, {"defects": []}, content=content,
                       work_order=dict(WO, grade_level="10", subject="Biology", question_count=1))
    assert not result["checks"]["structured_visual"]["pass"]
    assert not crew.qa_verdict_passes(result)
