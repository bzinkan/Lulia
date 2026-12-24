"""What teachers tell Lulia, and what Lulia answers (Phase 209).

A teacher sends a message from the Feedback card in Settings: what kind it is, which part of
Lulia it is about, and their words. It is a ``support_tickets`` row with category ``feedback``
(the kind, the part and what the teacher teaches are in ``details``), so the row policies that
keep one teacher's reports from another already cover it, and an answer is a ``ticket_replies``
row. The Super Admin reads, answers and closes messages in the admin console. No model reads
any of it, and nothing here is ever sent to one.

A student's name on the teacher's class lists becomes ``[student]`` before a message is stored
or emailed (decisions 10 and 44). A name Lulia has no class list for cannot be found, so the
form asks the teacher to leave names out.
"""
from __future__ import annotations

import html
import os
import re
import unicodedata
from typing import Optional

from psycopg2.extras import Json

from src.lms_agents.tools.email_sender import Email
from src.lms_agents.tools.roster_privacy import name_spans

CATEGORY = "feedback"
# What the teacher picks, and the words both sides read.
KINDS = {
    "problem": "Something isn't working",
    "idea": "An idea",
    "question": "A question",
    "praise": "Something I like",
}
# The parts of Lulia, named as the menu names them. The order is the order of the list.
AREAS = {
    "create": "Create",
    "week_plan": "Week Plan",
    "calendar": "Calendar",
    "curriculum": "Curriculum",
    "classes": "Classes and class lists",
    "grades": "Grades and the gradebook",
    "scan": "Scan & Grade",
    "games": "Games",
    "library": "Library",
    "google": "Google Classroom and Drive",
    "reader": "Lulia Reader (Chrome extension)",
    "account": "Signing in, billing or my account",
    "other": "Something else",
}
# support_tickets.status, and what the console calls each.
STATUSES = {"open": "New", "in_progress": "Answered", "resolved": "Done"}

MAX_MESSAGE = 2000
MESSAGES_A_DAY = 10
REPLIES_A_DAY = 30
HIDDEN = "[student]"


class Problem(ValueError):
    """Something the teacher can put right. Its words are written for the teacher."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ the words

def clean_text(text) -> str:
    """Plain text as typed: line breaks kept, control characters and trailing spaces gone."""
    text = unicodedata.normalize("NFC", str(text or "")).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) != "Cc")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def checked(text) -> str:
    """The message, or a Problem that says what to change."""
    text = clean_text(text)
    if not text:
        raise Problem("Write a few words first.")
    if len(text) > MAX_MESSAGE:
        raise Problem(f"That is {len(text):,} characters. Keep it under {MAX_MESSAGE:,}, or send it in two parts.")
    return text


def without_names(text: str, names: list[str]) -> tuple[str, bool]:
    """The text with each student's name replaced, and whether any was."""
    spans = name_spans(text, [n for n in names if n])
    if not spans:
        return text, False
    out, at = [], 0
    for start, end in spans:
        if start < at:            # two names that overlap: the first one covers it
            continue
        out += [text[at:start], HIDDEN]
        at = end
    out.append(text[at:])
    # "Ava Lee" found as two parts side by side is one student.
    return re.sub(re.escape(HIDDEN) + r"(?:\s+" + re.escape(HIDDEN) + r")+", HIDDEN, "".join(out)), True


def student_names(cur, teacher_id: str) -> list[str]:
    """Everyone ever on this teacher's class lists: a student who left still has a name."""
    cur.execute(
        """SELECT DISTINCT st.display_name FROM students st JOIN classes c ON c.class_id = st.class_id
            WHERE c.teacher_id = %s::uuid AND st.display_name IS NOT NULL""",
        (str(teacher_id),),
    )
    return [(row["display_name"] if isinstance(row, dict) else row[0]) for row in cur.fetchall()]


