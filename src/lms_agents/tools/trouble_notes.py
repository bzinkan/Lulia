"""What a student had trouble with, and a report comment Lulia can suggest (Phase 102).

Both are for the teacher only and are never shown to a student.

A paper's note is written by code from its marks and its key: which questions lost points, the
standard most of them share and what was left blank. No model, and a grade's ``reason`` is never
quoted.

A suggested comment starts from facts code gathers from the gradebook the teacher sees: the overall,
the kinds of work, the standards, the trend, missing work and the papers' notes. One fast call may
turn them into two or three sentences. In that call the student is STUDENT and every other name a
class-number token (decision 10); a reply with a he or she in it, or far too long, is set aside.
Without a model the same facts are written as plain sentences. The teacher edits it, saves it or
ignores it, and a class can turn suggestions off.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import json
import logging
import os
import re
from typing import Optional

from src.lms_agents.tools.answer_rules import grading_key

log = logging.getLogger(__name__)

PLACEHOLDER = "STUDENT"
GENDERED = re.compile(r"\b(he|she|him|her|his|hers|himself|herself)\b", re.IGNORECASE)
MAX_WORDS = 110
STRONG_AT = 85            # a standard the student has this share of, over 3+ questions, is a strength
WEAK_UNDER = 80           # the gradebook's "marked down most on" line (lib/gradebook.mjs weakestStandards)


# ---------------------------------------------------------------------------
# One paper
# ---------------------------------------------------------------------------
def _numbers(numbers: list[int]) -> str:
    words = [str(n) for n in sorted(numbers)]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _questions(numbers: list[int]) -> str:
    return f"question{'s' if len(numbers) > 1 else ''} {_numbers(numbers)}"


def paper_note(grades: list[dict], items: list[dict]) -> Optional[dict]:
    """``{sentence, focus, lost, total}`` for one paper from its ``grades`` rows and its key
    (``grading_key``), or None when nothing on it carries points. ``focus`` is the standard most of
    the lost questions share, when the paper has more than one standard and one stands out; its
    ``words`` are filled in by the caller."""
    standard_of = {i["question_number"]: (i.get("question") or {}).get("standard_code") for i in items}
    marked = [g for g in grades if float(g.get("points_possible") or 0) > 0]
    if not marked:
        return None
    wrong: list[int] = []
    partly: list[int] = []
    blank: list[int] = []
    by_standard: dict[str, list[int]] = {}
    for g in marked:
        number = g["question_number"]
        possible = float(g["points_possible"])
        earned = float(g.get("points_earned") or 0)
        code = standard_of.get(number)
        tally = by_standard.setdefault(code, [0, 0]) if code else None
        if tally is not None:
            tally[1] += 1
        if earned >= possible:
            continue
        (wrong if earned <= 0 else partly).append(number)
        if not str(g.get("student_response") or "").strip():
            blank.append(number)
        if tally is not None:
            tally[0] += 1
    total = len(marked)
    lost = len(wrong) + len(partly)
    if not lost:
        return {"sentence": "Every question right.", "focus": None, "lost": 0, "total": total}

    focus = None
    if len(by_standard) > 1:
        ranked = sorted(by_standard.items(), key=lambda kv: kv[1][0], reverse=True)
        code, (there, of) = ranked[0]
        # One standard stands out: it holds at least half of what was lost and more than any other.
        if there and there * 2 >= lost and there > ranked[1][1][0]:
            focus = {"code": code, "words": None, "lost": there, "total": of, "all": there == lost}

    if wrong:
        head = f"Missed {len(wrong)} of {total} ({_questions(wrong)})"
    else:
        head = f"Partly right on {len(partly)} of {total} ({_questions(partly)})"
    if focus:
        head += f", {'all' if focus['all'] else 'most of them'} on {focus['code']}"
    sentence = head + "."
    if wrong and partly:
        sentence += f" Partly right on {_questions(partly)}."
    if blank:
        sentence += f" Left {_questions(blank)} blank."
    return {"sentence": sentence, "focus": focus, "lost": lost, "total": total}


def student_notes(cur, teacher_id: str, class_id: str, student_id: str) -> dict[str, dict]:
    """A note for each of one student's papers in a class, by submission id."""
    from src.lms_agents.tools.gradebook import short_words
    from src.lms_agents.tools.standards_match import lookup_standard_descriptions

    cur.execute(
        """SELECT s.submission_id::text, s.assignment_id::text, g.question_number, g.student_response,
                  g.points_earned, g.points_possible
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           JOIN grades g ON g.submission_id = s.submission_id
           WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid AND s.student_id = %s::uuid""",
        (teacher_id, class_id, student_id),
    )
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        return {}
    by_paper: dict[str, list[dict]] = {}
    sheet_of: dict[str, str] = {}
    for r in rows:
        by_paper.setdefault(r["submission_id"], []).append(r)
        sheet_of[r["submission_id"]] = r["assignment_id"]
    cur.execute("SELECT assignment_id::text, questions, answer_key, content_json, key_corrections FROM assignments "
                "WHERE assignment_id = ANY(%s::uuid[])", (sorted(set(sheet_of.values())),))
    keys = {r["assignment_id"]: grading_key(dict(r)) for r in cur.fetchall()}
    notes = {}
    for paper, grades in by_paper.items():
        note = paper_note(grades, keys.get(sheet_of[paper], []))
        if note:
            notes[paper] = note
    codes = sorted({n["focus"]["code"] for n in notes.values() if n.get("focus")})
    if codes:
        try:
            words = lookup_standard_descriptions(cur, codes, teacher_id=teacher_id, class_id=class_id)
        except Exception:  # noqa: BLE001 - wording is a help, never a failure
            words = {}
        for note in notes.values():
            if note.get("focus"):
                note["focus"]["words"] = short_words(words.get(note["focus"]["code"]) or "") or None
    return notes


