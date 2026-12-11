"""Print the class summary for a stored sheet without changing grades, labels or usage records.

    python scripts/class_summary_try.py ASSIGNMENT_UUID CLASS_UUID [--name]

Run with the local dev database settings. --name makes one real model call for the
shared answers on this sheet, including ones already named in the application.
"""
import argparse
import os
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import class_summary, class_summary_readings as readings
from src.lms_agents.tools.claude_client import llm_api_key
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.roster_privacy import TOKEN_RE, load_roster


def trial(assignment_id, class_id, *, name=False):
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cur.execute("SELECT teacher_id::text FROM assignments WHERE assignment_id=%s", (assignment_id,))
            sheet = cur.fetchone()
            if not sheet:
                raise LookupError("Sheet not found.")
            teacher = sheet["teacher_id"]
            summary = class_summary.build(cur, teacher, assignment_id, class_id)
            roster = load_roster(cur, teacher)
            items = readings.naming_items(summary, {}, roster)
    finally:
        conn.rollback()
        conn.close()

    print(f"Approved papers counted: {summary['counted']}. Set aside: {summary['left_out']}.")
    print(f"Class average: {summary['average']}%." if summary["average"] is not None else "No average yet.")
    for q in summary["questions"]:
        line = (f"Question {q['n']}: {q['right']} right, {q['part']} partial, "
                f"{q['wrong']} wrong, {q['blank']} blank")
        if q.get("scored_only_zero"):
            line += f", {q['scored_only_zero']} zero with no recorded response"
        print(line + ".")
    print(f"Shared answers: {len(items)}.")
    if not items:
        return 0
    labels = {}
    if name:
        if not llm_api_key():
            print("Set the local model key to try the labels.", file=sys.stderr)
            return 1
        # The model client opens its own DB connection for telemetry. Disable that write for this call.
        previous = os.environ.get("LLM_USAGE_RECORD")
        os.environ["LLM_USAGE_RECORD"] = "0"
        try:
            labels = readings.ask(items, roster, teacher, assignment_id)
        finally:
            if previous is None:
                os.environ.pop("LLM_USAGE_RECORD", None)
            else:
                os.environ["LLM_USAGE_RECORD"] = previous
    numbers = {p["id"]: p["example"]["n"] for p in summary["patterns"]}
    for item in items:
        wrote = TOKEN_RE.sub("[name]", item["answer"])
        key = TOKEN_RE.sub("[name]", item["key"])
        line = f"Question {numbers[item['id']]}: {wrote!r} (key {key!r})"
        if name:
            entry = labels.get(item["id"])
            line += f" -> {entry['label'] or 'no label'}" if entry else " -> no usable reply"
        print(line)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assignment_id", type=UUID)
    parser.add_argument("class_id", type=UUID)
    parser.add_argument("--name", action="store_true", help="Try the configured model without saving labels.")
    args = parser.parse_args()
    try:
        return trial(str(args.assignment_id), str(args.class_id), name=args.name)
    except LookupError:
        print("The sheet or class could not be found.", file=sys.stderr)
    except Exception as exc:
        # Provider and database messages can contain request fragments. Expose only the failure type.
        print(f"The trial could not finish ({type(exc).__name__}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
