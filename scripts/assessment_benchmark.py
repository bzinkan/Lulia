"""Offline, reproducible assessment cases from the repository's planning catalog.

Run from the repository root with python -m scripts.assessment_benchmark.
--prompts emits one JSON line per case for a generation comparison. --review
reads JSON lines {id, content, rubric} from a saved run. No model calls,
class records, or credentials are needed. Use synthetic assessments only.
--delivery checks key and point parity with synthetic items across the same cases.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from src.lms_agents.tools import assessment_plan as planner
from src.lms_agents.tools.assessment_quality import assess
from src.lms_agents.tools.quiz_key import key_issues
from src.lms_agents.tools.template_renderer import shape_brief

CATALOG = Path(__file__).resolve().parents[1] / "data/prebuilt_worksheets/standards_catalog.csv"


def cases(all_strands=False):
    """A single skill and a related set from the same domain, stable across CSV row reorderings."""
    groups = defaultdict(lambda: defaultdict(list))
    with CATALOG.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            groups[row["Grade / Course"], row["Subject"]][row["Domain / Strand"]].append(row)
    for (grade, subject), domains in sorted(groups.items()):
        domain = min(domains, key=lambda d: (-len(domains[d]), d))
        if all_strands:
            for other in sorted(set(domains) - {domain}):
                source = min(domains[other], key=lambda row: (row["Priority"], row["Standard Code"], row["ID"]))
                topic, code = source["Unit / Topic"], source["Standard Code"]
                order = {"output_template_id": "quiz_test", "grade_level": grade, "subject": subject,
                         "topic": topic, "standards_ids": [code],
                         "assessment_plan": {"purpose": "quiz", "skills": [{"name": topic, "code": code}]}}
                if source["Stage"].startswith("High School"):
                    order["course_name"] = grade
                yield {"id": "strand-" + source["ID"], "domain": other,
                       "work_order": {**order, "assessment_plan": planner.make_plan(order)}}
        rows = sorted(domains[domain], key=lambda row: (row["Priority"], row["Standard Code"], row["ID"]))
        selected = {}
        for row in rows:
            selected.setdefault(row["Unit / Topic"], row["Standard Code"])
        skills = [{"name": name, "code": code} for name, code in list(selected.items())[:4]]
        for purpose, goals in [("quiz", skills[:1]), ("unit_test", skills)]:
            request = {"purpose": purpose, "skills": goals}
            order = {"assessment_plan": request, "output_template_id": "quiz_test",
                     "grade_level": grade, "subject": subject, "topic": goals[0]["name"] if purpose == "quiz" else domain,
                     "standards_ids": [s["code"] for s in goals]}
            if rows[0]["Stage"].startswith("High School"):
                order["course_name"] = grade
            plan = planner.make_plan(order)
            yield {"id": f"{grade} | {subject} | {purpose}", "work_order": {**order, "assessment_plan": plan}}


def instructions(order):
    plan = order["assessment_plan"]
    shape = shape_brief("quiz_test", plan["question_count"], subject=order["subject"], grade=order["grade_level"],
                        codes=order["standards_ids"], assessment=plan)
    return shape + planner.writer_block(order)


def check_cases(catalog, all_strands=False):
    """Exercise grade routing and both prompts. This never scores imaginary classroom outcomes."""
    bands = Counter()
    families = Counter()
    if len(catalog) != (697 if all_strands else 216) or len({case["id"] for case in catalog}) != len(catalog):
        raise ValueError("Unexpected count or duplicate case. Review catalog changes.")
    for case in catalog:
        wo = case["work_order"]
        plan = wo["assessment_plan"]
        band = planner.grade_band(wo["grade_level"])
        family = planner.subject_family(wo["subject"], wo.get("course_name"))
        prompt = instructions(wo)
        if (not prompt or family == "generalist" or (wo.get("course_name") and band != "g912")
                or sum(s["question_count"] for s in plan["skills"]) != plan["question_count"]
                or sum(s["points"] for s in plan["skills"]) != plan["total_points"]
                or ("EVIDENCE SHAPE" in prompt) != (family in {"science", "social"})
                or any(s["code"] not in prompt for s in plan["skills"])
                or not planner.rubric_block(wo)):
            raise ValueError(f"Broken plan or prompt for {case['id']}")
        bands[band] += 1
        families[family] += 1
    return {"plan_and_prompt_cases": len(catalog), "by_grade_band": dict(bands), "by_family": dict(families)}


def check_delivery(catalog):
    """Test plumbing with synthetic items. The fixture deliberately makes no pedagogical claims."""
    from src.lms_agents.crews.assignment_crew import render_python_view
    from src.lms_agents.tools.answer_rules import grading_key, score_answer
    from src.lms_agents.tools.assignment_docx import sheet_parts
    from src.lms_agents.tools.google_exports import form_plan
    from src.lms_agents.tools.gradebook import category_for
    from src.lms_agents.tools.quiz_key import canonical_key
    from src.lms_agents.tools.template_renderer import is_reading

    total = 0
    for case in catalog:
        order = case["work_order"]
        plan = order["assessment_plan"]
        questions, entries = [], []
        for skill in plan["skills"]:
            count = skill["question_count"]
            for i in range(count):
                n = len(questions) + 1
                points = skill["points"] // count + (i < skill["points"] % count)
                questions.append({"question_number": n, "question_type": "short_answer", "skill": skill["name"],
                                  "question_text": f"Enter the test value for item {n}.", "points": points,
                                  "standard_code": skill["code"], "reasoning": "apply", "explanation": "PrivateKeyNote"})
                entries.append({"question_number": n, "correct_answer": str(100 + n), "points": points})
        content = {"title": "Delivery check", "questions": questions}
        if is_reading(order["standards_ids"]):
            content["passage"] = {"title": "Reading", "text": "This short passage tests delivery."}
        key = canonical_key(content, {"answer_key": entries[::-1]})
        row = {**order, "work_order": order, "content_json": content, "answer_key": key}
        teacher = render_python_view("quiz_test", content, key, None, True, order)
        student = render_python_view("quiz_test", content, key, None, False, order)
        word = sheet_parts(row)
        form = form_plan(row)
        # The first question is the unscored name field.
        items = [item["questionItem"]["question"]["grading"] for item in form["items"][1:] if "questionItem" in item]
        grades = grading_key(row)
        report = assess(content, plan, key)
        if (report["issues"] or "PrivateKeyNote" in student or teacher.count("PrivateKeyNote") != len(entries)
                or "PrivateKeyNote" in json.dumps(word) or "PrivateKeyNote" in json.dumps(form)
                or word["score_total"] != plan["total_points"] or key["total_points"] != plan["total_points"]
                or len(grades) != len(items) or len(items) != plan["question_count"]
                or category_for("quiz_test", "google_form", plan["purpose"]) != (
                    "quiz" if plan["purpose"] == "quiz" else "test")):
            raise ValueError(f"Delivery mismatch for {case['id']}. {report['issues']}")
        for entry, grade, google in zip(entries, grades, items):
            right = entry["correct_answer"]
            if (google.get("correctAnswers", {}).get("answers") != [{"value": right}]
                    or google["pointValue"] != grade["points"] or grade["points"] != entry["points"]
                    or score_answer(grade["question"], grade, right)["share"] != 1
                    or score_answer(grade["question"], grade, "-1")["share"] != 0):
                raise ValueError(f"Scoring mismatch in {case['id']} at question {entry['question_number']}")
        total += len(entries)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prompts", action="store_true")
    mode.add_argument("--delivery", action="store_true")
    mode.add_argument("--review", type=Path)
    parser.add_argument("--all-strands", action="store_true", help="Include every additional catalog strand")
    args = parser.parse_args()
    catalog = list(cases(args.all_strands))
    summary = check_cases(catalog, args.all_strands)
    if args.delivery:
        summary["synthetic_items_checked"] = check_delivery(catalog)
    if args.prompts:
        for case in catalog:
            print(json.dumps({**case, "instructions": instructions(case["work_order"])}))
    elif args.review:
        pending = {case["id"]: case["work_order"]["assessment_plan"] for case in catalog}
        with args.review.open(encoding="utf-8-sig") as saved:
            for line in saved:
                record = json.loads(line)
                case_id = record["id"]
                if case_id not in pending:
                    raise ValueError("Unknown or duplicate assessment case.")
                report = assess(record["content"], pending.pop(case_id), record["rubric"])
                report["issues"].extend(key_issues(record["content"], record["rubric"]))
                print(json.dumps({"id": case_id, **report}))
        if pending:
            raise ValueError(f"Missing {len(pending)} assessments. Do not compare partial runs.")
    else:
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
