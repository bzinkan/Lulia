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


def trust_summary(qa_report, *, has_content: bool, source: str | None) -> dict:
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
    from src.lms_agents.tools.science_drawings import missing_note
    if pictures := missing_note(qa.get("drawings")):        # a science picture Sunburst could not paint (Phase 173)
        look_at = [*look_at, {"slide": None, "what": pictures}]
    return {
        "qa_score": score_int,
        "key_checked": checked,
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
    grade = str(wo.get("grade_level") or row.get("class_grade") or "")
    subject = str(wo.get("subject") or row.get("class_subject") or "")
    client = client or crew._get_client()
    with usage_context(agent="key_check", assignment_id=str(row.get("assignment_id")), teacher_id=str(row.get("teacher_id") or "") or None):
        if content.get("sources") or content.get("passage"):
            from src.lms_agents.tools.answer_rules import grading_key
            from src.lms_agents.tools.humanities_sources import read_sources
            from src.lms_agents.tools.humanities_work import evidence_errors, update_key
            key = {"answer_key": grading_key(row)}
            update_key(content, key)
            if problems := evidence_errors(content, key):
                raise ValueError(" ".join(problems))
            keyed = {str(k["question_number"]): k["correct_answer"] for k in key["answer_key"]}
            questions = [{**q, "answer": keyed.get(str(q.get("question_number")), q.get("answer"))} for q in questions]
            verdict = check_changed_answers(client, questions, grade, subject, documents=read_sources(content))
        else:
            verdict = check_changed_answers(client, questions, grade, subject)
    verdict["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    qa = dict(row.get("qa_report") or {}) if isinstance(row.get("qa_report"), dict) else {}
    qa["key_check"] = verdict
    own = conn is None
    if own:
        conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE assignments SET qa_report = %s WHERE assignment_id = %s::uuid", (Json(qa), str(row["assignment_id"])))
        conn.commit()
    finally:
        cur.close()
        if own:
            conn.close()
    return verdict
