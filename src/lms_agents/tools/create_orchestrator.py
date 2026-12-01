"""Chat-first Phase 2: the Create page's turn orchestrator.

Not the Q&A chat. Each turn reads the teacher's message in the context of the
thread (class grade and subject, state, the sheet on screen), decides ONE of
find / make / refine / slides / diagram_activity / use_shelf / clarify /
save_class, does it, and returns a
reply whose parts are things: standard codes, shelf cards, action buttons, an
artifact. Phase 1's refiner (`tools/assignment_refiner`) handles edits, the
existing durable generation handles "make", the Worksheet Library handles
"use". Shelf before generation: a topic turn shows ready-made sheets and a
"make a fresh one" button; nothing is generated until the teacher asks.

Threads live in `create_threads` (messages, the derived context, artifact ids).
docs/CHAT_FIRST_PLAN.md, Phase 2.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime, timezone
from uuid import uuid4

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.crews.assignment_crew import HAIKU, _call_claude, _extract_json, _get_client
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.trust import trust_summary
from src.lms_agents.tools.sheet_looks import TEACHER_LOOKS
from src.lms_agents.tools.assignment_events import record as record_event
from src.lms_agents.tools.standards_match import fallback_note, match_topic
from src.lms_agents.tools.template_renderer import get_template_config

log = logging.getLogger(__name__)

THREAD_LIMIT = 20
CODE_LIMIT = 4
SHELF_LIMIT = 3
INTENT_MODEL = HAIKU

# Formats a teacher can ask for from the chat (all render from one content JSON).
MAKE_TEMPLATES = ("worksheet", "exit_ticket", "quiz_test", "task_cards", "homework_packet", "study_guide")
TEMPLATE_PHRASES: dict[str, tuple[str, ...]] = {
    "exit_ticket": ("exit ticket", "exit tickets", "exit slip"),
    "quiz_test": ("quiz", "test"),
    "task_cards": ("task cards", "task card"),
    "homework_packet": ("homework packet", "packet"),
    "study_guide": ("study guide", "review guide"),
    "worksheet": ("worksheet", "work sheet", "practice sheet"),
}
# What a material can become in the teacher's Google Drive (Phase 90). The save itself
# happens in the browser, on the teacher's tap: it may have to ask Google for permission.
GOOGLE_TARGETS = {"form": "Google Form quiz", "slides": "Google Slides", "doc": "Google Doc"}
GOOGLE_BUTTONS = {"form": "Make the Google Form", "slides": "Save to Google Slides", "doc": "Save to Google Docs"}
# The button that opens the upload window on the page (Phase 128).
OWN_SHEET_ACTION = {"type": "own_sheet", "label": "Upload my own worksheet", "primary": True}
_GOOGLE_RE = re.compile(r"\bgoogle\s*(forms?|slides?|docs?|documents?)\b", re.IGNORECASE)
_GOOGLE_STRIP_RE = re.compile(
    r"\b(?:(?:as|in|into|to|for|on)\s+)?(?:an?\s+)?google\s*(?:forms?|slides?|docs?|documents?)\b", re.IGNORECASE)
_GOOGLE_ONLY_WORDS = re.compile(
    r"\b(?:this|it|that|these|them|one|turn|put|save|send|copy|version|now|please|into|as|to|in|my|drive)\b",
    re.IGNORECASE)

SUBJECT_LABELS = {
    "math": "Mathematics", "mathematics": "Mathematics", "maths": "Mathematics",
    "ela": "English Language Arts", "english": "English Language Arts", "reading": "English Language Arts",
    "writing": "English Language Arts", "language arts": "English Language Arts", "literacy": "English Language Arts",
    "science": "Science",
    "social studies": "Social Studies", "history": "Social Studies", "civics": "Social Studies",
    "geography": "Social Studies", "social": "Social Studies",
}
STAGE_LABELS = {
    "brief": "Reading the standards and planning",
    "writing": "Writing the questions",
    "checking": "Checking the answer key",
    "rendering": "Laying out the sheet",
}
STAGES = tuple(STAGE_LABELS)

_GRADE_RE = re.compile(
    r"\b(?:(k|kindergarten|kinder)|(?:grade\s*(\d{1,2}))|(?:(\d{1,2})(?:st|nd|rd|th)?[\s-]*grade(?:rs)?))\b",
    re.IGNORECASE,
)
_COUNT_RE = re.compile(r"\b(\d{1,2})\s*(?:questions?|problems?|items?|cards?)\b", re.IGNORECASE)
_MAKE_RE = re.compile(
    r"\b(?:make|create|generate|build|write|design|produce|draft|whip up|put together)\b|\b(?:i need|i want|give me|can i get|could i get)\b",
    re.IGNORECASE,
)
_FRESH_RE = re.compile(
    r"\b(?:make (?:a |me a |one |it )?(?:fresh|new)|fresh one|new one|generate (?:it|one)|just make|go ahead|make it anyway|make me one)\b",
    re.IGNORECASE,
)
_EDIT_RE = re.compile(
    r"^\s*(?:please\s+|can you\s+|could you\s+)?(?:"
    r"make (?:it|them|this|that|these|those|question|questions|q\s*\d|#\s*\d|\d|the (?:first|last|whole))"
    r"|(?:add|remove|delete|drop|replace|reword|rewrite|swap|fix|simplify|shorten|lengthen|change|edit|tweak|adjust|update|give)\b"
    r"|(?:easier|harder|simpler|shorter|longer|fewer|bigger|smaller)\b"
    r"|(?:turn|convert|switch) (?:it|this|that|them|into|to)\b"
    r"|(?:translate|spanish|french)\b"
    r")",
    re.IGNORECASE,
)
_EDIT_ANYWHERE_RE = re.compile(r"\b(?:version|instead|number \d|question \d|q\d|#\d)\b", re.IGNORECASE)


class CreateError(RuntimeError):
    """A turn could not run (bad thread, unknown action...). Message is safe to show."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def school_year_label(today: date | None = None) -> str:
    today = today or date.today()
    start = today.year if today.month >= 7 else today.year - 1
    return f"{start}-{start + 1}"


# ---------------------------------------------------------------------------
# Deterministic reads of a message
# ---------------------------------------------------------------------------
def parse_grade_subject(text: str) -> tuple[str | None, str | None]:
    """("4", "Mathematics") from "4th grade math"; (None, None) when absent."""
    t = text or ""
    grade = None
    m = _GRADE_RE.search(t)
    if m:
        if m.group(1):
            grade = "K"
        else:
            n = int(m.group(2) or m.group(3))
            if 1 <= n <= 12:
                grade = str(n)
    subject = None
    low = t.lower()
    for key in sorted(SUBJECT_LABELS, key=len, reverse=True):
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            subject = SUBJECT_LABELS[key]
            break
    return grade, subject


def template_from_text(text: str) -> str | None:
    low = (text or "").lower()
    candidates = sorted(((tid, p) for tid, ps in TEMPLATE_PHRASES.items() for p in ps), key=lambda x: -len(x[1]))
    for tid, phrase in candidates:
        if re.search(r"\b" + re.escape(phrase) + r"s?\b", low):
            return tid
    return None


def google_target_from_text(text: str) -> str | None:
    """"a Google Form quiz on fractions" -> "form"; "put it in Google Slides" -> "slides"."""
    m = _GOOGLE_RE.search(text or "")
    if not m:
        return None
    word = m.group(1).lower()
    return "form" if word.startswith("form") else "slides" if word.startswith("slide") else "doc"


def strip_google_words(text: str) -> str:
    """The message without its Google words, so the topic and the format read as usual."""
    return re.sub(r"\s+", " ", _GOOGLE_STRIP_RE.sub(" ", text or "")).strip(" ,.;:-")


def only_google_request(text: str) -> bool:
    """"make this a Google Form", "save it to Google Docs": nothing asked but the Google copy."""
    rest = _GOOGLE_ONLY_WORDS.sub(" ", strip_request_words(strip_google_words(text)))
    return not re.sub(r"[\s,.;:!?'-]+", "", rest)


def count_from_text(text: str) -> int | None:
    m = _COUNT_RE.search(text or "")
    if not m:
        return None
    n = int(m.group(1))
    return n if 1 <= n <= 50 else None


