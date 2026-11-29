"""A worksheet Lulia did not make, made ready to scan and grade (Phase 103).

The teacher uploads a blank copy (a PDF, or photos of the pages) and, if they have one, its
answer key. The pages are kept as they are: when printed, each is placed at 93% under Lulia's
code strip like any coded sheet (``sheet_codes.stamp_pdf``), so the sheet still looks like the
teacher's own, with the QR code, the corner marks and a name or the class-number bubbles added.

One reading call looks at the blank pages (no student has written on them, so nothing private
leaves) and lists the questions by their printed numbers, with the right answers and where a
student writes their name. The teacher's key wins over Lulia's answers. Lulia's answers are
checked once more by text (``assignment_refiner.check_changed_answers``), and anything it doubts
is marked for the teacher. The name box is what is whited out before a scanned copy reaches the
reader (decision 10), so a box Lulia only guessed must be confirmed by the teacher before the
sheet prints with codes.

Stored as an ``assignments`` row with ``output_template_id = 'own_sheet'``: the pages in the
private uploads bucket (``file_paths.own_sheet.pdf_key``), ``questions`` and ``answer_key`` in the
shapes ``grading_key`` reads, and no ``content_json``, so it is never refined, re-rendered or shared.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import uuid
from typing import Any, Optional

log = logging.getLogger(__name__)

TEMPLATE = "own_sheet"
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 10
MAX_QUESTIONS = 100
KINDS = ("choice", "short", "open", "matching", "drawing", "other")
CHECKED_KINDS = ("choice", "short", "matching")          # what a text-only check can work out
MIN_BOX = 0.02                                            # a name box narrower or shorter than this is a slip


class OwnSheetError(ValueError):
    """A problem the teacher can fix, said in their words."""


def bucket() -> str:
    return os.environ.get("S3_BUCKET_UPLOADS", "lulia-uploads")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def pages_pdf(files: list[tuple[str, bytes]]) -> bytes:
    """One PDF of every page the teacher sent, in order: a PDF's pages as they are, a photo
    as a page of its own (turned the right way up)."""
    import fitz
    from PIL import Image, ImageOps

    out = fitz.open()
    for name, data in files:
        if not data:
            continue
        if len(data) > MAX_BYTES:
            raise OwnSheetError(f"{name} is larger than 20 MB.")
        if data[:5] == b"%PDF-":
            try:
                src = fitz.open(stream=data, filetype="pdf")
            except Exception:  # noqa: BLE001
                raise OwnSheetError(f"{name} could not be opened as a PDF.") from None
            out.insert_pdf(src)
            src.close()
        else:
            try:
                image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
            except Exception:  # noqa: BLE001
                raise OwnSheetError(f"{name} is not a PDF or a picture Lulia can open. "
                                    "Save it as a PDF, JPG or PNG.") from None
            buf = io.BytesIO()
            image.save(buf, "JPEG", quality=88)
            width, height = image.size
            page = out.new_page(width=612, height=612 * height / max(width, 1))
            page.insert_image(page.rect, stream=buf.getvalue())
        if len(out) > MAX_PAGES:
            raise OwnSheetError(f"A sheet can have up to {MAX_PAGES} pages.")
    if len(out) == 0:
        raise OwnSheetError("Choose the worksheet's pages: a PDF, or a photo of each page.")
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


def page_pngs(pdf: bytes, dpi: int = 110, limit: int = MAX_PAGES) -> list[bytes]:
    import fitz
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        return [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(len(doc), limit))]
    finally:
        doc.close()


def page_count(pdf: bytes) -> int:
    import fitz
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        return len(doc)
    finally:
        doc.close()


def text_name_box(pdf: bytes) -> Optional[list[float]]:
    """Where page 1's "Name" line is, as fractions of the page, when the PDF has text."""
    import fitz
    from src.lms_agents.tools.sheet_codes import name_line_on

    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        page = doc[0]
        rect = name_line_on(page)
        if rect is None:
            return None
        w, h = page.rect.width, page.rect.height
        return clean_box([(rect.x0 - page.rect.x0) / w, (rect.y0 - page.rect.y0) / h,
                          (rect.x1 - page.rect.x0) / w, (rect.y1 - page.rect.y0) / h])
    finally:
        doc.close()


