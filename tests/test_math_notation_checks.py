"""What a review of the math notation found: mixed numbers, geometry, statistics and
chemistry outside the vocabulary, backslashes JSON ate, LaTeX the page would print as
written, number keys that stopped being marked by rule, and spacing on the page."""
import copy
import json
import shutil
import subprocess

import pytest

from src.lms_agents.tools.math_notation import (
    COMMANDS, GREEK, MATH_FONTS, html_math, plain_math, unreadable_math,
)


def test_mixed_numbers_are_spelled_as_mixed_numbers():
    assert plain_math(r"\(2\frac{1}{2}\)") == "2 1/2"
    assert plain_math(r"\(-3\frac{3}{4}\) cups") == "−3 3/4 cups"
    # A fraction beside a letter is still a factor.
    assert plain_math(r"\(2\frac{x}{y}\)") == "2(x/y)"
    assert plain_math(r"\(2\frac{1}{2}x\)") == "2(1/2)x"


def test_geometry_statistics_and_chemistry_typeset():
    cases = {
        r"\(m\angle A = 45^\circ\)": "m∠A=45°",
        r"\(\triangle ABC \cong \triangle DEF\)": "△ABC≅△DEF",
        r"\(\overline{AB} \parallel \overline{CD}\)": "A̅B̅∥C̅D̅",
        r"\(\bar{x} = 12.5\)": "x̄=12.5",
        r"\(\sqrt[3]{27} = 3\)": "∛(27)=3",
        r"\(f'(x) = 2x\)": "f'(x)=2x",
        r"\(\ce{2H2(g) + O2(g) -> 2H2O(l)}\)": "2H₂(g) + O₂(g) → 2H₂O(l)",
        r"\(\ce{NaCl(aq)}\)": "NaCl(aq)",
        r"\(\ce{Cu^2+ + 2e- -> Cu}\)": "Cu²⁺ + 2e⁻ → Cu",
        r"\(50\%\) of \(\$40\)": "50% of $40",
    }
    for source, plain in cases.items():
        assert plain_math(source) == plain, source
        assert unreadable_math(source) == [], source
    html = html_math(r"\(\sqrt[3]{x}\), \(\bar{x}\) and \(\overline{AB}\)")
    assert "<mroot>" in html and '<mover accent="true">' in html
    assert '<mrow style="border-top:' in html               # no overline character stretches across AB


def test_left_and_right_make_one_group():
    assert plain_math(r"\(\left(\frac{1}{2}\right)^2\)") == "(1/2)²"
    assert plain_math(r"\(2\left|x - 3\right|\)") == "2|x−3|"
    html = html_math(r"\(\left(\frac{1}{2}\right)^2\)")
    assert html.index("<msup><mrow><mo") < html.index("<mfrac>")   # the square belongs to the whole group
    # \right alone, or \left with no \right, prints as written and is caught.
    for broken in (r"\(x\right)\)", r"\(\left(x\)"):
        assert unreadable_math(broken) == [broken]
    assert plain_math(r"\(a \rightarrow b\)") == "a→b"


def test_backslashes_json_ate_are_given_back():
    # The writer escaped \( and \) but not the commands: JSON reads \f, \t, \n, \b and \r as control characters.
    text = json.loads(r'{"q": "Simplify \\(\frac{x+1}{x-1}\\). Is \\(3 \times 4 \neq 11\\)? \\(\bar{x}\\), \\(\theta \to 0\\)"}')["q"]
    assert "\x0c" in text and "\x08" in text
    assert plain_math(text) == "Simplify (x+1)/(x−1). Is 3×4≠11? x̄, θ→0"
    assert unreadable_math(text) == []
    # A line break that spells no command stays a line break.
    assert plain_math("\\(x +\ny\\)") == "x+y"


def test_a_reply_with_unescaped_latex_still_reads():
    from src.lms_agents.crews.assignment_crew import _extract_json
    reply = r'Here it is: {"questions": [{"question_text": "Simplify \(\sqrt{x^2}\) and \(\frac{1}{2}\)", "answer": "\(|x|\)"}]}'
    data = _extract_json(reply)
    question = data["questions"][0]
    assert plain_math(question["question_text"]) == "Simplify √(x²) and 1/2"
    assert plain_math(question["answer"]) == "|x|"
    assert _extract_json('{"q": "a" "b"}') is None


def test_math_the_page_would_print_as_written_is_found():
    assert unreadable_math(r"Is \(x \in A\)?") == [r"\(x \in A\)"]
    assert unreadable_math(r"Bare \frac{1}{2} beside \(\sqrt{4}\)") == [r"\frac"]
    assert unreadable_math(r"Open \( with no end") == [r"\("]
    assert unreadable_math("TeX $x^2$ prints") == ["$x^2$"]
    assert unreadable_math("Bare \x0crac{1}{2}") == [r"\frac"]
    for fine in ("Costs $5 and $6.", "Line one\nline two\tan apple", r"\(\frac{1}{2}\)", "", None):
        assert unreadable_math(fine) == []


