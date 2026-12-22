"""Lulia's files in a teacher's Google Drive: Google Docs, Sheets, Slides and Forms.

Everything goes through the Drive connection's one permission (``drive.file``):
Lulia can create files and see only the files it created. A Word file, an Excel
file or a PowerPoint is uploaded and Google converts it (Docs, Sheets, Slides). A
quiz becomes a Google Form through the Forms API, with the key's answers set so
choice and short answers grade themselves. No model is called. What a class sends
back is read by Grade from Classroom (``form_answers``), only when the teacher asks.

``form_plan`` decides what the Form holds and needs no network; ``make_form``
sends it. Every file is recorded in ``google_exports`` so a second click opens
the same file instead of making another, and a Classroom draft can attach a
Form's student link.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from contextlib import contextmanager
from uuid import uuid4

from anyio import CancelScope
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.math_notation import has_math, plain_math
from src.lms_agents.tools.quiz_key import misordered_choice_letters, scoring_rules, teacher_scored
from src.lms_agents.tools.google_integration_sync import DRIVE, SyncError, api_for, transaction

log = logging.getLogger(__name__)

UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FORMS = "https://forms.googleapis.com/v1/forms"
GOOGLE_TYPES = {
    "doc": "application/vnd.google-apps.document",
    "slides": "application/vnd.google-apps.presentation",
    "sheet": "application/vnd.google-apps.spreadsheet",
}
OFFICE_TYPES = {
    "doc": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "slides": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "sheet": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
OPEN_URLS = {
    "doc": "https://docs.google.com/document/d/{id}/edit",
    "slides": "https://docs.google.com/presentation/d/{id}/edit",
    "sheet": "https://docs.google.com/spreadsheets/d/{id}/edit",
    "form": "https://docs.google.com/forms/d/{id}/edit",
}
SHORT_ANSWER = 60            # a key answer this short can be matched by Forms
SHORT_WORDS = 4              # and of no more words than this: Forms matches a typed answer letter for letter
TEXT_LIMIT = 4000            # Longer sources span multiple text items.
TITLE_LIMIT = 2000           # a question longer than this goes into text items above its answer box
BANK_BUTTONS = 5             # up to this many word-bank choices are buttons; more are a dropdown
INVALID = "google_invalid_request"      # Google's 400: something in the request it will not take
NO_ANSWER = ("(open response)", "(no answer yet)")      # what a sheet writes where its key has no answer
LONG_ANSWER_WORDS = re.compile(r"\b(explain|describe|why|how do you know|justify|compare|show your work|tell how)\b", re.I)


def drive_subject(teacher_id: str) -> str | None:
    """The Google account the teacher's Drive connection uses, if it is connected."""
    with transaction() as cur:
        cur.execute("""SELECT google_subject FROM google_integration_connections
                       WHERE teacher_id=%s AND provider='drive' AND status='connected'""", (str(teacher_id),))
        row = cur.fetchone()
    return row["google_subject"] if row else None


async def finish_receipt_call(call, *args, release_on_cancel=None, **kwargs):
    """Join work involving the upload lease before cancellation releases it."""
    worker = asyncio.create_task(asyncio.to_thread(call, *args, **kwargs))
    with CancelScope(shield=True):
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            # Task.cancel() bypasses an AnyIO scope. Keep joining even if the
            # caller cancels again, so no worker can touch a returned socket.
            while not worker.done():
                try:
                    await asyncio.wait([worker])
                except asyncio.CancelledError:
                    continue
            if not worker.cancelled() and worker.exception() is None and release_on_cancel is not None:
                await finish_receipt_call(release_on_cancel, worker.result())
            raise


@contextmanager
def _receipts(conn):
    """Use the caller's upload claim when present, or a standalone transaction."""
    if conn is None:
        with transaction() as cur:
            yield cur
    else:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur


def existing(teacher_id: str, kind: str, *, subject: str | None, assignment_id: str | None = None,
             class_id: str | None = None, variant: str = "student", version: int | None = None,
             plan_id: str | None = None, fingerprint: str | None = None, conn=None) -> dict | None:
    """The file already saved for this sheet (or class, or week), version and Google account.
    A week's file also matches its fingerprint, so a changed week gets a new file."""
    with _receipts(conn) as cur:
        cur.execute(
            """SELECT google_file_id, url, responder_url, created_at FROM google_exports
               WHERE teacher_id=%s AND kind=%s AND variant=%s
                 AND assignment_id IS NOT DISTINCT FROM %s::uuid AND class_id IS NOT DISTINCT FROM %s::uuid
                 AND version IS NOT DISTINCT FROM %s AND google_subject IS NOT DISTINCT FROM %s
                 AND plan_id IS NOT DISTINCT FROM %s::uuid AND fingerprint IS NOT DISTINCT FROM %s
               ORDER BY created_at DESC LIMIT 1""",
            (str(teacher_id), kind, variant, assignment_id, class_id, version, subject, plan_id, fingerprint),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def _record(teacher_id: str, kind: str, file_id: str, url: str, *, subject: str | None, assignment_id=None,
            class_id=None, variant="student", version=None, responder_url=None, plan_id=None,
            fingerprint=None, conn=None) -> None:
    with _receipts(conn) as cur:
        cur.execute(
            """INSERT INTO google_exports (teacher_id, assignment_id, class_id, kind, variant, version,
                                           google_subject, google_file_id, url, responder_url, plan_id, fingerprint)
               VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s::uuid, %s)""",
            (str(teacher_id), assignment_id, class_id, kind, variant, version, subject, file_id, url, responder_url,
             plan_id, fingerprint),
        )
    if conn is not None:
        conn.commit()


def _safe_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "Lulia file")).strip()[:180] or "Lulia file"


async def upload_office_file(teacher_id: str, kind: str, name: str, data: bytes, *, assignment_id=None,
                             class_id=None, variant: str = "student", version=None, plan_id=None,
                             fingerprint=None, drive_session=None, receipt_conn=None) -> dict:
    """Upload a Word, Excel or PowerPoint file and let Google convert it. Returns {url, name, existing}."""
    if kind not in GOOGLE_TYPES:
        raise SyncError("unsupported", "Lulia can save a Google Doc, Sheet or Slides here.")
    if drive_session is None:
        subject = await asyncio.to_thread(drive_subject, teacher_id)
        api = await api_for(teacher_id, "drive")
    else:
        api, subject = drive_session
    boundary = uuid4().hex
    metadata = json.dumps({"name": _safe_name(name), "mimeType": GOOGLE_TYPES[kind]})
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n"
        f"--{boundary}\r\nContent-Type: {OFFICE_TYPES[kind]}\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    result = await api.json(
        "POST", UPLOAD, params={"uploadType": "multipart", "fields": "id,webViewLink"},
        headers={"Content-Type": f"multipart/related; boundary={boundary}"}, content=body,
    )
    file_id = result.get("id")
    if not file_id:
        raise SyncError("upload_unconfirmed", "Google did not confirm the upload. Check your Drive before trying again.", 502)
    url = result.get("webViewLink") or OPEN_URLS[kind].format(id=file_id)
    persist = asyncio.to_thread if receipt_conn is None else finish_receipt_call
    await persist(_record, teacher_id, kind, file_id, url, subject=subject, assignment_id=assignment_id,
                  class_id=class_id, variant=variant, version=version, plan_id=plan_id,
                  fingerprint=fingerprint, **({"conn": receipt_conn} if receipt_conn is not None else {}))
    result = {"url": url, "name": _safe_name(name), "existing": False}
    if drive_session is not None:
        result["file_id"] = file_id
    return result


