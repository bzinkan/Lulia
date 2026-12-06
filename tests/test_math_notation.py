def test_mixed_prose_and_native_typesetting():
    from src.lms_agents.tools.math_notation import has_math, html_math, math_runs, plain_math

    text = r"Costs $5 & $10. Solve \(x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}\)."
    html = html_math(text)
    assert "$5 &amp; $10" in html and "<msqrt>" in html and "<mfrac>" in html and "<msup>" in html
    assert has_math(text) and not has_math("Costs $5 & $10.")
    assert plain_math(text) == "Costs $5 & $10. Solve x=(−b±√(b²−4ac))/(2a)."
    assert [picture is not None for _, picture in math_runs(text)] == [False, True, False]


def test_script_grouping_nested_fractions_and_charged_compounds():
    from src.lms_agents.tools.math_notation import plain_math, html_math
    assert plain_math(r"\(\frac{1}{\frac{x+1}{y-2}}\)") == "1/((x+1)/(y−2))"
    assert plain_math(r"\(\log_{2}(x)+e^{2x}\)") == "log₂(x)+e^(2x)"
    assert plain_math(r"Use \(\ce{Ca(OH)2 + H2SO4 -> CaSO4 + 2H2O}\); G1 phase.") == "Use Ca(OH)₂ + H₂SO₄ → CaSO₄ + 2H₂O; G1 phase."
    assert plain_math(r"\(\ce{SO4^2-}\) or \(\mathrm{SO}_{4}^{2-}\)") == "SO₄²⁻ or SO₄²⁻"
    assert "<msubsup>" in html_math(r"\(\mathrm{SO}_{4}^{2-}\)")


def test_invalid_math_is_literal_and_other_expressions_survive():
    from src.lms_agents.tools.math_notation import has_math, html_math, plain_math
    invalid = (r"\(\sqrt{}\)", r"\(\href{x}{y}\)", r"\(x^{2\)", r"\(\ce{G1 phase}\)", r"\(" + "{" * 70 + "x" + "}" * 70 + r"\)")
    for item in invalid:
        assert plain_math(item) == item and not has_math(item)
        assert "<math" not in html_math(item)
    text = r"$100. G1 H2O x^4. \(unfinished \(x^4\). <a> &"
    assert plain_math(text) == r"$100. G1 H2O x^4. \(unfinished x⁴. <a> &"
    assert "&lt;a&gt; &amp;" in html_math(text)
    assert r"\(\url{a}\)" == plain_math(r"\(\url{a}\)")


def test_fraction_as_a_factor_remains_unambiguous():
    from src.lms_agents.tools.math_notation import plain_math
    assert plain_math(r"\(2\frac{x}{y}\)") != "2x/y"
    assert plain_math(r"\(\frac{x}{y}^2\)") == "(x/y)²"


def test_form_choices_keep_expression_identity_and_duplicate_displays_go_to_teacher():
    from src.lms_agents.tools.google_exports import form_plan

    def question(n, options, answer):
        return {"question_number": n, "question_text": r"Choose \(x^2\).", "options": options, "answer": answer}
    questions = [question(1, [r"\(x^2\)", r"\(x^3\)"], r"\(x^3\)"),
                 question(2, [r"\(x^2\)", "x²"], "A"),
                 question(3, [r"\(x^{2}\)", r"\(-x^{2}\)"], r"\(-x^2\)")]
    plan = form_plan({"content_json": {"questions": questions}})
    assert (plan["graded"], plan["manual"]) == (2, 1)
    first, duplicate, negative = [i["questionItem"]["question"] for i in plan["items"][1:]]
    assert plan["items"][1]["title"] == "1. Choose x²."
    assert first["choiceQuestion"]["options"] == [{"value": "x²"}, {"value": "x³"}]
    assert first["grading"]["correctAnswers"]["answers"] == [{"value": "x³"}]
    assert "correctAnswers" not in duplicate.get("grading", {})
    assert negative["grading"]["correctAnswers"]["answers"] == [{"value": "−x²"}]


def test_editor_keeps_source_while_grader_qa_and_games_see_maths():
    from src.lms_agents.crews.assignment_crew import printed_view, secondary_visual_guidance
    from src.lms_agents.tools.answer_rules import grading_key, score_answer
    from src.lms_agents.tools.class_games import plain
    from src.lms_agents.tools.sheet_editor import editor_view, apply_edit

    q = {"question_number": 1, "question_text": r"Evaluate \(x^2\).", "answer": r"\(\frac{2}{3}\)"}
    row = {"status": "complete", "content_json": {"title": "Fractions", "questions": [q]}}
    item, = grading_key(row)
    assert item["correct_answer"] == "2/3" and item["question"]["question_text"] == "Evaluate x²."
    assert score_answer(item["question"], item, "2/3")["share"] == 1
    assert printed_view(row["content_json"], {})["questions"][0]["key_answer"] == "2/3"
    edit = editor_view(row)
    entry, = edit["questions"]
    assert entry["answer"] == q["answer"]
    entry["question_text"] = r"Evaluate \(x^3\)."
    content, rubric, _ = apply_edit(row, edit)
    assert content["questions"][0]["question_text"] == entry["question_text"]
    assert rubric["answer_key"][0]["correct_answer"] == q["answer"]
    assert plain(q["question_text"]) == "Evaluate x²."
    assert r"\frac" in secondary_visual_guidance("11", "Math")
    assert r"\ce" in secondary_visual_guidance("10", "Science")
    assert secondary_visual_guidance("3", "Math") == ""


