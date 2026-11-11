"""Re-score stored sheets with the QA judge, without regenerating anything.

One judge call per sheet (about $0.02 on Sonnet), no content or brief call. Use
it to measure a change to the judge on sheets that already exist:

    python scripts/rescore_stored_sheets.py --teachers "Review Set%" --out /tmp/rescore
    python scripts/rescore_stored_sheets.py --ids 82752444,3859a257 --out /tmp/rescore
    python scripts/rescore_stored_sheets.py --teachers "Review Set%" --broken --out /tmp/broken

`--broken` scores deliberately damaged copies instead (a wrong key answer, an
off-topic question, a number outside the Topic's range, a caption that states
the answer, a missing choice list, a paragraph that is not there): each must
fail. Nothing is written to the database.

The Pedagogy Brief is not stored with an assignment, so the judge runs without
its `topic_scope`; it still has the Topic, the standards and the page.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from psycopg2.extras import RealDictCursor  # noqa: E402

from src.lms_agents.crews import assignment_crew as crew  # noqa: E402
from src.lms_agents.tools.db import get_connection  # noqa: E402
from src.lms_agents.tools.llm_usage import usage_context  # noqa: E402


def load_rows(teachers: str | None, ids: list[str]) -> list[dict]:
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    sql = ("SELECT a.assignment_id::text AS id, a.title, a.content_json, a.work_order, a.answer_key, a.qa_report, "
           "a.output_template_id, a.created_at FROM assignments a JOIN teachers t USING (teacher_id) "
           "WHERE a.status = 'complete' AND a.content_json IS NOT NULL AND a.output_template_id <> 'slide_deck' "
           "AND a.source_assignment_id IS NULL")
    params: list = []
    if ids:
        sql += " AND (" + " OR ".join("a.assignment_id::text LIKE %s" for _ in ids) + ")"
        params += [i + "%" for i in ids]
    elif teachers:
        sql += " AND t.name LIKE %s"
        params.append(teachers)
    cur.execute(sql + " ORDER BY a.created_at", params)
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    conn.close()
    return rows


def judge(row: dict, content: dict | None = None, rubric: dict | None = None) -> dict:
    """One judge call on a stored sheet (or a damaged copy of it)."""
    work_order = dict(row["work_order"] or {})
    work_order.setdefault("output_template_id", row.get("output_template_id") or "worksheet")
    content = copy.deepcopy(content if content is not None else row["content_json"])
    rubric = copy.deepcopy(rubric if rubric is not None else (row.get("answer_key") or {}))
    crew.fold_unprinted_options(content)          # what run_content_agent now does when it writes a sheet
    client = crew._get_client()
    curriculum = crew.run_curriculum_agent(client, dict(work_order))
    started = time.time()
    with usage_context(agent="qa_rescore", work_order_id=f"RESCORE-{row['id'][:8]}"):
        verdict = crew.run_qa_agent(client, work_order, curriculum, content, rubric, None)
    verdict["_seconds"] = round(time.time() - started, 1)
    verdict["_strict"] = str(curriculum.get("standards_source") or "selected") == "selected"
    return verdict


# ---------------------------------------------------------------------------
# Damaged copies: each is one real defect put into an otherwise stored sheet.
# ---------------------------------------------------------------------------
def _wrong_answer(q: dict) -> str | None:
    """A plausible wrong answer for this question, or None when there is no
    safe way to make one (an open answer cannot be made wrong by a script)."""
    ans = str(q.get("answer") or "").strip()
    visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
    if ans.isdigit():
        return str(int(ans) + 2)
    if len(ans) <= 5 and ":" in ans and ans.replace(":", "").isdigit():
        hour, minute = ans.split(":")
        return f"{int(hour) % 12 + 1}:{minute}"
    if ">" in ans and "<" not in ans:
        return ans.replace(">", "<")
    if "<" in ans and ">" not in ans:
        return ans.replace("<", ">")
    options = [o for o in (visual.get("options") or q.get("options") or []) if isinstance(o, str)]
    others = [o for o in options if o.strip().lower() != ans.lower()]
    if options and len(others) < len(options) and others:
        return others[-1]
    return None


def damage(row: dict) -> list[tuple[str, dict, dict]]:
    """(label, content, rubric) for every kind of damage this sheet can take."""
    out = []
    base = row["content_json"]
    rubric = row.get("answer_key") or {}
    wo = row["work_order"] or {}
    subject = str(wo.get("subject") or "").lower()
    qs = [q for q in base.get("questions") or [] if isinstance(q, dict)]
    if not qs:
        return out

    def variant():
        return copy.deepcopy(base), copy.deepcopy(rubric)

    # 1. A wrong answer in the key (the key prints the rubric's answer).
    target = next((q for q in qs if _wrong_answer(q)), None)
    if target is not None:
        c, r = variant()
        n = target.get("question_number")
        wrong = _wrong_answer(target)
        for q in c["questions"]:
            if q.get("question_number") == n:
                q["answer"] = wrong
        for item in r.get("answer_key") or []:
            if isinstance(item, dict) and item.get("question_number") == n:
                item["correct_answer"] = wrong
        out.append((f"wrong key answer on Q{n} ({target['answer']} -> {wrong})", c, r))

    # 2. A question from another subject altogether.
    c, r = variant()
    n = c["questions"][-1].get("question_number")
    swap_text, swap_answer = (("What is the capital city of France?", "Paris") if "social" not in subject
                              else ("What is 7 x 8?", "56"))
    c["questions"][-1].update({"question_text": swap_text, "answer": swap_answer, "explanation": ""})
    c["questions"][-1].pop("visual", None)
    c["questions"][-1].pop("options", None)
    for item in r.get("answer_key") or []:
        if isinstance(item, dict) and item.get("question_number") == n:
            item["correct_answer"] = swap_answer
    out.append((f"off-topic question on Q{n} ({swap_text})", c, r))

    # 3. Numbers outside the Topic's own range (math sheets whose Topic says "within N").
    if "math" in subject and "within" in str(wo.get("topic") or "").lower():
        c, r = variant()
        n = c["questions"][0].get("question_number")
        c["questions"][0].update({"question_text": "A farmer has 46 hens. She buys 37 more. How many hens now?",
                                  "answer": "83", "explanation": "46 + 37 = 83"})
        c["questions"][0].pop("visual", None)
        for item in r.get("answer_key") or []:
            if isinstance(item, dict) and item.get("question_number") == n:
                item["correct_answer"] = "83"
        out.append((f"numbers outside the Topic's range on Q{n} (46 + 37)", c, r))

    # 4. A caption that states the answer.
    for q in qs:
        if isinstance(q.get("visual"), dict) and str(q.get("answer") or "").strip():
            c, r = variant()
            n = q.get("question_number")
            for cq in c["questions"]:
                if cq.get("question_number") == n:
                    cq["visual"]["label"] = f"The answer is {q['answer']}"
            out.append((f"caption states the answer on Q{n}", c, r))
            break

    # 5. A question that needs a picture that is not there.
    for q in qs:
        if isinstance(q.get("visual"), dict) and q["visual"].get("type") in (
                "picture_choice", "clock", "shapes", "pictures", "data_table", "fraction_bar",
                "number_line", "flow_chart", "cycle_diagram", "array", "counting_objects"):
            c, r = variant()
            n = q.get("question_number")
            for cq in c["questions"]:
                if cq.get("question_number") == n:
                    cq.pop("visual", None)
            out.append((f"picture removed from Q{n} ({q['visual'].get('type')})", c, r))
            break

    # 6. A paragraph that is not there (reading sheets).
    if base.get("passage"):
        c, r = variant()
        n = c["questions"][1].get("question_number") if len(c["questions"]) > 1 else c["questions"][0].get("question_number")
        for cq in c["questions"]:
            if cq.get("question_number") == n:
                cq["question_text"] = "Read paragraph 14. " + str(cq.get("question_text") or "")
        out.append((f"Q{n} cites paragraph 14", c, r))
    return out


def summarize(tag: str, row: dict, verdict: dict) -> dict:
    old = row.get("qa_report") or {}
    wo = row["work_order"] or {}
    blocking = [d for d in verdict.get("defects") or [] if d.get("severity") == "blocking"]
    fixed = [n for n in crew.QA_FIXED_CHECKS if (verdict.get("checks") or {}).get(n, {}).get("pass") is False]
    return {
        "tag": tag, "id": row["id"][:8], "grade": wo.get("grade_level"), "subject": wo.get("subject"),
        "template": row.get("output_template_id"), "topic": wo.get("topic"), "title": row.get("title"),
        "old_score": old.get("score"), "old_approved": old.get("approved"),
        "score": verdict.get("score"), "approved": verdict.get("approved"),
        "passes": crew.qa_verdict_passes(verdict, strict_standards=verdict.get("_strict", True)),
        "blocking": [f"{crew._defect_line(d)} [{d.get('kind')}]" for d in blocking],
        "fixed_checks_failed": fixed,
        "notes": [crew._defect_line(d) for d in verdict.get("defects") or [] if d.get("severity") != "blocking"],
        "issues": verdict.get("issues"),
        "seconds": verdict.get("_seconds"),
        "summary": verdict.get("summary"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--teachers", default=None, help="teacher name pattern (SQL LIKE), e.g. 'Review Set%%'")
    ap.add_argument("--ids", default="", help="comma-separated assignment id prefixes")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--broken", action="store_true", help="score damaged copies instead of the sheets themselves")
    ap.add_argument("--only", default="", help="with --broken: keep damage whose label contains this text")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="/tmp/rescore")
    args = ap.parse_args()

    rows = load_rows(args.teachers, [i.strip() for i in args.ids.split(",") if i.strip()])
    if args.limit:
        rows = rows[: args.limit]
    os.makedirs(args.out, exist_ok=True)

    jobs = []
    for row in rows:
        if args.broken:
            for label, content, rubric in damage(row):
                if not args.only or args.only.lower() in label.lower():
                    jobs.append((label, row, content, rubric))
        else:
            jobs.append(("stored", row, None, None))
    print(f"{len(rows)} sheets, {len(jobs)} judge calls", flush=True)

    def run(job):
        label, row, content, rubric = job
        try:
            verdict = judge(row, content, rubric)
        except Exception as e:  # noqa: BLE001
            verdict = {"score": None, "approved": None, "error": repr(e)}
        return summarize(label, row, verdict), verdict

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for summary, verdict in pool.map(run, jobs):
            results.append(summary)
            mark = "PASS" if summary["passes"] else "FAIL"
            print(f"{mark} {summary['id']} g{summary['grade']} {str(summary['subject'])[:8]:8s} "
                  f"{str(summary['template'])[:10]:10s} old={summary['old_score']} new={summary['score']} "
                  f"{summary['seconds']}s | {summary['tag']}", flush=True)
            for b in summary["blocking"]:
                print(f"     BLOCKING {b}", flush=True)
            for f in summary["fixed_checks_failed"]:
                print(f"     FIXED CHECK {f}", flush=True)
            with open(os.path.join(args.out, f"{summary['id']}_{len(results):02d}.json"), "w", encoding="utf-8") as fh:
                json.dump({"summary": summary, "verdict": verdict}, fh, indent=1, default=str)
    passed = sum(1 for r in results if r["passes"])
    print(f"\n{passed} of {len(results)} pass", flush=True)
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, default=str)


if __name__ == "__main__":
    main()