def clean_box(box: Any) -> Optional[list[float]]:
    """``[left, top, right, bottom]`` as fractions of the page, or None when it is not a box."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in box)
    except (TypeError, ValueError):
        return None
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    if x1 - x0 < MIN_BOX or y1 - y0 < MIN_BOX:
        return None
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def guessed_box(box: Any) -> Optional[list[float]]:
    """The reader's guess at the name line, grown to hold a name written on and above the line.
    The reader tends to box the printed line alone; a guess is only shown, never printed, until
    the teacher confirms it."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in box)
    except (TypeError, ValueError):
        return None
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    if x1 - x0 < MIN_BOX:
        return None
    return clean_box([x0 - 0.01, min(y0, y1 - 0.035) - 0.015, x1 + 0.01, y1 + 0.01])


def store_pdf(teacher_id: str, pdf: bytes) -> str:
    from src.lms_agents.tools import storage
    key = f"own-sheets/{teacher_id}/{uuid.uuid4()}.pdf"
    storage.put_bytes(bucket(), key, pdf, content_type="application/pdf")
    return key


def read_pdf(key: str) -> Optional[bytes]:
    from src.lms_agents.tools import storage
    buf = io.BytesIO()
    try:
        storage.get_to_fileobj(bucket(), key, buf)
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[OwnSheets] could not read {key}: {exc}")
        return None
    return buf.getvalue() or None


# ---------------------------------------------------------------------------
# Reading the blank sheet and its key
# ---------------------------------------------------------------------------
def _model() -> str:
    from src.lms_agents.tools.ocr_processor import reader_model
    return (os.environ.get("ANTHROPIC_OWN_SHEET_MODEL") or reader_model()).strip()


def _prompt(sheet_pages: int, key_pages: int) -> str:
    key = (f"The last {key_pages} image{'s are' if key_pages > 1 else ' is'} the teacher's answer key: take every answer "
           "from it exactly as written, and work out only what it leaves out.\n" if key_pages else
           "There is no answer key: work out every answer yourself, carefully.\n")
    return f"""The first {sheet_pages} image{'s are the pages' if sheet_pages > 1 else ' is the page'} of a blank worksheet a teacher wants to grade with Lulia, in page order.
{key}
List every question a student answers on the worksheet, in order:
- "number": the question number printed on the sheet, as an integer. A question with lettered parts (3a, 3b) is one question whose answer gives each part ("a) 12  b) 15"). If the sheet prints no numbers, number them 1, 2, 3 in reading order.
- "text": the question as printed, at most 200 characters.
- "kind": "choice" (circle, check or pick one), "short" (a number, word or short phrase), "open" (a sentence or more), "matching", "drawing" or "other".
- "answer": the correct answer as a student would write it. For "open", what a full-credit answer must include. Empty when it cannot be known.
- "alternatives": other answers that also earn full credit (equal forms such as 3/4 and 0.75 need not be listed).
- "points": the points printed beside the question, else 1.
- "uses_picture": true when the question can only be answered by looking at a picture, diagram, graph or table on the sheet.
- "unsure": a short note when you are not sure of the answer (a faint picture, a question that needs a book or a page that is not here), else null.

Also give:
- "title": the worksheet's title, or a short description of it.
- "subject" and "grade": your best guess.
- "name_line": where a student writes their name on the FIRST page, as [left, top, right, bottom] fractions of that page's width and height, covering the label and the line; null when the page has no place for a name.

Return only a JSON object: {{"title": "", "subject": "", "grade": "", "name_line": [0.05, 0.03, 0.55, 0.08], "questions": [{{"number": 1, "text": "", "kind": "short", "answer": "", "alternatives": [], "points": 1, "uses_picture": false, "unsure": null}}]}}"""


