"""Fronts and backs scanned as two passes of a one-sided scanner (Phase 130). Pure: no database, no model.

A named copy needs none of this: its own code is on both sides. Copies of one master share a code, so
the back of one can only be told from the back of another by where it was in the pile. The first pass
is the fronts in order; turning the whole pile over gives the backs last paper first (``reverse``),
and a teacher who puts the pile back in order first gives them in the ``same`` order.

``offers`` says which of the two the page numbers allow. They often allow both, so a person says which:
a wrong guess gives every child another child's work.
"""
from __future__ import annotations

REVERSE, SAME = "reverse", "same"


def _halves(pages: list[dict]) -> tuple[list[dict], list[dict]] | None:
    ordered = sorted(pages, key=lambda p: p["seq"])
    if len(ordered) < 2 or len(ordered) % 2 or any(p.get("part") is None for p in ordered):
        return None                                            # photos, or a pass with a page too few
    half = len(ordered) // 2
    first, second = ordered[:half], ordered[half:]
    if len({p["part"] for p in ordered}) > 1 and {p["part"] for p in first} & {p["part"] for p in second}:
        return None                                            # a PDF with part of each pass in it
    return first, second


def _facing(a: dict, b: dict) -> bool | None:
    """Whether two pages can be the two sides of one paper. None: nothing to tell by."""
    if a["status"] != "matched" or b["status"] != "matched":
        blank, other = (a, b) if a["status"] == "blank" else (b, a)
        if blank["status"] == "blank" and other["status"] == "matched":
            return True if other["page"] == other["pages"] and other["page"] % 2 else False
        return None
    low, high = sorted((a["page"], b["page"]))
    return a["code"] == b["code"] and low % 2 == 1 and high == low + 1


def _fits(pairs) -> bool:
    facing = [_facing(a, b) for a, b in pairs]
    told = [f for f in facing if f is not None]
    return bool(told) and all(told) and len(told) * 2 >= len(facing)


def offers(pages: list[dict], codes: dict[str, dict]) -> list[str]:
    """The ways these two passes can be put together, the likelier first; [] when they are not two passes."""
    halves = _halves(pages)
    if not halves:
        return []
    first, second = halves
    ordered = first + second
    if all(a["part"] == b["part"] for a, b in zip(ordered[::2], ordered[1::2])) and _fits(zip(ordered[::2], ordered[1::2])):
        return []                                              # front, back, front, back: both sides at once
    return [how for how in (REVERSE, SAME) if _fits(zip(first, second[::-1] if how == REVERSE else second))]


def proved(pages: list[dict], codes: dict[str, dict]) -> str | None:
    """The way that fits, when nobody has to say: one paper alone, or named copies in the pile show it."""
    fits = offers(pages, codes)
    if fits and len(pages) == 2:
        return fits[0]
    if len(fits) != 1:
        return None
    first, second = _halves(pages)
    pairs = zip(first, second[::-1] if fits[0] == REVERSE else second)
    named = {a["code"] for a, b in pairs if a["status"] == "matched" and b["status"] == "matched"
             and codes.get(a["code"], {}).get("student_id")}
    return fits[0] if len(named) >= 2 else None


def pair(pages: list[dict], how: str) -> None:
    """Give every page its place in the pile as if both sides had been scanned at once."""
    first, second = _halves(pages)
    back = second[::-1] if how == REVERSE else second
    order = 0
    for a, b in zip(first, back):
        for p in sorted((a, b), key=lambda p: p.get("page") or 99):
            order += 1
            p["order"], p["part"] = order, "paired"
