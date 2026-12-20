"""Create a portable subject-specialist reading desk, or validate returned review notes.

python -m scripts.build_example_review > examples.html
python -m scripts.build_example_review --check Lulia-review-notes.json

Exported recommendations have no effect on generation. A reviewed source change
with an independent reviewer identity, date, digest and reasoning is still required.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from src.lms_agents.tools import teaching_examples

SCHEMA = "lulia-draft-notes-v1"
MAX_BYTES = 4_000_000
PILOT = (("ela", "k2"), ("science", "g35"), ("math", "g68"), ("languages", "g912"))


def inventory():
    return [packet for family, band in teaching_examples.CASES
            for packet in teaching_examples._packets(family, band)]


def render(*, pilot=False):
    rows = inventory()
    if pilot:
        rows = [p for cell in PILOT for p in rows if (p["family"], p["band"]) == cell]
    ids = {row["id"] for row in rows}
    if not rows or len(ids) != len(rows):
        raise ValueError("The draft list is empty or contains duplicate identifiers.")
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    template = Path(__file__).with_name("example_review.html").read_text(encoding="utf-8")
    return template.replace("__REVIEW_DATA__", data)


def validate(document):
    """Fail closed on ambiguous or stale records. Never echo free-form review text to a log."""
    if not isinstance(document, dict) or document.get("schema") != SCHEMA or not isinstance(document.get("notes"), list):
        raise ValueError("Expected a Lulia review notes file.")
    packets = {p["id"]: p for p in inventory()}
    counts = Counter()
    seen = set()
    for index, row in enumerate(document["notes"], 1):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError(f"Missing identifier on note {index}.")
        key = row["id"]
        if key not in packets or key in seen or row.get("sha256") != packets[key]["content_sha256"]:
            raise ValueError(f"Unknown, repeated or outdated item on note {index}.")
        seen.add(key)
        if row.get("rating") not in ("Recommend", "Revise", "Block"):
            raise ValueError(f"Missing decision on note {index}.")
        reason = row.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1800:
            raise ValueError(f"Provide a brief reason on note {index}.")
        counts[row["rating"]] += 1
    if not seen:
        raise ValueError("This review contains no decisions.")
    return {"checked": len(seen), "decisions": dict(counts), "unreviewed_in_file": len(packets) - len(seen)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", type=Path, help="Check a specialist's recommendations against the current drafts.")
    mode.add_argument("--pilot", action="store_true", help="Include only the four pilot classrooms.")
    parser.add_argument("--output", type=Path, help="Write an offline review page instead of sending it to stdout.")
    args = parser.parse_args()
    try:
        if args.check:
            if args.check.stat().st_size > MAX_BYTES:
                parser.error("Review file exceeds the size limit.")
            print(json.dumps(validate(json.loads(args.check.read_text(encoding="utf-8-sig")))))
        elif args.output:
            args.output.write_text(render(pilot=args.pilot), encoding="utf-8")
        else:
            sys.stdout.buffer.write(render(pilot=args.pilot).encode("utf-8"))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
