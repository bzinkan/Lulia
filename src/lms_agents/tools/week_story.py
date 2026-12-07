"""One story for a science week (Phase 176).

A hand-built week reads as one story: Monday is Observe ("Where does one cell end?"), Tuesday is Compare, Wednesday
is Test & revise, and every material of a day carries that day's question as its title. Here the planner writes a
step and a question for each day of a science week in the call it already makes (no model call of its own), and code:

- holds the step to a short list (`STEPS`) and checks the question (`question`): a real question in a student's words,
  short, with no standard code and no student token (decision 10); a test day's step is always "Show what you know";
- puts the day's story on its worksheet, exit ticket, quiz, student slides and teacher guide (`TAKES`; a warm-up
  reviews the lesson before, decision 60, and keeps its own title), where the question becomes the title and a small
  line over it says the day and the step ("Tuesday · Compare");
- tells the writer what the step asks students to do. The story says how a day goes, never what it is about: the Topic
  still bounds every sheet (decision 29), and a question that would take a sheet past its Topic is the writer's to
  keep inside it.

The story lives on the plan's days (`story`) and on a material's content (`day_story`), so a re-print, a change by
message, an accommodation copy and a new look keep it.
"""
from __future__ import annotations

import re
from typing import Any, Optional

FIELD = "day_story"          # on a work order and on a material's content
DAY_FIELD = "story"          # on a plan's day

# The steps a week moves through, in order, and what students do in each (for the planner and the writer).
STEPS: dict[str, str] = {
    "Wonder": "notice something puzzling and say what they want to find out",
    "Observe": "look closely and describe what they can see, before explaining it",
    "Compare": "find what is alike and what is different between two things",
    "Explain": "use what they saw as evidence to say how or why",
    "Test & revise": "check an idea against new evidence and fix the idea where it does not fit",
    "Apply": "use what they learned on a new case",
    "Review": "pull the lessons together before a test",
    "Show what you know": "answer on their own, with no new teaching",
}
TEST_STEP = "Show what you know"
_ALIASES = {
    "engage": "Wonder", "wonder": "Wonder", "question": "Wonder", "ask": "Wonder",
    "explore": "Observe", "observe": "Observe", "investigate": "Observe", "look closely": "Observe",
    "compare": "Compare", "contrast": "Compare", "compare and contrast": "Compare",
    "explain": "Explain", "explanation": "Explain",
    "test & revise": "Test & revise", "test and revise": "Test & revise", "test & refine": "Test & revise",
    "revise": "Test & revise", "test an idea": "Test & revise",
    "apply": "Apply", "elaborate": "Apply", "extend": "Apply",
    "review": "Review",
    "show what you know": TEST_STEP, "evaluate": TEST_STEP, "assess": TEST_STEP, "assessment": TEST_STEP,
}
# The materials of a day that carry its story. A warm-up reviews the lesson before (decision 60).
TAKES = frozenset({"worksheet", "exit_ticket", "quiz_test", "teacher_guide"})
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}
MAX_WORDS = 14
MAX_CHARS = 110
_CODE = re.compile(r"\b(?=[A-Z0-9.\-]*[A-Z])[A-Z0-9]{1,6}(?:[.\-][A-Z0-9]{1,6}){1,4}\b")
_TOKEN = re.compile(r"\b(?:STUDENT|PERSON)_\d+\b")
_STRIP = "\"'“”‘’`*_ "


def applies(subject: Any) -> bool:
    """Whether a week of this subject gets a story: science, as for the week's figures."""
    from src.lms_agents.tools import week_figures
    return week_figures.applies(subject)


def takes(template_id: Any) -> bool:
    return str(template_id or "") in TAKES


def day_key(value: Any) -> str:
    return str(value or "").strip().lower()[:3]


# ---------------------------------------------------------------------------
# Cleaning what the planner wrote
# ---------------------------------------------------------------------------
def step(raw: Any) -> str:
    """One of `STEPS`, or "" for anything else."""
    text = " ".join(str(raw or "").replace("&amp;", "&").split()).strip(_STRIP).rstrip(".:").lower()
    if not text:
        return ""
    for name in STEPS:
        if text == name.lower():
            return name
    return _ALIASES.get(text, "")


