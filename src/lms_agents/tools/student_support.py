"""Teacher-selected introductory material for a student task."""
import re
from typing import Literal

StudentSupport = Literal["questions_only", "tutorial", "reading"]

MAX_INTRO_CHARS = 450
_TITLES = {"tutorial": "Tutorial", "reading": "Reading"}
# Other fields can be part of a task: a CER writing frame, an organizer to complete,
# a word bank supplying answer choices, or a document to interpret.
OPTIONAL_SCAFFOLDS = ("worked_example", "worked_examples", "vocabulary_box", "self_check_prompt")


def needs_intro(order: dict) -> bool:
    return order.get("student_support") in _TITLES and order.get("delivery") != "student_slides"


def valid_intro(text) -> bool:
    return isinstance(text, str) and 0 < len(text.strip()) <= MAX_INTRO_CHARS


def intro(content: dict) -> tuple[str, str] | None:
    title = _TITLES.get(content.get("student_support"))
    text = content.get("student_intro")
    if title and isinstance(text, str) and text.strip():
        return title, text.strip()
    return None


def writer_block(order: dict) -> str:
    mode = order.get("student_support")
    if not mode:
        return ""
    rule = (
        "\nTEACHER'S CHOICE FOR STUDENT PRACTICE: Keep directions brief. Keep all task inputs "
        "(word problems, sources to analyze, question diagrams, choices and data). Only put a passage "
        "in `passage` when students must use it to answer a question. Omit additional teaching in "
        "directions, question stems and scaffold boxes, even if a template ordinarily includes it. "
        "Keep worked solutions for the answer key."
    )
    if not needs_intro(order):
        return rule + " Write only the tasks and their necessary inputs. Omit student_intro."
    rule += f" Keep student_intro within {MAX_INTRO_CHARS} characters."
    if mode == "tutorial":
        return rule + (" In a top-level string `student_intro`, give one short worked example or step-by-step "
                       "how-to using a parallel problem. Use different details from the practice questions.")
    return rule + (" In a top-level string `student_intro`, give one short grade-appropriate paragraph of "
                   "background reading. Keep it distinct from any source the questions ask students to analyze.")


def apply(content: dict, order: dict) -> None:
    """Honor the teacher's choice before checking, saving and rendering the writer's structured content."""
    mode = order.get("student_support")
    if not mode:
        content.pop("student_support", None)
        content.pop("student_intro", None)
        return
    content["student_support"] = mode
    if not needs_intro(order):
        content.pop("student_intro", None)
    elif not valid_intro(content.get("student_intro")):
        raise ValueError(f"The requested student introduction needs 1 to {MAX_INTRO_CHARS} characters.")
    omit_extra_scaffolds(content)


def omit_extra_scaffolds(content: dict) -> None:
    scaffolds = content.get("scaffolds")
    if isinstance(scaffolds, dict):
        kept = {key: value for key, value in scaffolds.items() if key not in OPTIONAL_SCAFFOLDS}
        organizer = kept.get("graphic_organizer")
        if isinstance(organizer, dict) and not _organizer_is_task(organizer, content):
            kept.pop("graphic_organizer")
        content["scaffolds"] = kept


def _organizer_is_task(organizer: dict, content: dict) -> bool:
    # A strategy card is optional instruction. Keep an organizer that students complete or use as evidence.
    steps = organizer.get("steps") or []
    if any(re.search(r"\?|^\s*(?:write|list|record|draw|sketch|fill|complete|label|name|identify)\b", str(step), re.I)
           for step in steps):
        return True
    return any(re.search(r"\b(?:organizer|chart|table|diagram|map)\b", str(q.get("question_text") or ""), re.I)
               for q in content.get("questions") or [] if isinstance(q, dict))
