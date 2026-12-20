"""Question-level results from the approved papers of one teacher's sheet and class."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import re
from uuid import UUID

from src.lms_agents.tools import answer_matcher, answer_rules, gradebook
from src.lms_agents.tools.class_materials import kind_of
from src.lms_agents.tools.grade_review import CREDIT_LINE, review_state
from src.lms_agents.tools.quiz_key import scoring_rules, selected_positions

CREDIT_PERCENT = 100 * Decimal(str(CREDIT_LINE))
MIN_PAPERS = 5
MIN_SAME = 3
MIN_SHARE = 0.25
MAX_APPROVE_BATCH = 200  # grading.ApproveMany's request limit
MAX_CHIPS = 4
MAX_SINGLE_ANSWER = 40

# Case and punctuation can carry meaning in notation (Co/CO, x!/x, x=2/y=2).
_NOTATION = re.compile(r"[=\\^_{}|<>±×÷∑√]|[)\dA-Za-z]!(?:\s|$)|\b(?:[A-Z][a-z]?\d*){2,}\b")
_MANUAL_SCORE = re.compile(r"\([^()]* pts\)")


def _answer_group(text: str, symbolic: bool) -> str:
    if symbolic or _NOTATION.search(text):
        return "literal:" + text
    number = answer_rules.parse_number(text)
    if number is not None:
        return f"number:{number.value}:{number.unit}"
    return "words:" + answer_matcher._same(text)


def _group_id(n, group, key):
    parts = json.dumps([n, group, key], ensure_ascii=False, separators=(",", ":"))
    return sha256(parts.encode()).hexdigest()


def _paper_order(paper):
    return paper["name"].casefold(), paper["submission_id"]


def _choice_evidence(item, rows):
    """Show a possible explanation only for repeated, identifiable wrong choices.
    The label comes from the authored question, never from a student's response.
    """
    from src.lms_agents.tools.assessment_quality import _choices

    question = item["question"]
    notes = question.get("misconceptions")
    if question.get("question_type") not in ("multiple_choice", "multi_select") or not isinstance(notes, list):
        return []
    options = _choices(question)
    if len(notes) != len(options) or not all(options) or len(set(options)) != len(options):
        return []
    key = selected_positions(question, item["correct_answer"])
    if not key or any(notes[i] for i in key):
        return []
    counts = Counter()
    for row in rows:
        if row["points_earned"] >= row["points_possible"]:
            continue
        picked = selected_positions(question, row["student_response"])
        if picked:
            counts.update(picked - key)
    return [{"choice": chr(65 + i), "students": count, "possible_reason": notes[i].strip()}
            for i, count in counts.most_common() if count >= MIN_SAME and count >= MIN_SHARE * len(rows)
            and isinstance(notes[i], str) and notes[i].strip()]


def review_priority(questions):
    """Use the same evidence threshold on the class card and on a single skill's follow-up."""
    eligible = []
    for q in questions:
        # Legacy manual scores can support a single practice prompt when the
        # current key exists. A class plan or comparison needs the saved key too.
        conflict = any(issue["reason"] != "unverified_key" for issue in q.get("checks", ()))
        if q["old_key"] or conflict or q["marked"] < MIN_PAPERS or q["marked"] - q["right"] < MIN_SAME:
            continue
        shared = next((answer for answer in q["answers"] if answer["shared"]), None)
        if shared or q["needs_look"] or q.get("choice_evidence"):
            eligible.append((q, shared))
    return max(eligible, key=lambda pair: (pair[1]["students"] if pair[1] else 0,
                                         pair[0]["possible"] - pair[0]["earned"], -pair[0]["n"]), default=None)


def _evidence_gaps(selected, unmarked):
    """Only comparable marks count for a class plan or a follow-up chart."""
    gaps = []
    for q in selected:
        gaps.extend(q["checks"])
        if q["distinct_papers"] < MIN_PAPERS:
            gaps.append({"reason": "too_few", "n": q["n"], "marked": q["distinct_papers"],
                         "required": MIN_PAPERS})
    if len(selected) < 2:
        # Point to an available second item before asking for another assessment.
        gaps.append({"reason": "too_few", "n": unmarked[0], "marked": 0, "required": MIN_PAPERS}
                    if unmarked else {"reason": "one_question"})
    return gaps