def _json_object(text: str) -> Optional[dict]:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read_sheet(sheet_pngs: list[bytes], key_pngs: list[bytes], *, teacher_id: Optional[str] = None,
               client=None) -> dict:
    """The reader's view of a blank sheet: ``{title, subject, grade, name_line, questions}``."""
    from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
    from src.lms_agents.tools.llm_usage import usage_context
    from src.lms_agents.tools.ocr_processor import _image_block

    if client is None and not llm_api_key():
        raise OwnSheetError("Lulia cannot read worksheets right now. Try again later.")
    model_id = _model()
    images = [_image_block(p, model_id, None) for p in [*sheet_pngs, *key_pngs]]
    try:
        model = client or get_client(api_key=llm_api_key())
        with usage_context(agent="own_sheet_reader", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=8000,
                system="You read blank worksheets for a teacher and write their answer keys. You answer with JSON only.",
                messages=[{"role": "user", "content": [*images,
                                                       {"type": "text", "text": _prompt(len(sheet_pngs), len(key_pngs))}]}],
            )
        data = _json_object(response_text(response))
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[OwnSheets] reading failed: {exc}")
        raise OwnSheetError("Lulia could not read this worksheet. Try again, or try a clearer copy.") from None
    if not data:
        raise OwnSheetError("Lulia could not read this worksheet. Try again, or try a clearer copy.")
    return data


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value if value is not None else "").split())[:limit]


def clean_questions(raw: Any) -> list[dict]:
    """The questions as Lulia keeps them: one a printed number, in order, every field checked.
    Numbers that repeat or are missing are replaced by 1, 2, 3 in order."""
    items = [q for q in (raw if isinstance(raw, list) else []) if isinstance(q, dict)][:MAX_QUESTIONS]
    out = []
    for q in items:
        try:
            number = int(str(q.get("number", q.get("question_number"))).strip())
        except (TypeError, ValueError):
            number = 0
        kind = q.get("kind") if q.get("kind") in KINDS else "other"
        alternatives = q.get("alternatives") if isinstance(q.get("alternatives"), list) else []
        try:
            points = float(q.get("points") or 1)
        except (TypeError, ValueError):
            points = 1.0
        out.append({
            "number": number,
            "text": _text(q.get("text"), 300),
            "kind": kind,
            "answer": _text(q.get("answer"), 500),
            "alternatives": [a for a in (_text(a, 200) for a in alternatives[:8]) if a],
            "points": min(100.0, max(0.5, round(points * 2) / 2)),
            "uses_picture": bool(q.get("uses_picture")),
            "unsure": _text(q.get("unsure"), 200) or None,
        })
    numbers = [q["number"] for q in out]
    if any(n <= 0 for n in numbers) or len(set(numbers)) != len(numbers):
        for index, q in enumerate(out, start=1):
            q["number"] = index
    return out


def check_answers(questions: list[dict], grade: str = "", subject: str = "", *, client=None,
                  teacher_id: Optional[str] = None) -> dict[str, dict]:
    """A second look at the answers a text check can work out. ``{number: {issue, suggested}}``."""
    from src.lms_agents.tools.assignment_refiner import check_changed_answers
    from src.lms_agents.tools.claude_client import get_client, llm_api_key
    from src.lms_agents.tools.llm_usage import usage_context

    checkable = [{"question_number": q["number"], "question_text": q["text"], "answer": q["answer"]}
                 for q in questions if q["kind"] in CHECKED_KINDS and not q["uses_picture"] and q["answer"]]
    if not checkable or (client is None and not llm_api_key()):
        return {}
    try:
        with usage_context(agent="own_sheet_key_check", teacher_id=teacher_id):
            verdict = check_changed_answers(client or get_client(api_key=llm_api_key()), checkable, grade, subject)
    except Exception as exc:  # noqa: BLE001 - the teacher still sees every answer
        log.warning(f"[OwnSheets] key check failed: {exc}")
        return {}
    out = {}
    for problem in verdict.get("problems") or []:
        number = str(problem.get("question_number"))
        if number in {str(q["number"]) for q in questions}:
            out[number] = {"issue": _text(problem.get("issue"), 200) or "This answer may be wrong.",
                           "suggested": _text(problem.get("suggested_answer"), 200) or None}
    return out


# ---------------------------------------------------------------------------
# Stored shape
# ---------------------------------------------------------------------------
def stored_columns(questions: list[dict]) -> tuple[list[dict], dict]:
    """``(questions, answer_key)`` in the shapes ``answer_rules.grading_key`` reads."""
    stored = [{"question_number": q["number"], "question_text": q["text"], "question_type": q["kind"],
               "uses_picture": q["uses_picture"]} for q in questions]
    key = {"answer_key": [{
        "question_number": q["number"], "correct_answer": q["answer"], "acceptable_alternatives": q["alternatives"],
        "points": q["points"],
        "scoring_notes": ("An open answer: full credit when it covers what the key describes, part credit for part of it."
                          if q["kind"] == "open" else ""),
    } for q in questions]}
    return stored, key


