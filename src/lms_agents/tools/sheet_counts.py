"""How many questions a planned sheet has, decided by code (Phase 109).

Brian asked why his worksheet had only 2 questions: the planner writes a question count beside every sheet it plans,
and the week's builder used whatever it wrote. 2 was made with 2, 0 with none, and "10-12" stopped the writer. The
count is now the class's own (`classes.template_prefs.question_counts`, chosen in Pack setup), within the grade's
ceiling (`pedagogy_director.question_cap`). The planner decides what kind of task a sheet is, never how long it is; a
teacher who asks for a number in "Tell Lulia what to change", or sets one on a plan they confirm, gets that number.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from src.lms_agents.tools import textbook_sheets

# What each material has when the class has not chosen: (kindergarten to 2nd grade, 3rd grade and up).
DEFAULTS = {"warm_up": (3, 4), "worksheet": (8, 10), "exit_ticket": (3, 4), "quiz_test": (8, 10), "student_slides": (6, 8),
            **textbook_sheets.JOB_DEFAULTS}
BOUNDS = {"warm_up": (2, 6), "worksheet": (4, 24), "exit_ticket": (2, 5), "quiz_test": (5, 24), "student_slides": (4, 16),
          **textbook_sheets.JOB_BOUNDS}
CHOICES = {
    "warm_up": (2, 3, 4, 5, 6),
    "worksheet": (4, 5, 6, 8, 10, 12, 15, 16, 20, 24), "exit_ticket": (2, 3, 4, 5),
    "quiz_test": (5, 6, 8, 10, 12, 15, 16, 20, 24), "student_slides": (4, 6, 8, 10, 12, 16),
    **textbook_sheets.JOB_CHOICES,
}
# Formats the planner may use for a worksheet that are longer or shorter by design.
FORMATS = {"homework_packet": 20, "morning_work": 6}
MOST = 40
UNCOUNTED = {"teacher_guide"}        # no questions at all (Phase 119)
FEWEST_UNASKED = 3   # a plan's own count under this, that no teacher asked for, is a planner's slip
_ABOUT_COUNT = re.compile(
    r"\b(?:questions?|problems?|items?|exercises?|shorter|shorten|longer|lengthen|fewer|how many)\b", re.I)


def max_requested(template: str) -> int:
    """A teacher's explicit assessment can be longer than a practice sheet."""
    return 50 if template == "quiz_test" else MOST


def requested_bounds(template: str) -> tuple[int, int]:
    return (1, max_requested(template)) if template == "quiz_test" else BOUNDS.get(template, (0, 0))


def whole(value: Any) -> Optional[int]:
    """A whole number above zero, or None: "10" is 10; "10-12", 0, True and None are not counts."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and re.fullmatch(r"\s*\d{1,3}\s*", value):
        value = int(value)
    return value if isinstance(value, int) and value > 0 else None


def asks_about_count(message: Any) -> bool:
    """Whether the teacher's words are about how many questions a sheet has."""
    return bool(_ABOUT_COUNT.search(str(message or "")))


def _cap(grade: Any, subject: Any) -> Optional[int]:
    if not grade:
        return None
    from src.lms_agents.tools.pedagogy_director import question_cap
    return question_cap(str(grade), str(subject or ""))


def _young(grade: Any) -> bool:
    from src.lms_agents.tools.grade_levels import grade_to_int
    number = grade_to_int(str(grade)) if grade not in (None, "") else None
    return number is not None and number <= 2


def clean_counts(value: Any, grade: Any = None, subject: Any = None) -> dict[str, int]:
    """Every material's count for a class: what it chose, else the default, within the grade's ceiling."""
    chosen = value if isinstance(value, dict) else {}
    cap, young = _cap(grade, subject), _young(grade)
    counts = {}
    for material, (low, high) in BOUNDS.items():
        count = whole(chosen.get(material)) or DEFAULTS[material][0 if young else 1]
        counts[material] = min(max(low, min(high, count)), cap or high)
    return counts


def choices(grade: Any = None, subject: Any = None) -> dict[str, list[int]]:
    """What Pack setup offers for each material, within the grade's ceiling."""
    cap = _cap(grade, subject) or MOST
    return {material: [n for n in options if n <= cap] for material, options in CHOICES.items()}


def words(counts: dict | None) -> str:
    """The counts as the planner is told them."""
    return (f"a worksheet has {count_for('worksheet', counts)} questions, an exit ticket {count_for('exit_ticket', counts)}, "
            f"a quiz {count_for('quiz_test', counts)} and student slides {count_for('student_slides', counts)}")


def count_for(template: str, counts: dict | None) -> int:
    if template in UNCOUNTED:
        return 0
    kept = {**{material: pair[1] for material, pair in DEFAULTS.items()}, **(counts or {})}
    if template in FORMATS:
        return FORMATS[template]
    return kept.get(template) or kept["worksheet"]


def settle(order: dict, counts: dict | None) -> dict:
    """The order with code's count on it. A number the teacher asked for stays."""
    order = dict(order)
    if str(order.get("output_template_id") or "") in UNCOUNTED:
        return {**order, "question_count": 0}
    config = dict(order.get("config") or {})
    asked = whole(config.get("question_count")) if config.get("count_from") == "teacher" else None
    template = str(order.get("output_template_id") or "worksheet")
    count = min(asked, max_requested(template)) if asked else count_for(template, counts)
    if not asked:
        config.pop("count_from", None)
    config["question_count"] = order["question_count"] = count
    order["config"] = config
    return order


def for_order(order: dict, template: str, counts: dict | None, grade: Any = None, subject: Any = None) -> int:
    """The count a planned sheet is built with. Next Week's own plans carry the class's counts and were settled already;
    an older plan, or one from the full planner, keeps its number when it is a real one."""
    if template in UNCOUNTED:
        return 0
    config = order.get("config") or {}
    count = whole(config.get("question_count")) or whole(order.get("question_count"))
    asked = config.get("count_from") == "teacher" or bool(order.get("confirmed"))
    if count and (asked or count >= FEWEST_UNASKED):
        return min(count, max_requested(template))
    return count_for(template, counts if counts is not None else clean_counts(None, grade, subject))


def for_retired_reteach(order: dict, counts: dict | None, grade: Any, subject: Any) -> int:
    """Reconstruct the saved count when retrying a pack built before retirement."""
    if counts is None:
        default = 5 if _young(grade) else 6
        counts = {**clean_counts(None, grade, subject), "reteach": min(default, _cap(grade, subject) or default)}
    else:
        counts = {"reteach": 6, **counts}
    return for_order(order, "reteach", counts, grade, subject)