def _skill_results(items, questions, grades):
    """Weight by actual available points. An unmarked question contributes neither a zero nor a paper."""
    groups = {}
    for result in questions:
        n = result["n"]
        q = items[n]["question"]
        skill = q.get("skill")
        code = q.get("standard_code")
        skill = " ".join(skill.split()) if isinstance(skill, str) else ""
        code = code.strip() if isinstance(code, str) else ""
        if not (skill or code):
            continue
        group = groups.setdefault((skill.casefold(), code),
                                  {"name": skill or code, "code": code, "items": [], "unmarked": []})
        if result["marked"]:
            group["items"].append(result)
        else:
            group["unmarked"].append(n)
    out = []
    for group in groups.values():
        selected = group.pop("items")
        if not selected:
            continue
        gaps = _evidence_gaps(selected, group.pop("unmarked"))
        numbers = [q["n"] for q in selected]
        marks = [row for n in numbers for row in grades[n]]
        papers = len({row["submission_id"] for row in marks})
        earned = sum(row["points_earned"] for row in marks)
        possible = sum(row["points_possible"] for row in marks)
        old = sum(q["old_key"] for q in selected)
        priority = review_priority(selected) if not old else None
        needs_look = 100 * earned < CREDIT_PERCENT * possible
        # A single repeated error can merit a look. Planning for the class needs
        # corroboration on a second scored question, with today's key on each.
        ready = priority and needs_look and not gaps
        evidence = None
        if ready:
            # A teacher can set aside one paper and approve another with identical
            # scores, or make two corrections that cancel out. Bind the preview to
            # the exact included marks, without hashing names or student answers.
            snapshot = [group["name"], group["code"], papers, [
                [q["n"], q["text"], q["key"], q["marked"], q["right"], q["earned"], q["possible"],
                 sorted(row["mark_revision"] for row in grades[q["n"]])]
                for q in selected]]
            evidence = sha256(json.dumps(snapshot, ensure_ascii=False).encode()).hexdigest()
        out.append({**group, "questions": numbers, "papers": papers, "marked": len(marks),
                    "earned": float(earned), "possible": float(possible),
                    "percent": float(round(100 * earned / possible, 1)),
                    "needs_look": needs_look, "planning_evidence": evidence,
                    "limited": bool(gaps), "evidence_gaps": gaps,
                    "old_key": old, "follow_up": priority[0]["n"] if priority else None})
    return sorted(out, key=lambda group: (group["percent"], group["questions"][0]))