def test_marked_guide_arithmetic_and_grading_respect_grouping():
    from src.lms_agents.tools.equation_check import holds, false_sentences
    from src.lms_agents.tools.answer_rules import grading_key, score_answer

    assert holds(r"\(\frac{1}{3}+\frac{1}{3}=\frac{2}{3}\)") is True
    assert false_sentences(r"Now: \(\frac{1}{3}+\frac{1}{3}=\frac{3}{4}\).")
    item, = grading_key({"questions": [{"question_number": 1, "question_text": "Simplify.", "answer": r"\(\frac{x+1}{y}\)"}]})
    assert score_answer(item["question"], item, "(x+1)/y")["share"] == 1
    assert score_answer(item["question"], item, "x+1/y")["share"] is None


def test_grouping_unsupported_markers_and_nontext_options_keep_their_meaning():
    from src.lms_agents.tools.answer_rules import grading_key, score_answer
    from src.lms_agents.tools.math_notation import plain_math, html_math

    assert plain_math(r"\(\frac{x+1}{x-1}^2\)") == "((x+1)/(x−1))²"
    assert plain_math(r"\({x+1}^2\)") == "(x+1)²"
    assert plain_math(r"\(e^{\frac{2}{x}}\)") == "e^(2/x)"
    assert plain_math(r"\(\int_a^b x\)") == r"\(\int_a^b x\)"
    assert "a&lt;b" in html_math(r"\(\text{a<b}\)")
    q = {"question_number": 1, "question_text": "Choose the picture.", "answer": r"\(\mathrm{Co}\)",
         "visual": {"type": "picture_choice", "options": [{"clock": {"hours": 2}}, {"shape": "oval"}]}}
    item, = grading_key({"questions": [q]})
    assert item["question"]["visual"] == q["visual"]
    assert score_answer(item["question"], item, "CO")["share"] is None
    assert score_answer(item["question"], item, "Co")["share"] == 1


def test_nested_division_and_factorials_never_drop_information():
    from src.lms_agents.tools.answer_rules import grading_key, score_answer
    from src.lms_agents.tools.math_notation import plain_math

    assert plain_math(r"\(a/\frac{b}{c}\)") == "a/(b/c)"
    assert plain_math(r"\(a\div\frac{b}{c}\)") == "a÷(b/c)"
    for answer in ("5!", "x!"):
        item, = grading_key({"questions": [{"question_number": 1, "question_text": "Write the expression.",
                                           "answer": r"\(" + answer + r"\)"}]})
        assert score_answer(item["question"], item, answer)["share"] == 1
        assert score_answer(item["question"], item, answer[:-1])["share"] is None
        assert score_answer(item["question"], item, answer + "!")["share"] is None


def test_symbolic_short_responses_on_forms_keep_their_points_for_teacher_review():
    from src.lms_agents.tools.google_exports import form_plan

    questions = [
        {"question_number": 1, "question_text": "Simplify.", "answer": r"\(x^2\)", "points": 4},
        {"question_number": 2, "question_text": "Evaluate.", "answer": r"\(\frac{1}{2}\)", "points": 2},
    ]
    plan = form_plan({"content_json": {"questions": questions}})
    symbolic, numeric = [i["questionItem"]["question"] for i in plan["items"][1:]]
    assert (plan["graded"], plan["manual"]) == (1, 1)
    assert symbolic["textQuestion"] == {"paragraph": False}
    assert symbolic["grading"] == {"pointValue": 4}
    assert numeric["grading"]["correctAnswers"] == {"answers": [{"value": "1/2"}]}


def test_unknown_marked_arithmetic_never_checks_a_fragment_and_bare_ions_have_charge():
    from src.lms_agents.tools.equation_check import false_sentences, holds
    from src.lms_agents.tools.math_notation import plain_math, has_math

    for expression in (r"\(120=5!\)", r"\(8=2^3\)", r"\(9=\sqrt{81}\)", r"\(1+\alpha=2\)"):
        assert holds(expression) is None
        assert false_sentences("Check " + expression + ".") == []
    assert false_sentences(r"\(120=5!\). Then \(4+4=7\).") == ["4+4=7"]
    assert plain_math(r"\(\ce{NH4+ + Cl- -> NH4Cl}\)") == "NH₄⁺ + Cl⁻ → NH₄Cl"
    assert not has_math(r"\(\ce{Fe3+}\)")  # Fe^{3+} resolves a single-element count/charge ambiguity

def test_chemical_count_attaches_to_the_whole_parenthesized_group():
    from xml.etree import ElementTree as ET
    from src.lms_agents.tools.math_notation import html_math, plain_math

    ns = {"m": "http://www.w3.org/1998/Math/MathML"}
    for formula, plain, expected_groups in (
        ("Ca(OH)2", "Ca(OH)₂", ["(OH)"]),
        ("K4(ON(SO3)2)2", "K₄(ON(SO₃)₂)₂", ["(ON(SO3)2)", "(SO3)"]),
    ):
        source = r"\(\ce{" + formula + r"}\)"
        math = ET.fromstring(html_math(source))
        bases = math.findall(".//m:msub/m:mrow", ns)
        assert ["".join(base.itertext()) for base in bases] == expected_groups
        for base in bases:
            assert base[0].tag == base[-1].tag == "{http://www.w3.org/1998/Math/MathML}mo"
            assert (base[0].text, base[-1].text) == ("(", ")")
        assert plain_math(source) == plain