# ---------------------------------------------------------------------------
# A quiz as a Google Form
# ---------------------------------------------------------------------------
def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _math_choice(text) -> str:
    return "".join(str(text or "").replace("−", "-").split())


def _option_text(option) -> str:
    if isinstance(option, str):
        return option.strip()
    if isinstance(option, dict):
        for key in ("label", "text", "word", "picture", "image", "name", "option", "value"):
            if option.get(key):
                return str(option[key]).strip()
    return ""


def _choices(q: dict, *, exact=False) -> list[str] | None:
    """The question's choices as text, or None when they are not words (clocks,
    shapes, or pictures whose words the sheet hides on purpose)."""
    visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
    raw = q.get("options") if isinstance(q.get("options"), list) and len(q.get("options")) >= 2 else None
    if raw is None and str(visual.get("type") or "") in ("picture_choice", "picture_options"):
        if visual.get("words") is False:
            return None
        raw = visual.get("options")
        if any(isinstance(o, dict) and (o.get("clock") is not None or o.get("time") is not None) for o in raw or []):
            return None
    texts = [_option_text(o) for o in raw or []]
    if len(texts) < 2 or not all(texts):
        return None
    if not exact and not any(has_math(t) for t in texts) and len({_norm(t) for t in texts}) != len(texts):
        return None
    return texts[:10]


def _choice_answer(options: list[str], answer: str) -> str | None:
    """Which option the key names: its text, its letter ("B", "B. government"), or
    an option the answer contains. None when the key cannot be matched for sure."""
    key = _norm(answer)
    if not key:
        return None
    for option in options:
        if _norm(option) == key:
            return option
    letter = re.match(r"^\s*\(?([A-Ja-j])[\).:]?(?:\s+(.*))?$", str(answer))
    if letter:
        index = ord(letter.group(1).upper()) - 65
        rest = _norm(letter.group(2) or "")
        if 0 <= index < len(options) and (not rest or rest == _norm(options[index])):
            return options[index]
        if rest and 0 <= index < len(options):
            return None            # "C. laws" when C is "courts": the key contradicts itself
    inside = [o for o in options if _norm(o) and re.search(rf"\b{re.escape(_norm(o))}\b", key)]
    return inside[0] if len(inside) == 1 else None


def _choice_answers(options: list[str], answer: str, normalize=_norm) -> list[str] | None:
    """Which options a "select all that apply" key names, in the options' order. None when any
    part of the key matches no option, so the Form never marks by half a key."""
    text = str(answer or "")
    whole = _named_choice(options, text, normalize)
    if whole:
        return [whole]
    for separators in (r"\s*;\s*|\s*\n\s*", r"\s*,\s*|\s+and\s+|\s*&\s*"):
        parts = [p.strip() for p in re.split(separators, text) if p.strip()]
        if len(parts) >= 2:
            found = [_named_choice(options, p, normalize) for p in parts]
            return [o for o in options if o in found] if all(found) else None
    return None


def _named_choice(options: list[str], answer: str, normalize=_norm) -> str | None:
    """The option a key names by its own words or its letter. Never "an option the answer happens
    to contain": with several right answers, half a match would mark a student wrong."""
    key = normalize(answer)
    for option in options:
        if key and normalize(option) == key:
            return option
    letter = re.match(r"^\s*\(?([A-Ja-j])[\).:]?(?:\s+(.*))?$", str(answer))
    if letter:
        index = ord(letter.group(1).upper()) - 65
        rest = normalize(letter.group(2) or "")
        if 0 <= index < len(options) and (not rest or rest == normalize(options[index])):
            return options[index]
    return None


def _points(value) -> int:
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return 1


def _one_line(text) -> str:
    """Words on one line. Google Forms takes no line break in a title or in a choice: with one in either it
    refuses the whole request and no Form is made (Brian's uploaded quiz, 2026-12-09)."""
    return " ".join(str(text or "").split())


def _title_and_rest(text) -> tuple[str, str]:
    """A question of several lines as a Form shows it: the first line is its title, and the lines after it sit
    under the title as its description, the one place a Form keeps line breaks."""
    lines = [line for line in (_one_line(part) for part in str(text or "").splitlines()) if line]
    return (lines[0], "\n".join(lines[1:])) if lines else ("", "")


def _key_choice(options: list[str], answer: str) -> str | None:
    """The one choice a key names, among choices as the Form will show them."""
    shown = [_one_line(plain_math(option)) for option in options]
    if any(has_math(option) for option in options):
        return _named_choice(shown, answer, _math_choice)
    return _choice_answer(shown, answer)


def _stem_choices(stem: str, *, exact=False) -> tuple[str, list[str]] | None:
    """A question's choices from where a sheet's writer puts them, inside the question's own words
    ("...What might it be?\\nA. A mineral\\nB. A cloud"), as (stem, choices). None unless they can be a Form's
    choices: two to ten of them, no two the same."""
    from src.lms_agents.tools.sheet_text import lettered_choices

    found = lettered_choices(stem)
    if not found or not 2 <= len(found[1]) <= 10:
        return None
    shown = [_one_line(plain_math(choice)) for choice in found[1]]
    same = _math_choice if exact or any(has_math(choice) for choice in found[1]) else (lambda c: _norm(c) or c.lower())
    if not all(shown) or len({same(choice) for choice in shown}) != len(shown):
        return None
    return found[0], found[1]


# A sheet's word bank (Phase 185), which a matching question answers from: "E. Condensation: water vapor cools".
_BANK_LETTER = re.compile(r"^\(?([A-Za-z])[\).:]\s+(?=\S)")
_BANK_KEY = re.compile(r"^\(?([A-Za-z])(?:[\).:]\s*(.*))?$", re.S)
_BANK_RANGE = re.compile(r"\b([A-Z])\s*(?:[–—-]|to|through)\s*([A-Z])\b")


def _bank(content: dict) -> list[str]:
    """The sheet's word bank as a Form lists it: each entry on one line, none twice."""
    raw = content.get("word_bank")
    entries = [_one_line(plain_math(str(w))) for w in raw if isinstance(w, (str, int, float))] if isinstance(raw, list) else []
    return list(dict.fromkeys(entry for entry in entries if entry))


