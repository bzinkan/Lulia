"""The name a student wrote on a paper with no Lulia code, read and matched to the class list (Phase 189).

Only the picture of the Name line (``plain_pages.name_picture``) is read, and only by Amazon Textract, inside
Lulia's own AWS account, where the scans are already stored. No page, no answer and no other part of a paper goes
there, and neither the picture nor what was read goes to OpenAI, Anthropic or Google: every page a model sees has
its names painted white first, as before (decision 10). What was read is used once, here, to find the student. It
is never stored and never logged.

The reader only reads. Code decides whose the paper is, and only when it is sure:

  * two parts of a student's name are written there ("Jordan Reed", "Reed, Jordan"), or
  * one part and the initial of another ("Jordan R."), or
  * one part alone ("Jordan") when nothing else written there says otherwise,

and in each case exactly one of the teacher's students fits. A name spelled nearly the same is never taken
(decisions 55 and 79: a near spelling is only ever a question for the teacher), two students who both fit are never
chosen between, and anything else leaves the paper as it was before this phase: the teacher says whose it is.

The reader is off unless ``NAME_READER=textract``. Turn it on in production only after the AWS organization has
opted out of AI service improvement for Textract, so no name picture is kept by Amazon (``docs/NAME_READER.md``).
"""
from __future__ import annotations

import logging
import os
import threading
import time
from difflib import SequenceMatcher

from src.lms_agents.tools.school_gradebook import SUFFIXES, fold

log = logging.getLogger(__name__)

READ = "Lulia read the name on this paper."
KEPT_BOTH = "This student already has a paper for this sheet, so both are kept."

SURE_ONE = 90.0          # how sure the reader must be of a name part that stands alone
SURE_TWO = 80.0          # ... and of each part when two agree, or of an initial
MIN_ALONE = 3            # "Bo" or "Li" alone is too little to go on
RESEMBLES = 0.7          # a badly read last name still looks like the last name
BACK_OFF = 300.0         # seconds without the reader after it could not be reached
MAX_BYTES = 5_000_000    # Textract takes 10 MB; a name picture is a few KB

# Words children write beside their name, or that a page prints there. Never a name on their own, never a reason
# to doubt one.
STOP = frozenset("""
    name names first last middle student students date day class period per block hour hr homeroom room rm teacher
    grade score total points pts quiz test number num no id and the of for to
    mr mrs ms miss mx dr
    science math maths mathematics reading writing english ela language arts social studies history spelling
    monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thur thurs fri sat sun
    january february march april may june july august september october november december
    jan feb mar apr jun jul aug sep sept oct nov dec
""".split())


def enabled() -> bool:
    return (os.environ.get("NAME_READER") or "").strip().lower() == "textract"


# ---------------------------------------------------------------------------
# Reading: Amazon Textract, the name picture only
# ---------------------------------------------------------------------------
_client = None
_lock = threading.Lock()
_down_until = 0.0


def _textract():
    global _client
    with _lock:
        if _client is None:
            import boto3
            from botocore.config import Config

            _client = boto3.client(
                "textract",
                aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
                aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
                config=Config(region_name=os.environ.get("AWS_REGION", "us-east-1"), connect_timeout=5,
                              read_timeout=15, retries={"max_attempts": 2, "mode": "standard"}),
            )
        return _client


def words_of(reply: dict) -> list[dict]:
    """Textract's answer as ``[{"text", "confidence", "handwriting", "line"}]``, in reading order."""
    blocks = (reply or {}).get("Blocks") or []
    line_of: dict[str, int] = {}
    lines = [b for b in blocks if b.get("BlockType") == "LINE"]
    for n, line in enumerate(lines):
        for rel in line.get("Relationships") or []:
            if rel.get("Type") == "CHILD":
                for word_id in rel.get("Ids") or []:
                    line_of[word_id] = n
    out = []
    for b in blocks:
        if b.get("BlockType") != "WORD":
            continue
        out.append({"text": str(b.get("Text") or ""), "confidence": float(b.get("Confidence") or 0.0),
                    "handwriting": b.get("TextType") == "HANDWRITING", "line": line_of.get(b.get("Id"), -1)})
    return out


def read(picture: bytes | None, client=None) -> list[dict] | None:
    """What is written on a name picture, or None when the reader is off, cannot be reached or was given nothing.
    A failure is logged by its kind only, and the reader rests for a few minutes so a stack is not held up."""
    global _down_until
    if not picture or len(picture) > MAX_BYTES:
        return None
    if client is None:
        if not enabled() or time.monotonic() < _down_until:
            return None
        client = _textract()
    try:
        reply = client.detect_document_text(Document={"Bytes": picture})
    except Exception as exc:  # noqa: BLE001 - no name read means the teacher is asked, as before
        _down_until = time.monotonic() + BACK_OFF
        code = ((getattr(exc, "response", None) or {}).get("Error") or {}).get("Code")
        log.warning("[name_reader] the name reader could not be used (%s); the teacher is asked instead",
                    code or type(exc).__name__)
        return None
    return words_of(reply)


# ---------------------------------------------------------------------------
# Deciding: code, and only when it is sure
# ---------------------------------------------------------------------------
def parts(name: str) -> list[str]:
    """The parts of a name, folded: "O’Neil-Reed, Kae’den J." -> ["oneil", "reed", "kaeden", "j"]."""
    return [w for w in fold(name).split() if w not in SUFFIXES and not any(ch.isdigit() for ch in w)]


