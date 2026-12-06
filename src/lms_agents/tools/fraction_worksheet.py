"""Printable fraction notation and worked examples for practice worksheets."""
from fractions import Fraction
from html import escape
from math import lcm
import re


_FRACTION = re.compile(r"(?<![\w/⁄])([-−]?\d{1,4})[ \t]*[/⁄][ \t]*(\d{1,4})(?![\w/⁄])")
_FRACTION_TOPIC = re.compile(r"\b(?:fractions?|denominators?|numerators?)\b", re.I)
_FRACTION_STANDARD = re.compile(r"(?:^|\.)NF\.", re.I)
LAYOUT_MARKER = '<meta name="lulia-worksheet-layout" content="fractions-v1">'
REFRESH_LOOK = "fraction_layout"


def uses_fraction_layout(content: dict) -> bool:
    if _FRACTION_TOPIC.search(f'{content.get("title", "")} {content.get("instructions", "")}'):
        return True
    return any(
        _FRACTION_STANDARD.search(str(question.get("standard_code") or ""))
        or len(_FRACTION.findall(str(question.get("question_text") or ""))) >= 2
        for question in content.get("questions") or [] if isinstance(question, dict)
    )


def can_refresh(row: dict) -> bool:
    content = row.get("content_json")
    files = row.get("file_paths") or {}
    html = files.get("student_html") if isinstance(files, dict) else ""
    return bool(
        row.get("status") == "complete" and row.get("output_template_id") == "worksheet"
        and isinstance(content, dict) and content.get("questions") and uses_fraction_layout(content)
        and LAYOUT_MARKER not in (html or "")
    )


def fraction_text(value) -> str:
    """Stack numeric fractions without treating slash-separated dates as math."""
    from src.lms_agents.tools.math_notation import math_runs
    text = str(value) if value is not None else ""
    return "".join(markup or _numeric_fractions(words) for words, markup in math_runs(text))


def _numeric_fractions(text):
    parts = []
    end = 0
    for match in _FRACTION.finditer(text):
        parts.append(escape(text[end:match.start()]))
        top, bottom = match.groups()
        spoken_top = "minus " + top[1:] if top.startswith(("-", "−")) else top
        shown_top = top.replace("-", "−")
        parts.append(
            f'<span class="math-fraction" role="math" aria-label="{spoken_top} over {bottom}">'
            f'<span aria-hidden="true">{shown_top}</span><span aria-hidden="true">{bottom}</span></span>'
        )
        end = match.end()
    parts.append(escape(text[end:]))
    return "".join(parts)