def questions_of(row: dict) -> list[dict]:
    """The questions back from a stored row, with the teacher's checks beside them."""
    own = own_meta(row)
    entries = (row.get("answer_key") or {}).get("answer_key") if isinstance(row.get("answer_key"), dict) else []
    by_number = {e.get("question_number"): e for e in entries or [] if isinstance(e, dict)}
    out = []
    for q in row.get("questions") or []:
        if not isinstance(q, dict):
            continue
        entry = by_number.get(q.get("question_number"), {})
        out.append({
            "number": q.get("question_number"), "text": q.get("question_text") or "",
            "kind": q.get("question_type") if q.get("question_type") in KINDS else "other",
            "answer": entry.get("correct_answer") or "", "alternatives": entry.get("acceptable_alternatives") or [],
            "points": entry.get("points") or 1, "uses_picture": bool(q.get("uses_picture")),
            "unsure": (own.get("unsure") or {}).get(str(q.get("question_number"))),
            "check": (own.get("checks") or {}).get(str(q.get("question_number"))),
        })
    return out


def own_meta(row: dict) -> dict:
    paths = row.get("file_paths") if isinstance(row.get("file_paths"), dict) else {}
    own = paths.get("own_sheet")
    return own if isinstance(own, dict) else {}


def name_box_for_print(row: dict) -> Any:
    """What ``stamp_pdf`` blanks on page 1: fractions, "none", or None to look for it in the text."""
    own = own_meta(row)
    if own.get("name_box") == "none":
        return "none"
    return clean_box(own.get("name_box"))


def print_block(row: dict) -> Optional[str]:
    """Why an own sheet cannot print with codes yet."""
    own = own_meta(row)
    if not own.get("pdf_key"):
        return "This sheet's pages are missing. Upload it again."
    if own.get("name_box") is None or own.get("name_from") == "reader":
        return "Show Lulia where students write their name on this sheet first, so it can keep names private."
    return None


def view(row: dict, *, with_preview: bool = True) -> dict:
    """What the review screen shows."""
    own = own_meta(row)
    questions = questions_of(row)
    preview = None
    if with_preview and own.get("pdf_key"):
        pdf = read_pdf(own["pdf_key"])
        if pdf:
            png = page_pngs(pdf, dpi=80, limit=1)
            preview = "data:image/png;base64," + base64.b64encode(png[0]).decode() if png else None
    reason = print_block(row)
    return {
        "assignment_id": str(row.get("assignment_id")), "title": row.get("title"), "class_id": row.get("class_id"),
        "pages": own.get("pages"), "page_size": own.get("page_size"), "preview": preview,
        "name_box": own.get("name_box"), "name_from": own.get("name_from"), "key_from": own.get("key_from"),
        "questions": questions,
        "to_check": sum(1 for q in questions if q["check"] or q["unsure"] or not q["answer"]),
        "ready": reason is None, "reason": reason,
    }


