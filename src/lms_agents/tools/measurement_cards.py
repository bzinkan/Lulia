"""Data-grounded examples for repairing rectangle vocabulary applications."""
from __future__ import annotations

import re

from src.lms_agents.tools import rectangle_plate


def _card(term, name, across, down, unit, unit_word):
    """The illustrated table convention is length across, width down."""
    top = f"{across} {unit}"
    side = f"{down} {unit}"
    row = f"{name} • Length {top}, width {side}."
    if term == "rectangle":
        return ("A flat shape with four straight sides and four square corners.",
                f"{name} is a rectangle. Imagine a sketch with four straight sides but one corner smaller "
                "than a square corner. Could it represent this shape accurately? Give a reason.",
                "No. A rectangle needs four square corners. The smaller corner fails that test.")
    if term == "length":
        return ("Here, the distance across the top from left to right.",
                f"{row} What label would you write on the bottom side? Use the word length and the row to explain.",
                f"{top}. The row gives a length of {top} across the top. The opposite bottom side is equally long.")
    if term == "width":
        return ("Here, the distance from the top to the bottom of the rectangle.",
                f"{row} Which measurement labels the left side? Explain why the other measurement does not fit.",
                f"{side}. The left side runs top to bottom, so it uses the width. The {top} length runs across.")
    if term == "opposite sides":
        return ("Sides across from each other that share no corner. In a rectangle they have equal lengths.",
                f"{row} Start on the left side. Which side is opposite it, what is its label, and why?",
                f"The right side, {side}. It faces the left side without sharing a corner. Both sides measure the width.")
    if term == unit_word:
        return (f"A unit of length written {unit}.",
                f"{row} A ribbon runs along the top from corner to corner. What does the number in the "
                "top label count? Explain how you would check it using a strip one " + unit_word + " long.",
                f"The {across} counts {unit_word}s along the top. Fit the strip end to end {across} times "
                "with no gaps or overlaps.")
    if term == "cell edge":
        return (f"One side of a grid square. It spans the interval between two neighboring marks. "
                f"Here one cell edge represents 1 {unit}.",
                f"{row} Predict how many cell edges fit along the top and how many fit down the left. "
                "Use the scale to explain each count.",
                f"{across} across and {down} down. One cell edge represents 1 {unit}, so {top} takes {across} "
                f"edges and {side} takes {down}.")
    return None


def applications(shared, questions, targets):
    """Use only an exact source with a known scale, never infer measurements or an unsupported term."""
    dimensions = rectangle_plate.dimensions(shared)
    if not dimensions or not targets:
        return None
    unit, rows = dimensions
    word = {"m": "meter", "cm": "centimeter"}.get(unit)
    if (not word or not re.search(rf"\bcell edge represents 1 {unit}\b", shared.get("caption", ""), re.I)
            or any(length <= width for _, length, width in rows)):
        return None
    edits = []
    for number in sorted(targets):
        q = questions[number]
        text = str(q.get("explanation") or "")
        candidates = [r for r in rows if re.search(r"(?<!\w)" + re.escape(r[0]) + r"(?!\w)", text, re.I)]
        if len(candidates) != 1:
            return None
        example = _card(q["question_text"].strip().casefold(), *candidates[0], unit, word)
        if not example:
            return None
        definition, prompt, solution = example
        edits.append(dict(n=number, definition=definition, example=prompt, work=solution,
                          score="Credit an equivalent explanation with this evidence. " + solution))
    return {"items": edits}