def browser_words(agent: Optional[str]) -> str:
    """"Chrome on a Chromebook" from a User-Agent line, or nothing when it is not clear."""
    agent = str(agent or "")
    device = next((words for mark, words in (
        ("CrOS", "a Chromebook"), ("iPad", "an iPad"), ("iPhone", "an iPhone"), ("Android", "Android"),
        ("Windows", "Windows"), ("Macintosh", "a Mac"), ("Linux", "Linux")) if mark in agent), "")
    browser = next((words for mark, words in (
        ("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("CriOS/", "Chrome"), ("Chrome/", "Chrome"),
        ("Safari/", "Safari")) if mark in agent), "")
    return " on ".join(part for part in (browser, device) if part)


def _subject(kind: str, area: Optional[str], text: str) -> str:
    first = " ".join(text.split())
    first = first if len(first) <= 70 else first[:69].rstrip() + "…"
    where = f" · {AREAS[area]}" if area else ""
    return f"{KINDS[kind]}{where}: {first}"


# ------------------------------------------------------------------ the teacher's side

_THREAD = """SELECT st.ticket_id::text AS id, st.message, st.status, st.details,
                    st.created_at AT TIME ZONE 'UTC' AS created_at,
                    st.updated_at AT TIME ZONE 'UTC' AS updated_at"""


def _replies(cur, ticket_ids: list[str]) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {tid: [] for tid in ticket_ids}
    if not ticket_ids:
        return found
    cur.execute(
        """SELECT ticket_id::text AS ticket_id, author_type, message, created_at AT TIME ZONE 'UTC' AS created_at
             FROM ticket_replies WHERE ticket_id = ANY(%s::uuid[]) ORDER BY created_at, reply_id""",
        (ticket_ids,),
    )
    for row in cur.fetchall():
        found[row["ticket_id"]].append({
            "from": "lulia" if row["author_type"] == "admin" else "teacher",
            "message": row["message"], "created_at": row["created_at"],
        })
    return found


def _shape(row: dict, replies: list[dict]) -> dict:
    details = row.get("details") or {}
    return {
        "id": row["id"], "kind": details.get("kind"), "area": details.get("area"),
        "message": row["message"], "status": row["status"] if row["status"] in STATUSES else "open",
        "created_at": row["created_at"], "updated_at": row["updated_at"], "replies": replies,
    }


def _sent_today(cur, teacher_id: str) -> int:
    cur.execute(
        "SELECT COUNT(*) AS n FROM support_tickets WHERE teacher_id = %s::uuid AND category = %s "
        "AND created_at > NOW() - INTERVAL '1 day'",
        (str(teacher_id), CATEGORY),
    )
    return int(cur.fetchone()["n"])


def mine(cur, teacher_id: str) -> dict:
    """Everything this teacher sent, the thread touched last first, each with its answers."""
    cur.execute(
        _THREAD + " FROM support_tickets st WHERE st.teacher_id = %s::uuid AND st.category = %s "
        "ORDER BY st.updated_at DESC, st.created_at DESC LIMIT 50",
        (str(teacher_id), CATEGORY),
    )
    rows = [dict(r) for r in cur.fetchall()]
    replies = _replies(cur, [r["id"] for r in rows])
    return {
        "kinds": [{"id": k, "label": v} for k, v in KINDS.items()],
        "areas": [{"id": k, "label": v} for k, v in AREAS.items()],
        "max_message": MAX_MESSAGE,
        "left_today": max(0, MESSAGES_A_DAY - _sent_today(cur, teacher_id)),
        "items": [_shape(r, replies[r["id"]]) for r in rows],
    }


def send(cur, teacher_id: str, *, kind: str, message: str, area: Optional[str] = None,
         class_id: Optional[str] = None, agent: Optional[str] = None) -> dict:
    """Store one message. Returns it as the teacher's list shows it, with whether a name was left out."""
    if kind not in KINDS:
        raise Problem("Choose what kind of message this is.")
    if area is not None and area not in AREAS:
        area = "other"
    text = checked(message)
    if _sent_today(cur, teacher_id) >= MESSAGES_A_DAY:
        raise Problem("You have sent ten messages today, and Lulia has them all. You can send more tomorrow.", 429)
    text, hidden = without_names(text, student_names(cur, teacher_id))
    details = {"kind": kind, "area": area}
    if class_id:          # what the teacher teaches helps read the message; only their own class is looked at
        cur.execute(
            "SELECT grade_level, subject FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid",
            (str(class_id), str(teacher_id)),
        )
        row = cur.fetchone()
        if row:
            details.update(grade=row["grade_level"], subject=row["subject"])
    if browser_words(agent):
        details["browser"] = browser_words(agent)
    cur.execute(
        "INSERT INTO support_tickets (teacher_id, subject, message, category, priority, details) "
        "VALUES (%s::uuid, %s, %s, %s, 'medium', %s) RETURNING ticket_id::text AS id",
        (str(teacher_id), _subject(kind, area, text), text, CATEGORY, Json(details)),
    )
    ticket_id = cur.fetchone()["id"]
    cur.execute(_THREAD + " FROM support_tickets st WHERE st.ticket_id = %s::uuid", (ticket_id,))
    return {"item": _shape(dict(cur.fetchone()), []), "names_removed": hidden}


def write_back(cur, teacher_id: str, ticket_id: str, message: str) -> dict:
    """The teacher adds to one of their own messages. It is new again for the console."""
    text = checked(message)
    cur.execute(
        "SELECT t.email FROM support_tickets st JOIN teachers t ON t.teacher_id = st.teacher_id "
        "WHERE st.ticket_id = %s::uuid AND st.teacher_id = %s::uuid AND st.category = %s FOR NO KEY UPDATE OF st",
        (str(ticket_id), str(teacher_id), CATEGORY),
    )
    owner = cur.fetchone()
    if not owner:
        raise Problem("Lulia couldn't find that message.", 404)
    cur.execute(
        """SELECT COUNT(*) AS n FROM ticket_replies r JOIN support_tickets st ON st.ticket_id = r.ticket_id
            WHERE st.teacher_id = %s::uuid AND r.author_type = 'teacher' AND r.created_at > NOW() - INTERVAL '1 day'""",
        (str(teacher_id),),
    )
    if int(cur.fetchone()["n"]) >= REPLIES_A_DAY:
        raise Problem("That is a lot of messages for one day, and Lulia has them all. You can send more tomorrow.", 429)
    text, hidden = without_names(text, student_names(cur, teacher_id))
    cur.execute(
        "INSERT INTO ticket_replies (ticket_id, author_email, author_type, message) VALUES (%s::uuid, %s, 'teacher', %s)",
        (str(ticket_id), owner["email"], text),
    )
    cur.execute("UPDATE support_tickets SET status = 'open', updated_at = NOW(), resolved_at = NULL "
                "WHERE ticket_id = %s::uuid", (str(ticket_id),))
    cur.execute(_THREAD + " FROM support_tickets st WHERE st.ticket_id = %s::uuid", (str(ticket_id),))
    row = dict(cur.fetchone())
    return {"item": _shape(row, _replies(cur, [row["id"]])[row["id"]]), "names_removed": hidden}


# ------------------------------------------------------------------ the console's side

def waiting(cur) -> int:
    """How many messages nobody has answered or closed."""
    cur.execute("SELECT COUNT(*) AS n FROM support_tickets WHERE category = %s AND status = 'open'", (CATEGORY,))
    return int(cur.fetchone()["n"])


def inbox(cur, *, status: Optional[str] = None, kind: Optional[str] = None, area: Optional[str] = None,
          limit: int = 100) -> dict:
    """Messages for the console: new ones first, then the rest by when they were last touched.
    Names its columns: a teacher's name, email and state, never a student (decision 44)."""
    where, params = ["st.category = %s"], [CATEGORY]
    if status in STATUSES:
        where.append("st.status = %s"); params.append(status)
    if kind in KINDS:
        where.append("st.details->>'kind' = %s"); params.append(kind)
    if area in AREAS:
        where.append("st.details->>'area' = %s"); params.append(area)
    cur.execute(
        _THREAD + """, st.teacher_id::text AS teacher_id, t.name AS teacher_name, t.email AS teacher_email,
                       t.state_code AS teacher_state
             FROM support_tickets st LEFT JOIN teachers t ON t.teacher_id = st.teacher_id
            WHERE """ + " AND ".join(where) + """
            ORDER BY (st.status = 'open') DESC, st.updated_at DESC, st.created_at DESC LIMIT %s""",
        (*params, max(1, min(int(limit), 200))),
    )
    rows = [dict(r) for r in cur.fetchall()]
    replies = _replies(cur, [r["id"] for r in rows])
    items = []
    for row in rows:
        details = row.get("details") or {}
        items.append({
            **_shape(row, replies[row["id"]]),
            "teacher": {"id": row["teacher_id"], "name": row["teacher_name"], "email": row["teacher_email"],
                        "state": row["teacher_state"]},
            "grade": details.get("grade"), "subject": details.get("subject"), "browser": details.get("browser"),
        })
    return {"items": items, **summary(cur)}


def summary(cur) -> dict:
    """Counts by status, and where the unclosed messages point: the parts of Lulia teachers wrote about most."""
    cur.execute("SELECT status, COUNT(*) AS n FROM support_tickets WHERE category = %s GROUP BY status", (CATEGORY,))
    counts = {key: 0 for key in STATUSES}
    for row in cur.fetchall():
        counts[row["status"] if row["status"] in STATUSES else "open"] += int(row["n"])
    cur.execute(
        """SELECT COALESCE(details->>'area', 'other') AS area, details->>'kind' AS kind, COUNT(*) AS n
             FROM support_tickets WHERE category = %s AND status <> 'resolved' GROUP BY 1, 2""",
        (CATEGORY,),
    )
    by_area: dict[str, dict] = {}
    for row in cur.fetchall():
        area = row["area"] if row["area"] in AREAS else "other"
        entry = by_area.setdefault(area, {"area": area, "label": AREAS[area], "total": 0,
                                          **{k: 0 for k in KINDS}})
        entry["total"] += int(row["n"])
        if row["kind"] in KINDS:
            entry[row["kind"]] += int(row["n"])
    order = list(AREAS)
    return {
        "counts": counts,
        "areas": sorted(by_area.values(), key=lambda e: (-e["total"], order.index(e["area"]))),
        "kinds": [{"id": k, "label": v} for k, v in KINDS.items()],
        "area_names": [{"id": k, "label": v} for k, v in AREAS.items()],
        "statuses": [{"id": k, "label": v} for k, v in STATUSES.items()],
    }


def _ticket(cur, ticket_id: str) -> dict:
    cur.execute(
        "SELECT st.ticket_id::text AS id, st.message, st.details, t.email, t.name FROM support_tickets st "
        "LEFT JOIN teachers t ON t.teacher_id = st.teacher_id "
        "WHERE st.ticket_id = %s::uuid AND st.category = %s FOR NO KEY UPDATE OF st",
        (str(ticket_id), CATEGORY),
    )
    row = cur.fetchone()
    if not row:
        raise Problem("That message is not here any more.", 404)
    return dict(row)


def answer(cur, ticket_id: str, admin_email: str, message: str) -> dict:
    """Lulia's answer to one message. Returns who to tell, and the words."""
    text = checked(message)
    ticket = _ticket(cur, ticket_id)
    cur.execute(
        "INSERT INTO ticket_replies (ticket_id, author_email, author_type, message) VALUES (%s::uuid, %s, 'admin', %s)",
        (str(ticket_id), admin_email, text),
    )
    cur.execute("UPDATE support_tickets SET status = 'in_progress', updated_at = NOW(), resolved_at = NULL "
                "WHERE ticket_id = %s::uuid", (str(ticket_id),))
    return {"to": ticket["email"], "theirs": ticket["message"], "reply": text}


def set_status(cur, ticket_id: str, status: str) -> str:
    if status not in STATUSES:
        raise Problem("A message is new, answered or done.")
    _ticket(cur, ticket_id)
    cur.execute(
        "UPDATE support_tickets SET status = %s, updated_at = NOW(), "
        "resolved_at = CASE WHEN %s = 'resolved' THEN NOW() ELSE NULL END WHERE ticket_id = %s::uuid",
        (status, status, str(ticket_id)),
    )
    return status


# ------------------------------------------------------------------ email

def _origin() -> str:
    return (os.environ.get("DASHBOARD_URL") or "http://localhost:3001").rstrip("/")


def _page(lead: str, body: str, link: str, action: str, quiet: str) -> str:
    quoted = html.escape(body).replace("\n", "<br>")
    return f"""<!DOCTYPE html><html><body style="margin:0;background:#F5EDE0;font-family:Helvetica,Arial,sans-serif;color:#1C1917">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#FFFFFF;border-radius:14px;padding:32px">
<tr><td style="font-family:Georgia,serif;font-size:24px;color:#D86C52;padding-bottom:16px">Lulia Lesson Lab</td></tr>
<tr><td style="font-size:15px;line-height:1.5;padding-bottom:16px">{html.escape(lead)}</td></tr>
<tr><td style="font-size:15px;line-height:1.5;padding:14px 16px;background:#F5EDE0;border-radius:10px">{quoted}</td></tr>
<tr><td style="padding:24px 0"><a href="{html.escape(link, quote=True)}" style="display:inline-block;background:#D86C52;color:#FFFFFF;text-decoration:none;font-weight:bold;font-size:15px;padding:12px 22px;border-radius:10px">{html.escape(action)}</a></td></tr>
<tr><td style="font-size:13px;line-height:1.5;color:#78716C">{html.escape(quiet)}</td></tr>
</table></td></tr></table></body></html>"""


def notice_for_admins(item: dict, teacher: dict, admins: list[str]) -> list[Email]:
    """One email to each Super Admin when a message comes in, so nobody has to watch the console."""
    kind = KINDS.get(item.get("kind"), "A message")
    where = AREAS.get(item.get("area"))
    teaches = " ".join(str(part) for part in (
        f"grade {teacher['grade']}" if teacher.get("grade") else "", teacher.get("subject") or "") if part)
    who = ", ".join(part for part in (teacher.get("name") or "A teacher", teacher.get("email") or "",
                                      teacher.get("state") or "", teaches) if part)
    link = f"{_origin()}/admin/feedback"
    subject = f"Lulia feedback: {kind}" + (f" · {where}" if where else "")
    lead = f"{who} wrote:"
    quiet = "Answer it in the admin console. The teacher sees your answer in Settings and gets it by email."
    text = f"{lead}\n\n{item['message']}\n\nRead and answer it:\n{link}\n\n{quiet}\n"
    page = _page(lead, item["message"], link, "Open feedback", quiet)
    return [Email(to=address, subject=subject, text=text, html=page) for address in admins]


def reply_for_teacher(to: str, theirs: str, reply: str) -> Email:
    """The answer, sent to the teacher who wrote. It carries no account name and no student's."""
    link = f"{_origin()}/settings#feedback"
    short = " ".join(theirs.split())
    short = short if len(short) <= 160 else short[:159].rstrip() + "…"
    lead = f"You wrote to Lulia Lesson Lab: \"{short}\" Here is the answer."
    quiet = "You can write back from the Feedback card in Settings. Replies to this email are not read."
    text = f"{lead}\n\n{reply}\n\nSee it in Lulia, or write back:\n{link}\n\n{quiet}\n\nLulia Lesson Lab\n"
    return Email(to=to, subject="An answer to your Lulia feedback", text=text,
                 html=_page(lead, reply, link, "Open Lulia", quiet))