# ---------------------------------------------------------------------------
# Making and changing one
# ---------------------------------------------------------------------------
def create(conn, *, teacher_id: str, class_id: Optional[str], title: Optional[str],
           sheet_files: list[tuple[str, bytes]], key_files: list[tuple[str, bytes]],
           grade: str = "", subject: str = "", client=None) -> str:
    """Read the blank sheet, write and check its key, and store it. Returns the assignment id."""
    from psycopg2.extras import Json

    sheet = pages_pdf(sheet_files)
    key = pages_pdf(key_files) if any(data for _, data in key_files) else None
    sheet_pngs = page_pngs(sheet)
    key_pngs = page_pngs(key) if key else []
    read = read_sheet(sheet_pngs, key_pngs, teacher_id=teacher_id, client=client)
    questions = clean_questions(read.get("questions"))
    if not questions:
        raise OwnSheetError("Lulia found no questions on this sheet. Try a clearer copy, or one page at a time.")
    checks = check_answers(questions, grade or _text(read.get("grade"), 20), subject or _text(read.get("subject"), 40),
                           client=client, teacher_id=teacher_id)

    name_box, name_from = text_name_box(sheet), "text"
    if name_box is None:
        name_box, name_from = guessed_box(read.get("name_line")), "reader"
        if name_box is None:
            name_from = None
    pdf_key = store_pdf(teacher_id, sheet)
    import fitz
    doc = fitz.open(stream=sheet, filetype="pdf")
    size = [round(doc[0].rect.width, 1), round(doc[0].rect.height, 1)]
    pages = len(doc)
    doc.close()
    stored, answer_key = stored_columns(questions)
    meta = {"pdf_key": pdf_key, "pages": pages, "page_size": size, "name_box": name_box, "name_from": name_from,
            "key_from": "teacher" if key else "lulia",
            "checks": checks, "unsure": {str(q["number"]): q["unsure"] for q in questions if q["unsure"]}}
    aid = str(uuid.uuid4())
    shown = _text(title, 200) or _text(read.get("title"), 200) or "My worksheet"
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO assignments (assignment_id, class_id, teacher_id, title, output_template_id, output_format,
                                        questions, answer_key, qa_report, status, file_paths, visibility, renderer,
                                        version, created_at)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, 'print', %s, %s, %s, 'complete', %s, 'private', 'own',
                       1, NOW())""",
            (aid, class_id, teacher_id, shown, TEMPLATE, Json(stored), Json(answer_key),
             Json({"key_check": {"checked": len(questions), "problems": len(checks), "own_sheet": True}}),
             Json({"own_sheet": meta})),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return aid


def apply_edits(row: dict, *, title: Optional[str], questions: Optional[list[dict]], name_box: Any) -> dict:
    """The row's new ``title``, ``questions``, ``answer_key`` and ``file_paths`` after the teacher's
    edits, plus ``new_version`` when the name box moved (a printed copy blanks the old box)."""
    own = dict(own_meta(row))
    out: dict[str, Any] = {"title": row.get("title"), "questions": row.get("questions"),
                           "answer_key": row.get("answer_key"), "new_version": False}
    if title is not None:
        shown = _text(title, 200)
        if not shown:
            raise OwnSheetError("Give the sheet a title.")
        out["title"] = shown
    if questions is not None:
        before = {str(q["number"]): q for q in questions_of(row)}
        try:
            numbers = [int(q.get("number")) for q in questions]
        except (TypeError, ValueError):
            raise OwnSheetError("Every question needs a whole number, 1 or more.") from None
        if any(n < 1 for n in numbers):
            raise OwnSheetError("Every question needs a whole number, 1 or more.")
        if len(set(numbers)) != len(numbers):        # the teacher's numbers are kept, never renumbered
            raise OwnSheetError("Two questions have the same number.")
        cleaned = clean_questions(questions)
        if not cleaned:
            raise OwnSheetError("A sheet needs at least one question to grade.")
        if not any(q["answer"] for q in cleaned):
            raise OwnSheetError("Give at least one answer, so Lulia has something to grade.")
        checks = dict(own.get("checks") or {})
        unsure = dict(own.get("unsure") or {})
        for q in cleaned:
            old = before.get(str(q["number"]))
            if old is None or old["answer"] != q["answer"]:      # the teacher answered it: Lulia's doubt is settled
                checks.pop(str(q["number"]), None)
                unsure.pop(str(q["number"]), None)
        numbers = {str(q["number"]) for q in cleaned}
        own["checks"] = {n: v for n, v in checks.items() if n in numbers}
        own["unsure"] = {n: v for n, v in unsure.items() if n in numbers}
        out["questions"], out["answer_key"] = stored_columns(cleaned)
    if name_box is not None:
        if name_box == "none":
            box = "none"
        else:
            box = clean_box(name_box)
            if box is None:
                raise OwnSheetError("Draw a box around where students write their name.")
        if box != own.get("name_box") or own.get("name_from") != "teacher":
            out["new_version"] = box != own.get("name_box")
            own["name_box"], own["name_from"] = box, "teacher"
    paths = dict(row.get("file_paths") or {}) if isinstance(row.get("file_paths"), dict) else {}
    paths["own_sheet"] = own
    out["file_paths"] = paths
    return out