def question(raw: Any) -> str:
    """The day's question as a student reads it, or "" when it is not one Lulia should print."""
    text = " ".join(str(raw or "").split()).strip(_STRIP)
    text = re.sub(r"[<>{}\[\]\\]", "", text).strip()
    if not text or _TOKEN.search(text) or _CODE.search(text):
        return ""
    text = text.rstrip(".!:;,").strip()
    if not text.endswith("?"):
        text += "?"
    words = text.split()
    if text.count("?") != 1 or not 3 <= len(words) <= MAX_WORDS or len(text) > MAX_CHARS:
        return ""
    return text[0].upper() + text[1:]


def _test_day(day: dict) -> bool:
    paced = day.get("pacing_lesson") if isinstance(day.get("pacing_lesson"), dict) else {}
    if paced.get("kind") == "assessment":
        return True
    for order in day.get("work_orders") or []:
        if isinstance(order, dict) and "quiz_test" in (order.get("output_template_id"), order.get("variant")):
            return True
    return False


def clean(raw_step: Any, raw_question: Any, *, test_day: bool = False) -> Optional[dict]:
    """{step, question}, or None when there is no question to print. A test day is always "Show what you know"."""
    asked = question(raw_question)
    if not asked:
        return None
    return {"step": TEST_STEP if test_day else step(raw_step), "question": asked}


def _raw_of(day: dict) -> tuple[Any, Any]:
    raw = day.get(DAY_FIELD)
    if isinstance(raw, dict):
        return raw.get("step"), raw.get("question")
    return day.get("step"), day.get("question")


def settle(days: Any, subject: Any) -> Any:
    """Each day's story cleaned by code: kept as `story` {step, question}, else none. Other subjects get none.
    The planner's loose `step` and `question` keys never stay on a day."""
    if not isinstance(days, list):
        return days
    science = applies(subject)
    out = []
    for day in days:
        if not isinstance(day, dict):
            out.append(day)
            continue
        raw_step, raw_question = _raw_of(day)
        day = {k: v for k, v in day.items() if k not in (DAY_FIELD, "step", "question")}
        story = clean(raw_step, raw_question, test_day=_test_day(day)) if science else None
        if story:
            day[DAY_FIELD] = story
        out.append(day)
    return out


def revised(new_day: dict, raw: dict, original: dict) -> dict:
    """A day changed by message: a new question the model gave wins; a day whose lesson changed without one loses
    its old question (it was about the old lesson); a day whose lesson stayed keeps its story."""
    day = {k: v for k, v in new_day.items() if k not in ("step", "question")}
    if not isinstance(original.get(DAY_FIELD), dict) and not (raw.get("question") or isinstance(raw.get(DAY_FIELD), dict)):
        return day
    raw_step, raw_question = _raw_of(raw)
    old = original.get(DAY_FIELD) if isinstance(original.get(DAY_FIELD), dict) else {}
    fresh = clean(raw_step or old.get("step"), raw_question, test_day=_test_day(day)) if raw_question else None
    if fresh:
        day[DAY_FIELD] = fresh
    elif old and str(day.get("topic") or "") == str(original.get("topic") or "") \
            and str(day.get("title") or "") == str(original.get("title") or ""):
        day[DAY_FIELD] = dict(old)
    else:
        day.pop(DAY_FIELD, None)
    return day


def of_day(day: Any) -> Optional[dict]:
    story = day.get(DAY_FIELD) if isinstance(day, dict) else None
    if isinstance(story, dict) and question(story.get("question")):
        return {"step": step(story.get("step")), "question": question(story.get("question"))}
    return None


def for_day(day: Any) -> Optional[dict]:
    """The story a day's materials carry, with the day it is for."""
    story = of_day(day)
    return {**story, "day": day_key(day.get("day"))} if story else None


# ---------------------------------------------------------------------------
# On a material
# ---------------------------------------------------------------------------
def _usable(story: Any) -> Optional[dict]:
    if not isinstance(story, dict) or not question(story.get("question")):
        return None
    out = {"step": step(story.get("step")), "question": question(story.get("question"))}
    if day_key(story.get("day")) in DAY_NAMES:
        out["day"] = day_key(story.get("day"))
    return out


def of_content(content: Any) -> Optional[dict]:
    return _usable(content.get(FIELD)) if isinstance(content, dict) else None