def test_the_checker_sends_back_a_sheet_that_would_print_raw_latex():
    from src.lms_agents.crews import assignment_crew as crew
    content = {"title": "Vectors", "instructions": "Show your work.",
               "questions": [{"question_number": 1, "question_text": r"Find \(\overline{AB}\).", "answer": "5"},
                             {"question_number": 2, "question_text": r"Draw \(\overrightarrow{AB}\).", "answer": "a ray"},
                             {"question_number": 3, "question_text": "Add the vectors.", "answer": "6"}]}
    rubric = {"answer_key": [{"question_number": 3, "correct_answer": r"\(\vec{u} + \mathbf{v}\)"}]}
    assert crew._detect_unreadable_math(content, rubric) == [
        r"Question 2: \(\overrightarrow{AB}\)", r"Question 3: \(\vec{u} + \mathbf{v}\)"]
    assert "unreadable_math" in crew.QA_FIXED_CHECKS
    # The judge still reads the plain spelling.
    assert crew.printed_view(content, rubric)["questions"][0]["question_text"] == "Find A̅B̅."
    # The writer is told every command that typesets.
    guide = crew.math_writing_guidance("9", "Math")
    assert all("\\" + name in guide for name in COMMANDS - GREEK)


def test_a_refine_that_writes_raw_latex_is_refused():
    from src.lms_agents.tools import assignment_refiner as refiner
    old = {"title": "Angles", "questions": [
        {"question_number": n, "question_text": text, "answer": answer, "difficulty": "easy",
         "standard_code": "4.MD.C.6", "explanation": "because"}
        for n, text, answer in [(1, "Name the angle.", "ABC"), (2, "Measure the angle.", "45")]]}
    intent = refiner.parse_intent("change question 2", "worksheet", 2)
    new = copy.deepcopy(old)
    new["questions"][1]["question_text"] = r"Measure \(\measuredangle ABC\)."
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert any("question 2 would print raw LaTeX" in e for e in errors)
    new["questions"][1]["question_text"] = r"Measure \(\angle ABC\)."
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert errors == []


def test_number_keys_written_with_math_are_marked_by_rule():
    from src.lms_agents.tools.answer_rules import grading_key, score_answer

    def mark(key, said):
        item = grading_key({"questions": [{"question_number": 1, "question_text": "How much?"}],
                            "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": key}]}})[0]
        return item, score_answer(item["question"], item, said)

    for key, said, share in [(r"x = \(\frac{3}{4}\)", "3/4", 1.0), (r"x = \(\frac{3}{4}\)", "1/2", 0.0),
                             (r"\(2\frac{1}{2}\)", "5/2", 1.0), (r"\(2\frac{1}{2}\)", "2 1/2", 1.0),
                             (r"\(\frac{3}{4}\) cup", "0.75 cup", 1.0), (r"\(45^\circ\)", "45°", 1.0)]:
        item, result = mark(key, said)
        assert not item.get("symbolic_answer") and result["share"] == share, (key, said, result)
    # An expression the number rules would misread still waits for an exact match or the judge.
    item, result = mark(r"\(5!\)", "5")
    assert item["symbolic_answer"] and result["share"] is None


def test_typeset_math_names_a_font_with_math_metrics():
    assert f"font-family:{MATH_FONTS}" in html_math(r"\(\ce{H2SO4}\)")
    assert MATH_FONTS.startswith("'TeX Gyre Termes Math'")


def _laid_out(html: str, script: str):
    fonts = subprocess.run(["fc-list"], capture_output=True, text=True).stdout if shutil.which("fc-list") else ""
    if "TeX Gyre Termes Math" not in fonts:
        pytest.skip("the API image installs fonts-texgyre-math; this machine does not have it")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page()
        page.set_content("<body style='font:16pt Liberation Serif'>" + html + "</body>")
        found = page.evaluate(script)
        browser.close()
    return found


def test_a_chemical_formula_has_no_gap_after_a_subscript():
    gaps = _laid_out(html_math(r"\(\ce{H2SO4 + 2H2O}\)"), """() => [...document.querySelectorAll('msub')].map(e => {
        const [base, script] = e.children;
        const w = el => el.getBoundingClientRect().width;
        return w(e) - w(base) - w(script);
    })""")
    # Without a math font Chromium leaves about 0.2em (4px here) after each subscript: "H₂ SO₄".
    assert len(gaps) == 3 and max(gaps) < 1.5, gaps


def test_brackets_keep_their_size_and_place():
    # A math font lets Chromium stretch a bracket to its row: "Ca ( OH )₂" and a lowered ")" in (x+1)².
    html = html_math(r"\(\ce{Ca(OH)2}\) \((x+1)^2\)")
    assert "<mo>(</mo>" not in html and html.count('<mo stretchy="false" lspace="0" rspace="0">') == 4
    boxes = _laid_out(html, """() => [...document.querySelectorAll('mo[stretchy=false]')].map(e => {
        const r = e.getBoundingClientRect();
        return [r.width, r.bottom];
    })""")
    letter = 16 * 96 / 72
    assert all(width < 0.45 * letter for width, _ in boxes), boxes
    assert abs(boxes[2][1] - boxes[3][1]) < 1, boxes          # the two brackets of (x+1) end on one line
    # \left and \right still grow around what they hold.
    assert '<mo lspace="0" rspace="0">(</mo>' in html_math(r"\(\left(\frac{1}{2}\right)\)")