def _question(item, rows, counted):
    n, key = item["question_number"], item["correct_answer"]
    question = item["question"]
    rules = scoring_rules(question)
    literal = bool(item.get("symbolic_answer") or rules["case_sensitive"] or rules["punctuation_sensitive"])
    rubric = item.get("analytic_rubric") or {}
    result = {
        "n": n, "text": question.get("question_text") or f"Question {n}",
        "has_drawing": bool(question.get("visual")), "key": key, "points": item["points"],
        "rubric": bool(rubric), "marked": len(rows), "papers": [],
        "right": 0, "part": 0, "wrong": 0, "blank": 0, "scored_only_zero": 0,
        "earned": 0, "possible": 0, "criteria": [], "answers": [], "others": 0,
    }
    groups = defaultdict(list)
    criterion_scores = defaultdict(list)
    paper_counts = Counter(row["submission_id"] for row in rows)
    result["distinct_papers"] = len(paper_counts)
    # The effective max is authoritative for authored items. Legacy marks can
    # have an implicit default of one point and no recorded max to compare.
    has_points = bool(rubric or question.get("points") is not None or item.get("key_points"))
    maximum = Decimal(str(item["points"]))
    current_key = answer_rules.has_key(key)
    affected = {}
    problems = defaultdict(set)
    for row in rows:
        earned, possible = row["points_earned"], row["points_possible"]
        result["earned"] += earned
        result["possible"] += possible
        sid = row["submission_id"]
        paper = {"submission_id": sid, "name": row["name"], "n": n}
        recorded = (row["correct_answer"] or "").strip()
        issues = []
        if not current_key:
            issues.append("missing_key")
        elif not answer_rules.has_key(recorded):
            issues.append("unverified_key")
        elif recorded != key.strip():
            issues.append("old_key")
        if has_points and possible != maximum:
            issues.append("different_points")
        if paper_counts[sid] > 1:
            issues.append("duplicate")
        for issue in issues:
            problems[issue].add(sid)
            if issue != "missing_key":
                # A full-credit mark may have been earned against an earlier key.
                affected[sid] = paper
        for criterion_id, score in (row["criterion_scores"] or {}).items():
            if type(score) is int:
                criterion_scores[criterion_id].append(score)
        if earned >= possible:
            result["right"] += 1
            continue
        result["papers"].append(paper)
        wrote = " ".join((row["student_response"] or "").split())
        score_only = row["submission_method"] == "manual" and (not wrote or _MANUAL_SCORE.fullmatch(wrote))
        blank = not wrote or answer_rules._norm(wrote) in answer_rules._BLANK_WORDS
        if earned > 0:
            bucket = "part"
        elif score_only:
            bucket = "scored_only_zero"
        else:
            bucket = "blank" if blank else "wrong"
        result[bucket] += 1
        if not (rubric or blank or score_only):
            group = _answer_group(wrote, literal)
            groups[group].append((wrote, paper))

    result["old_key"] = len(problems.get("old_key", ()))
    result["key_verified"] = bool(rows) and not any(
        reason in problems for reason in ("missing_key", "unverified_key", "old_key"))
    result["checks"] = [{"reason": reason, "n": n, "count": len(problems[reason])}
                        for reason in sorted(problems)]
    result["check_papers"] = sorted(affected.values(), key=_paper_order)
    result["papers"].sort(key=_paper_order)
    if not result["checks"] and len(rows) >= MIN_PAPERS:
        result["choice_evidence"] = _choice_evidence(item, rows)
    result["needs_look"] = result["possible"] > 0 and 100 * result["earned"] < CREDIT_PERCENT * result["possible"]
    result["earned"], result["possible"] = float(result["earned"]), float(result["possible"])
    for criterion in rubric.get("criteria", []):
        scores = criterion_scores[criterion["id"]]
        result["criteria"].append({"label": criterion["label"], "max_points": criterion["max_points"],
                                   "average": round(sum(scores) / len(scores), 1) if scores else None})

    patterns = []
    for group, entries in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0])):
        students = len(entries)
        spellings = Counter(wrote for wrote, _ in entries)
        wrote = min(spellings, key=lambda text: (-spellings[text], text))
        shared = counted >= MIN_PAPERS and students >= MIN_SAME and students >= MIN_SHARE * counted
        papers = sorted((paper for _, paper in entries), key=_paper_order)
        gid = _group_id(n, group, key)
        if shared:
            patterns.append({"id": gid, "label": None, "questions": [n], "students": students,
                             "example": {"n": n, "wrote": wrote, "key": key}, "papers": papers})
        if len(result["answers"]) < MAX_CHIPS and (students >= 2 or len(wrote) <= MAX_SINGLE_ANSWER):
            result["answers"].append({"id": gid, "wrote": wrote, "students": students, "shared": shared,
                                      "label": None, "papers": papers})
        else:
            result["others"] += students
    return result, patterns


def apply_readings(summary, labels):
    """Apply saved {group_id: {label: words or None}} to an unlabelled build result."""
    def reading(gid):
        return (labels.get(gid) or {}).get("label")

    questions = [{**q, "answers": [{**a, "label": reading(a["id"])} for a in q["answers"]]}
                 for q in summary["questions"]]
    merged = {}
    for pattern in summary["patterns"]:
        label = reading(pattern["id"])
        key = ("label", label.casefold()) if label else ("group", pattern["id"])
        if key not in merged:
            merged[key] = {**pattern, "label": label, "questions": set(), "papers": {}}
        row = merged[key]
        row["questions"].update(pattern["questions"])
        for paper in pattern["papers"]:
            row["papers"].setdefault(paper["submission_id"], paper)

    patterns = []
    for row in merged.values():
        papers = sorted(row["papers"].values(), key=_paper_order)
        patterns.append({**row, "questions": sorted(row["questions"]), "papers": papers, "students": len(papers)})
    patterns.sort(key=lambda p: (-p["students"], p["questions"], p["id"]))
    return {**summary, "patterns": patterns, "questions": questions,
            "to_name": sum(p["id"] not in labels for p in summary["patterns"])}