def attach(content: Any, work_order: Optional[dict]) -> Any:
    """The content with its work order's story on it, and the day's question as its title (code's, never the
    writer's). Unchanged without one."""
    story = _usable((work_order or {}).get(FIELD))
    if isinstance(content, dict) and story:
        content[FIELD] = story
        content["title"] = story["question"]
    return content


def carry(original: Any, revised_content: Any) -> Any:
    """A changed material keeps the story it had, and the question as its title unless the teacher retitled it."""
    if not isinstance(revised_content, dict):
        return revised_content
    story = of_content(original)
    if not story:
        revised_content.pop(FIELD, None)
        return revised_content
    revised_content[FIELD] = story
    if str((original or {}).get("title") or "") == story["question"]:
        revised_content["title"] = story["question"]
    return revised_content


def step_line(story: Any) -> str:
    """The small line over the title: "Tuesday · Compare", "Compare", or ""."""
    story = _usable(story)
    if not story:
        return ""
    return " · ".join(part for part in (DAY_NAMES.get(story.get("day") or "", ""), story["step"]) if part)


# ---------------------------------------------------------------------------
# What models are told
# ---------------------------------------------------------------------------
def prompt_section(subject: Any) -> str:
    """The planner's lines about the week's story, or "" for a week that has none."""
    if not applies(subject):
        return ""
    steps = "\n".join(f"  - {name}: students {what}" for name, what in STEPS.items())
    return f"""
THE WEEK'S STORY: this science week reads as one story. Beside each day's title, give it a "step" and a "question":
  "step": "Observe", "question": "Where does one cell end?"
- "step" is one of these, written exactly:
{steps}
- The steps move forward through each lesson: a lesson over several days goes, for example, Observe, then Compare, then
  Test & revise; a new lesson may start again at Wonder or Observe. A test or quiz day is "{TEST_STEP}", and a review
  day before it is "Review". The day's procedures do what its step says.
- "question" is the one question the day's lesson answers, in a student's own words, at most 12 words, ending with "?",
  about that day's own topic. It becomes the title of the day's sheets, so it names no standard code, no student and
  no answer. Each day's question is different, and each grows from the day before.
"""


def writer_block(work_order: Optional[dict]) -> str:
    """The Content Agent's lines about the day's story, or ""."""
    story = _usable((work_order or {}).get(FIELD))
    if not story:
        return ""
    when = step_line(story)
    doing = STEPS.get(story["step"], "")
    step_text = (f" It is {when}: the {story['step']} step of this week's story, where students {doing}."
                 if story["step"] else "")
    return f"""
TODAY'S QUESTION: "{story['question']}"{step_text}
Code prints this question as the sheet's title, so any title you write is replaced. Build the questions so that a
student who works through them can answer today's question in their own words by the end{', and so that they do what the step asks' if story['step'] else ''}.
The question is about the Topic above and never widens it: when the two differ, the Topic decides.
"""


def refine_block(content: Any) -> str:
    """What a change by message is told about the title it cannot change, or ""."""
    story = of_content(content)
    if not story:
        return ""
    return (f"TODAY'S QUESTION (the sheet's title, set by code for this day of the week's story): \"{story['question']}\". "
            "Keep it as the title.")


def guide_block(work_order: Optional[dict]) -> str:
    """The teacher guide writer's lines about the day's question, or ""."""
    story = _usable((work_order or {}).get(FIELD))
    if not story:
        return ""
    when = f" ({step_line(story)})" if step_line(story) else ""
    doing = f" In this step students {STEPS[story['step']]}." if story["step"] in STEPS else ""
    return (f"\n\nTODAY'S QUESTION{when}: \"{story['question']}\". It is the title of the class's sheets today.{doing} "
            "Pose it as direct instruction opens, and come back to it at the end, when students answer it in their "
            "own words.")


def same_question(text: Any, asked: Any) -> bool:
    """Whether some words already ask the day's question (a guide's opening often does)."""
    def plain(value: Any) -> str:
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(value or "").lower()).split())
    return bool(plain(asked)) and plain(asked) in plain(text)


def judge_view(content: Any) -> Optional[dict]:
    story = of_content(content)
    return {"step": story["step"], "question": story["question"]} if story else None