def _bank_parts(entry: str) -> tuple[str, str, str]:
    """(letter, words, term) of a word-bank entry: its letter if it has one, the words after the letter, and
    the term those words open with ("Condensation" of "Condensation: water vapor changes to liquid water")."""
    lettered = _BANK_LETTER.match(entry)
    words = entry[lettered.end():] if lettered else entry
    term = re.split(r"\s*(?::|—|–|\s-\s|=)\s*", words, maxsplit=1)[0]
    return (lettered.group(1).upper() if lettered else ""), words, term


def _bank_entry(entries: list[str], answer: str) -> str | None:
    """Which word-bank entry a key names: by its letter ("E", or "E. Condensation" for the entry that opens
    that way), or by its words or its term alone. None when the key names none of them, could be two, or says
    more than the entry does ("G. Igneous rock. It formed when melted rock cooled."): that answer is written."""
    key = str(answer or "").strip()
    if not _norm(key) or len(entries) < 2:
        return None
    parts = [_bank_parts(entry) for entry in entries]
    letters = [letter for letter, _, _ in parts]
    said = _BANK_KEY.match(key)
    if said and all(letters) and len(set(letters)) == len(letters) and said.group(1).upper() in letters:
        index = letters.index(said.group(1).upper())
        rest = _norm(said.group(2) or "")
        return entries[index] if rest in ("", _norm(parts[index][1]), _norm(parts[index][2])) else None
    named = [entry for entry, (_, words, term) in zip(entries, parts)
             if _norm(key) in (_norm(entry), _norm(words), _norm(term))]
    return named[0] if len(named) == 1 else None


def _bank_choices(entries: list[str], right: str, stem: str) -> list[str]:
    """The entries one question chooses from: the letters its own words name ("Match the process to D–F") when
    the right entry is among them, else the whole bank."""
    letters = [_bank_parts(entry)[0] for entry in entries]
    said = _BANK_RANGE.search(stem)
    if said and all(letters) and said.group(1) in letters and said.group(2) in letters:
        first, last = letters.index(said.group(1)), letters.index(said.group(2))
        if first < last and first <= entries.index(right) <= last:
            return entries[first:last + 1]
    return entries


def _match_parts(q: dict) -> tuple[list[str], list[str]] | None:
    """A matching exercise kept as one question (``match_list``, Phase 201) as a Form can hold it: its items
    and the choices they are answered from, each on one line. None when the question is not one, or when two of
    its choices read the same on a Form: Google refuses those, so that question is one to write an answer to."""
    from src.lms_agents.tools import match_list

    found = match_list.read(q.get("visual"))
    if not found:
        return None
    rows = [_one_line(plain_math(row)) for row in found[0]]
    options = [_one_line(plain_math(option)) for option in found[1]]
    if not all(rows) or not all(options) or len({_norm(option) or option.lower() for option in options}) != len(options):
        return None
    return rows, options


def _check_unit_quiz_sources(order, content):
    """Readback can only detect changes after export. Check the public givens before planning."""
    from src.lms_agents.tools import lesson_tables
    from src.lms_agents.tools.assignment_docx import DocxUnavailable

    shared = order.get("lesson_collection")
    if order.get("package_mode") != "unit" or not isinstance(shared, dict) or not shared.get("record"):
        return
    order = {**order, "output_template_id": "quiz_test"}
    # Inspect only what a student will see. Drawings in private solutions and
    # teacher corrections do not require an additional diagram on the Form.
    tasks = []
    for q in content.get("questions") or []:
        if isinstance(q, dict):
            # "On the paper grid" has the same dependency as "on the grid".
            text = re.sub(r"\bpaper\s+(?=grids?\b)", "", str(q.get("question_text") or ""), flags=re.I)
            tasks.append({"question_text": text, "visual": q.get("visual")})
    public = {"questions": tasks}
    reference = content.get("reference_visual")
    if isinstance(reference, dict) and not reference.get("teacher_only"):
        public["reference_visual"] = reference
    if reason := lesson_tables.authoring_issue(order, public):
        raise DocxUnavailable(reason)

    # A shared record alone does not require an overview on every quiz. When
    # explicitly requested, the full original must survive, including its units.
    if re.search(r"\b(?:give|show|include|provide|print|repeat|keep|display|use)\s+(?:the\s+)?"
                 r"(?:original|unchanged|full|complete|shared|same)\s+(?:\w+\s+){0,2}table\b",
                 str(shared.get("visual") or ""), re.I):
        probe = {"shared_visual": public.get("reference_visual")}
        lesson_tables.quiz_reference(order, probe)
        if "reference_visual" not in probe:
            raise DocxUnavailable("Restore the approved quiz reference table before exporting.")


def quiz_reference_lines(order: dict, content: dict) -> tuple[list[str], set[int]]:
    """Give Forms and text-only LMS exports the same student-visible rows and units."""
    from src.lms_agents.tools import printed_support
    from src.lms_agents.tools.answer_rules import _question_number
    from src.lms_agents.tools.assignment_docx import DocxUnavailable

    _check_unit_quiz_sources(order, content)
    requested = content.get("reference_visual")
    shared = content.get("shared_visual")
    if shared and not (isinstance(shared, dict) and shared.get("teacher_only")):
        raise DocxUnavailable("Check the shared quiz visual before exporting. Use Word or PDF for diagrams.")
    if requested is None or (isinstance(requested, dict) and requested.get("teacher_only")):
        return [], set()
    record, repeat = printed_support.quiz_table(content, False)
    if not record:
        raise DocxUnavailable("Check the quiz reference table before exporting.")
    # Print tolerates invalid repeat markers on older copies. Transfers must
    # preserve each requested repetition, including on a nonconsecutive key.
    markers = requested.get("repeat_with_questions", [])
    tasks = (q for q in content.get("questions") or [] if isinstance(q, dict))
    numbers = {_question_number(q.get("question_number", i)) for i, q in enumerate(tasks, 1)}
    if not isinstance(markers, list) or any(type(n) is not int or n <= 0 or n not in numbers for n in markers):
        raise DocxUnavailable("Review the reference table’s question numbers before exporting.")
    # Keep every label beside its value, even when a narrow display wraps a row.
    return ["  ·  ".join(f"{label}: {value}" for label, value in zip(record[0], cells))
            for cells in record[1:]], repeat