def _tokens(words: list[dict]) -> list[dict]:
    """What was handwritten, a folded word at a time, with how sure the reader was."""
    out: list[dict] = []
    for w in words or []:
        if not w.get("handwriting"):
            continue
        for t in fold(w.get("text") or "").split():
            if any(ch.isdigit() for ch in t):
                continue
            out.append({"t": t, "c": float(w.get("confidence") or 0.0), "line": w.get("line", -1)})
    return out


def _resembles(a: str, b: str) -> bool:
    return SequenceMatcher(None, a, b).ratio() >= RESEMBLES


def _strength(tokens: list[dict], name_parts: list[str], stop: frozenset | set) -> int:
    """0 nothing to go on, 1 one part of the name alone, 2 a part and an initial, 3 two parts."""
    wanted = [p for p in dict.fromkeys(name_parts) if len(p) >= 2]
    if not wanted:
        return 0
    found: dict[str, tuple[float, set[int]]] = {}                 # name part -> (how sure, the tokens it used)
    for i, tok in enumerate(tokens):
        spellings = [(tok["t"], tok["c"], {i})]
        if i + 1 < len(tokens) and tokens[i + 1]["line"] == tok["line"]:      # "Kae den" for Kae'den
            nxt = tokens[i + 1]
            spellings.append((tok["t"] + nxt["t"], min(tok["c"], nxt["c"]), {i, i + 1}))
        for text, sure, used in spellings:
            if text in wanted and sure >= SURE_TWO and sure > found.get(text, (0.0, set()))[0]:
                found[text] = (sure, used)
    solid = [p for p in found if p not in stop]                    # "May" beside a name may be the date
    if len(solid) >= 2 and any(len(p) >= MIN_ALONE for p in solid):
        return 3
    if len(solid) != 1:
        return 0
    part = solid[0]
    sure, used = found[part]
    if len(part) < MIN_ALONE or sure < SURE_ONE:
        return 0
    others = [p for p in name_parts if p != part]
    initial = False
    for i, tok in enumerate(tokens):
        if i in used:
            continue
        text = tok["t"]
        if len(text) == 1:
            if tok["c"] < SURE_ONE:                                # a stray mark read as a letter
                continue
            if any(o.startswith(text) for o in others):
                initial = True
            else:
                return 0                                           # "Jordan K." is not Jordan Reed
        elif len(text) >= MIN_ALONE and text not in stop:
            if not any(_resembles(text, o) for o in others if len(o) >= 2):
                return 0                                           # another word there that is not this name
    return 2 if initial else 1


def match(words: list[dict] | None, students: list[dict], class_id: str | None = None,
          also_stop: tuple[str, ...] | list[str] = ()) -> dict | None:
    """The one student what was written names, or None. ``students`` are the teacher's own, any class, as
    ``{"student_id", "class_id", "display_name", ...}``; ``class_id`` is the class the stack was scanned for, which
    settles only the same child on two class lists. ``also_stop`` are words that are never a student's name here
    (the teacher's own name, which children write on their papers)."""
    tokens = _tokens(words or [])
    if not tokens or not students:
        return None
    stop = STOP | {w for w in also_stop if w}
    best, winners = 0, []
    for student in students:
        name_parts = parts(student.get("display_name") or "")
        strength = _strength(tokens, name_parts, stop)
        if strength > best:
            best, winners = strength, [(student, name_parts)]
        elif strength and strength == best:
            winners.append((student, name_parts))
    if not winners:
        return None
    if len(winners) == 1:
        return winners[0][0]
    if len({" ".join(sorted(p)) for _, p in winners}) > 1:         # two children fit: never chosen between
        return None
    here = [s for s, _ in winners if class_id and str(s.get("class_id")) == str(class_id)]
    return here[0] if len(here) == 1 else None


def candidates(cur, teacher_id: str) -> dict:
    """Everyone a paper of this teacher's could be: the active students of their classes that are not archived,
    and the teacher's own name, which is never a student's."""
    cur.execute(
        "SELECT st.student_id::text AS student_id, st.class_id::text AS class_id, st.class_number, st.display_name "
        "FROM students st JOIN classes c ON c.class_id = st.class_id "
        "WHERE c.teacher_id = %s::uuid AND st.active AND c.archived_at IS NULL "
        "ORDER BY c.created_at, st.class_number",
        (teacher_id,),
    )
    students = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT name FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))
    row = cur.fetchone()
    teacher = parts((dict(row).get("name") if row else "") or "")
    return {"students": students, "also_stop": tuple(p for p in teacher if len(p) >= 2)}


def whose(picture: bytes | None, people: dict, class_id: str | None, client=None) -> dict | None:
    """Read one name picture and say whose paper it is: ``{"student_id", "class_id", "label"}``, or None when the
    reader is off, read nothing, or code is not sure."""
    from src.lms_agents.tools import sheet_codes

    if not (people or {}).get("students"):
        return None
    words = read(picture, client=client)
    if not words:
        return None
    student = match(words, people["students"], class_id, people.get("also_stop") or ())
    if not student:
        return None
    return {"student_id": student["student_id"], "class_id": student["class_id"],
            "label": sheet_codes.student_label(student)}
