"""What a teacher can trust about a sheet (chat-first Phase 4).

A generated sheet's answer key was checked by the QA judge (``qa_report.score``);
a refined sheet's changed answers were Haiku-checked (``qa_report.refine``) on
top of that; a shelf copy with editable content has had neither until the
teacher prints, when ``check_assignment_key`` runs Haiku over every answer and
stores ``qa_report.key_check``. ``trust_summary`` turns that into the one line
the Create pane shows next to Print.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from psycopg2.extras import Json

log = logging.getLogger(__name__)

LIBRARY_SOURCE = "worksheet_library"
DIAGRAM_SOURCE = "diagram_library"   # a Label the Diagram activity: its key is the drawing's own labels


def review_issues(qa: dict) -> list[str]:
    """What is still unresolved on this version. A key check cannot clear a content defect."""
    defects = [d for d in qa.get("defects") or [] if isinstance(d, dict) and d.get("severity") == "blocking"]
    # Rechecking one answer cannot certify a failed review of the whole assessment.
    issues = []
    for d in defects:
        where = f"Question {d['question']}" if d.get("question") else "This material"
        what = d.get("what") or str(d.get("kind") or "needs review").replace("_", " ")
        issues.append(f"{where} — {what}")
    for name, check in (qa.get("checks") or {}).items():
        if not isinstance(check, dict) or check.get("pass") is not False:
            continue
        if name in ("assessment_key", "assessment_plan") or (not defects and qa.get("approved") is False):
            issues.append(str(check.get("notes") or name.replace("_", " ")))
    if not issues and not defects and qa.get("approved") is False:
        issues.append("The review did not pass. Check the questions and answers before use.")
    if not issues and qa.get("score") == 0:
        issues.append("The answer check did not finish. Check the key again.")
    return list(dict.fromkeys(issues))


def saved_key_issues(row: dict) -> list[str]:
    """Validate the stored mapping before effective-key lookup can hide duplicate or missing rows."""
    if row.get("output_template_id") != "quiz_test" or (row.get("qa_report") or {}).get("from_file"):
        return []
    key, content = row.get("answer_key"), row.get("content_json")
    if not isinstance(content, dict):
        return []
    if not (row.get("work_order") or {}).get("assessment_plan") and not (isinstance(key, dict) and "answer_key" in key):
        return []  # A historical sheet may have only inline answers.
    from src.lms_agents.tools.quiz_key import key_issues
    return key_issues(content, key)


def assessment_hold(row: dict) -> str | None:
    """Keep a failed generated assessment editable, without distributing a broken copy."""
    if row.get("output_template_id") != "quiz_test":
        return None
    qa = row.get("qa_report") or {}
    if not isinstance(qa, dict) or qa.get("from_file"):
        return None
    if problems := saved_key_issues(row):
        return "Review this assessment before sharing it. " + problems[0][:280]
    issues = review_issues(qa)
    if issues:
        return "Review this assessment before sharing it. " + issues[0][:280]
    if (qa.get("key_check") or {}).get("problems"):
        return "Review the flagged answers before sharing this assessment."
    return None


def trust_summary(qa_report, *, has_content: bool, source: str | None, template_id: str | None = None) -> dict:
    qa = qa_report if isinstance(qa_report, dict) else {}
    key = qa.get("key_check") if isinstance(qa.get("key_check"), dict) else None
    score = qa.get("score")
    try:
        score_int = int(round(float(score))) if score is not None else None
    except (TypeError, ValueError):
        score_int = None
    problems = len(key.get("problems") or []) if key else 0
    # The judge read the sheet as it was: words the teacher wrote since then have not been checked (Phase 112).
    edit = qa.get("edit") if isinstance(qa.get("edit"), dict) else {}
    own_words = bool(edit.get("changed") or edit.get("added"))
    checked = bool(key) or (score_int is not None and not own_words) or source == DIAGRAM_SOURCE
    # Slides to teach from have a check of their own (Phase 130). One made before it carries the score of the sheet it
    # came from, which was never about the slides.
    slides = qa.get("deck_check") if isinstance(qa.get("deck_check"), dict) else None
    guide = qa.get("guide") if isinstance(qa.get("guide"), dict) else None          # a teacher guide on Create (Phase 132)
    from_file = qa.get("from_file") if isinstance(qa.get("from_file"), dict) else None    # a quiz read from the teacher's file (Phase 162)
    terms = qa.get("key_terms") if isinstance(qa.get("key_terms"), dict) else None      # key terms (Phase 184)
    look_at = []
    if terms is not None:
        # Every definition was given a verdict by a checker of the other family; what it held back was taken out.
        checked, score_int, has_content = bool(terms.get("checked")), None, False
        look_at = [{"slide": None, "what": str(c)} for c in terms.get("check_these") or [] if c]
        problems = len(look_at)
        label = ("Definitions not checked. Read them before class" if not checked
                 else f"Definitions checked · {problems} to look at" if problems else "Definitions checked")
    elif guide is not None:
        checked, score_int = bool(guide.get("checked")), None
        look_at = [{"slide": None, "what": str(c)} for c in guide.get("check_these") or [] if c]
        problems = len(look_at)
        label = ("Guide not checked. Read it before class" if not checked
                 else f"Guide checked · {problems} to look at" if problems else "Guide checked")
    elif slides is not None:
        checked, score_int = bool(slides.get("checked")), None
        look_at = [c for c in slides.get("check_these") or [] if isinstance(c, dict) and c.get("what")]
        problems = len(look_at)
        label = ("Slides not checked. Read them before class" if not checked
                 else f"Slides checked · {problems} to look at" if problems else "Slides checked")
    elif isinstance(qa.get("deck"), dict):
        score_int = None
        label = "Questions checked with the sheet · teaching slides not checked"
    elif source == DIAGRAM_SOURCE:
        label = "Answers are the drawing's own labels"
    elif key and (key.get("incomplete") or key.get("note") == "key check unavailable"
                  or key.get("checked") == 0 or (key.get("ok") is False and not problems)):
        # Older unavailable checks claimed ok=True and the full question count.
        checked, score_int = False, None
        label = "Answer key check incomplete. Check again before use."
    elif key:
        label = "Answer key checked" + (f" · {problems} to look at" if problems else "")
    elif own_words:
        label = "Edited by you · key not checked again"
    elif from_file is not None:
        # The words are the teacher's own. The answers are their key's, or Lulia's: those are said to be Lulia's,
        # and what it doubts is listed. A key of the teacher's with nothing doubted needs no second check.
        look_at = [{"slide": None, "what": f"Question {c.get('question')}: {c.get('what')}"}
                   for c in from_file.get("check_these") or [] if isinstance(c, dict) and c.get("what")]
        problems = len(look_at)
        own_key = from_file.get("key_from") == "file"
        checked, score_int = own_key and not problems, None
        label = ("From your file · answers from its key" if own_key
                 else "From your file · Lulia worked out the answers" if from_file.get("key_from") == "lulia"
                 else "From your file · Lulia worked out some answers") + (f" · {problems} to check" if problems else "")
    elif score_int is not None:
        label = f"Quality {score_int} · key checked by the judge"
    elif source == LIBRARY_SOURCE:
        label = "From the Worksheet Library" + ("" if has_content else " · fixed copy")
    else:
        label = "Key not checked yet"
    if has_content and not (from_file or guide or slides or terms or qa.get("deck")):
        issues = review_issues(qa)
        if issues:
            checked = False
            problems += len(issues)
            label = "Needs review before use"
            look_at.extend({"slide": None, "what": issue} for issue in issues)
        for problem in (key or {}).get("problems") or []:
            if isinstance(problem, dict):
                number = problem.get("question_number") or problem.get("question")
                look_at.append({"slide": None, "what": f"Question {number or '?'} — " +
                                str(problem.get("issue") or problem.get("reason") or "check the answer.")})
    from src.lms_agents.tools.science_drawings import missing_note
    if pictures := missing_note(qa.get("drawings")):        # a science picture Sunburst could not paint (Phase 173)
        look_at = [*look_at, {"slide": None, "what": pictures}]
    return {
        "qa_score": score_int,
        "key_checked": checked,
        "release_blocked": bool(assessment_hold({"output_template_id": template_id, "qa_report": qa})),
        "key_problems": problems,
        "checked_at": key.get("at") if key else None,
        "can_check": bool(has_content),
        "source": source,
        "label": label,
        "check_these": [{"slide": c.get("slide"), "what": str(c["what"])[:300]} for c in look_at],
    }


def check_assignment_key(row: dict, *, client=None, conn=None) -> dict:
    """Haiku checks every answer of the stored content and the verdict is kept in
    ``qa_report.key_check`` ({checked, problems, ok, at}). Returns the verdict."""
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools.assignment_refiner import check_changed_answers
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.llm_usage import usage_context

    content = row.get("content_json")
    questions = [q for q in (content.get("questions") or []) if isinstance(q, dict)] if isinstance(content, dict) else []
    if not questions:
        raise ValueError("This sheet has no stored questions to check.")
    wo = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    quiz = row.get("output_template_id") == "quiz_test"
    qa = dict(row.get("qa_report") or {})
    if quiz:
        from contextlib import closing, nullcontext
        from src.lms_agents.tools.answer_rules import grading_key
        from src.lms_agents.tools.roster_privacy import load_roster
        if problems := saved_key_issues(row):
            raise ValueError("Edit the scoring key before rechecking. " + problems[0][:280])
        key_rows = grading_key(row, source=True)
        questions = [{**item["question"], "answer": item["correct_answer"]} for item in key_rows]
        from src.lms_agents.tools.assessment_flow import without_old_explanations
        content = without_old_explanations({**content, "questions": questions}, row.get("key_corrections"))
        rubric = {"answer_key": [{k: v for k, v in item.items() if k != "question"} for item in key_rows]}
        with (nullcontext(conn) if conn is not None else closing(get_connection())) as db, db.cursor() as cur:
            roster = load_roster(cur, row["teacher_id"])
        content, rubric, wo = roster.hide_all([content, rubric, wo])
        questions = content["questions"]
    grade = str(wo.get("grade_level") or row.get("class_grade") or "")
    subject = str(wo.get("subject") or row.get("class_subject") or "")
    client = client or crew._get_client()
    with usage_context(agent="key_check", assignment_id=str(row.get("assignment_id")), teacher_id=str(row.get("teacher_id") or "") or None):
        if quiz and not qa.get("from_file") and (review_issues(qa) or wo.get("assessment_plan")):
            plan = wo.get("assessment_plan") or {}
            standards = wo.get("catalog_standards") or [
                {"code": skill["code"], "description": skill["name"]}
                for skill in plan.get("skills") or [] if skill.get("code")]
            curriculum = {"standards": standards, "standards_source": "selected" if standards else "topic_match:none"}
            reviewed = crew.run_qa_agent(client, {**wo, "output_template_id": "quiz_test",
                                                 "grade_level": grade, "subject": subject},
                                         curriculum, content, rubric)
            for field in ("assessment", "defects", "approved", "checks", "issues", "revision_notes", "score"):
                qa.pop(field, None)
            qa.update(reviewed)
        if content.get("sources") or content.get("passage"):
            from src.lms_agents.tools.answer_rules import grading_key
            from src.lms_agents.tools.humanities_sources import read_sources
            from src.lms_agents.tools.humanities_work import evidence_errors, update_key
            key = {"answer_key": rubric["answer_key"] if quiz else grading_key(row)}
            update_key(content, key)
            if problems := evidence_errors(content, key):
                raise ValueError(" ".join(problems))
            keyed = {str(k["question_number"]): k["correct_answer"] for k in key["answer_key"]}
            questions = [{**q, "answer": keyed.get(str(q.get("question_number")), q.get("answer"))} for q in questions]
            verdict = check_changed_answers(client, questions, grade, subject, documents=read_sources(content))
        else:
            verdict = check_changed_answers(client, questions, grade, subject)
    verdict["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    qa["key_check"] = verdict
    own = conn is None
    if own:
        conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""UPDATE assignments SET qa_report = %s
                       WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid
                         AND key_corrections IS NOT DISTINCT FROM %s::jsonb""",
                    (Json(qa), str(row["assignment_id"]), str(row["teacher_id"]),
                     Json(row.get("key_corrections")) if row.get("key_corrections") is not None else None))
        if getattr(cur, "rowcount", None) == 0:
            raise ValueError("The answer key changed. Reload it and check again.")
        row["qa_report"] = qa
        conn.commit()
    finally:
        cur.close()
        if own:
            conn.close()
    return verdict
