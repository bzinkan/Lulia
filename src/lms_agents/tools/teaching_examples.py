"""Select one reviewed teaching example, without a network lookup or teacher data.

For an offline review packet run
    python -B -m src.lms_agents.tools.teaching_examples math g68
The command only prints an original task, its assessment, and its version digest.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date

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


def review_packet(family: str, band: str) -> dict:
    """Expose a draft for offline human review only. Includes the method it must teach."""
    case = CASES[family, band]
    method, visual, _, verification, examples = _METHODS[family]
    data = {
        "id": f"{family}.{band}", "band": band, "family": family,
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


def reviewed_example(order: dict) -> dict | None:
    """Fail closed on ambiguous context, unsupported formats or unreviewed content."""
    if not _HUMAN_REVIEWS or any(order.get(key) for key in (
            "reader_source", "browser_material", "shape_reference", "no_standards")):
        return None
    label = grade_label(order.get("grade_level"))
    if not label or not re.fullmatch(r"K|[1-9]|1[012]", label):
        return None
    family = subject_family(order.get("subject"), order.get("course_name"))
    if family == "languages" and not re.search(
            r"\bspanish\b", f'{order.get("subject")} {order.get("course_name")}', re.I):
        return None
    band = grade_band(label)
    case = CASES.get((family, band))
    template = ("student_slides" if order.get("delivery") == "student_slides"
                else order.get("output_template_id"))
    if not case or template not in case.formats:
        return None
    topic = order.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        return None
    normalized = _words(topic)
    if not any(_words(phrase) in normalized for phrase in case.topics):
        return None
    packet = review_packet(family, band)
    if not packet["reviewed"]:
        return None
    # Do not give a generator the weak student answer, author identity or review notes.
    return {key: packet[key] for key in ("id", "task", "criteria", "assessment")}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Inspect one original teaching example for review.")
    parser.add_argument("family", choices=sorted(_METHODS))
    parser.add_argument("band", choices=_BANDS)
    args = parser.parse_args()
    print(json.dumps(review_packet(args.family, args.band), indent=2, ensure_ascii=False))
