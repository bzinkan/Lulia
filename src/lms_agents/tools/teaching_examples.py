"""Select one reviewed teaching example, without a network lookup or teacher data.

For an offline review packet run
    python -B -m src.lms_agents.tools.teaching_examples math g68
Append a slug such as flow for an additional packet, or pass --coverage alone
for the reviewed inventory, draft IDs and shortfall in every cell. No files are read
from teachers, evaluation sets or model outputs.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date

from src.lms_agents.config import (
    reference_arts, reference_communication, reference_diagrams, reference_discovery, reference_movement,
)
from src.lms_agents.config.feature_flags import teaching_examples_enabled
from src.lms_agents.config.reference_visuals import DRAFTS as VISUAL_DRAFTS
from src.lms_agents.config.teaching_cases import CASES
from src.lms_agents.tools.assessment_plan import grade_band, subject_family
from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.learning_design import _METHODS

_BANDS = ("k2", "g35", "g68", "g912")


@dataclass(frozen=True)
class Review:
    reviewed: bool
    reviewer_id: str
    reviewed_on: date
    content_sha256: str
    rationale: str


# Maintainers add a human decision here by reviewed source change after checking the
# complete packet. No teacher input, environment flag or generated result can add it.
_HUMAN_REVIEWS: dict[str, Review] = {}


@dataclass(frozen=True)
class Table:
    """An inline data_table for the existing renderer, with no paths, URLs or answer overlays."""
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Reference:
    kind: str
    formats: tuple[str, ...]
    topics: tuple[str, ...]
    task: str
    criteria: str
    course: str = ""
    objective: str = ""
    standards: tuple[str, ...] = ()
    style: str = ""
    weak_response: str = ""
    assessment: str = ""
    visual: Table | reference_diagrams.Drawing | None = None
    origin: str = "original"


# Source-controlled drafts only. IDs are family.band.slug. A failure diagnoses a
# distinct task and never competes for a generation slot, even after review.
_REFERENCES = {
    "math.g68.flow": Reference(
        "exemplar", ("worksheet", "exit_ticket"), ("water flow", "unit rates"),
        "A steady tap fills 9 liters in 6 minutes. Write its rate in liters per minute. "
        "How much would it deliver in the next 4 minutes? Show how the units guide both operations.",
        "9 liters divided by 6 minutes gives 1.5 liters per minute. Four more minutes supply 6 liters. "
        "Accept a ratio table or scaling from 3 liters in 2 minutes."),
    "math.g68.scale": Reference(
        "exemplar", ("worksheet", "student_slides"), ("scale drawing", "map scale"),
        "On a park map, 2 cm stands for 150 m. A trail goes 3 cm east and then 5 cm north on the map. "
        "How far does a visitor walk along the trail? Explain which lengths you used.",
        "The walked route is 8 map centimeters, four groups of 2 cm. This represents 600 m. "
        "The straight distance between the endpoints would answer a different question.",
        standards=("7.G.A.1",)),
    "math.g68.balance": Reference(
        "exemplar", ("worksheet", "quiz_test"), ("linear equations", "distributive property"),
        "Two identical bags each contain x counters and 3 extra counters. Together they balance 22 counters. "
        "Represent the balance and solve it in two ways.",
        "2(x + 3) = 22. Halve both sides to obtain x + 3 = 11, or distribute and subtract 6 to obtain 2x = 16. "
        "Both give x = 8. Check by rebuilding two groups of 11.", course="Pre-Algebra"),
    "math.g68.spread": Reference(
        "exemplar", ("teacher_guide", "worksheet"), ("mean absolute deviation", "data spread"),
        "Two fictional crews record packing times in minutes. A has 4, 5, 6 and B has 2, 5, 8. "
        "Which crew is more consistent? Compare both the means and the mean absolute deviations.",
        "Both means are 5 minutes. The absolute deviations total 2 for A and 6 for B. "
        "The mean deviations are two thirds of a minute and 2 minutes, so A varies less.",
        objective="compare variability"),
    "math.g68.reversed": Reference(
        "failure", ("worksheet",), ("unit rates", "speed"),
        "A cart travels 18 meters in 3 seconds at a steady speed. Find its speed in meters per second.",
        "18 m divided by 3 s gives 6 m/s.",
        weak_response="3 divided by 18 gives one sixth of a meter per second.",
        assessment="The reciprocal is seconds per meter. Have the learner put units on both numbers before "
        "dividing, then multiply the proposed speed by 3 seconds and compare with 18 meters."),
    "math.g68.percent": Reference(
        "failure", ("worksheet", "exit_ticket"), ("percent change",),
        "A club grows from 16 members to 20. What is the percent increase?",
        "The increase is 4 members. Divide by the original 16 to obtain 25 percent.",
        weak_response="Four out of twenty is twenty percent.",
        assessment="The student found the fraction of current members who are new. Label a bar of 16 as the "
        "original 100 percent and place four more beside it. Ask how many such groups fill the original bar."),
    "math.g68.offset": Reference(
        "failure", ("student_slides", "worksheet"), ("proportional relationships",),
        "A bike rental costs $4 to start plus $2 per hour. Is the total proportional to hours rented?",
        "No. One hour costs $6, while two cost $8. Doubling the hours does not double the total.",
        weak_response="Yes, because each hour adds the same amount.",
        assessment="A constant increase establishes linear growth. Ask the learner to double the first total, "
        "check it against the second, then repeat after subtracting the fixed fee."),
    "math.g68.refill": Reference(
        "visual", ("worksheet", "student_slides"), ("refill station", "water consumption"),
        "The table gives water added at a refill station over time. Use two rows to test for a constant "
        "rate, then check the remaining row. Describe what a one-minute row would contain.",
        "Each amount divided by its corresponding time gives 1.5 liters per minute. "
        "The one-minute row would show 1.5 liters.",
        visual=Table(("Minutes", "Liters added"), (("2", "3"), ("4", "6"), ("6", "9")))),
    "science.g35.shade": Reference(
        "visual", ("worksheet", "teacher_guide"), ("shade and temperature", "surface temperature"),
        "Two identical tiles began at the same temperature. One was shaded and one was sunny. "
        "Use the fictional observations to describe how each tile changed. Suggest a repeat trial.",
        "The sunny tile warmed by 9 degrees Celsius and the shaded tile by 2. Repeat with the tiles "
        "swapped while holding the duration and starting temperatures fixed.",
        style="workbook", visual=Table(("Tile", "Start (°C)", "After 10 min (°C)"),
                                     (("Sunny", "20", "29"), ("Shaded", "20", "22")))),
}


def _additional_references():
    """Source-only inventory. A draft has no approval field and can never supply its own review."""
    for collection in (reference_arts, reference_communication, reference_discovery, reference_movement):
        for cell, entries in collection.DRAFTS.items():
            family, band = cell.split(".")
            formats = CASES[family, band].formats
            for number, entry in enumerate(entries, 1):
                topic, task, criteria, *diagnosis = entry
                kind = "failure" if diagnosis else "exemplar"
                weak, response = diagnosis or ("", "")
                yield f"{cell}.{kind}-{number}", Reference(
                    kind, formats, (topic,), task, criteria, weak_response=weak, assessment=response)

    for cell, (topic, task, criteria, headers, rows) in VISUAL_DRAFTS.items():
        family, band = cell.split(".")
        yield f"{cell}.table", Reference(
            "visual", CASES[family, band].formats, (topic,), task, criteria, visual=Table(headers, rows))
    for key, (topic, task, criteria, model) in reference_diagrams.DRAFTS.items():
        family, band, _ = key.split(".")
        yield key, Reference(
            "visual", CASES[family, band].formats, (topic,), task, criteria, visual=model)


_REFERENCES.update(_additional_references())


def _valid(ref: Reference) -> bool:
    if (not isinstance(ref, Reference) or ref.origin != "original" or not ref.task.strip()
            or not ref.criteria.strip() or not ref.formats or not ref.topics):
        return False
    if ref.kind == "failure":
        return bool(ref.weak_response.strip() and ref.assessment.strip() and ref.visual is None)
    if ref.weak_response or ref.assessment:
        return False
    if ref.kind == "exemplar":
        return ref.visual is None
    t = ref.visual
    if ref.kind == "visual" and not isinstance(t, Table):
        return reference_diagrams.specification(t) is not None
    return bool(ref.kind == "visual" and isinstance(t, Table) and t.headers and t.rows
                and all(len(row) == len(t.headers) for row in t.rows)
                and all(isinstance(text, str) and text.strip() and not re.search(r"[<>]|://|data:", text)
                        for row in (t.headers, *t.rows) for text in row))


def review_packet(family: str, band: str, slug: str = "") -> dict:
    """Preserve the exact IDs and digest inputs of the original dual-purpose packets."""
    case = CASES[family, band]
    method, visual, _, verification, examples = _METHODS[family]
    key = f"{family}.{band}"
    if slug:
        key += "." + slug
        ref = _REFERENCES.get(key)
        if not re.fullmatch(r"[a-z0-9_-]+", slug) or not _valid(ref):
            raise KeyError(key)
        data = {"id": key, "band": band, "family": family, "method": method,
                "verification": verification, **asdict(ref)}
        if isinstance(ref.visual, Table):
            data["visual"]["type"] = "data_table"
        elif ref.visual:
            from src.lms_agents.tools.visual_renderer import render_visual
            data["visual"], data["drawing_description"] = reference_diagrams.specification(ref.visual)
            # Bind the specialist's decision to the actual student drawing. Only the
            # structured model, never markup, can be selected for a future prompt.
            rendered = render_visual(data["visual"])
            drawing = re.fullmatch(r'<div class="question-visual">(<svg [^>]+>.*</svg>)</div>', rendered, re.S)
            if not drawing:
                raise KeyError(key)
            data["drawing_svg"] = drawing[1]
    else:
        data = {
            "id": key, "band": band, "family": family,
            "anchor": examples[_BANDS.index(band)], "method": method,
            "visual": visual, "verification": verification, **asdict(case),
        }
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    data["content_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    data["reviewed"] = _approved(data)
    return data


def _approved(data: dict) -> bool:
    review = _HUMAN_REVIEWS.get(data["id"])
    return bool(isinstance(review, Review) and review.reviewed is True
                and isinstance(review.reviewer_id, str) and review.reviewer_id.strip()
                and isinstance(review.rationale, str) and review.rationale.strip()
                and type(review.reviewed_on) is date and review.reviewed_on <= date.today()
                and review.content_sha256 == data["content_sha256"])


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def _packets(family, band):
    if (family, band) not in CASES:
        return
    yield review_packet(family, band)
    prefix = f"{family}.{band}."
    for key, ref in _REFERENCES.items():
        if key.startswith(prefix) and _valid(ref) and re.fullmatch(r"[a-z0-9_-]+", key[len(prefix):]):
            yield review_packet(family, band, key[len(prefix):])


def coverage() -> dict:
    """Count a task once across the library. A legacy annotated exemplar fills one exemplar slot."""
    targets = {"exemplar": 5, "failure": 3}
    cells, seen = {}, set()
    for family, band in CASES:
        approved = {"exemplar": 0, "failure": 0, "visual": 0}
        awaiting = dict(approved)
        drafts, duplicates = [], []
        for packet in _packets(family, band):
            task = " ".join(packet["task"].casefold().split())
            kind = packet.get("kind", "exemplar")
            if not packet["reviewed"]:
                awaiting[kind] += 1
                drafts.append(packet["id"])
            elif task in seen:
                duplicates.append(packet["id"])
            else:
                approved[kind] += 1
                seen.add(task)
        cells[f"{family}.{band}"] = {
            "approved": approved, "awaiting_review": awaiting, "drafts": drafts, "duplicates": duplicates,
            "needed": {kind: max(0, count - approved[kind]) for kind, count in targets.items()},
        }
    return {"target": sum(targets.values()) * len(cells),
            "remaining": sum(sum(c["needed"].values()) for c in cells.values()), "cells": cells}


def _match(packet, order, topic, course, codes):
    """All declared constraints are required. Prefer the most specific relevant pattern."""
    phrases = [p for p in map(_words, packet["topics"]) if p.strip() and p in topic]
    if not phrases:
        return None
    objective = order.get("objective") or order.get("learning_objective") or ""
    style = order.get("design_theme") or order.get("style") or ""
    tags = ((packet.get("course"), course), (packet.get("objective"), objective), (packet.get("style"), style))
    if any(wanted and (not isinstance(got, str) or _words(wanted) != _words(got)) for wanted, got in tags):
        return None
    required = packet.get("standards") or ()
    if required and not codes.intersection(code.casefold() for code in required):
        return None
    # Several matching concepts outrank one broad tag. Count shared words once.
    return (sum(bool(value) for value, _ in tags) + bool(required),
            len(set(" ".join(phrases).split())), max(map(len, phrases)))


def _select(order, *, visual_only=False):
    if not teaching_examples_enabled():
        return None
    if not _HUMAN_REVIEWS or any(order.get(key) for key in (
            "reader_source", "browser_material", "shape_reference", "no_standards", "humanities_sources",
            "private", "holdout", "source_assignment_content")):
        return None
    label = grade_label(order.get("grade_level"))
    topic = order.get("topic")
    if not label or not re.fullmatch(r"K|[1-9]|1[012]", label) or not isinstance(topic, str) or not topic.strip():
        return None
    course = order.get("course_name") or ""
    subject = order.get("subject") or ""
    family = subject_family(subject, course)
    if any(subject_family(value) not in ("generalist", family) for value in (subject, course)):
        return None
    template = ("student_slides" if order.get("delivery") == "student_slides"
                else order.get("output_template_id"))
    standards = order.get("standards_ids")
    codes = {s.strip().casefold() for s in standards if isinstance(s, str)} if isinstance(standards, (list, tuple)) else set()
    matches = []
    normalized = _words(topic)
    for packet in _packets(family, grade_band(label)):
        kind = packet.get("kind", "exemplar")
        if not packet["reviewed"] or kind == "failure" or template not in packet["formats"]:
            continue
        if visual_only and kind != "visual":
            continue
        if kind == "visual" and order.get("visual_type") and order["visual_type"] != packet["visual"]["type"]:
            continue
        if family == "languages" and not packet.get("course") and not re.search(
                r"\bspanish\b", f"{subject} {course}", re.I):
            continue
        score = _match(packet, order, normalized, course, codes)
        if score:
            # Only prefer the visual in a tie when this order explicitly asks for one.
            want_visual = order.get("illustrate_worksheet") is True or bool(order.get("visual_type"))
            matches.append(((*score, want_visual and kind == "visual"), packet))
    if not matches:
        return None
    packet = max(matches, key=lambda m: m[0])[1]
    # Only reviewed task and success criteria. Diagnoses sometimes quote a wrong response.
    result = {key: packet[key] for key in ("id", "task", "criteria")}
    if packet.get("kind") == "visual":
        result["visual"] = packet["visual"]
    return result


def reviewed_example(order: dict) -> dict | None:
    return _select(order)


def reviewed_visual(order: dict) -> dict | None:
    return _select(order, visual_only=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Inspect original teaching drafts or measure review coverage.")
    parser.add_argument("family", nargs="?", choices=sorted(_METHODS))
    parser.add_argument("band", nargs="?", choices=_BANDS)
    parser.add_argument("slug", nargs="?")
    parser.add_argument("--coverage", action="store_true")
    args = parser.parse_args()
    if args.coverage and args.family:
        parser.error("Use --coverage alone.")
    if not args.coverage and not args.band:
        parser.error("Supply a subject family and grade band or --coverage.")
    try:
        report = coverage() if args.coverage else review_packet(args.family, args.band, args.slug or "")
    except KeyError:
        parser.error("Unknown teaching packet.")
    print(json.dumps(report, indent=2, ensure_ascii=False))