# ---------------------------------------------------------------------------
# A report comment
# ---------------------------------------------------------------------------
def comment_facts(data: dict, student: dict, notes: dict[str, dict], descriptions: dict[str, str],
                  subject: str) -> dict:
    """What a comment may say about one student, from the gradebook ``load`` gives for the term.
    No name: the student is STUDENT wherever a sentence needs them."""
    from src.lms_agents.tools.gradebook import CATEGORY_LABELS, COUNTING

    columns = [c for c in data["columns"] if not c.get("hidden")]
    cells = student.get("cells") or {}
    scored: list[tuple[dict, int]] = []
    for column in sorted(columns, key=lambda c: (c.get("date") or "", c["key"])):
        cell = cells.get(column["key"]) or {}
        possible = cell.get("possible") or column.get("possible")
        if cell.get("state") in COUNTING and possible:
            scored.append((column, round(float(cell.get("earned") or 0) / float(possible) * 100)))
    trend = None
    if len(scored) >= 4:
        half = len(scored) // 2
        first = sum(p for _, p in scored[:half]) / half
        last = sum(p for _, p in scored[-half:]) / half
        trend = "rising" if last - first >= 8 else "falling" if first - last >= 8 else "steady"

    grid = ((data.get("standards") or {}).get("cells") or {}).get(student["student_id"]) or {}

    def standard(code: str, cell: dict) -> dict:
        return {"code": code, "skill": " ".join(str(descriptions.get(code) or "").split())[:220] or None,
                "percent": cell.get("percent")}

    strong = sorted(((c, s) for c, s in grid.items() if s.get("total", 0) >= 3 and (s.get("percent") or 0) >= STRONG_AT),
                    key=lambda kv: (-(kv[1].get("percent") or 0), -kv[1].get("total", 0)))[:2]
    weak = sorted(((c, s) for c, s in grid.items()
                   if s.get("total", 0) >= 2 and s.get("percent") is not None and s["percent"] < WEAK_UNDER),
                  key=lambda kv: (kv[1]["percent"], -kv[1].get("total", 0)))[:2]

    missing = [c["title"] for c in columns if c["key"] in (student.get("missing") or [])]
    trouble = []
    for column, _ in reversed(scored):
        paper = (cells.get(column["key"]) or {}).get("submission_id")
        note = notes.get(paper) if paper else None
        if note and note.get("lost") and note.get("focus"):
            code = note["focus"]["code"]
            trouble.append({"title": column["title"], "skill": " ".join(str(descriptions.get(code) or "").split())[:220]
                            or None, "lost": note["lost"], "total": note["total"]})
        if len(trouble) >= 3:
            break
    return {
        "subject": subject,
        "term": (data.get("term") or {}).get("name") or "the year",
        "overall_percent": round(student["overall"]) if student.get("overall") is not None else None,
        "by_kind_of_work": {CATEGORY_LABELS.get(k, k): round(v) for k, v in (student.get("by_category") or {}).items()},
        "graded_papers": len(scored),
        "trend": trend,
        "strengths": [standard(c, s) for c, s in strong],
        "next_steps": [standard(c, s) for c, s in weak],
        "missing_work": {"count": len(missing), "titles": missing[:4]},
        "papers_with_trouble": trouble,
    }


def first_name(student: dict) -> str:
    name = " ".join(str(student.get("display_name") or "").split())
    if name:
        return name.split(" ")[0]
    number = student.get("class_number")
    return f"Student {number}" if number is not None else "This student"


def _skill(text: Optional[str]) -> Optional[str]:
    """A standard's wording cut to its first clause, for a plain sentence."""
    text = " ".join(str(text or "").split())
    if not text:
        return None
    text = re.split(r"[;:.]\s|,?\s(?:e\.g\.|for example|including|such as)\b|\s\(", text)[0].rstrip(".,; ")
    if len(text) > 70:
        text = text[:70].rsplit(" ", 1)[0].rstrip(",;")
    return text[0].lower() + text[1:] if text[:2] != text[:2].upper() else text