_SLIDES_RE = re.compile(r"\b(?:slides?|slide deck|deck|presentation|powerpoint|pptx|keynote)\b", re.IGNORECASE)


def looks_like_slides(text: str) -> bool:
    """The teacher wants a deck of the sheet on screen ("make slides for this",
    "turn this into a presentation", "powerpoint version")."""
    return bool(_SLIDES_RE.search(text or ""))


# "ink saver", "black and white version", "no colour", "save ink"; and the way back.
_INK_SAVER_RE = re.compile(
    r"\b(?:ink[- ]?sav(?:er|ing)|sav(?:e|es|ing) (?:on )?(?:ink|toner)|black[- ](?:and|&|n)[- ]white|b ?& ?w|"
    r"gr[ae]yscale|(?:no|without|less) (?:colou?r|ink))\b", re.IGNORECASE)
# "full colour", "colour printer", "print it in color" (Phase 86).
_FULL_COLOUR_RE = re.compile(
    r"\b(?:full[- ]colou?r|colou?r printer|(?:print|printed|printing) (?:it |this |them )?in colou?r)\b", re.IGNORECASE)
_COLOUR_BACK_RE = re.compile(
    r"\b(?:(?:back (?:to|in)|in|with|add|put) (?:the )?colou?r|colou?r (?:version|look|again|back)|"
    r"(?:undo|remove|turn off|no|not) (?:the )?ink[- ]?saver)\b", re.IGNORECASE)


def look_from_text(text: str) -> str | None:
    """The look a message asks for, or None. Only looks the chip offers."""
    t = text or ""
    if _FULL_COLOUR_RE.search(t):
        return "full_colour"
    if _COLOUR_BACK_RE.search(t):
        return "retro_earth"
    if _INK_SAVER_RE.search(t):
        return "ink_saver"
    return None


def looks_like_edit(text: str) -> bool:
    t = (text or "").strip()
    return bool(_EDIT_RE.search(t) or _EDIT_ANYWHERE_RE.search(t))


def looks_like_make(text: str) -> bool:
    return bool(_MAKE_RE.search(text or ""))


def looks_like_fresh(text: str) -> bool:
    return bool(_FRESH_RE.search(text or ""))


_LABEL_RE = re.compile(r"\blabel(?:s|led|ing|ling)?\b", re.IGNORECASE)
_ONLINE_RE = re.compile(r"\b(?:online|on screen|activity|interactive|dropdowns?|drop[- ]downs?)\b", re.IGNORECASE)


def looks_like_label_online(text: str) -> bool:
    """The teacher asks for the online Label the Diagram activity ("label the
    water cycle online", "a labeling activity for the plant cell"), not for a
    sheet: a labelling word and an on-screen word, and no sheet format named
    ("a worksheet labeling the parts of a plant" stays a sheet)."""
    t = text or ""
    return bool(_LABEL_RE.search(t) and _ONLINE_RE.search(t)) and template_from_text(t) is None


# The teacher has a worksheet already and wants Lulia to grade it (Phase 128): "upload my worksheet",
# "can I use my own quiz", "grade a worksheet I made". A sheet to be made like theirs is not this.
_OWN_NOUN = (r"(?:work\s?sheets?|sheets?|quiz(?:zes)?|tests?|hand\s?outs?|packets?|exit tickets?|study guides?|"
             r"task cards?|assignments?|papers?|pdfs?)")
_OWN_WORDS = r"(?:(?!(?:make|create|generate|build|write|about|on)\b)[\w'’-]+\s+){0,4}"
_UPLOAD_RE = re.compile(
    r"\bupload(?:ing)?\s+(?:(?:my|our|an?|the|this|that|these|some|one of my)\s+" + _OWN_WORDS + r"|(?:own\s+)?)" + _OWN_NOUN + r"\b"
    r"|\b(?:use|using|bring|grade|grading|scan|scanning|print|add|turn|have|got)\b[^.?!]{0,30}?\b(?:my|our) own\s+"
    + _OWN_WORDS + _OWN_NOUN + r"\b"
    r"|\b(?:grade|grading|scan|scanning|use|print)\b[^.?!]{0,30}?\b" + _OWN_NOUN
    + r"\s+(?:that\s+)?i(?:'ve|’ve)?\s+(?:already\s+)?(?:have|made|wrote|bought|got|use)\b",
    re.IGNORECASE)
_NOT_UPLOAD_RE = re.compile(
    r"\b(?:like|similar|based on|same as|match(?:es|ing)?)\b"          # a sheet shaped like theirs
    r"|\bupload(?:ing)?\b[^.?!]*\bto (?:my |the |our )?(?:google|classroom|drive|canvas|schoology)\b",  # going out
    re.IGNORECASE)


def looks_like_own_sheet(text: str) -> bool:
    """The teacher wants to bring a worksheet they already have, not to have one made."""
    t = text or ""
    return bool(_UPLOAD_RE.search(t)) and not _NOT_UPLOAD_RE.search(t)


def strip_request_words(text: str) -> str:
    """"make me a 4th grade worksheet on comparing fractions" -> "comparing fractions"."""
    t = (text or "").strip()
    t = _GRADE_RE.sub(" ", t)
    t = re.sub(r"\b(?:please|can you|could you|i need|i want|give me|make me|make|create|generate|build|write|me|a|an|the|some|for my|for|class|students|kids)\b", " ", t, flags=re.I)
    for phrases in TEMPLATE_PHRASES.values():
        for p in phrases:
            t = re.sub(r"\b" + re.escape(p) + r"s?\b", " ", t, flags=re.I)
    for key in SUBJECT_LABELS:
        t = re.sub(r"\b" + re.escape(key) + r"\b", " ", t, flags=re.I)
    t = re.sub(r"\b(?:on|about|covering|over)\b", " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,.;:-")
    return t


# ---------------------------------------------------------------------------
# Intent (Haiku) for the messages the regexes cannot read
# ---------------------------------------------------------------------------
_INTENT_SYSTEM = (
    "You route one message from a K-12 teacher in Lulia's Create chat, where every reply is a teaching "
    "material (a worksheet, exit ticket, quiz, task cards, homework packet or study guide, or a slide deck made "
    "from the sheet on screen). Return JSON only."
)


def intent_llm(client, message: str, ctx: dict, artifact: dict | None) -> dict:
    on_screen = (
        f"yes: \"{artifact.get('title')}\" ({artifact.get('output_template_id')}, {artifact.get('status')})"
        if artifact else "no"
    )
    user = (
        "CONTEXT\n"
        f"- Grade: {ctx.get('grade') or 'unknown'}; Subject: {ctx.get('subject') or 'unknown'}; State: {ctx.get('state_code') or 'unknown'}\n"
        f"- Topic in this thread so far: {ctx.get('topic') or 'none'}\n"
        f"- A sheet is on screen: {on_screen}\n\n"
        f"MESSAGE\n{message}\n\n"
        "Return exactly:\n"
        '{"action": "find" | "make" | "refine" | "slides" | "clarify", "topic": "<the skill in a few words or null>", '
        f'"template_id": one of {json.dumps(list(MAKE_TEMPLATES))} or null, "question_count": <int or null>, '
        '"grade": "K".."12" or null, "subject": "Mathematics" | "English Language Arts" | "Science" | "Social Studies" | null, '
        '"question": "<one short question when action is clarify, else null>", "confidence": <0..1>}\n\n'
        "Rules:\n"
        "- find: the teacher names a topic, skill or standard they want material for, even phrased as "
        "\"I need a worksheet on X\". topic = the skill, not the format.\n"
        "- make: the teacher asks to go ahead and make/generate one for the topic already in this thread "
        "(\"make a fresh one\", \"just make it\", \"go ahead\").\n"
        "- refine: the message asks to change the sheet on screen (only when one is on screen).\n"
        "- slides: the teacher wants a slide deck / presentation built from the sheet on screen (only when one is on screen).\n"
        "- clarify: no topic can be read from the message or the thread. Put ONE short question in \"question\".\n"
        "- grade and subject only when the message states them; template_id only when the message names a "
        "format; question_count only when stated."
    )
    with usage_context(agent="create_intent"):
        text = _call_claude(client, INTENT_MODEL, _INTENT_SYSTEM, user, max_tokens=300)
    parsed = _extract_json(text)
    if not isinstance(parsed, dict):
        return {"action": "find", "topic": message, "confidence": 0.3}
    action = str(parsed.get("action") or "find").lower()
    if action not in ("find", "make", "refine", "slides", "clarify"):
        action = "find"
    parsed["action"] = action
    if parsed.get("template_id") not in MAKE_TEMPLATES:
        parsed["template_id"] = None
    try:
        parsed["question_count"] = int(parsed["question_count"]) if parsed.get("question_count") else None
    except (TypeError, ValueError):
        parsed["question_count"] = None
    return parsed


