"""What a review of the math notation found: mixed numbers, geometry, statistics and
chemistry outside the vocabulary, backslashes JSON ate, LaTeX the page would print as
written, number keys that stopped being marked by rule, and spacing on the page."""
import copy
import json
import shutil
import subprocess

import pytest

from src.lms_agents.tools.math_notation import (
    COMMANDS, GREEK, MATH_FONTS, html_math, plain_math, restore_backslashes, unreadable_math,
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


def test_lost_backslashes_come_back_before_whitespace_is_squeezed():
    # A form feed and a tab are whitespace: squeezed first, "\frac" would be " rac" and "\times" " imes".
    text = json.loads(r'{"q": "Write \\(\frac{1}{2} \times 4\\) and \\(x \neq 3\\), not \frac{1}{2}.\nThen\tstop."}')["q"]
    assert restore_backslashes(text) == "Write \\(\\frac{1}{2} \\times 4\\) and \\(x \\neq 3\\), not \\frac{1}{2}.\nThen\tstop."
    assert restore_backslashes("Plain words") == "Plain words" and restore_backslashes(None) is None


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


def test_repeated_currency_response_lines_are_prose_on_paper_and_in_the_checker():
    from src.lms_agents.crews import assignment_crew as crew

    steps = ["1. First row: $___ / ___ markers = $___ per marker.",
             "2. Second row: $___ / ___ markers = $___ per marker."]
    content = {"scaffolds": {"graphic_organizer": {"steps": steps}}}
    assert crew._detect_unreadable_math(content, None, "worksheet") == []
    for text in [*steps, "$1.60 / ___ pencils = $____, then $2.10 / ___ pencils = $____.",
                 "Pay $ ___, save $ .25, spend $____.", "$____.__ − $.50 = $____.__"]:
        assert unreadable_math(text) == []
        assert html_math(text) == plain_math(text) == text
    steps.append(r"Use $x_i$ per marker.")
    assert any("$x_i$" in issue for issue in crew._detect_unreadable_math(content, None, "worksheet"))


def test_currency_blanks_never_mask_math_errors_in_the_same_sentence():
    for text, marker in [
        ("$___ then $2^3$", "$2^3$"),
        ("$___ / ___ = $___ and $x_2$", "$x_2$"),
        ("$5 ___ x_1 = $2", "$5 ___ x_1 = $"),
        ("$5 ___ x__2 = $2", "$5 ___ x__2 = $"),
        ("$5 ___ {x} = $2", "$5 ___ {x} = $"),
        ("$___$", "$___$"),
        ("$___ / _ = $___", "$___ / _ = $"),
        (r"$___ / \frac{1}{2} = $___", r"\frac"),
        (r"$___ and $___ with \(x \in A\)", r"\(x \in A\)"),
        (r"$___ and $___ with \(x", r"\("),
    ]:
        assert marker in unreadable_math(text), text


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


# ---------------------------------------------------------------------------
# Word's own PDF, slides and teacher guides
# ---------------------------------------------------------------------------
def test_a_word_file_with_equation_pictures_turns_kerning_on(monkeypatch):
    # Without kerning, Word's own Save as PDF drew each line's words wider than Word laid them out while the
    # picture stayed put: "ion," ran 4.4pt under SO₄²⁻ and a gap opened after it. Measured in Word, 2026-12-06.
    from io import BytesIO

    from docx import Document
    from docx.oxml.ns import qn
    from PIL import Image

    from src.lms_agents.tools import math_docx, visual_images

    png = BytesIO()
    Image.new("RGBA", (40, 20)).save(png, "PNG")
    monkeypatch.setattr(math_docx, "draw", lambda htmls, **kw: [visual_images.Picture(png.getvalue(), 0.5, 0.25) for _ in htmls])

    def kerning(doc):
        properties = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
        return [(child.tag.split("}")[1], child.get(qn("w:val"))) for child in properties if child.tag.endswith(("}kern", "}sz"))]

    doc = Document()
    doc.add_paragraph().add_run(r"The sulfate ion, \(\ce{SO4^2-}\), has a charge.")
    math_docx.add_word_equations(doc)
    math_docx.kern_text(doc)                              # once is enough, and it stays before the size
    assert kerning(doc) == [("kern", "2"), ("sz", "22")]
    plain = Document()
    plain.add_paragraph().add_run(r"The sulfate ion, \(\ce{SO4^2-}\), has a charge.")
    math_docx.add_word_equations(plain, pictures=False)   # no picture in a line, nothing to line up
    assert kerning(plain) == [("sz", "22")]


def _vector_deck():
    from tests.test_create_slides import _topic_content
    content = _topic_content()
    deck = content["deck"]
    deck["title"] = r"Vectors \(\mathbf{v}\)"
    deck["teach"][0]["bullets"] = [r"\(\overrightarrow{AB}\) points from A to B", "Systems work together 1"]
    deck["worked_example"]["steps"] = ["Muscles pull on bones", r"Then \(\boldsymbol{u}\) moves"]
    content["questions"][1]["question_text"] = r"Is \(\mathbf{v}\) a vector?"
    deck["practice_notes"]["3"] = r"Accept \(\overrightarrow{CD}\)."
    return content


def test_slides_that_would_show_math_as_code_are_mended_or_listed():
    from src.lms_agents.tools import deck_check as dc
    from tests.test_create_slides import SCIENCE, _Judge, CLEAN

    content = _vector_deck()
    found = [f for f in dc.problems(content, SCIENCE) if f["kind"] == "unreadable_math"]
    assert [f["path"] for f in found] == [("title",), ("teach", 1), ("worked_example",), ("question", 2), ("question", 3)]
    assert all(f["sure"] and "would show as code" in f["what"] for f in found)
    mended, left = dc.without(content, found)
    assert mended["deck"]["teach"][0]["bullets"] == ["Systems work together 1"]
    assert mended["deck"]["worked_example"]["steps"] == ["Muscles pull on bones"]
    assert [q["question_text"] for q in mended["questions"]] == [content["questions"][0]["question_text"], content["questions"][2]["question_text"]]
    assert "2" not in mended["deck"]["practice_notes"]                       # question 3, now 2, kept without its note
    assert [f["path"] for f in left] == [("title",)] and dc.unreadable_parts(mended) == [(("title",), [r"\(\mathbf{v}\)"])]
    # The checker sends it back once; what the fix leaves is listed for the teacher.
    asked = []
    _, report = dc.checked(SCIENCE, content, lambda c, f: asked.append(f) or None, client=_Judge(CLEAN))
    assert any("would show as code" in f["what"] and f["fix"] for f in asked[0])
    assert any("would show as code" in line["what"] and line["slide"] == 1 for line in report["check_these"])
    # A sheet's own questions were checked with the sheet; its teacher's notes were not.
    sheet = [f["path"] for f in dc.problems(content, SCIENCE, own_questions=False) if f["kind"] == "unreadable_math"]
    assert ("question", 2) not in sheet and ("question", 3) in sheet


def test_a_change_that_writes_math_as_code_goes_back():
    from src.lms_agents.tools import deck_patch as dp
    from tests.test_create_slides import _topic_content

    content = _topic_content()
    slide = {"from": 1, "title": "Arrows", "bullets": [r"\(\overrightarrow{AB}\) is an arrow", "It has a size"], "notes": "n"}
    _, errors = dp.apply_patch(content, {"teach": [slide]}, own_questions=True)
    assert [e for e in errors if "would show" in e] == [
        r"teach slide 1 would show \(\overrightarrow{AB}\) as code, not as math: write it with only the commands that typeset, or in words"]
    _, errors = dp.apply_patch(content, {"teach": [{**slide, "bullets": [r"\(\vec{AB}\) is an arrow", "It has a size"]}]}, own_questions=True)
    assert errors == []
    # What the slides had before is not the change's to fix.
    old = _vector_deck()
    _, errors = dp.apply_patch(old, {"teach": [{"from": 2, "title": "Simpler", "bullets": ["Lungs take in air", "The heart pumps"],
                                                "notes": "Say it."}]}, own_questions=True)
    assert errors == []


def test_a_guide_with_math_the_page_cannot_typeset_is_mended():
    from src.lms_agents.tools import teacher_guide as tg
    from tests.test_teacher_guide import _raw

    raw = _raw(hook=r"What is \(\mathbf{v}\)?", stuck=[r"Draw \(\overrightarrow{AB}\).", "Count the parts aloud."],
               words=[{"word": "Vector", "meaning": r"\(\boldsymbol{v}\) has a size"}])
    raw["steps"][1]["say"] = r"Draw \(\overrightarrow{AB}\) on the bed."
    raw["steps"][2]["name"] = r"Name \(\mathbf{u}\)"
    raw["check"]["if_not"] = r"Show \(\overrightarrow{AB}\) again."
    guide = tg.clean(raw)
    found = [f for f in tg.problems(guide) if "would show as code" in f["what"]]
    assert {f["where"] for f in found} == {"hook", "stuck.1", "words.1", "steps.2.say", "steps.3.name", "check.if_not"}
    mended = tg.without(guide, found)
    assert not [f for f in tg.problems(mended) if "would show as code" in f["what"]]
    assert mended["hook"] == "" and mended["stuck"] == ["Count the parts aloud."] and mended["words"] == []
    assert mended["steps"][1]["say"] == "" and mended["steps"][1]["write"] and mended["steps"][2]["name"] == "Step 3"
    assert mended["check"]["if_not"] == "" and len(mended["steps"]) == 3


def test_a_guide_keeps_the_math_json_ate_and_its_board_notes_are_plain(alone):
    from src.lms_agents.tools import teacher_guide as tg
    from src.lms_agents.tools import teacher_guide_pages as pages
    from tests.test_teacher_guide import RAW, Model, _content, _raw, _work

    raw = _raw()
    raw["steps"][0]["say"] = "I plant \\(\x0crac{5}{8}\\) of the bed."      # the writer escaped \( but not \frac
    guide = tg.clean(raw)
    assert guide["steps"][0]["say"] == r"I plant \(\frac{5}{8}\) of the bed." and not tg.problems(guide)
    content = _content(steps=[guide["steps"][0], *RAW["steps"][1:]])
    assert "<mfrac>" in pages.render_guide(content, _work())
    notes = pages.board_slides(content)[1]["notes"]
    assert "Say: I plant 5/8 of the bed." in notes and "\\(" not in notes
    # Math the page cannot typeset goes back once, and a fix that keeps it is taken out.
    bad = _raw()
    bad["steps"][1]["say"] = r"Draw \(\overrightarrow{AB}\) on the bed."
    model = Model(bad, {"steps": RAW["steps"]})
    assert tg.write(_work(), client=model)["steps"][1]["say"] == RAW["steps"][1]["say"]
    assert "would show as code" in model.asked[1]
    kept = tg.write(_work(), client=Model(bad, {"steps": bad["steps"]}))
    assert kept["steps"][1]["say"] == "" and kept["steps"][1]["write"] == RAW["steps"][1]["write"]


from tests.test_teacher_guide import alone  # noqa: E402,F401 - fixture