def _addition_or_subtraction_example(content: dict, used: list[set[tuple[str, str]]]) -> dict | None:
    topic = f'{content.get("title", "")} {content.get("instructions", "")}'
    subtract = bool(re.search(r"\b(?:subtract\w*|difference)\b", topic, re.I))
    if not subtract and not re.search(r"\b(?:add\w*|sum)\b", topic, re.I):
        return None
    same_denominator = bool(re.search(r"\b(?:like|same) denominators?\b", topic, re.I))
    if same_denominator:
        samples = [((3, 8), (1, 8)), ((4, 9), (1, 9)), ((3, 10), (1, 10)), ((5, 12), (2, 12))]
    else:
        samples = [((1, 3), (1, 4)), ((2, 5), (1, 3)), ((3, 8), (1, 6)), ((5, 9), (2, 7))]
    for left, right in samples:
        terms = {tuple(map(str, left)), tuple(map(str, right))}
        if any(terms <= question for question in used):
            continue
        a, b = left
        c, d = right
        symbol = "−" if subtract else "+"
        operation = "Subtract" if subtract else "Add"
        common = lcm(b, d)
        left_top, right_top = a * (common // b), c * (common // d)
        answer_top = left_top - right_top if subtract else left_top + right_top
        answer = str(Fraction(answer_top, common))
        steps = [f"Both fractions already have a denominator of {common}."] if same_denominator else [
            f"Find a common denominator. The least common multiple of {b} and {d} is {common}.",
            f"Rename the fractions: {a}/{b} = {left_top}/{common} and {c}/{d} = {right_top}/{common}.",
        ]
        steps.append(f"{operation} the numerators and keep the denominator: {left_top}/{common} {symbol} "
                     f"{right_top}/{common} = {answer_top}/{common}.")
        if answer != f"{answer_top}/{common}":
            steps.append(f"Simplify {answer_top}/{common} to {answer}.")
        return {"problem": f"{a}/{b} {symbol} {c}/{d}", "steps": steps, "answer": answer}
    return None


def example_html(content: dict) -> str:
    used = [set(_FRACTION.findall(str(question.get("question_text") or "")))
            for question in content.get("questions") or [] if isinstance(question, dict)]
    scaffolds = content.get("scaffolds") or {}
    example = scaffolds.get("worked_example") if isinstance(scaffolds, dict) else None
    terms = set(_FRACTION.findall(str(example.get("problem") or ""))) if isinstance(example, dict) else set()
    if (not terms or any(terms <= question for question in used)
            or not isinstance(example.get("steps"), list) or not example["steps"] or not example.get("answer")):
        example = _addition_or_subtraction_example(content, used)
    if not example:
        return ""
    steps = "".join(f"<li>{fraction_text(step)}</li>" for step in example["steps"] if step)
    return (
        '<section class="fraction-example"><h2>Worked example</h2>'
        f'<div class="fraction-example-problem">{fraction_text(example["problem"])}</div>'
        f'<ol>{steps}</ol><div class="fraction-example-answer"><strong>Answer</strong> '
        f'{fraction_text(example["answer"])}</div></section>'
    )


WORK_SPACE = '<div class="fraction-work"><div>Show your work</div><div class="fraction-answer">Answer <span></span></div></div>'
CSS = """<style>
.fraction-sheet .math-fraction { display:inline-flex; flex-direction:column; align-items:stretch; text-align:center;
  vertical-align:middle; line-height:1; font-size:.88em; font-variant-numeric:tabular-nums; white-space:nowrap;
  margin:0 .10em; }
.fraction-sheet .math-fraction > span { padding:.10em .13em; }
.fraction-sheet .math-fraction > span:first-child { border-bottom:1.25px solid currentColor; }
.fraction-sheet .fraction-example { border:1px solid var(--t-border); border-left:3px solid var(--t-primary);
  padding:7px 13px; border-radius:5px; margin:0 var(--pad-x) 9px; break-inside:avoid; }
.fraction-example h2 { margin:0 0 5px; font-size:14px; color:var(--t-text); }
.fraction-example-problem { font-size:19px; font-weight:700; }
.fraction-example ol { margin:5px 0; padding-left:22px; }
.fraction-example ol li + li { margin-top:2px; }
.fraction-example-answer { font-size:15px; }
.fraction-example-answer strong { font-size:12px; margin-right:5px; }
.fraction-sheet .question { break-inside:avoid; }
body .page.sheet.fraction-sheet .q-row > .question { margin-bottom:0; padding:7px 0 5px; }
.sheet.fraction-sheet .footer { margin-top:9px; }
.fraction-sheet .fraction-work { box-sizing:border-box; min-height:.93in; display:flex; flex-direction:column;
  justify-content:space-between; border:1px solid var(--t-border); border-radius:4px;
  margin:7px 0 0 32px; padding:5px 7px; font-size:10px; color:var(--t-text); }
.fraction-sheet .q-row .fraction-work { margin-left:0; }
.fraction-answer { display:flex; align-items:end; gap:7px; }
.fraction-answer span { display:block; flex:1; border-bottom:1px solid var(--t-text); height:1em; }
.worksheet-artwork { display:block; width:1.65in; max-width:100%; object-fit:contain;
  margin:8px 0 0 32px; filter:grayscale(1); }
</style>"""