# ---------------------------------------------------------------------------
# Context: class, teacher state, the artifact on screen
# ---------------------------------------------------------------------------
def load_class(cur, teacher_id: str, class_id: str | None) -> dict | None:
    if not class_id:
        return None
    cur.execute(
        "SELECT class_id, name, grade_level, subject, template_prefs->>'print_look' AS print_look FROM classes "
        "WHERE class_id = %s::uuid AND teacher_id = %s::uuid AND archived_at IS NULL",
        (str(class_id), str(teacher_id)),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def load_state_code(cur, teacher_id: str) -> str | None:
    cur.execute("SELECT state_code FROM teachers WHERE teacher_id = %s::uuid", (str(teacher_id),))
    row = cur.fetchone()
    return (row["state_code"] if row else None) or None


ARTIFACT_COLUMNS = (
    "assignment_id, title, status, stage, output_template_id, version, source_assignment_id, "
    "class_id, assigned_date, created_at, questions, file_paths, qa_report, design_theme, "
    "work_order->'browser_material'->>'selected_at' AS generation_started_at, "
    "content_json->'deck'->>'slide_count' AS slide_count, "
    "(content_json IS NOT NULL) AS has_content"
)


def template_label(template_id: str | None) -> str | None:
    """A format's name for the pane: the template's config, or the online
    activity's name (it has no sheet template)."""
    from src.lms_agents.tools import diagram_activity
    if template_id == diagram_activity.TEMPLATE_ID:
        return diagram_activity.TEMPLATE_NAME
    return (get_template_config(template_id or "worksheet") or {}).get("name")


def _artifact_summary(row: dict) -> dict:
    qs = row.get("questions") or []
    fp = row.get("file_paths") or {}
    error = fp.get("error") if isinstance(fp, dict) else None
    activity_url = fp.get("activity_url") if isinstance(fp, dict) else None
    return {
        "assignment_id": str(row["assignment_id"]),
        "title": row.get("title"),
        "status": row.get("status"),
        "stage": row.get("stage"),
        "stage_label": STAGE_LABELS.get(row.get("stage") or "", None),
        "output_template_id": row.get("output_template_id"),
        "template_label": template_label(row.get("output_template_id")),
        "version": row.get("version") or 1,
        "source_assignment_id": str(row["source_assignment_id"]) if row.get("source_assignment_id") else None,
        "class_id": str(row["class_id"]) if row.get("class_id") else None,
        "assigned_date": row["assigned_date"].isoformat() if row.get("assigned_date") else None,
        "question_count": len(qs) if isinstance(qs, list) else 0,
        "slide_count": int(row["slide_count"]) if str(row.get("slide_count") or "").isdigit() else None,
        "editable": bool(row.get("has_content")),
        "look": (row.get("design_theme") or "retro_earth") if (row.get("design_theme") or "retro_earth") in TEACHER_LOOKS else None,
        "looks": ([{"id": k, "label": v} for k, v in TEACHER_LOOKS.items()]
                  if row.get("has_content") and row.get("output_template_id") not in ("slide_deck", "label_diagram") else []),
        "trust": trust_summary(row.get("qa_report"), has_content=bool(row.get("has_content")),
                               source=(fp.get("source") if isinstance(fp, dict) else None)),
        "error": error,
        "activity_url": activity_url,
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "generation_started_at": row.get("generation_started_at"),
    }


def load_artifacts(cur, teacher_id: str, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    cur.execute(
        f"SELECT {ARTIFACT_COLUMNS} FROM assignments "
        "WHERE assignment_id = ANY(%s::uuid[]) AND teacher_id = %s::uuid",
        ([str(i) for i in ids], str(teacher_id)),
    )
    return {str(r["assignment_id"]): _artifact_summary(dict(r)) for r in cur.fetchall()}


# ---------------------------------------------------------------------------
# Threads
# ---------------------------------------------------------------------------
def _uuid_list(value) -> list[str]:
    """A UUID[] column as a list of strings. psycopg2 hands it over as the
    literal '{a,b}' text unless a uuid[] typecaster is registered (none is)."""
    if not value:
        return []
    if isinstance(value, str):
        inner = value.strip().strip("{}")
        return [v.strip().strip('"') for v in inner.split(",") if v.strip()]
    return [str(a) for a in value]


def _thread_from_row(row: dict) -> dict:
    t = dict(row)
    t["thread_id"] = str(t["thread_id"])
    t["class_id"] = str(t["class_id"]) if t.get("class_id") else None
    t["messages"] = list(t.get("messages") or [])
    t["context"] = dict(t.get("context") or {})
    t["artifact_ids"] = _uuid_list(t.get("artifact_ids"))
    for k in ("created_at", "updated_at"):
        if isinstance(t.get(k), datetime):
            t[k] = t[k].isoformat()
    return t


def load_thread(cur, teacher_id: str, thread_id: str) -> dict:
    cur.execute(
        "SELECT thread_id, teacher_id, class_id, title, messages, context, artifact_ids, created_at, updated_at "
        "FROM create_threads WHERE thread_id = %s::uuid AND teacher_id = %s::uuid",
        (str(thread_id), str(teacher_id)),
    )
    row = cur.fetchone()
    if not row:
        raise CreateError("Thread not found")
    return _thread_from_row(row)


def new_thread(teacher_id: str, class_id: str | None) -> dict:
    return {
        "thread_id": str(uuid4()), "teacher_id": str(teacher_id), "class_id": class_id, "title": None,
        "messages": [], "context": {}, "artifact_ids": [], "created_at": now_iso(), "updated_at": now_iso(),
        "_new": True,
    }


def save_thread(conn, thread: dict) -> None:
    cur = conn.cursor()
    try:
        if thread.pop("_new", False):
            cur.execute(
                "INSERT INTO create_threads (thread_id, teacher_id, class_id, title, messages, context, artifact_ids) "
                "VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s::uuid[])",
                (thread["thread_id"], thread["teacher_id"], thread.get("class_id"), thread.get("title"),
                 Json(thread["messages"]), Json(thread["context"]), thread["artifact_ids"]),
            )
        else:
            cur.execute(
                "UPDATE create_threads SET class_id = %s::uuid, title = %s, messages = %s, context = %s, "
                "artifact_ids = %s::uuid[], updated_at = NOW() WHERE thread_id = %s::uuid AND teacher_id = %s::uuid",
                (thread.get("class_id"), thread.get("title"), Json(thread["messages"]), Json(thread["context"]),
                 thread["artifact_ids"], thread["thread_id"], thread["teacher_id"]),
            )
        conn.commit()
    finally:
        cur.close()


def list_threads(cur, teacher_id: str, limit: int = THREAD_LIMIT, *, class_id=None,
                 title_query: str = "", before: tuple | None = None) -> list[dict]:
    conditions = ["t.teacher_id = %s::uuid", "NOT (t.context ? 'prepared')"]
    params = [str(teacher_id)]
    if class_id == "none":
        conditions.append("t.class_id IS NULL")
    elif class_id:
        conditions.append("t.class_id = %s::uuid")
        params.append(str(class_id))
    if title_query.strip():
        conditions.append("strpos(lower(COALESCE(NULLIF(t.title, ''), 'Untitled')), lower(%s)) > 0")
        params.append(title_query.strip())
    if before:
        conditions.append("(t.updated_at, t.thread_id) < (%s, %s::uuid)")
        params.extend(before)
    cur.execute(
        "SELECT t.thread_id, t.title, t.class_id, c.name AS class_name, t.artifact_ids, t.updated_at "
        "FROM create_threads t LEFT JOIN classes c ON c.class_id = t.class_id AND c.teacher_id = t.teacher_id "
        "WHERE " + " AND ".join(conditions) + " ORDER BY t.updated_at DESC, t.thread_id DESC LIMIT %s",
        (*params, limit),
    )
    out = []
    for r in cur.fetchall():
        ids = _uuid_list(r.get("artifact_ids"))
        out.append({
            "thread_id": str(r["thread_id"]), "title": r.get("title") or "Untitled",
            "class_id": str(r["class_id"]) if r.get("class_id") else None,
            "class_name": r.get("class_name"),
            "artifact_count": len(ids), "last_artifact_id": ids[-1] if ids else None,
            "updated_at": r["updated_at"].isoformat() if isinstance(r.get("updated_at"), datetime) else r.get("updated_at"),
        })
    return out


def thread_detail(conn, teacher_id: str, thread_id: str) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        thread = load_thread(cur, teacher_id, thread_id)
        thread["artifacts"] = load_artifacts(cur, teacher_id, thread["artifact_ids"])
    finally:
        cur.close()
    return thread


def delete_thread(conn, teacher_id: str, thread_id: str) -> bool:
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM create_threads WHERE thread_id = %s::uuid AND teacher_id = %s::uuid",
                    (str(thread_id), str(teacher_id)))
        deleted = cur.rowcount > 0
        conn.commit()
    finally:
        cur.close()
    return deleted


# ---------------------------------------------------------------------------
# Standards and the shelf
# ---------------------------------------------------------------------------
def match_codes(cur, topic: str, ctx: dict, teacher_id: str, limit: int = CODE_LIMIT) -> list[dict]:
    """Codes that fit the topic, best first. Also sets ``ctx["codes_note"]``:
    the sentence the reply carries when no code at this grade in the teacher's
    state fits ("I found no Ohio 5th grade standard on the water cycle, so ...");
    removed when the codes are the state's own."""
    ctx.pop("codes_note", None)
    if not (topic or "").strip():
        return []
    try:
        result = match_topic(
            cur, topic, subject=ctx.get("subject"), grade=ctx.get("grade"), state_code=ctx.get("state_code"),
            teacher_id=teacher_id, limit=limit,
        )
    except Exception as exc:  # noqa: BLE001 - standards are a bonus, never a blocker
        log.warning(f"[Create] match_topic failed: {exc}")
        return []
    note = fallback_note(result.get("fallback"), topic)
    if note:
        ctx["codes_note"] = note
    from src.lms_agents.tools.worksheet_library import normalize_standard_code
    seen, out = set(), []
    for m in result.get("matches") or []:
        code = m.get("code")
        if code and code not in seen:
            seen.add(code)
            out.append({"code": code, "short": normalize_standard_code(code) or code,
                        "description": m.get("description"), "standard_id": m.get("standard_id")})
    return out


def shelf_cards(conn, teacher_id: str, codes: list[str], grade: str | None, subject: str | None,
                limit: int = SHELF_LIMIT) -> list[dict]:
    """Up to `limit` published Worksheet Library sheets for the matched codes."""
    if not codes:
        return []
    try:
        from src.lms_agents.routers.prebuilt_worksheets import _card, library_enabled
        from src.lms_agents.tools import worksheet_library as lib
        from src.lms_agents.tools.worksheet_catalog_schema import WORKSHEET_ACTIVITY_TYPES, WORKSHEET_SOURCE
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[Create] shelf unavailable: {exc}")
        return []
    if not library_enabled(teacher_id):
        return []
    candidates = lib.candidate_codes(codes)
    subjects = lib.library_subjects(subject) if subject else []
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(
            """SELECT *,
                      (SELECT COUNT(*) FROM jsonb_array_elements_text(COALESCE(standards, '[]'::jsonb)) e
                        WHERE e = ANY(%(codes)s::text[])) AS code_hits
               FROM prebuilt_activities
               WHERE status = 'published'
                 AND source = %(source)s
                 AND activity_type = ANY(%(types)s::text[])
                 AND standards ?| %(codes)s::text[]
                 AND (%(grade)s::text IS NULL OR grade_level IS NULL OR grade_level = %(grade)s)
                 AND (%(subjects)s::text[] = '{}'::text[] OR subject IS NULL OR subject = ANY(%(subjects)s::text[]))
               ORDER BY (SELECT MIN(array_position(%(codes)s::text[], e))
                           FROM jsonb_array_elements_text(COALESCE(standards, '[]'::jsonb)) e
                          WHERE e = ANY(%(codes)s::text[])) ASC NULLS LAST,
                        code_hits DESC, use_count DESC, version DESC, updated_at DESC
               LIMIT %(limit)s""",
            {"codes": candidates, "source": WORKSHEET_SOURCE, "types": list(WORKSHEET_ACTIVITY_TYPES),
             "grade": grade, "subjects": subjects, "limit": int(limit)},
        )
        rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        log.warning(f"[Create] shelf query failed: {exc}")
        return []
    finally:
        cur.close()
    return [_card(dict(r)) for r in rows]


# ---------------------------------------------------------------------------
# Reply pieces
# ---------------------------------------------------------------------------
def _message(role: str, text: str, **parts) -> dict:
    msg = {"id": uuid4().hex[:12], "role": role, "text": text, "ts": now_iso()}
    msg.update({k: v for k, v in parts.items() if v is not None})
    return msg


def _label(template_id: str) -> str:
    return ((get_template_config(template_id) or {}).get("name") or template_id.replace("_", " ")).lower()


def make_actions(primary: str) -> list[dict]:
    actions = [{"type": "make", "template_id": primary, "label": f"Make a fresh {_label(primary)}", "primary": True}]
    for tid in MAKE_TEMPLATES:
        if tid != primary:
            actions.append({"type": "make", "template_id": tid, "label": _label(tid).capitalize()})
    actions.append({"type": "make", "template_id": "worksheet", "illustrate_worksheet": True,
                    "label": "Make worksheet with optional illustration"})
    return actions


def drawing_action(drawing: dict, primary: bool = False) -> dict:
    """The button that makes the online Label the Diagram activity for a
    library drawing ({diagram_id, parts, title} from drawing_for_topic)."""
    action = {"type": "diagram_activity", "diagram_id": drawing["diagram_id"],
              "label": f"{drawing['title']} online"}
    if drawing.get("parts"):
        action["parts"] = list(drawing["parts"])
    if primary:
        action["primary"] = True
    return action


def drawing_actions() -> list[dict]:
    """One button per library drawing, for a labelling request the library
    has no drawing for."""
    from src.lms_agents.tools import diagram_activity
    return [drawing_action({"diagram_id": d["id"], "title": d["title"]}) for d in diagram_activity.drawings()]


def _codes_line(codes: list[dict]) -> str:
    return ", ".join((c.get("short") or c["code"]) for c in codes[:CODE_LIMIT])


def _title_for(message: str) -> str:
    t = re.sub(r"\s+", " ", (message or "").strip())
    return (t[:57] + "…") if len(t) > 60 else t


# ---------------------------------------------------------------------------
# The turn
# ---------------------------------------------------------------------------
async def run_turn(
    conn,
    teacher_id: str,
    *,
    thread_id: str | None = None,
    message: str = "",
    class_id: str | None = None,
    action: str | None = None,
    activity_id: str | None = None,
    template_id: str | None = None,
    question_count: int | None = None,
    artifact_id: str | None = None,
    shaped_like: str | None = None,
    diagram_id: str | None = None,
    parts: list[str] | None = None,
    look: str | None = None,
    prepared: bool = False,
    browser_material: dict | None = None,
    standard_code: str | None = None,
    google: str | None = None,
    illustrate_worksheet: bool = False,
    client=None,
) -> dict:
    """One Create turn. Returns {thread_id, title, message (the reply), context,
    artifact (the artifact on screen, or None), artifacts (summaries by id), class_id}."""
    teacher_id = str(teacher_id)
    message = (message or "").strip()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        thread = load_thread(cur, teacher_id, thread_id) if thread_id else new_thread(teacher_id, None)
        ctx = thread["context"]

        # 1. Context: the class (request wins, then the thread's), the teacher's state.
        cls = load_class(cur, teacher_id, class_id or thread.get("class_id"))
        if cls:
            thread["class_id"] = str(cls["class_id"])
            ctx["class_id"] = str(cls["class_id"])
            ctx["grade"] = str(cls.get("grade_level") or "") or ctx.get("grade")
            ctx["subject"] = cls.get("subject") or ctx.get("subject")
            ctx["class_name"] = cls.get("name")
        elif class_id and not cls:
            raise CreateError("Class not found")
        if not ctx.get("state_code"):
            ctx["state_code"] = load_state_code(cur, teacher_id)
        artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
        # The sheet an edit applies to: the one the teacher has on screen when the
        # page says so (and it belongs to this thread), else the thread's latest.
        selected = artifact_id if artifact_id and str(artifact_id) in thread["artifact_ids"] else None
        current_id = selected or ctx.get("artifact_id")
        current = artifacts.get(str(current_id)) if current_id else None

        if message:
            thread["messages"].append(_message("teacher", message))
            if not thread.get("title"):
                thread["title"] = _title_for(message)
        if template_id and template_id not in MAKE_TEMPLATES:
            raise CreateError(f"Unknown template '{template_id}'")

        # A Google Form quiz, Google Slides or a Google Doc (Phase 90): chosen on the page or
        # said in the message. The Google words come off the message so the topic and the
        # format read as usual; the target waits in the thread for the finished material.
        google_said = google_target_from_text(message)
        wanted_google = google if google in GOOGLE_TARGETS else google_said
        google_note = None
        if wanted_google:
            from src.lms_agents.tools.google_connections import provider_enabled
            if provider_enabled("drive"):
                ctx["google"] = wanted_google
            else:
                ctx.pop("google", None)
                google_note = ("Google is not switched on here yet, so I cannot save to Google. "
                               "The finished sheet has Word and PowerPoint files under Export.")
                wanted_google = None
        if google_said:
            message = strip_google_words(message)
        google_only = bool(google_said) and only_google_request(message)

        # 2. Decide the action. Explicit buttons first, then clear patterns, then Haiku.
        intent: dict = {}
        answered_pending = False
        if action in ("make", "use_shelf", "save_class", "refine", "slides", "diagram_activity", "look", "from_standard"):
            decided = action
        elif google_only and current and wanted_google == "slides" \
                and current.get("output_template_id") != "slide_deck":
            decided = "slides"   # Google Slides of a sheet: slides first, then the save
        elif google_only and current:
            decided = "google"
        elif google_only or (google_said and not message):
            noun = GOOGLE_TARGETS.get(ctx.get("google") or "", "Google file")
            reply = _message("lulia", google_note or f"What should the {noun} be on? Say the topic, "
                                                     "for example \"multiplying decimals\".", kind="clarify")
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)
        elif not message:
            raise CreateError("Say what you are teaching, or pick an action.")
        elif not google_said and looks_like_own_sheet(message):
            # No grade, subject or model call: the page opens the upload window, and the sheet is
            # kept as the teacher's own (tools/own_sheets), never as a sheet of this thread.
            reply = _message(
                "lulia",
                "Upload a blank copy, as a PDF or photos of the pages, and its answer key if you have one. It keeps "
                "its own look. I read the questions, write the key for you to check, and add the code that lets a "
                "scanned stack be graded.",
                kind="own_sheet", actions=[dict(OWN_SHEET_ACTION)],
            )
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)
        elif looks_like_label_online(message):
            decided = "diagram_activity"   # no grade or subject needed: the drawing is the content
        elif ctx.get("pending") == "grade_subject":
            decided = "answer_grade_subject"
        elif current and look_from_text(message):
            decided, look = "look", look_from_text(message)   # a look change is never a model edit
        elif current and looks_like_slides(message):
            decided = "slides"
        elif current and looks_like_edit(message):
            decided = "refine"   # the refine branch answers "still making it" while it generates
        elif ctx.get("topic") and looks_like_fresh(message):
            decided = "make"
        else:
            g, s = parse_grade_subject(message)
            # A grade or subject said in so many words wins over what the thread
            # remembers, unless a class fixes them (then the class is the truth).
            # Phase 4 walk-through: "main idea, 4th grade ELA" in a math thread
            # was matched against math codes.
            classless = not thread.get("class_id")
            if g and (classless or not ctx.get("grade")):
                if g != ctx.get("grade"):
                    ctx.pop("codes", None)
                    ctx.pop("codes_note", None)
                ctx["grade"] = g
            if s and (classless or not ctx.get("subject")):
                if s != ctx.get("subject"):
                    ctx.pop("codes", None)
                    ctx.pop("codes_note", None)
                ctx["subject"] = s
            client = client or _get_client()
            intent = await asyncio.to_thread(intent_llm, client, message, ctx, current)
            if intent.get("grade") and not ctx.get("grade"):
                ctx["grade"] = str(intent["grade"])
            if intent.get("subject") and not ctx.get("subject"):
                ctx["subject"] = intent["subject"]
            decided = intent["action"]
            if decided in ("refine", "slides") and not current:
                decided = "find"
            if decided == "make" and not ctx.get("topic") and not intent.get("topic"):
                decided = "clarify"
            if decided == "make" and intent.get("topic") and not ctx.get("topic"):
                decided = "find"   # shelf before generation; make only once the options are on screen
                ctx["make_after_find"] = True

        # A standard chosen on the Curriculum page is the match. The shelf still comes first.
        pinned_codes: list[dict] | None = None
        if decided == "from_standard":
            if not cls:
                raise CreateError("Choose a class first.")
            from src.lms_agents.tools.class_standards import class_standard, topic_from_wording
            from src.lms_agents.tools.worksheet_library import normalize_standard_code
            standard = class_standard(str(cls["class_id"]), (standard_code or "").strip())
            if not standard:
                raise CreateError("That standard is not in this class's curriculum.")
            topic = topic_from_wording(standard["description"]) or standard["code"]
            pinned_codes = [{
                "code": standard["code"],
                "short": normalize_standard_code(standard["code"]) or standard["code"],
                "description": standard["description"],
                "standard_id": None,
            }]
            ctx.pop("codes_note", None)
            if not thread.get("title"):
                thread["title"] = _title_for(topic)
            decided, intent = "find", {"topic": topic, "template_id": template_id or "worksheet"}

        reply: dict
        # 3. Grade and subject are needed before standards mean anything.
        if decided in ("find", "make") and not (ctx.get("grade") and ctx.get("subject")):
            topic = intent.get("topic") or strip_request_words(message) or message
            ctx["pending"] = "grade_subject"
            ctx["pending_topic"] = topic
            ctx["pending_template"] = template_id or intent.get("template_id") or template_from_text(message)
            reply = _message(
                "lulia",
                f"Happy to help with {topic}. What grade and subject is this for? (For example: 4th grade math.)",
                kind="clarify", pending="grade_subject",
            )
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "answer_grade_subject":
            g, s = parse_grade_subject(message)
            if not (g or s):
                client = client or _get_client()
                intent = await asyncio.to_thread(intent_llm, client, message, ctx, current)
                g, s = intent.get("grade"), intent.get("subject")
            if g:
                ctx["grade"] = str(g)
            if s:
                ctx["subject"] = s
            if not (ctx.get("grade") and ctx.get("subject")):
                missing = "grade" if not ctx.get("grade") else "subject"
                reply = _message("lulia", f"Got it. And which {missing}?", kind="clarify", pending="grade_subject")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            ctx.pop("pending", None)
            answered_pending = True
            message = ctx.pop("pending_topic", None) or message
            template_id = template_id or ctx.pop("pending_template", None)
            decided = "find"
            intent = {"topic": message, "template_id": template_id}

        # 4. Do it.
        if decided == "find":
            if message and not wanted_google and not answered_pending:
                ctx.pop("google", None)
            topic = (intent.get("topic") if intent else None) or strip_request_words(message) or message
            ctx["topic"] = topic
            named = template_id or intent.get("template_id") or template_from_text(message)
            if not named and ctx.get("google") == "form":
                named = "quiz_test"
            ctx["template_id"] = named or ctx.get("template_id") or "worksheet"
            if question_count or intent.get("question_count") or count_from_text(message):
                ctx["question_count"] = question_count or intent.get("question_count") or count_from_text(message)
            codes = pinned_codes if pinned_codes is not None else match_codes(cur, topic, ctx, teacher_id)
            ctx["codes"] = codes
            cards = shelf_cards(conn, teacher_id, [c["code"] for c in codes], ctx.get("grade"), ctx.get("subject"))
            # Shelf before generation. When the shelf has nothing and the teacher
            # asked for a sheet in so many words, there is nothing to show first:
            # make it now rather than answer a request with a button.
            asked_to_make = bool(ctx.pop("make_after_find", False)) or looks_like_make(message)
            make_now = asked_to_make and not cards
            if make_now:
                decided = "make"
            else:
                line = _codes_line(codes)
                head = f"{line}: {topic}." if line else f"{topic.capitalize()}."
                # Said in so many words when the state has nothing at this grade:
                # the codes are another grade's or national ones, or there are none.
                note = ctx.get("codes_note")
                if note:
                    head += f" {note}"
                if cards:
                    body = f" {len(cards)} ready-made sheet{'s' if len(cards) > 1 else ''} match. Preview one, use it as is, or I can make a fresh {_label(ctx['template_id'])}."
                elif codes:
                    body = f" Nothing on the shelf for this yet. I can make a fresh {_label(ctx['template_id'])}."
                elif note:
                    body = f" I can still make a fresh {_label(ctx['template_id'])} on it."
                else:
                    body = f" I could not match a standard, but I can still make a fresh {_label(ctx['template_id'])} on it."
                extra = []
                # A topic that names a library drawing can also be labelled on
                # screen: offered as a button, made only when pressed.
                from src.lms_agents.tools.diagram_activity import drawing_for_topic
                drawing = drawing_for_topic(topic)
                if drawing:
                    body += f" Students can also label the {drawing['name']} drawing online."
                    extra.append(drawing_action(drawing))
                # So a sheet is not made twice: what the class's Classroom already has on it.
                if thread.get("class_id"):
                    from src.lms_agents.tools.google_integration_sync import classroom_work_like
                    seen = classroom_work_like(teacher_id, str(thread["class_id"]), topic)
                    if seen:
                        body += " Already in Google Classroom: " + "; ".join(
                            f"“{work['title']}” ({work['when']})" for work in seen) + "."
                if not thread.get("class_id") and ctx.get("grade") and ctx.get("subject"):
                    extra.append({"type": "save_class", "label": f"Save grade {ctx['grade']} {ctx['subject']} as a class"})
                body += _google_line(ctx, google_note)
                reply = _message(
                    "lulia", head + body, kind="find", codes=codes, cards=cards,
                    actions=make_actions(ctx["template_id"]) + extra,
                )
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "make":
            topic = ctx.get("topic") or (intent.get("topic") if intent else None) or strip_request_words(message)
            if not topic:
                raise CreateError("Tell me the topic first.")
            tid = template_id or intent.get("template_id") or template_from_text(message) or ctx.get("template_id") or "worksheet"
            count = question_count or (intent.get("question_count") if intent else None) or count_from_text(message) \
                or ctx.get("question_count") or (get_template_config(tid) or {}).get("default_question_count") or 10
            ctx["template_id"], ctx["question_count"], ctx["topic"] = tid, int(count), topic
            # The find turn's match stands, an empty one included: "no standard
            # fits" is an answer, and re-matching could only repeat it.
            codes = ctx["codes"] if "codes" in ctx else match_codes(cur, topic, ctx, teacher_id)
            ctx["codes"] = codes
            note = ctx.get("codes_note")
            payload = {
                "work_order_id": f"CREATE-{thread['thread_id'][:8]}-{uuid4().hex[:6]}",
                "class_id": thread.get("class_id"),
                "teacher_id": teacher_id,
                "output_template_id": tid,
                "output_format": "html",
                "design_theme": "retro_earth",
                "standards_ids": [c["code"] for c in codes],
                # Matched to the topic here, not picked by the teacher: the crew
                # treats them as serving the topic (and an empty list as "none
                # fits", not as "pull the grade's standards").
                "standards_origin": "matched",
                "standards_note": note,
                "subject": ctx.get("subject") or "General",
                "grade_level": ctx.get("grade") or "4",
                "question_count": int(count),
                "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3},
                "has_kb_coverage": False,
                "accommodation_versions": [],
                "topic": topic,
                "original_prompt": message or topic,
                "create_thread_id": thread["thread_id"],
            }
            if tid == "worksheet" and illustrate_worksheet:
                payload["illustrate_worksheet"] = True
            if prepared:      # Lulia is preparing this one: it counts for nothing until kept
                payload["prepared"] = True
            if browser_material is not None:
                payload["browser_material"] = browser_material
                print_look = (cls or {}).get("print_look")
                if print_look in TEACHER_LOOKS:
                    payload["design_theme"] = print_look
            if shaped_like:
                reference = shape_reference(cur, teacher_id, shaped_like)
                if reference:
                    payload["shape_reference"] = reference
                    # the reference's structure includes its length; one count, not two
                    count = len(reference["questions"]) or count
                    payload["question_count"] = ctx["question_count"] = int(count)
            from src.lms_agents.routers.assignments import enqueue_generation
            from src.lms_agents.tools.launch_limits import DailyCapReached
            try:
                new_id = await enqueue_generation(payload)
            except DailyCapReached as exc:
                reply = _message("lulia", str(exc), kind="info", cap=exc.cap)
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            except Exception as exc:  # noqa: BLE001
                log.error(f"[Create] enqueue failed: {exc}")
                reply = _message("lulia", f"I could not start that: {exc}", kind="error")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            thread["artifact_ids"].append(new_id)
            if browser_material is not None:
                ctx["browser_assignment_id"] = new_id
            ctx["artifact_id"] = new_id
            codes_line = _codes_line(codes)
            reply = _message(
                "lulia",
                f"Requested a {_label(tid)} on {topic}" + (f" ({codes_line})" if codes_line else "") +
                f", {int(count)} questions." + (f" {note}" if note else "") + _google_line(ctx, google_note),
                kind="make", artifact_id=new_id,
            )
            thread["messages"].append(reply)
            artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "refine":
            target = current
            if not target:
                raise CreateError("There is no sheet to change yet.")
            if target.get("output_template_id") == "label_diagram":
                reply = _message("lulia", ACTIVITY_FIXED_NOTE, kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if target.get("status") != "complete":
                reply = _message("lulia", "Still making that one. Ask again once it is on the right.", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            source = _load_assignment_row(cur, teacher_id, target["assignment_id"])
            fp = source.get("file_paths") if isinstance(source.get("file_paths"), dict) else {}
            if not source.get("content_json") and fp.get("source") == "worksheet_library":
                reply = _message(
                    "lulia",
                    "That shelf sheet is a fixed copy from an older batch, so I cannot edit it in place. "
                    "I can make a fresh sheet shaped like it and change that one.",
                    kind="info",
                    actions=[{"type": "make", "template_id": "worksheet", "shaped_like": target["assignment_id"],
                              "label": "Make a fresh one shaped like this", "primary": True}],
                )
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            from src.lms_agents.tools.assignment_refiner import RefineFailed, RefineUnavailable, refine_assignment
            try:
                result = await asyncio.to_thread(
                    refine_assignment, source, teacher_id, message or "",
                    target_template=template_id, question_count=question_count, client=client,
                )
            except (RefineUnavailable, RefineFailed, ValueError) as exc:
                reply = _message("lulia", str(exc), kind="error")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if result.get("applied"):
                new_id = result["assignment_id"]
                thread["artifact_ids"].append(new_id)
                ctx["artifact_id"] = new_id
                ctx["template_id"] = result.get("template") or ctx.get("template_id")
                reply = _message("lulia", f"Done. {result.get('summary')} This is v{result.get('version')}; the earlier one is kept.",
                                 kind="refine", artifact_id=new_id)
                artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            else:
                reply = _message("lulia", result.get("note") or "I could not make that change cleanly.", kind="info")
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "look":
            from src.lms_agents.tools.fraction_worksheet import REFRESH_LOOK

            target = current
            if not target:
                raise CreateError("There is no sheet to change yet.")
            if look not in TEACHER_LOOKS and look != REFRESH_LOOK:
                raise CreateError("Pick a look: " + ", ".join(TEACHER_LOOKS.values()) + ".")
            if target.get("status") != "complete":
                reply = _message("lulia", "Still making that one. Change its look once it is on the right.", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            source = _load_assignment_row(cur, teacher_id, target["assignment_id"])
            from src.lms_agents.tools.assignment_refiner import RefineUnavailable, change_look
            try:
                result = await asyncio.to_thread(change_look, source, teacher_id, look)
            except (RefineUnavailable, ValueError) as exc:
                reply = _message("lulia", str(exc), kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if result.get("applied"):
                new_id = result["assignment_id"]
                thread["artifact_ids"].append(new_id)
                ctx["artifact_id"] = new_id
                record_event("look", assignment_id=new_id, teacher_id=teacher_id, conn=conn,
                             look=look, thread_id=thread["thread_id"])
                if look == REFRESH_LOOK:
                    message_text = f"{result.get('summary')} Saved as version {result.get('version')}."
                else:
                    message_text = (f"Done. {result.get('summary')} Nothing else changed. "
                                    f"This is v{result.get('version')}; the earlier one is kept.")
                reply = _message("lulia", message_text, kind="look", artifact_id=new_id)
                artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            else:
                reply = _message("lulia", result.get("note") or "The look is unchanged.", kind="info")
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "slides":
            target = current
            if not target:
                reply = _message("lulia", "Slides are built from a sheet. Pick or make a worksheet first, then say "
                                          "\"make slides for this\".", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if target.get("status") != "complete":
                reply = _message("lulia", "Still making that one. Ask for slides once it is on the right.", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if target.get("output_template_id") == "slide_deck":
                reply = _message("lulia", "That is already a slide deck. To change it, change the sheet it came from "
                                          "and make slides again.", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if target.get("output_template_id") == "label_diagram":
                reply = _message("lulia", "Slides are built from a sheet, and this is an online activity. "
                                          "Make or pick a sheet first, then say \"make slides for this\".", kind="info")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            source = _load_assignment_row(cur, teacher_id, target["assignment_id"])
            from src.lms_agents.tools.deck_generator import DeckFailed, DeckUnavailable, make_deck
            try:
                result = await asyncio.to_thread(make_deck, source, teacher_id, client=client)
            except (DeckUnavailable, DeckFailed, ValueError) as exc:
                reply = _message("lulia", str(exc), kind="error")
                thread["messages"].append(reply)
                return _finish(conn, thread, ctx, reply, artifacts)
            if result.get("applied"):
                new_id = result["assignment_id"]
                thread["artifact_ids"].append(new_id)
                ctx["artifact_id"] = new_id
                ctx["template_id"] = "slide_deck"
                reply = _message("lulia", f"Made slides from \"{target.get('title')}\": {result.get('summary')} "
                                          f"This is v{result.get('version')}; the sheet is kept."
                                          + (" Google Slides above them puts them in your Drive."
                                             if ctx.get("google") == "slides" else ""),
                                 kind="slides", artifact_id=new_id)
                artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            else:
                reply = _message("lulia", result.get("note") or "I could not make slides for that sheet.", kind="info")
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "google":
            kind = ctx.get("google")
            target = current
            deck = target.get("output_template_id") == "slide_deck"
            if not kind:
                text = google_note or "Google is not switched on here yet."
                reply = _message("lulia", text, kind="info")
            elif target.get("status") != "complete":
                reply = _message("lulia", f"Still making that one. The {GOOGLE_TARGETS[kind]} button shows above it "
                                          "once it is ready.", kind="info")
            elif target.get("output_template_id") == "label_diagram":
                reply = _message("lulia", "This is an online activity, so it has no Google copy. Copy its student "
                                          "link instead.", kind="info")
            elif deck and kind != "slides":
                reply = _message("lulia", "A slide deck goes to Google Slides. For a Form or a Doc, open the sheet "
                                          "these slides came from.", kind="info",
                                 actions=[{"type": "google", "kind": "slides", "assignment_id": target["assignment_id"],
                                           "label": GOOGLE_BUTTONS["slides"], "primary": True}])
            else:
                reply = _message(
                    "lulia",
                    f"Ready. Tap {GOOGLE_BUTTONS[kind]} and it goes into your Google Drive. "
                    "The first time, Google asks you to allow Lulia, then brings you back here.",
                    kind="google",
                    actions=[{"type": "google", "kind": kind, "assignment_id": target["assignment_id"],
                              "label": GOOGLE_BUTTONS[kind], "primary": True}],
                )
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "diagram_activity":
            reply = await _diagram_activity_turn(
                conn, cur, teacher_id, thread, ctx, current,
                message=message, explicit=action == "diagram_activity", diagram_id=diagram_id, parts=parts,
            )
            thread["messages"].append(reply)
            artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "use_shelf":
            if not activity_id:
                raise CreateError("Which sheet? Pass activity_id.")
            used = use_shelf_sheet(conn, teacher_id, activity_id, thread.get("class_id"))
            new_id = used["assignment_id"]
            record_event("use", assignment_id=new_id, teacher_id=teacher_id, conn=conn,
                         activity_id=activity_id, thread_id=thread["thread_id"])
            thread["artifact_ids"].append(new_id)
            ctx["artifact_id"] = new_id
            ctx["template_id"] = "worksheet"
            reply = _message("lulia", f"Added \"{used.get('title')}\" to your sheets. It is on the right; say what to change if it needs tweaks.",
                             kind="use_shelf", artifact_id=new_id)
            thread["messages"].append(reply)
            artifacts = load_artifacts(cur, teacher_id, thread["artifact_ids"])
            return _finish(conn, thread, ctx, reply, artifacts)

        if decided == "save_class":
            if not (ctx.get("grade") and ctx.get("subject")):
                raise CreateError("I need a grade and subject before saving a class.")
            saved = save_class(conn, teacher_id, ctx["grade"], ctx["subject"])
            thread["class_id"] = saved["class_id"]
            ctx["class_id"] = saved["class_id"]
            ctx["class_name"] = saved["name"]
            reply = _message("lulia", f"Saved {saved['name']} as a class. New sheets in this thread go to it.",
                             kind="save_class", class_id=saved["class_id"])
            thread["messages"].append(reply)
            return _finish(conn, thread, ctx, reply, artifacts)

        # clarify (from Haiku) or anything unhandled
        question = (intent.get("question") if intent else None) or "What are you teaching? A topic or a standard code is enough."
        reply = _message("lulia", question, kind="clarify")
        thread["messages"].append(reply)
        return _finish(conn, thread, ctx, reply, artifacts)
    finally:
        cur.close()


def _google_line(ctx: dict, note: str | None = None) -> str:
    """What happens next for a Google request, said once on the find and make replies."""
    if note:
        return f" {note}"
    kind = ctx.get("google")
    if kind == "form":
        return " When it is ready, tap Google Form above the sheet."
    if kind == "slides":
        return " When the sheet is ready, tap Google Slides above it: Lulia makes the slides and saves them."
    if kind == "doc":
        return " When it is ready, tap Google Doc above the sheet."
    return ""


def _finish(conn, thread: dict, ctx: dict, reply: dict, artifacts: dict) -> dict:
    thread["context"] = ctx
    save_thread(conn, thread)
    current = artifacts.get(ctx.get("artifact_id") or "") if ctx.get("artifact_id") else None
    return {
        "thread_id": thread["thread_id"],
        "title": thread.get("title"),
        "class_id": thread.get("class_id"),
        "message": reply,
        "context": ctx,
        "artifact": current,
        "artifacts": artifacts,
    }


ACTIVITY_FIXED_NOTE = (
    "This online activity is drawn from Lulia's diagram library, so I cannot change it in place. "
    "For other parts, ask for a new one and list them, like \"label the plant cell online: nucleus, vacuole, cell wall\"."
)


async def _diagram_activity_turn(conn, cur, teacher_id: str, thread: dict, ctx: dict, current: dict | None, *,
                                 message: str, explicit: bool, diagram_id: str | None,
                                 parts: list[str] | None) -> dict:
    """Make the online Label the Diagram activity (Phase 49): no model call.
    The drawing comes from, in order: the button's drawing, a drawing the
    message names, the library drawing on the sheet on screen, the thread's
    topic. A request the library cannot draw gets one button per drawing."""
    from src.lms_agents.tools import diagram_activity as da
    for key in ("pending", "pending_topic", "pending_template"):
        ctx.pop(key, None)   # a labelling request needs no grade or subject
    sheet = current if current and current.get("output_template_id") != da.TEMPLATE_ID else None
    try:
        if diagram_id:
            origin, content = "button", da.content_for_diagram(diagram_id, parts)
        elif message and da.find_in_text(message)[0]:
            origin, content = "message", da.content_for_topic(message)
        elif sheet and sheet.get("status") == "complete":
            row = _load_assignment_row(cur, teacher_id, sheet["assignment_id"])
            cj = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
            origin = "sheet"
            content = da.content_from_questions(row.get("title") or sheet.get("title"), cj.get("questions") or [])
        else:
            origin, content = "topic", da.content_for_topic(ctx.get("topic") or "")
    except da.DiagramActivityError as exc:
        return _message("lulia", str(exc), kind="info", actions=drawing_actions())
    result = await asyncio.to_thread(da.deploy, content, teacher_id, thread.get("class_id"))
    new_id = result.get("assignment_id")
    if result.get("error") or not new_id:
        return _message("lulia", f"I could not make that activity: {result.get('error') or 'no page came back'}",
                        kind="error")
    thread["artifact_ids"].append(new_id)
    ctx["artifact_id"] = new_id
    n = len(content.get("questions") or [])
    record_event("diagram_activity", assignment_id=new_id, teacher_id=teacher_id, conn=conn,
                 thread_id=thread["thread_id"], diagram_id=(content.get("diagram_activity") or {}).get("diagram_id"),
                 parts=n, origin=origin, pressed=explicit or None)
    return _message(
        "lulia",
        f"Made \"{content.get('title')}\": {n} numbered parts, each with a dropdown of words to choose from. "
        "Try it on the right, then copy the student link.",
        kind="diagram_activity", artifact_id=new_id,
    )


def _load_assignment_row(cur, teacher_id: str, assignment_id: str) -> dict:
    cur.execute(
        """SELECT a.assignment_id, a.class_id, a.teacher_id, a.plan_id, a.work_order_id,
                  a.title, a.output_template_id, a.output_format, a.design_theme,
                  a.standards_ids, a.answer_key, a.qa_report, a.status, a.file_paths,
                  a.content_json, a.work_order, a.pack_id, a.version, a.key_corrections, a.assigned_date,
                  c.subject AS class_subject, c.grade_level AS class_grade
           FROM assignments a
           LEFT JOIN classes c ON c.class_id = a.class_id
           WHERE a.assignment_id = %s::uuid AND a.teacher_id = %s::uuid""",
        (str(assignment_id), str(teacher_id)),
    )
    row = cur.fetchone()
    if not row:
        raise CreateError("Assignment not found")
    return dict(row)


def use_shelf_sheet(conn, teacher_id: str, activity_id: str, class_id: str | None) -> dict:
    from src.lms_agents.routers.prebuilt_worksheets import _fetch_or_404, library_enabled
    from src.lms_agents.tools import worksheet_library as lib
    if not library_enabled(teacher_id):
        raise CreateError("The Worksheet Library is not enabled for this account.")
    try:
        row = _fetch_or_404(conn, activity_id)
    except Exception as exc:  # noqa: BLE001 - HTTPException from the router helper
        raise CreateError("That sheet is not on the shelf any more.") from exc
    try:
        return lib.attach_worksheet_as_assignment(conn, row, teacher_id, class_id)
    except lib.LibraryCopyError as exc:
        raise CreateError(f"Could not copy that sheet: {exc}") from exc
    except ValueError as exc:
        raise CreateError(str(exc)) from exc


def shape_reference(cur, teacher_id: str, assignment_id: str) -> dict | None:
    """The structure of one of the teacher's sheets (title + question list), for
    'make a fresh one shaped like this' on a shelf copy that has no editable source."""
    cur.execute(
        "SELECT title, questions, content_json, file_paths FROM assignments WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid",
        (str(assignment_id), str(teacher_id)),
    )
    row = cur.fetchone()
    if not row:
        return None
    if not isinstance(row, dict):
        row = dict(zip(("title", "questions", "content_json", "file_paths"), row))
    questions = row.get("questions")
    if not questions and isinstance(row.get("content_json"), dict):
        questions = row["content_json"].get("questions")
    if not questions:
        # A fixed shelf copy from an older batch has no structured source at
        # all, only its designed HTML: read the question stems and item types
        # out of that (the generator marks them with .qtext and a block class).
        questions = questions_from_sheet_html(row.get("file_paths"))
    if not isinstance(questions, list) or not questions:
        return None
    return {
        "assignment_id": str(assignment_id),
        "title": row.get("title") or "",
        "questions": [
            {"question_number": q.get("question_number"), "question_type": q.get("question_type"),
             "question_text": str(q.get("question_text") or "")[:200]}
            for q in questions if isinstance(q, dict)
        ],
    }


_QTEXT_RE = re.compile(r'<span class="qtext">(.*?)</span>(.*?)(?=<div class="q">|</body>|$)', re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_TYPES = (("matchwrap", "match"), ("choices", "tchoice"), ("writeline", "write"), ("drawbox", "drawbox"),
                ("countbox", "countbox"))


def questions_from_sheet_html(file_paths, html: str | None = None) -> list[dict]:
    """Question stems and item types from a shelf sheet's student HTML
    (``file_paths.asset_url``), for the shape reference of a fixed copy."""
    if html is None:
        fp = file_paths if isinstance(file_paths, dict) else {}
        url = fp.get("asset_url")
        if not url:
            return []
        try:
            from src.lms_agents.tools import storage
            raw = storage.read_public_bytes(url)
            html = raw.decode("utf-8", "replace") if raw else ""
        except Exception as exc:  # noqa: BLE001
            log.warning(f"[Create] could not read the shelf copy for its shape: {exc}")
            return []
    out = []
    for i, (stem, tail) in enumerate(_QTEXT_RE.findall(html or ""), 1):
        text = re.sub(r"\s+", " ", _TAG_RE.sub(" ", stem)).strip()
        if not text:
            continue
        qtype = next((t for cls, t in _BLOCK_TYPES if f'class="{cls}"' in tail or f"class='{cls}'" in tail), "short_answer")
        out.append({"question_number": i, "question_type": qtype, "question_text": text})
    return out


def save_class(conn, teacher_id: str, grade: str, subject: str) -> dict:
    name = f"Grade {grade} {subject}" if grade != "K" else f"Kindergarten {subject}"
    class_id = str(uuid4())
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO classes (class_id, teacher_id, name, subject, grade_level, school_year) "
            "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s)",
            (class_id, str(teacher_id), name, subject, str(grade), school_year_label()),
        )
        conn.commit()
    finally:
        cur.close()
    return {"class_id": class_id, "name": name, "grade_level": str(grade), "subject": subject}


def send_artifact(conn, teacher_id: str, thread: dict, assignment_id: str, class_id: str | None,
                  assigned_date: str | None) -> dict:
    """Put an artifact on a class (and optionally a day) so it shows in that
    class's materials and calendar."""
    if assignment_id not in thread["artifact_ids"]:
        raise CreateError("That sheet is not part of this thread.")
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = load_class(cur, teacher_id, class_id or thread.get("class_id"))
        if not cls:
            raise CreateError("Pick a class first.")
        cur.execute(
            "UPDATE assignments SET class_id = %s::uuid, assigned_date = %s "
            "WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid",
            (str(cls["class_id"]), assigned_date, str(assignment_id), str(teacher_id)),
        )
        if cur.rowcount == 0:
            raise CreateError("Assignment not found")
        conn.commit()
        record_event("send", assignment_id=assignment_id, teacher_id=teacher_id, conn=conn,
                     class_id=str(cls["class_id"]), assigned_date=assigned_date)
        summary = load_artifacts(cur, teacher_id, [assignment_id]).get(str(assignment_id))
    finally:
        cur.close()
    return {"assignment_id": str(assignment_id), "class_id": str(cls["class_id"]), "class_name": cls.get("name"),
            "assigned_date": assigned_date, "artifact": summary}