def build(cur, teacher_id, assignment_id, class_id, *, include_origin=True):
    """Count approved, effective marks. The caller supplies a dictionary cursor."""
    teacher_id, assignment_id, class_id = map(str, (teacher_id, assignment_id, class_id))
    summary, marks, origin = _assessment(cur, teacher_id, assignment_id, class_id)
    if include_origin and origin:
        comparison = _followup_comparison(cur, teacher_id, summary, marks, origin)
        if comparison:
            summary["followup_comparison"] = comparison
    return summary


def _assessment(cur, teacher_id, assignment_id, class_id):
    cur.execute(
        """SELECT a.title, a.questions, a.answer_key, a.content_json, a.key_corrections, a.output_template_id,
                  a.work_order->'review_origin' AS review_origin,
                  a.work_order->>'delivery' AS delivery, a.work_order->>'sheet_job' AS job,
                  a.work_order->'assessment_plan'->>'purpose' AS purpose,
                  a.work_order ? 'class_game_id' AS game
             FROM assignments a JOIN classes c ON c.teacher_id = a.teacher_id
            WHERE a.teacher_id = %s::uuid AND a.assignment_id = %s::uuid AND c.class_id = %s::uuid""",
        (teacher_id, assignment_id, class_id),
    )
    assignment = cur.fetchone()
    if assignment is None:
        raise LookupError("Sheet or class not found.")
    cur.execute(
        """SELECT s.submission_id::text, s.student_id::text, s.submission_method, s.status, s.approved_at,
                  COALESCE(NULLIF(st.display_name, ''), NULLIF(s.student_name, ''), 'Student') AS name
             FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
             LEFT JOIN students st ON st.student_id = s.student_id AND st.class_id = %s::uuid
            WHERE a.teacher_id = %s::uuid AND s.assignment_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
            ORDER BY CASE WHEN s.approved_at IS NULL THEN s.status = 'graded' END,
                     CASE WHEN s.approved_at IS NULL THEN st.class_number END NULLS LAST,
                     CASE WHEN s.approved_at IS NULL THEN s.created_at END,
                     s.created_at DESC NULLS LAST, s.submission_id""",
        (class_id, teacher_id, assignment_id, class_id),
    )
    waiting = {"needs": 0, "ready": 0, "first_id": None, "ready_ids": []}
    newest = {}
    for paper in cur.fetchall():
        state = review_state(paper["status"], paper["approved_at"])
        if state != "approved":
            waiting["ready" if state == "ready" else "needs"] += 1
            if waiting["first_id"] is None:
                waiting["first_id"] = paper["submission_id"]
            if state == "ready" and len(waiting["ready_ids"]) < MAX_APPROVE_BATCH:
                waiting["ready_ids"].append(paper["submission_id"])
        elif paper["student_id"]:
            newest.setdefault(paper["student_id"], paper)

    book = gradebook.marks_on_papers(cur, [p["submission_id"] for p in newest.values()])
    kept = {p["submission_id"]: p for p in newest.values() if not book.get(p["submission_id"], {}).get("status")}
    grades = defaultdict(list)
    totals = defaultdict(lambda: [0, 0])
    if kept:
        cur.execute(
            """SELECT submission_id::text, mark_revision::text, question_number, student_response, correct_answer,
                      points_earned, points_possible, criterion_scores
                 FROM grades WHERE submission_id = ANY(%s::uuid[]) AND question_number IS NOT NULL
                   AND points_possible > 0 AND points_earned IS NOT NULL ORDER BY question_number, submission_id""",
            (list(kept),),
        )
        for row in cur.fetchall():
            sid = row["submission_id"]
            grades[row["question_number"]].append({**kept[sid], **row})
            totals[sid][0] += row["points_earned"]
            totals[sid][1] += row["points_possible"]

    under, percentages = [], []
    for sid, (earned, possible) in totals.items():
        percent = 100 * earned / possible
        percentages.append(percent)
        if percent < CREDIT_PERCENT:
            paper = kept[sid]
            under.append({"submission_id": sid, "name": paper["name"], "student_id": paper["student_id"],
                          "percent": float(round(percent, 1))})
    under.sort(key=lambda p: (p["percent"], _paper_order(p)))
    items = {item["question_number"]: item for item in answer_rules.grading_key(assignment)}
    key = assignment.get("answer_key")
    entries = key.get("answer_key") if isinstance(key, dict) else key
    for entry in entries if isinstance(entries, list) else ():
        if isinstance(entry, dict) and entry.get("points") is not None:
            n = answer_rules._question_number(entry.get("question_number", entry.get("n")))
            if n in items:
                items[n]["key_points"] = True
    # A manual or older paper can have a numbered mark outside today's key. Retain the score and review link.
    for n, rows in grades.items():
        if n not in items:
            items[n] = {"question_number": n, "correct_answer": "", "question": {}, "points": float(rows[0]["points_possible"])}
    questions, patterns = [], []
    for n in sorted(items) if totals else ():
        result, shared = _question(items[n], grades[n], len(totals))
        questions.append(result)
        patterns.extend(shared)
    patterns.sort(key=lambda p: (-p["students"], p["questions"], p["id"]))
    summary = {
        "assignment_id": assignment_id, "class_id": class_id, "title": assignment["title"],
        "kind": kind_of(assignment["output_template_id"], assignment["delivery"], assignment["job"], assignment["game"]),
        "purpose": assignment.get("purpose") if assignment["output_template_id"] == "quiz_test" else None,
        "waiting": waiting, "left_out": len(newest) - len(kept), "counted": len(totals),
        "average": float(round(sum(percentages) / len(percentages), 1)) if percentages else None,
        "credit_line_percent": float(CREDIT_PERCENT), "under": under,
        "questions": questions, "patterns": patterns, "to_name": len(patterns),
        "skills": _skill_results(items, questions, grades),
    }
    origin = assignment.get("review_origin") if assignment["output_template_id"] == "exit_ticket" else None
    return summary, grades, origin