def _about(skill: str) -> str:
    """A skill as the end of "a strong understanding of …": "how to solve …", "the concept of …"."""
    first, _, rest = skill.partition(" ")
    if first == "understand" and rest:
        return rest
    return f"how to {skill}" if first in _VERBS else skill


def plain_comment(facts: dict, name: str) -> str:
    """The comment written by code, when no model can write it (or its reply was set aside)."""
    term = facts.get("term") or "the year"
    when = "this year" if term == "the year" else f"in {term}"
    out = []
    if facts.get("overall_percent") is not None:
        out.append(f"{name} has {facts['overall_percent']}% in {facts.get('subject') or 'this class'} {when}.")
    strong = next((s for s in facts.get("strengths") or [] if _skill(s.get("skill"))), None)
    if strong:
        out.append(f"{name} shows a strong understanding of {_about(_skill(strong['skill']))}.")
    if facts.get("trend") == "rising":
        out.append(f"{name}'s scores have gone up over {term}.")
    step = next((s for s in facts.get("next_steps") or [] if _skill(s.get("skill"))), None)
    if step is None:
        step = next((t for t in facts.get("papers_with_trouble") or [] if _skill(t.get("skill"))), None)
    if step:
        out.append(f"Next, {name} will keep practicing {_about(_skill(step['skill']))}.")
    elif facts.get("papers_with_trouble"):           # a standard with no wording: name the work instead
        out.append(f"Next, {name} will keep practicing the skills from {facts['papers_with_trouble'][0]['title']}.")
    missing = (facts.get("missing_work") or {}).get("count") or 0
    if missing:
        out.append(f"{name} has {missing} missing assignment{'s' if missing != 1 else ''} to turn in.")
    if not out:
        out.append(f"{name} has no graded work {when} yet.")
    return " ".join(out)


# Standard wordings usually open with what the student does ("Solve...", "Use..."); "how to" fits those.
_VERBS = {"add", "analyze", "apply", "compare", "compute", "convert", "describe", "determine", "divide", "explain",
          "find", "fluently", "graph", "identify", "interpret", "measure", "multiply", "order", "read", "recognize",
          "represent", "round", "solve", "subtract", "use", "write", "classify", "construct",
          "develop", "draw", "evaluate", "summarize", "cite", "plan", "conduct", "model"}


def _clean_reply(text: str) -> str:
    text = " ".join(str(text or "").split()).strip().strip('"“”').strip()
    return re.sub(r"^(comment|report card comment)\s*:\s*", "", text, flags=re.IGNORECASE)


def suggest_comment(facts: dict, student: dict, roster, teacher_id: str, client=None) -> dict:
    """``{"body", "written_by"}``: Lulia's comment from ``facts``, or the plain one.

    ``roster`` is ``roster_privacy.Roster`` for the teacher, so any name in a title or a class name
    leaves as a token. The student's own name never leaves: the facts call them STUDENT."""
    from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
    from src.lms_agents.tools.llm_usage import usage_context

    name = first_name(student)
    plain = {"body": plain_comment(facts, name), "written_by": "plain"}
    if client is None and not llm_api_key():
        return plain
    shown = roster.hide_all(facts) if roster else facts
    prompt = f"""Write a report card comment about one student from these facts.

FACTS (JSON):
{json.dumps(shown, indent=1)}

RULES:
- Two or three sentences, under 70 words, warm and specific, in plain words a family understands.
- Call the student {PLACEHOLDER}. Never use he, she, him, her, his or hers; repeat {PLACEHOLDER} or write around it.
- Name one strength and one next step when the facts give them. Describe skills in plain words, never as standard codes.
- Mention missing work only when the facts count some, and say how many, not which.
- State only what the facts say: nothing about effort, behaviour, attendance or home.
- Return only the comment."""
    try:
        model = client or get_client(api_key=llm_api_key())
        with usage_context(agent="report_comment", teacher_id=teacher_id):
            response = model.messages.create(
                model=os.environ.get("OPENAI_COMMENT_MODEL") or model_for("fast"), max_tokens=400,
                system="You write short report card comments for a teacher, from facts only.",
                messages=[{"role": "user", "content": prompt}],
            )
        reply = _clean_reply(response_text(response))
    except Exception as exc:  # noqa: BLE001 - the plain comment stands in
        log.warning(f"[TroubleNotes] Comment suggestion failed: {exc}")
        return plain
    if (not reply or PLACEHOLDER not in reply or GENDERED.search(reply.replace(PLACEHOLDER, ""))
            or len(reply.split()) > MAX_WORDS):
        return plain
    body = reply.replace(PLACEHOLDER, name)
    body = roster.restore(body) if roster else body
    return {"body": body, "written_by": "lulia"}