def form_plan(row: dict, *, preview=False) -> dict:
    """What the Form holds, in order, with image sources keyed by question position.

    ``graded`` and ``manual`` count questions as the sheet numbers them. A matching exercise is one question on
    the sheet and several items here (its directions, then a pick for each part: 8a, 8b, 8c), so ``parts`` says
    which items belong to one: ``{item index: [index of its directions, whether the whole exercise marks itself]}``.
    ``asks`` says which question of the sheet each item answers, for reading the class's responses back
    (``form_answers``): ``{item index: [question number as the key has it, part of a matching exercise or None]}``."""
    from src.lms_agents.tools import match_list
    from src.lms_agents.tools.answer_rules import _question_number, grading_key
    from src.lms_agents.tools.assignment_docx import DocxUnavailable, _boxes, check_exportable
    from src.lms_agents.tools import printed_support
    from src.lms_agents.tools.slide_artwork import question_art
    from src.lms_agents.tools.sheet_text import notation, question_lines, secondary
    from src.lms_agents.tools.humanities_export import reading_pages, rubric_criteria, rubric_lines, rubric_title
    from src.lms_agents.tools.humanities_sources import read_sources
    from src.lms_agents.tools.student_support import intro

    content = check_exportable(row)
    key = {str(item["question_number"]): item for item in grading_key({**row, "content_json": content, "questions": content.get("questions")})}
    title = plain_math(str(content.get("title") or row.get("title") or "Quiz")).strip()[:300]
    items: list[dict] = [{
        "title": "Your name",
        "questionItem": {"question": {"required": True, "textQuestion": {"paragraph": False}}},
    }]
    instructions = plain_math(str(content.get("instructions") or "")).strip()
    reference = ""
    repeat = set()
    guide = {}
    if row.get("output_template_id") == "study_guide":
        guide = printed_support.study_scaffolds(content.get("scaffolds"), False)
        examples = [guide.get("worked_example"), *guide["worked_examples"]]
        # Question pictures travel with their own response. A worked diagram needs
        # an independent image, which the current text-only introduction cannot hold.
        if guide.get("record_table") or any(isinstance(e, dict) and e.get("visual") for e in examples):
            raise DocxUnavailable("This study guide needs a worked diagram or shared table. Use Word or PDF to keep it with the example.")
    if row.get("output_template_id") == "quiz_test":
        if duration := printed_support.duration_label(content):
            instructions = " · ".join(filter(None, (duration, instructions)))
        requested = content.get("reference_visual")
        rows, repeat = quiz_reference_lines(row.get("work_order") or {}, content)
        reference = "\n".join(rows)
        if len(reference) > TEXT_LIMIT:
            raise DocxUnavailable("The complete reference table is too long for this Google Form.")
    for start in range(TEXT_LIMIT, len(instructions), TEXT_LIMIT):
        items.append({"title": "Directions (continued)", "textItem": {},
                      "description": instructions[start:start + TEXT_LIMIT]})
    from src.lms_agents.tools.humanities_export import cited_content
    content = cited_content(content)
    if section := intro(content):
        heading, text = section
        text = plain_math(text)
        for start in range(0, len(text), TEXT_LIMIT):
            items.append({"title": heading, "textItem": {}, "description": text[start:start + TEXT_LIMIT]})
    # Reserve space for unit numbers; one text item per page keeps every cited unit in the Form.
    for page in reading_pages(read_sources(content), max_chars=TEXT_LIMIT - 300, max_units=14):
        separator = "\n" if page["unit"] == "line" else "\n\n"
        verses = [("\n" if i in page["breaks_before"] else "") + f"{i}. {plain_math(p)}" for i, p in page["paragraphs"]]
        description = separator.join(verses)
        heading = plain_math(page["heading"])
        if page["pages"] > 1:
            heading += f" ({page['page']} of {page['pages']})"
        credit = plain_math(page["credit"])
        if credit and page["page"] == 1:
            if len(description) + len(credit) + 2 <= TEXT_LIMIT:
                description = credit + "\n\n" + description
            else:
                for start in range(0, len(credit), TEXT_LIMIT):
                    items.append({"title": heading[:300], "textItem": {},
                                  "description": credit[start:start + TEXT_LIMIT]})
        items.append({"title": heading[:300], "textItem": {}, "description": description})
    for criterion in rubric_criteria(content):
        items.append({"title": plain_math(rubric_title(content) + " — " + criterion["label"])[:300], "textItem": {},
                      "description": plain_math("\n".join(rubric_lines(criterion)))})

    # The word bank (Phase 185) is printed once above a sheet's questions, and its matching questions cannot be
    # answered without it: the Form shows it above them too.
    bank = _bank(content)
    if bank:
        items.append({"title": "Word bank", "textItem": {}, "description": "\n".join(bank)[:TEXT_LIMIT]})

    pictures: list[tuple[int, dict]] = []
    parts: dict[int, list] = {}
    asks: dict[int, list] = {}
    asked = graded = manual = 0
    work_order = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    from_file = work_order.get("source") == "teacher_file"       # a quiz read from the teacher's own file (Phase 162)
    if reference:
        items.append({"title": "Reference table", "textItem": {}, "description": reference})
    if (guide or row.get("output_template_id") == "quiz_test" and not from_file) and content.get("scaffolds"):
        # Use only the student-facing text. A frame supports a scored question, never adds one.
        before, after = _boxes(guide or printed_support.scaffolds(content["scaffolds"], False), teacher=False)
        if guide:
            for example in guide["worked_examples"]:
                if isinstance(example, dict):
                    boxes, _ = _boxes({"worked_example": example}, teacher=False)
                    before.extend(boxes)
        for box in before + after:
            text = plain_math("\n".join(box["lines"] + box["items"] + box["steps"]))
            for start in range(0, len(text), TEXT_LIMIT):
                items.append({"title": _one_line(box["title"])[:300], "textItem": {},
                              "description": text[start:start + TEXT_LIMIT]})
    last_section = ""
    for q in content.get("questions") or []:
        if not isinstance(q, dict):
            continue
        section = _one_line(plain_math(str(q.get("section") or "")))[:80]
        if section and section != last_section:          # each part's heading once, above its first question
            items.append({"title": section, "textItem": {}})
        last_section = section
        number = q.get("question_number")
        asked += 1
        in_key = _question_number(number) if _question_number(number) is not None else asked
        if reference and in_key in repeat:
            visual = q.get("visual")
            if not (isinstance(visual, dict) and visual.get("type") == "data_table"
                    and all(visual.get(k) == requested.get(k) for k in ("headers", "rows"))):
                items.append({"title": f"Reference for question {in_key}", "textItem": {}, "description": reference})
        entry = key.get(str(number)) or {}
        answer = str(entry.get("correct_answer") or "").strip()
        if answer.lower() in NO_ANSWER:
            answer = ""
        points = _points(entry.get("points", 1))
        stem = str(q.get("question_text") or q.get("text") or "").strip()
        kind = str(q.get("question_type") or "")
        rules = scoring_rules(q)
        strict = rules["case_sensitive"] or rules["punctuation_sensitive"]
        performance = teacher_scored(q)
        written = bool(entry.get("analytic_rubric") or entry.get("review_criteria") or performance
                       or (entry.get("question") or q).get("criteria"))
        matching = _match_parts(q) if not written else None
        if matching and points % len(matching[0]):
            # Splitting a five-point task into three whole-number parts would change
            # its value. Keep the original list and score the response as one task.
            matching = None
        if matching:
            # A matching exercise stays one question, numbered as the teacher's file numbers it (Phase 201): its
            # directions once, then a pick for each part (8a, 8b, 8c) that marks itself from the key's own line.
            rows, choices = matching
            words = notation(stem, work_order.get("grade_level")) if (
                secondary(work_order.get("grade_level")) and not content.get("sources")) else stem
            words = plain_math(words)
            numbered = number not in (None, "")
            head, rest = _title_and_rest(words)
            lead: dict = {"title": f"{number}. {head}" if numbered else head, "textItem": {}}
            if len(words) + (len(str(number)) + 2 if numbered else 0) > TITLE_LIMIT:
                lead = {"title": f"Question {number}" if numbered else "Question", "textItem": {},
                        "description": words[:TEXT_LIMIT]}
            elif rest:
                lead["description"] = rest
            directions = len(items)
            items.append(lead)
            said = match_list.part_answers(answer, len(rows)) or [""] * len(rows)
            rights = [_choice_answer(choices, given) for given in said]
            each = points // len(rows)
            picked = "RADIO" if len(choices) <= BANK_BUTTONS else "DROP_DOWN"
            if key_of_picture := match_list.picture_key(q.get("visual")):     # the picture it is answered from, on its first part
                pictures.append((len(items), {"type": "file_picture", "key": key_of_picture}))
            for index, (matched, right) in enumerate(zip(rows, rights)):
                name = f"{number}{match_list.label(index)}" if numbered else match_list.label(index)
                part: dict = {"title": f"{name}. {matched}"}
                if len(part["title"]) > TITLE_LIMIT:
                    part = {"title": name, "description": matched[:TEXT_LIMIT]}
                question = {"required": True, "choiceQuestion": {"type": picked, "options": [{"value": c} for c in choices]}}
                if right:
                    question["grading"] = {"pointValue": each, "correctAnswers": {"answers": [{"value": right}]}}
                question.setdefault("grading", {"pointValue": each})
                part["questionItem"] = {"question": question}
                parts[len(items)] = [directions, all(rights)]
                asks[len(items)] = [in_key, index]
                items.append(part)
            if all(rights):
                graded += 1
            else:          # the key names no choice for a part: the teacher marks that part in Forms
                manual += 1
            continue
        if match_list.read(q.get("visual")):
            # A matching exercise a Form cannot hold a part at a time is one answer to write, with its list as
            # a picture: the teacher marks it, and its key line ("a. …; b. …") is never what a student must type.
            kind = "open_response"
        # The prose normalizer drops signs, operators and punctuation. Keep distinct
        # printed choices such as -4 and 4 or x + 4 and x - 4, even without TeX.
        choice_task = kind in ("multiple_choice", "multi_select")
        options = None if written else _choices(q, exact=strict or choice_task)
        if options and choice_task and len({_norm(o) for o in options}) < len(options):
            strict = True
        if options is None and kind != "open_response" and not written:
            # A sheet's writer has no field for choices and writes them into the question. They are the Form's
            # choices when the key names one of them; otherwise the question stays one to write an answer to.
            found = _stem_choices(stem, exact=strict or choice_task)
            if found and choice_task and len({_norm(o) for o in found[1]}) < len(found[1]):
                strict = True
            if found and (kind == "multi_select" or (_named_choice(found[1], answer, _one_line) if strict
                                                     else _key_choice(found[1], answer))):
                stem, options = found
            # A literal such as JavaScript's lowercase true must stay typed. Generating
            # "True" instead changes what the student can enter and drops the point value.
            elif not strict and _norm(answer) in ("true", "false"):
                options = ["True", "False"]
        math_options = any(has_math(option) for option in options or [])
        stem = question_lines(stem, options, form=True)
        if secondary(work_order.get("grade_level")) and not content.get("sources"):
            stem = notation(stem, work_order.get("grade_level"))
        stem = plain_math(stem)
        if options:
            options = [_one_line(plain_math(option)) for option in options]
            if misordered_choice_letters(options):
                raise DocxUnavailable(f"Check the order of the answer letters for question {in_key} before exporting.")
        duplicate_labels = bool(options) and (
            len(set(options)) < len(options) or (math_options and len({_math_choice(o) for o in options}) < len(options)))
        if duplicate_labels:
            # Forms requires unique values. Preserve position and send the ambiguous key to teacher review.
            options = [f"{chr(65 + i)}. {label}" for i, label in enumerate(options)]
        # A title is one line (`_one_line`): the first line of the question, with the rest under it.
        head, rest = _title_and_rest(stem)
        numbered = number not in (None, "")
        item: dict = {"title": f"{number}. {head}" if numbered else head}
        if len(stem) + (len(str(number)) + 2 if numbered else 0) > TITLE_LIMIT:
            heading = f"Question {number}" if number is not None else "Question"
            for start in range(0, len(stem), TEXT_LIMIT):
                items.append({"title": heading, "description": stem[start:start + TEXT_LIMIT], "textItem": {}})
            item = {"title": f"{heading} — response"}
        elif rest:
            item["description"] = rest
        # A question answered from the word bank picks its entry, when the key names one and nothing more.
        banked = _bank_entry(bank, answer) if bank and not options and kind != "open_response" and not strict else None
        right = None
        if options and not duplicate_labels:
            if strict:
                right = _named_choice(options, plain_math(answer), _one_line)
            else:
                right = _named_choice(options, answer, _math_choice) if math_options else _choice_answer(options, answer)
        if written:
            if performance:
                direction = "Show your work to your teacher."
                if kind.lower() == "short_answer" and str(q.get("response_mode") or "").lower() == "oral":
                    direction = "Say your answer to your teacher. This form does not record your voice."
                item["description"] = "\n".join(filter(None, (item.get("description"),
                    direction + " You can leave the response box blank.")))
            question = {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": points}}
            manual += 1
        elif options and kind == "multi_select":      # "select all that apply": boxes to tick, marked only by a whole key
            normalize = _one_line if strict else _math_choice if math_options else _norm
            rights = _choice_answers(options, answer, normalize) if not duplicate_labels else None
            question = {"required": True, "choiceQuestion": {"type": "CHECKBOX", "options": [{"value": o} for o in options]}}
            if rights:
                question["grading"] = {"pointValue": points, "correctAnswers": {"answers": [{"value": r} for r in rights]}}
                graded += 1
            else:
                manual += 1
        elif options:
            question = {"required": True, "choiceQuestion": {"type": "RADIO", "options": [{"value": o} for o in options]}}
            if right:
                question["grading"] = {"pointValue": points, "correctAnswers": {"answers": [{"value": right}]}}
                graded += 1
            else:          # the key names no single choice: the teacher marks it in Forms
                manual += 1
        elif banked:
            choices = _bank_choices(bank, banked, stem)
            question = {"required": True,
                        "choiceQuestion": {"type": "RADIO" if len(choices) <= BANK_BUTTONS else "DROP_DOWN",
                                           "options": [{"value": choice} for choice in choices]},
                        "grading": {"pointValue": points, "correctAnswers": {"answers": [{"value": banked}]}}}
            graded += 1
        elif kind != "open_response" and (entry.get("symbolic_answer") or strict or rules.get("required_form")
                                          or rules["require_units"]):
            # A Form cannot enforce all notation, letter case or unit rules on a typed answer.
            question = {"required": True, "textQuestion": {"paragraph": False}, "grading": {"pointValue": points}}
            manual += 1
        elif kind != "open_response" and answer and len(answer) <= SHORT_ANSWER and "\n" not in answer \
                and len(answer.split()) <= SHORT_WORDS and not LONG_ANSWER_WORDS.search(stem):
            accepted = [answer] + [
                _one_line(a) for a in entry.get("acceptable_alternatives") or []
                if _one_line(a) and len(str(a)) <= SHORT_ANSWER]
            question = {"required": True, "textQuestion": {"paragraph": False},
                        "grading": {"pointValue": points,
                                    "correctAnswers": {"answers": [{"value": a} for a in dict.fromkeys(accepted)]}}}
            graded += 1
        else:
            question = {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": points}}
            manual += 1
        question.setdefault("grading", {"pointValue": points})
        item["questionItem"] = {"question": question}
        visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
        # On a quiz from the teacher's file the choices were only put in boxes so the page prints them:
        # the Form has them as its own choices, and a picture of the same words above them adds nothing.
        boxed_choices = from_file and bool(options) and visual.get("type") == "picture_choice"
        if visual.get("type") and not boxed_choices:
            pictures.append((len(items), visual))
        elif art := question_art(content, number):
            from src.lms_agents.tools.slide_artwork import artwork_caption
            caption = artwork_caption(work_order, content["instructional_image"]["description"])
            pictures.append((len(items), {"artwork": art, **({"caption": caption} if caption else {})}))
        else:
            # Counts only during preview. A failed rendering of an explicitly referenced
            # weekly figure still counts as a missing image and keeps the Form in draft.
            from src.lms_agents.tools import week_figures
            source_text = q.get("question_text") or q.get("text")
            if week_figures.named(content, source_text):
                art = "" if preview else _figure_art(content, q)
                pictures.append((len(items), {"artwork": art}))
        asks[len(items)] = [in_key, None]
        items.append(item)
    for item in items:          # whatever built it, no title leaves with a line break in it
        item["title"] = _one_line(item.get("title"))
    return {"title": _one_line(title), "description": instructions[:TEXT_LIMIT],
            "items": items, "pictures": pictures, "parts": parts, "asks": asks, "graded": graded, "manual": manual}


def _figure_art(content: dict, q: dict) -> str:
    from src.lms_agents.tools import week_figures
    return week_figures.question_art(content, q.get("question_text") or q.get("text"))


def _form_image_description(visual: dict) -> str:
    """Match the student version of the drawing. Never put private diagram labels into alt text."""
    from src.lms_agents.tools import office_pictures, template_renderer

    if visual.get("type"):
        shown = template_renderer._visual_for({"visual": visual}, False)
        if description := office_pictures.describe(shown):
            return description
    return visual.get("caption") or "Reference image for this question"


def _picture_urls(assignment_id: str, row: dict, visuals: list[dict]) -> list[str | None]:
    """Each visual at a short-lived address Google can fetch while it builds
    the Form. SYNC: call via asyncio.to_thread."""
    from src.lms_agents.tools import sheet_looks as looks
    from src.lms_agents.tools import storage
    from src.lms_agents.tools import template_renderer as tr
    from src.lms_agents.tools.assignment_pdf import bucket_name
    from src.lms_agents.tools.file_quiz import PICTURE_TYPE, picture_uri
    from src.lms_agents.tools.mermaid_renderer import warm
    from src.lms_agents.tools.slide_artwork import encoded_art
    from src.lms_agents.tools.student_slides import SCREEN_CSS
    from src.lms_agents.tools.visual_images import draw, has_placeholder, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    if not visuals or not storage.presigned_get(bucket_name(), "probe").startswith("https://"):
        return [None] * len(visuals)          # Google cannot fetch from a local address
    work_order = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    css, body, theme = sheet_css(looks.meta_from(work_order), row.get("design_theme"))
    with tr.using_theme(theme):
        try:
            warm({"questions": [{"visual": v} for v in visuals]}, theme)
        except Exception:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
            pass
        rendered = [render_visual(tr._visual_for({"visual": v}, False)) or ""
                    if v.get("type") and v["type"] != PICTURE_TYPE else "" for v in visuals]
        drawn = draw(rendered, css=css + SCREEN_CSS, body_class=body)
    urls: list[str | None] = []
    batch = uuid4().hex[:10]
    for n, (visual, picture) in enumerate(zip(visuals, drawn, strict=True)):
        if has_placeholder(rendered[n]):
            urls.append(None)
            continue
        artwork = encoded_art(visual, "artwork") if not picture else ""
        if visual.get("type") == PICTURE_TYPE:
            uri = picture_uri(visual.get("key"))
            if not uri:
                urls.append(None)
                continue
            image, extension, mime = base64.b64decode(uri.split(",", 1)[1]), "jpg", "image/jpeg"
        elif picture:
            image, extension, mime = picture.png, "png", "image/png"
        elif artwork:
            image, extension, mime = base64.b64decode(artwork), "jpg", "image/jpeg"
        else:
            urls.append(None)
            continue
        key = f"google-forms/{assignment_id}/{batch}/{n}.{extension}"
        storage.put_bytes(bucket_name(), key, image, content_type=mime)
        urls.append(storage.presigned_get(bucket_name(), key, expires=900))
    return urls


def source_export_fingerprint(row: dict) -> str | None:
    from src.lms_agents.tools.humanities_export import revised_export
    material = row.get("content_json") or {}
    long_item = len(str(material.get("instructions") or "")) > TEXT_LIMIT or any(
        isinstance(q, dict) and len(f"{q.get('question_number')}. {q.get('question_text') or q.get('text') or ''}") > 2000
        for q in material.get("questions") or [])
    from src.lms_agents.tools.visual_images import structured_drawings
    fingerprint = "source-and-art-v3" if revised_export(row) or long_item else None
    if structured_drawings(row):
        fingerprint = "source-and-art-v4-drawings"
    if row.get("output_template_id") == "study_guide" and material.get("scaffolds"):
        fingerprint = (fingerprint or "guide") + "-student-support-v1"
    # Teacher corrections can change without a version bump. A saved quiz or teacher
    # document must never be reused for a different effective key.
    if row.get("key_corrections") or row.get("output_template_id") == "quiz_test":
        import hashlib
        # Invalidate drafts saved before private boxes, directions and shared tables were checked.
        revision = "grading-v2"
        if row.get("output_template_id") == "quiz_test" and any(
                material.get(field) for field in ("scaffolds", "reference_visual", "minutes")):
            revision = ["student-references-v1", material.get("scaffolds"), material.get("reference_visual"),
                        material.get("minutes"), material.get("instructions")]
        source = json.dumps([fingerprint, revision, row.get("key_corrections"), row.get("answer_key")],
                            sort_keys=True, default=str)
        return hashlib.sha256(source.encode()).hexdigest()
    return fingerprint


def _creates(items: list[dict], start: int = 0) -> list[dict]:
    return [{"createItem": {"item": item, "location": {"index": start + n}}} for n, item in enumerate(items)]


def _plain_item(item: dict) -> dict:
    """An item Google refused, as plainly as a Form can hold it: every word on one line and, for a question,
    a box to write in that the teacher marks. Choices it had are kept in its words."""
    question = (item.get("questionItem") or {}).get("question") or {}
    choices = [_one_line(o.get("value")) for o in (question.get("choiceQuestion") or {}).get("options") or []]
    words = [_one_line(item.get("description")), "Choices: " + " | ".join(choices) if choices else ""]
    plain: dict = {"title": _one_line(item.get("title"))[:TITLE_LIMIT] or "Question"}
    description = " ".join(part for part in words if part)[:TEXT_LIMIT]
    if description:
        plain["description"] = description
    if "questionItem" in item:
        replacement = {"required": False, "textQuestion": {"paragraph": True}}
        if "pointValue" in (question.get("grading") or {}):
            replacement["grading"] = {"pointValue": question["grading"]["pointValue"]}
        plain["questionItem"] = {"question": replacement}
    else:
        plain["textItem"] = {}
    return plain


def _why(exc: SyncError) -> str:
    return exc.detail or exc.code


async def _discard(api, form_id: str) -> None:
    """Moves a Form that could not be filled to the Drive trash, so a save that failed leaves no empty Form
    behind for the teacher to find. It is Lulia's own file of a moment ago, which ``drive.file`` lets it trash."""
    try:
        await api.json("PATCH", f"{DRIVE}/files/{form_id}", params={"supportsAllDrives": "true"}, json={"trashed": True})
    except Exception as exc:  # noqa: BLE001 - the teacher is told the Form was not made either way
        log.warning("[google_exports] an unfilled Form stayed in Drive (%s)", type(exc).__name__)


def valid_export_points(row: dict, key: list[dict]) -> bool:
    """Do not let the legacy one-point default turn explicit bad scores into credit."""
    from src.lms_agents.tools.answer_rules import _question_number
    stored = row.get("answer_key")
    entries = stored.get("answer_key") if isinstance(stored, dict) else stored
    rubric = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        number = _question_number(entry.get("question_number", entry.get("n")))
        if number is not None:
            if number in rubric:
                return False
            rubric[number] = entry
    for item in key:
        points = item["points"]
        original = rubric.get(item["question_number"], {}).get("points", item["question"].get("points"))
        if item.get("analytic_rubric"):
            original = item["analytic_rubric"]["total_points"]
        try:
            if not float(points).is_integer() or points < 1 or isinstance(original, bool):
                return False
            if original is not None and float(original) != points:
                return False
        except (TypeError, ValueError, OverflowError):
            return False
    return True


def checked_form_plan(row: dict, *, preview=False) -> dict:
    """The same grading and point validation for destination review and actual delivery."""
    plan = form_plan(row, preview=True) if preview else form_plan(row)
    items = plan["items"]
    from src.lms_agents.tools.answer_rules import grading_key
    from src.lms_agents.tools.assignment_docx import DocxUnavailable
    # Assignment detail also carries a legacy questions array. Match the exact
    # content used by the save endpoint even when a historical copy disagrees.
    key = grading_key({**row, "questions": (row.get("content_json") or {}).get("questions")})
    expected = {e["question_number"]: e["points"] for e in key}
    totals = {}
    for index, (number, _) in plan["asks"].items():
        grading = items[index]["questionItem"]["question"].get("grading") or {}
        totals[number] = totals.get(number, 0) + grading.get("pointValue", 0)
    if not valid_export_points(row, key) or len(expected) != len(key) or expected != totals:
        raise DocxUnavailable("Google Forms cannot preserve the points for every question. Check the key and use whole-number scores.")
    target = ((row.get("work_order") or {}).get("assessment_plan") or {}).get("total_points")
    if target is not None and target != sum(expected.values()):
        raise DocxUnavailable("The point total differs from the assessment plan. Check the quiz key before sharing.")
    plan["points"] = int(sum(expected.values()))
    return plan


def destination_review(row: dict, *, qti_pilot=False, moodle_pilot=False,
                       schoology_pilot=False, teams_pilot=False) -> dict:
    """Small teacher-facing summary. Never return the scoring map, original items or image bytes."""
    from src.lms_agents.tools.assignment_docx import DocxUnavailable
    from src.lms_agents.tools.quiz_transfer import release_issue
    from src.lms_agents.tools.trust import assessment_hold
    review = {}
    try:
        plan = checked_form_plan(row, preview=True)
        # A technically valid Form can still be on hold for grading or privacy.
        # Match the Drive route's legacy status fallback and keep private QA text out.
        source = row if row.get("status") else {**row, "status": "complete"}
        if reason := release_issue(source, assessment_hold):
            raise DocxUnavailable(reason)
        review["form"] = {"manual": plan["manual"], "graded": plan["graded"],
                          "pictures": len(plan["pictures"]), "points": plan["points"]}
    except DocxUnavailable as exc:
        review["form"] = {"blocked": str(exc)}
    except Exception:  # malformed historical material must still open for the teacher
        review["form"] = {"blocked": "Check the questions and answer key before creating a Form."}
    if qti_pilot or moodle_pilot or schoology_pilot or teams_pilot:
        from src.lms_agents.tools import moodle_xml, schoology, teams_quiz
        from src.lms_agents.tools.quiz_transfer import QuizUnavailable, checked_quiz
        formats = (("qti", qti_pilot, None), ("moodle", moodle_pilot, moodle_xml.review),
                   ("schoology", schoology_pilot, schoology.review), ("teams", teams_pilot, teams_quiz.review))
        for destination, enabled, inspect in formats:
            if not enabled:
                continue
            try:
                if reason := release_issue(row, assessment_hold):
                    review[destination] = {"blocked": reason}
                elif inspect:
                    review[destination] = inspect(row)
                else:
                    checked_quiz(row)
                    review[destination] = {"eligible": True}
            except QuizUnavailable as exc:
                review[destination] = {"blocked": str(exc)}
            except Exception:  # Unrecognized historical schema. Never include source text in the summary.
                review[destination] = {"blocked": "Check the quiz and key before exporting."}
    return review


def _saved_form_matches(saved: dict, form_id: str, plan: dict, items: list[dict]) -> bool:
    """Check the draft Google actually saved, without logging or returning its contents."""
    def canonical(item, remote):
        from copy import deepcopy
        item = deepcopy(item)
        item.pop("itemId", None)
        if item.get("description") == "":
            item.pop("description")
        if "questionItem" in item:
            part = item["questionItem"]
            question = part["question"]
            question.pop("questionId", None)
            question.setdefault("required", False)
            if "textQuestion" in question:
                question["textQuestion"].setdefault("paragraph", False)
            if "choiceQuestion" in question:
                choice = question["choiceQuestion"]
                choice.setdefault("shuffle", False)
                for option in choice["options"]:
                    option.setdefault("isOther", False)
            if "grading" in question:
                grading = question["grading"]
                if type(grading["pointValue"]) is not int:
                    raise ValueError
                if "correctAnswers" in grading:
                    grading["correctAnswers"]["answers"].sort(key=lambda a: a["value"])
            if "image" in part:
                # Google replaces the expiring source URL with its own hosted image.
                image = part["image"]
                if not image["contentUri" if remote else "sourceUri"].startswith("https://"):
                    raise ValueError
                part["image"] = image.get("altText", "")
        return item

    try:
        return (saved["formId"] == form_id and saved["settings"]["quizSettings"]["isQuiz"] is True
                and saved["info"]["title"] == plan["title"]
                and saved["info"].get("description", "") == plan["description"]
                and len(saved["items"]) == len(items)
                and all(canonical(found, True) == canonical(expected, False)
                        for found, expected in zip(saved["items"], items)))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


async def make_form(teacher_id: str, assignment_id: str, row: dict) -> dict:
    """Save an unpublished Form. Only the teacher can publish it from Forms.
    ``graded`` and ``manual`` count questions as the sheet numbers them (``form_plan``); ``plain`` counts items.

    The quiz goes in as one request. When Google refuses it (a 400), it says why only in words Lulia keeps for
    its own log, and one item it will not take must not cost the teacher the Form: a fresh Form is filled one
    item at a time, and an item Google refuses again goes in plainly (``_plain_item``) and is counted in
    ``plain``. A Form that cannot be filled is moved to the trash, never left empty in the teacher's Drive."""
    plan = await asyncio.to_thread(checked_form_plan, row)
    items = list(plan["items"])
    drawing_positions = {position for position, _ in plan["pictures"]}
    subject = await asyncio.to_thread(drive_subject, teacher_id)
    api = await api_for(teacher_id, "drive")
    publication = {"params": {"unpublished": "true"}}
    head: list[dict] = [{"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}},
                                            "updateMask": "quizSettings.isQuiz"}}]
    if plan["description"]:
        head.append({"updateFormInfo": {"info": {"description": plan["description"]}, "updateMask": "description"}})

    async def new_form() -> str:
        created = await api.json("POST", FORMS, json={"info": {"title": plan["title"], "documentTitle": plan["title"]}},
                                 **publication)
        if not created.get("formId"):
            raise SyncError("form_unconfirmed", "Google did not confirm the Form. Check your Drive before trying again.", 502)
        return created["formId"]

    async def send(to: str, requests: list[dict]) -> None:
        await api.json("POST", f"{FORMS}/{to}:batchUpdate", json={"requests": requests})

    form_id = await new_form()
    plain: list[int] = []
    try:
        await send(form_id, head + _creates(items))
    except SyncError as refused:
        await _discard(api, form_id)
        if refused.code != INVALID:
            raise
        log.warning("[google_exports] Google refused a Form (%s); adding its items one at a time", _why(refused))
        form_id = await new_form()
        try:
            await send(form_id, head)
            for index, item in enumerate(items):
                try:
                    await send(form_id, _creates([item], index))
                except SyncError as exc:
                    if exc.code != INVALID:
                        raise
                    log.warning("[google_exports] Form item %s refused (%s); added as a plain item", index, _why(exc))
                    items[index] = _plain_item(item)
                    await send(form_id, _creates([items[index]], index))
                    plain.append(index)
        except SyncError as exc:
            log.warning("[google_exports] the Form could not be made (%s)", _why(exc))
            await _discard(api, form_id)
            if exc.code != INVALID:
                raise
            raise SyncError("form_refused", "Google would not make a Form from this quiz, and nothing was left in "
                                            "your Drive. Save it as a Google Doc for now, and press Report a "
                                            "problem so Lulia can be fixed.", 422) from None
    graded, manual = plan["graded"], plan["manual"]
    lost = set()
    for index in plain:         # a question that went in plainly no longer marks itself
        question = (plan["items"][index].get("questionItem") or {}).get("question") or {}
        if "correctAnswers" in (question.get("grading") or {}):
            # A matching exercise is one question however many of its parts went in plainly, and it is counted
            # here only if it was counted as marking itself.
            question_of, counted = plan["parts"].get(index, (index, True))
            if counted:
                lost.add(question_of)
    graded, manual = graded - len(lost), manual + len(lost)

    missing = 0
    attached = set()
    if plan["pictures"]:
        try:
            urls = await asyncio.to_thread(_picture_urls, assignment_id, row, [v for _, v in plan["pictures"]])
        except Exception as exc:  # noqa: BLE001 - the quiz is already in Drive; report the unavailable visuals
            log.warning("[google_exports] Form images could not be prepared (%s)", type(exc).__name__)
            urls = []
        added = [(position, url) for (position, _), url in zip(plan["pictures"], urls) if url]
        missing = len(plan["pictures"]) - len(added)
        pictures = []
        captions = {index: visual["caption"] for index, visual in plan["pictures"] if visual.get("caption")}
        images = dict(plan["pictures"])
        for position, url in added:
            item = items[position]
            question_item = {**item["questionItem"], "image": {
                "sourceUri": url, "altText": _form_image_description(images[position])}}
            updated = {**item, "questionItem": question_item}
            mask = "questionItem.image"
            if position in captions:        # under the lines of the question the item already holds, if any
                updated["description"] = "\n".join(part for part in (item.get("description"), captions[position]) if part)
                mask += ",description"
            pictures.append({"updateItem": {"item": updated, "location": {"index": position}, "updateMask": mask}})
        if pictures:
            try:
                await api.json("POST", f"{FORMS}/{form_id}:batchUpdate", json={"requests": pictures})
                attached.update(position for position, _ in added)
                for patch in pictures:
                    change = patch["updateItem"]
                    items[change["location"]["index"]] = change["item"]
            except SyncError as exc:
                log.warning(f"[google_exports] drawings not added to form: {exc.code}")
                missing = len(plan["pictures"])
    drawings_pending = bool(drawing_positions - attached)
    verification_pending = False
    if not drawings_pending and not plain:
        try:
            saved = await api.json("GET", f"{FORMS}/{form_id}",
                                   params={"fields": "formId,info(title,description),settings(quizSettings),items"})
            verification_pending = not _saved_form_matches(saved, form_id, plan, items)
        except SyncError:
            verification_pending = True
    # A teacher can request a Form directly from Create. Saving never grants
    # permission to open responses, even when Google supplies a responder URI.
    url = OPEN_URLS["form"].format(id=form_id)
    await asyncio.to_thread(_record, teacher_id, "form", form_id, url, subject=subject, assignment_id=assignment_id,
                            version=row.get("version"), responder_url=None, fingerprint=source_export_fingerprint(row))
    return {"url": url, "responder_url": None, "graded": graded, "manual": manual, "plain": len(plain),
            "pictures_missing": missing, "drawings_pending": drawings_pending,
            "draft": True, "verification_pending": verification_pending,
            "review_questions": sorted({plan["asks"][i][0] for i in plain if i in plan["asks"]}),
            "existing": False}
