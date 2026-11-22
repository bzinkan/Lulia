"""Compare grading models on sheets whose true answers are known (Phase 53).

    python scripts/grader_bakeoff.py --kit /tmp/grader_kit --scan /tmp/grader_kit/scan.pdf

The kit comes from scripts/grader_testkit.py. Each reader setup (model, image
detail, resolution) reads every sheet; the rules and one judge then mark what it
read. Each judge model also marks the answers the rules leave open, given the TRUE
writing, so a misread is never charged to the judge.

The number that decides is SILENT WRONG GRADES: Lulia gave the wrong credit and did
not flag it for the teacher. The recommendation is the cheapest setup with the
fewest of them. Nothing is written to the database (usage is counted in memory).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.lms_agents.crews import grading_crew as crew  # noqa: E402
from src.lms_agents.tools import llm_usage, scan_ingest as si  # noqa: E402
from src.lms_agents.tools.answer_matcher import judge_answers  # noqa: E402
from src.lms_agents.tools.answer_rules import _norm, grading_key, score_answer, tidy  # noqa: E402
from src.lms_agents.tools.ocr_processor import process_pages_with_vision  # noqa: E402

USAGE: list[dict] = []
llm_usage._insert = USAGE.append               # count every call here instead of in the database


def same_reading(read, written: str) -> bool:
    got, want = tidy(read), tidy(written)
    if not want:
        return not got
    squeeze = lambda t: _norm(t).replace(" ", "")
    return squeeze(got) == squeeze(want) or got.replace("³", "3") == want.replace("³", "3")


def load_pages(scan: str, kit: dict, dpi: int) -> dict[str, bytes]:
    """``{code: cleaned page}``, the same clean-up a real scan gets."""
    with open(scan, "rb") as handle:
        data = handle.read()
    by_code = {s["code"]: s for s in kit["sheets"]}
    out: dict[str, bytes] = {}
    for image in si.page_images(data, dpi=dpi):
        page = si.read_page(image, dpi=dpi)
        if page["status"] == "matched" and page["code"] in by_code:
            out[page["code"]] = si.jpeg(si.blank_private(page["upright"], by_code[page["code"]]["name_rect"],
                                                         page["page"], dpi=dpi))
    return out


def read_and_mark(sheet: dict, image: bytes, arm: dict) -> dict:
    key = grading_key({"questions": sheet["questions"]})
    questions = [item["question"] for item in key]
    started = time.time()
    with llm_usage.usage_context(agent=arm["label"]):
        reading = process_pages_with_vision([image], questions, model=arm["model"], detail=arm["detail"])
    seconds = time.time() - started
    with llm_usage.usage_context(agent=f"judge:{arm['label']}"):
        grades = crew._grade_responses(reading.get("responses", {}), key, reading.get("confidence", {}))
    rows = []
    for grade, answer in zip(grades, sheet["answers"]):
        expected = float(answer["credit"])
        given = float(grade["points_earned"]) / float(grade["points_possible"])
        rows.append({
            "sheet": sheet["sheet"], "n": answer["n"], "written": answer["write"], "read": grade["student_response"],
            "read_right": same_reading(grade["student_response"], answer["write"]), "expected": expected, "given": given,
            "flagged": grade["needs_review"], "decided_by": grade["decided_by"], "reason": grade["reason"],
        })
    return {"seconds": seconds, "rows": rows, "failed": bool(reading.get("failed"))}


def cost_of(label: str) -> float:
    """List price with no cache discount: this test sends the same pages to every
    setup, so later setups would look cheaper, and a real student's page is new."""
    return sum(llm_usage.estimate_cost_usd(row["model"], row["input_tokens"] + row["cache_read_tokens"],
                                           row["output_tokens"])
               for row in USAGE if row.get("agent") == label)


def run_reader(arm: dict, kit: dict, pages: dict[str, bytes], workers: int) -> dict:
    sheets = [s for s in kit["sheets"] if s["code"] in pages]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda s: read_and_mark(s, pages[s["code"]], arm), sheets))
    rows = [row for result in results for row in result["rows"]]
    wrong = [r for r in rows if r["given"] != r["expected"]]
    silent = [r for r in wrong if not r["flagged"]]
    return {
        "label": arm["label"], "sheets": len(sheets), "answers": len(rows),
        "read_right": sum(r["read_right"] for r in rows),
        "misread_unflagged": sum(1 for r in rows if not r["read_right"] and not r["flagged"]),
        "wrong_grades": len(wrong), "silent_wrong": len(silent),
        "false_credit": sum(1 for r in silent if r["given"] > r["expected"]),
        "flagged": sum(r["flagged"] for r in rows),
        "failed_reads": sum(result["failed"] for result in results),
        "cost_per_copy": cost_of(arm["label"]) / max(len(sheets), 1),
        "seconds_per_copy": statistics.median(result["seconds"] for result in results) if results else 0,
        "silent_detail": [{k: r[k] for k in ("sheet", "n", "written", "read", "expected", "given", "reason")} for r in silent],
    }