def _followup_comparison(cur, teacher_id, current, current_marks, origin):
    """Read each assessment once. Never equate unpublished, untagged or different skills."""
    from src.lms_agents.tools.lulia_ask import _MATERIAL

    if not isinstance(origin, dict) or origin.get("class_id") != current["class_id"]:
        return None
    number = origin.get("question_number")
    if type(number) is not int or number < 1:
        return None
    try:
        aid = str(UUID(str(origin.get("assignment_id"))))
    except ValueError:
        return None
    if aid == current["assignment_id"]:
        return None
    # Work-order metadata is a reference, never authorization to read a sheet.
    cur.execute(f"""SELECT 1 FROM assignments a WHERE {_MATERIAL}
                     AND a.assignment_id = ANY(%(sheets)s::uuid[])""",
                {"class": current["class_id"], "teacher": teacher_id, "sheets": [aid, current["assignment_id"]]})
    if len(cur.fetchall()) != 2:
        return None
    original, original_marks, _ = _assessment(cur, teacher_id, aid, current["class_id"])
    before = next((s for s in original["skills"] if number in s["questions"]), None)
    result = {"assignment_id": aid, "question_number": number}
    if not before:
        return {**result, "gaps": [{"side": "before", "reason": "no_original"}]}
    result["skill"] = before["name"]
    after = next((s for s in current["skills"] if s["code"] == before["code"]
                  and s["name"].casefold() == before["name"].casefold()), None)
    gaps = [{"side": "before", **gap} for gap in before["evidence_gaps"]]
    if after:
        gaps.extend({"side": "after", **gap} for gap in after["evidence_gaps"])
    else:
        gaps.append({"side": "after", "reason": "skill_mismatch" if current["counted"] else "no_marks"})
    if gaps:
        return {**result, "gaps": gaps}

    def counts(summary, skill):
        questions = [q for q in summary["questions"] if q["n"] in skill["questions"]]
        return {"papers": skill["papers"], "questions": len(questions),
                "full_credit": sum(q["right"] for q in questions), "marked": skill["marked"]}

    def complete(marks, skill):
        return set.intersection(*({row["student_id"] for row in marks[n]} for n in skill["questions"]))

    # Compare response totals, never individual growth. Only this
    # coverage count leaves the comparison, never a roster or matched scores.
    both = complete(original_marks, before) & complete(current_marks, after)
    return {**result, "before": counts(original, before), "after": counts(current, after),
            "complete_on_both": len(both)}