def run_judge(model: str, kit: dict) -> dict:
    """Every answer the rules leave open, marked from the TRUE writing."""
    label = f"judge-test:{model}"
    outcomes: list[dict] = []

    def one(sheet: dict) -> None:
        key = {item["question_number"]: item for item in grading_key({"questions": sheet["questions"]})}
        items, expected = [], {}
        for answer in sheet["answers"]:
            item = key[answer["n"]]
            if answer["write"] and score_answer(item["question"], item, answer["write"])["share"] is None:
                items.append({"n": answer["n"], "question": item["question"]["question_text"],
                              "key": item["correct_answer"], "also_accept": [], "scoring_notes": "",
                              "points": item["points"], "student_answer": answer["write"]})
                expected[answer["n"]] = float(answer["credit"])
        if not items:
            return
        with llm_usage.usage_context(agent=label):
            judged = judge_answers(items, model=model)
        for number, want in expected.items():
            got = judged.get(number)
            outcomes.append({"sheet": sheet["sheet"], "n": number, "want": want,
                             "got": got["share"] if got else None, "sure": bool(got and got["sure"]),
                             "reason": got["reason"] if got else ""})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one, kit["sheets"]))
    answered = [o for o in outcomes if o["got"] is not None]
    wrong = [o for o in answered if o["got"] != o["want"]]
    return {"model": model, "answers": len(outcomes), "right": len(answered) - len(wrong),
            "false_credit": sum(1 for o in wrong if o["got"] > o["want"]),
            "false_no_credit": sum(1 for o in wrong if o["got"] < o["want"]),
            "silent_wrong": sum(1 for o in wrong if o["sure"]),
            "unsure_or_missing": sum(1 for o in outcomes if o["got"] is None or not o["sure"]),
            "cost": cost_of(label), "wrong_detail": wrong}


def report(readers: list[dict], judges: list[dict], scan: str) -> str:
    lines = [f"# Grader test on {os.path.basename(scan)}", ""]
    if "simulated" in os.path.basename(scan).lower():
        lines += ["**Simulated handwriting.** This shows the test works. It does not show which model reads a child's "
                  "writing best, so do not choose a model from it.", ""]
    lines += ["Silent wrong = Lulia gave the wrong credit and did not flag it for the teacher.", "",
             "## Reading and marking", "",
             "| Setup | Read right | Wrong grades | Silent wrong | Flagged | Failed reads | Cost a copy | Seconds |",
             "|---|---|---|---|---|---|---|---|"]
    for r in readers:
        lines.append(f"| {r['label']} | {r['read_right']}/{r['answers']} | {r['wrong_grades']} | **{r['silent_wrong']}** "
                     f"| {r['flagged']} | {r['failed_reads']} | ${r['cost_per_copy']:.4f} | {r['seconds_per_copy']:.1f} |")
    lines += ["", "## Judge alone, on the true writing", "",
              "| Model | Right | Gave credit wrongly | Withheld credit wrongly | Silent wrong | Unsure | Cost |",
              "|---|---|---|---|---|---|---|"]
    for j in judges:
        lines.append(f"| {j['model']} | {j['right']}/{j['answers']} | {j['false_credit']} | {j['false_no_credit']} "
                     f"| **{j['silent_wrong']}** | {j['unsure_or_missing']} | ${j['cost']:.4f} |")
    if readers:
        best = min(readers, key=lambda r: (r["silent_wrong"], r["wrong_grades"], r["cost_per_copy"]))
        lines += ["", f"**Reader to use:** {best['label']} ({best['silent_wrong']} silent wrong, ${best['cost_per_copy']:.4f} a copy)."]
    if judges:
        best = min(judges, key=lambda j: (j["silent_wrong"], j["answers"] - j["right"], j["cost"]))
        lines.append(f"**Judge to use:** {best['model']} ({best['silent_wrong']} silent wrong).")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kit", required=True, help="the folder grader_testkit.py wrote")
    parser.add_argument("--scan", required=True, help="the filled-in sheets as one PDF")
    parser.add_argument("--readers", default="gpt-6.1-terra,gpt-6.2-sol")
    parser.add_argument("--details", default="auto,original")
    parser.add_argument("--dpis", default="150,220")
    parser.add_argument("--judges", default="gpt-6-luna,gpt-6.1-terra,gpt-6.2-sol")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", default=None, help="where to write report.md and results.json (default: the kit)")
    args = parser.parse_args()

    with open(os.path.join(args.kit, "truth.json"), encoding="utf-8") as handle:
        kit = json.load(handle)
    judge_list = [m.strip() for m in args.judges.split(",") if m.strip()]
    os.environ["ANTHROPIC_GRADE_MODEL"] = judge_list[0]     # the judge behind every reader setup

    readers: list[dict] = []
    for dpi in [int(d) for d in args.dpis.split(",")]:
        pages = load_pages(args.scan, kit, dpi)
        print(f"{dpi} dpi: {len(pages)} of {len(kit['sheets'])} sheets found in the scan", flush=True)
        for model in [m.strip() for m in args.readers.split(",") if m.strip()]:
            for detail in [d.strip() for d in args.details.split(",") if d.strip()]:
                arm = {"model": model, "detail": detail, "label": f"{model} / {detail} / {dpi} dpi"}
                readers.append(run_reader(arm, kit, pages, args.workers))
                last = readers[-1]
                print(f"  {arm['label']}: read {last['read_right']}/{last['answers']}, "
                      f"{last['silent_wrong']} silent wrong, ${last['cost_per_copy']:.4f} a copy", flush=True)
    judges = [run_judge(model, kit) for model in judge_list]

    text = report(readers, judges, args.scan)
    out = args.out or args.kit
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as handle:
        handle.write(text)
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as handle:
        json.dump({"readers": readers, "judges": judges, "total_cost": sum(float(r.get("cost_usd") or 0) for r in USAGE)},
                  handle, ensure_ascii=False, indent=1)
    print("\n" + text)
    print(f"Total model cost: ${sum(float(r.get('cost_usd') or 0) for r in USAGE):.2f}")


if __name__ == "__main__":
    main()
