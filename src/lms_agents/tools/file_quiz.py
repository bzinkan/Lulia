"""A quiz the teacher already has, read from their file so it can be a Google Form (Phase 162).

The teacher uploads a PDF, a Word file (.docx) or photos of the pages on Create. One reading
call copies the questions as printed: the words, the choices, the answers (from a key in the
file or a key uploaded beside it, else worked out and checked once more by text) and which
picture a question needs. Nothing is rewritten: it is the teacher's own quiz in another form.
It keeps the file's own numbers too: a matching exercise is one question (``match_list``,
Phase 201), never a question for each of its items.

What is stored is an ordinary quiz (``output_template_id = 'quiz_test'``, the whole content in
``content_json``), so the page, the click-to-edit window, a change by message, the key check and
every export work as they do for a sheet Lulia wrote, and the Google Form is the Form any quiz
gets (``google_exports.form_plan``). It is marked as the teacher's file
(``work_order.source = 'teacher_file'``, ``qa_report.from_file``): it is never shared with other
teachers, and it is not written into the class's history of what Lulia made.

A picture a question needs is cut from the page (a PDF, a photo) or taken from the Word file
as it is, kept in the private uploads bucket, and drawn through the ``file_picture`` visual, so
the sheet, its Word and PowerPoint copies and the Form all show it. The picture never goes to
any model call but the one that reads the file.

The file is blank (no student has written on it), as an own sheet's is (decision 37).
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

SOURCE = "teacher_file"
TEMPLATE = "quiz_test"
AGENT = "file_quiz_reader"
PICTURE_TYPE = "file_picture"
PICTURE_PREFIX = "file-quizzes/"
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 10
MAX_QUESTIONS = 60
MAX_TEXT = 45_000                 # a Word file's words, or a PDF's own, sent with the pages
MAX_PICTURES = 30
MAX_PASSAGE = 8_000
PICTURE_WIDTH = 1000              # pixels: wide enough for a graph's labels, small enough to embed
DEFAULT_DAILY_READS = 25
KINDS = ("choice", "choices", "short", "open", "match")
QUESTION_TYPES = {"choice": "multiple_choice", "choices": "multi_select", "short": "short_answer",
                  "open": "open_response", "match": "matching"}
OPEN_ANSWER = "Answers will vary."
OPEN_NOTE = "An open answer: full credit when it covers what the key describes, part credit for part of it."
_PICTURE_KEY = re.compile(r"^file-quizzes/[0-9a-f-]{36}/[0-9a-f]{32}/\d{1,3}\.jpg$")
_OLD_OFFICE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

NOT_A_FILE = "Lulia reads a PDF, a Word file (.docx) or photos of the pages. Save the quiz as one of those."
OLD_WORD = ("This is an older Word file (.doc). Open it in Word or Google Docs, save it as .docx or PDF, "
            "and upload that.")
CANNOT_READ = "Lulia could not read this file. Try again, or try a clearer copy."
NO_READER = "Lulia cannot read files right now. Try again later."


class FileQuizError(ValueError):
    """A problem the teacher can fix, said in their words."""


def bucket() -> str:
    return os.environ.get("S3_BUCKET_UPLOADS", "lulia-uploads")


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------
@dataclass
class Source:
    """What the teacher uploaded, ready for the reader."""
    name: str
    kind: str                                             # "pages" (a PDF or photos) or "word"
    pdf: Optional[bytes] = None
    pngs: list[bytes] = field(default_factory=list)       # each page as the reader sees it
    text: str = ""                                        # a Word file as text, or a PDF's own words by page
    pictures: list[bytes] = field(default_factory=list)   # a Word file's pictures, in the order of "[picture N]"

    @property
    def pages(self) -> int:
        return len(self.pngs)


def file_kind(name: str, data: bytes) -> str:
    """"pdf", "word" or "image", or FileQuizError saying what to upload instead."""
    if not data:
        raise FileQuizError("That file is empty. Choose the quiz again.")
    if len(data) > MAX_BYTES:
        raise FileQuizError(f"{name} is larger than 20 MB.")
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == _OLD_OFFICE:
        raise FileQuizError(OLD_WORD)
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                names = set(package.namelist())
        except Exception:  # noqa: BLE001
            raise FileQuizError(NOT_A_FILE) from None
        if "word/document.xml" in names:
            return "word"
        raise FileQuizError(NOT_A_FILE)
    try:
        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
    except Exception:  # noqa: BLE001
        raise FileQuizError(NOT_A_FILE) from None
    return "image"


def _showable(blob: bytes) -> bool:
    """A picture a page can show (a Word file may also hold drawings in formats no browser reads)."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as image:
            return image.width >= 40 and image.height >= 40          # a bullet or a rule is not a picture
    except Exception:  # noqa: BLE001
        return False


def load(files: list[tuple[str, bytes]]) -> Optional[Source]:
    """The uploaded files as one source: a Word file on its own, or a PDF and photos as pages in order.
    None when nothing was sent."""
    files = [(name, data) for name, data in files or [] if data]
    if not files:
        return None
    kinds = [file_kind(name, data) for name, data in files]
    name = files[0][0]
    if "word" in kinds:
        if len(files) > 1:
            raise FileQuizError("Upload one Word file at a time.")
        from src.lms_agents.tools.office_reader import OfficeFileError, word_markdown_with_pictures
        try:
            text, pictures = word_markdown_with_pictures(files[0][1], keep=_showable, limit=MAX_PICTURES)
        except OfficeFileError as exc:
            raise FileQuizError(str(exc)) from None
        if len(text) > MAX_TEXT:
            raise FileQuizError("This file is too long to read in one go. Upload the quiz's own pages, a part at a time.")
        return Source(name=name, kind="word", text=text, pictures=pictures)

    import fitz
    from src.lms_agents.tools import own_sheets
    try:
        pdf = own_sheets.pages_pdf(files)
    except own_sheets.OwnSheetError as exc:
        message = str(exc)
        if "up to" in message:
            message = (f"Lulia reads up to {MAX_PAGES} pages at a time. Upload the quiz's own pages, "
                       "or a longer one in parts.")
        raise FileQuizError(message) from None
    pngs = own_sheets.page_pngs(pdf, dpi=120, limit=MAX_PAGES)
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        words = [(i + 1, " ".join(doc[i].get_text().split())) for i in range(len(doc))]
    finally:
        doc.close()
    text = "\n\n".join(f"Page {n}: {t}" for n, t in words if len(t) >= 20)[:MAX_TEXT]
    return Source(name=name, kind="pages", pdf=pdf, pngs=pngs, text=text)


# ---------------------------------------------------------------------------
# The reading call
# ---------------------------------------------------------------------------
def _model() -> str:
    from src.lms_agents.tools.ocr_processor import reader_model
    return (os.environ.get("ANTHROPIC_FILE_QUIZ_MODEL") or os.environ.get("ANTHROPIC_OWN_SHEET_MODEL")
            or reader_model()).strip()


_PICTURE_ON_PAGE = ('when the question cannot be answered without a picture, diagram, graph, map or table printed in '
                    'the file, {"page": 1, "box": [left, top, right, bottom]}: the page it is on, counted from 1, and '
                    'a box around the whole of it with its labels and caption, as fractions of that page\'s width and '
                    'height. Else null.')
_PICTURE_IN_WORD = ('when the question cannot be answered without one of the numbered pictures, that picture\'s number '
                    '(the N of "[picture N]" in the text); else null. Never write "[picture N]" in a question\'s text.\n'
                    '- "table": when the question cannot be answered without a table in the text, {"headers": [], "rows": [[]]} '
                    'with the table as printed; else null. Do not also write the table into the question\'s text.')


def prompt(source: Source, key: Optional[Source]) -> str:
    what = ("The images are its pages, in order." if source.kind == "pages" else
            "Its text is given first, with [picture N] where each picture sits; the pictures follow, each under its number.")
    key_line = ("The teacher also uploaded its answer key, given last: take every answer from it exactly, and work out "
                "only what it leaves out.\n" if key else "")
    picture = _PICTURE_ON_PAGE if source.kind == "pages" else _PICTURE_IN_WORD
    table_key = ', "table": null' if source.kind == "word" else ""
    return f"""A teacher uploaded a quiz or worksheet they already have and wants it as a Google Form quiz. {what}
{key_line}
Copy what is printed. Do not rewrite, reorder, add or leave out questions.

List every question a student answers, in the file's order. For each:
- "text": the question as printed, without its number and without its points ("(2 points)" goes in "points"). Write a blank to fill in as ____ and math on one line (3/4, x^2). When several questions lean on one lead-in ("Use the table for 4-6", a short story problem), each of them needs it: put it at the start of each one's text. Directions that only say how to answer ("Circle the best answer") are left out.
- "kind": "choice" when ONE of the printed choices is picked (true or false counts: its choices are True and False); "choices" when MORE than one is picked ("select all that apply", "choose two"); "match" for a matching exercise (see below); "short" for a number, a word or a short phrase; "open" for a sentence or more, work that must be shown, or a drawing.
- "choices": the choices as printed, in order, without their letters. An empty list unless the kind is "choice", "choices" or "match".
- A matching exercise stays ONE question, under the number the file gives it: several items under one set of directions, each answered from the same list ("Match each word with its meaning", "Write E, D or M beside each sentence"). Never make its items questions of their own. (Only when the file gives every item a question number of its own, like 11, 12 and 13 down the page, is each one a question: kind "choice", with the shared list as its choices.) Its kind is "match"; its "text" is the directions as printed; its "choices" are the whole list the items are answered from (when the directions give letters or words to write, like E, D and M, those are the choices); and "items" lists what is matched, in the file's order: [{{"text": "", "answer": ""}}], each item's text as printed without its blank and without its own letter, and its answer the exact words of its right choice. Leave its own "answer" as "". Its "points" are the points printed for the whole exercise, else one for each item.
- "items": an empty list unless the kind is "match".
- A question with lettered parts (3a, 3b) that is not a matching exercise becomes one question for each part, each with the shared words it needs.
- "answer": the right answer. For "choice", the exact words of the right choice. For "choices", the right choices joined by " ; ". For "short", what a student would type. For "open", what a full-credit answer must include.
- "alternatives": other short answers that are also right ("1/2" for "0.5"). Usually empty.
- "from_key": true when the answer comes from an answer key (a key page, or answers that are marked, bold, circled or highlighted in the file); false when you worked it out.
- "points": the points printed for the question, else 1.
- "picture": {picture}
- "unsure": a short note when you are not sure of the answer or could not read part of the question, else null.

Leave out lines for a name, a date or a class, and anything that is not a question. An answer key's own page is not a question.

Also give:
- "title": the title printed on it, or a short one that says what it covers.
- "subject" and "grade": your best guess, like "Math" and "5".
- "instructions": the directions printed for the whole quiz, else "".
- "passage": when the questions are about a reading printed in the file, {{"title": "", "text": ""}} with the reading as printed and a blank line between paragraphs; else null.
- "about": the file's topic in a few words of your own, like "the water cycle" or "adding fractions with unlike denominators".

Return only a JSON object: {{"title": "", "subject": "", "grade": "", "instructions": "", "passage": null, "about": "", "questions": [{{"text": "", "kind": "choice", "choices": [], "items": [], "answer": "", "alternatives": [], "from_key": false, "points": 1, "picture": null{table_key}, "unsure": null}}]}}"""


def _blocks(source: Source, model_id: str, label: str) -> list[dict]:
    from src.lms_agents.tools.ocr_processor import _image_block

    out: list[dict] = [{"type": "text", "text": label}]
    if source.kind == "pages":
        out += [_image_block(png, model_id, None) for png in source.pngs]
        if source.text:
            out.append({"type": "text", "text": "The same pages' own words, to copy spelling from:\n" + source.text})
        return out
    out.append({"type": "text", "text": source.text})
    for number, blob in enumerate(source.pictures, start=1):
        out.append({"type": "text", "text": f"Picture {number}:"})
        out.append(_image_block(_jpeg(blob), model_id, None))
    return out


def _json_object(text: str) -> Optional[dict]:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read(source: Source, key: Optional[Source] = None, *, teacher_id: Optional[str] = None, client=None) -> dict:
    """The reader's view of the file: ``{title, subject, grade, instructions, passage, about, questions}``."""
    from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
    from src.lms_agents.tools.llm_usage import usage_context

    if client is None and not llm_api_key():
        raise FileQuizError(NO_READER)
    model_id = _model()
    content = _blocks(source, model_id, "The teacher's file:")
    if key is not None:
        content += _blocks(key, model_id, "The teacher's answer key:")
    content.append({"type": "text", "text": prompt(source, key)})
    try:
        model = client or get_client(api_key=llm_api_key())
        with usage_context(agent=AGENT, teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=14000,
                system="You copy a teacher's own quiz, word for word, into a list of questions with their answers. "
                       "You answer with JSON only.",
                messages=[{"role": "user", "content": content}],
            )
        data = _json_object(response_text(response))
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[FileQuiz] reading failed: {exc}")
        raise FileQuizError(CANNOT_READ) from None
    if not data:
        raise FileQuizError("Lulia could not read this file to its end. Try it a few pages at a time.")
    return data


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------
def _jpeg(blob: bytes) -> bytes:
    """Any picture as a JPEG no wider than ``PICTURE_WIDTH``, on white."""
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(Image.open(io.BytesIO(blob)))
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        white = Image.new("RGB", image.size, "white")
        white.paste(image, mask=image.split()[-1])
        image = white
    else:
        image = image.convert("RGB")
    if image.width > PICTURE_WIDTH:
        image = image.resize((PICTURE_WIDTH, max(1, round(image.height * PICTURE_WIDTH / image.width))))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=84)
    return out.getvalue()


def picture_box(raw: Any, pages: int) -> Optional[tuple[int, list[float]]]:
    """The reader's ``{"page", "box"}`` as ``(page, [left, top, right, bottom])``, or None when it is not one."""
    from src.lms_agents.tools.own_sheets import clean_box

    if not isinstance(raw, dict):
        return None
    try:
        page = int(str(raw.get("page")).strip())
    except (TypeError, ValueError):
        return None
    box = clean_box(raw.get("box"))
    return (page, box) if box and 1 <= page <= pages else None


def cut_picture(pdf: bytes, page_number: int, box: list[float]) -> Optional[bytes]:
    """The picture inside the reader's box, as a JPEG. The box is a guess, and a picture cut short
    is worse than one with a line of text beside it: the cut grows to hold every picture or drawing
    of the page that the box mostly covers, plus a margin."""
    import fitz

    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        page = doc[page_number - 1]
        whole = page.rect
        w, h = whole.width, whole.height
        cut = fitz.Rect(whole.x0 + box[0] * w, whole.y0 + box[1] * h, whole.x0 + box[2] * w, whole.y0 + box[3] * h)
        found: list[Any] = []
        try:
            found += [fitz.Rect(info["bbox"]) for info in page.get_image_info()]
            found += [fitz.Rect(r) for r in page.cluster_drawings()]
        except Exception:  # noqa: BLE001 - the guess alone still gives a picture
            pass
        for rect in found:
            rect = rect & whole
            if rect.is_empty or rect.width < 0.04 * w or rect.height < 0.03 * h:
                continue                                    # a rule, a bullet, an answer blank
            if rect.get_area() > 0.7 * whole.get_area():
                continue                                    # a scanned page is one picture of everything
            if (rect & cut).get_area() >= 0.3 * rect.get_area():
                cut = cut | rect
        pad = 0.012 * w
        cut = fitz.Rect(cut.x0 - pad, cut.y0 - pad, cut.x1 + pad, cut.y1 + pad) & whole
        if cut.is_empty or cut.width < 8 or cut.height < 8:
            return None
        return _jpeg(page.get_pixmap(clip=cut, dpi=150).tobytes("png"))
    except Exception as exc:  # noqa: BLE001 - a quiz without one picture is still a quiz
        log.warning(f"[FileQuiz] a picture could not be cut: {exc}")
        return None
    finally:
        doc.close()


def store_picture(teacher_id: str, batch: str, number: int, jpeg: bytes) -> str:
    from src.lms_agents.tools import storage
    key = f"{PICTURE_PREFIX}{teacher_id}/{batch}/{number}.jpg"
    storage.put_bytes(bucket(), key, jpeg, content_type="image/jpeg")
    return key


_URIS: dict[str, str] = {}


def picture_uri(key: Any) -> Optional[str]:
    """A stored picture as a data URI for the page (kept in memory: a picture never changes)."""
    key = str(key or "")
    if not _PICTURE_KEY.match(key):
        return None
    if key in _URIS:
        return _URIS[key]
    from src.lms_agents.tools import storage
    buf = io.BytesIO()
    try:
        storage.get_to_fileobj(bucket(), key, buf)
    except Exception as exc:  # noqa: BLE001
        log.warning(f"[FileQuiz] picture {key} could not be read: {exc}")
        return None
    if not buf.getvalue():
        return None
    if len(_URIS) > 300:
        _URIS.clear()
    _URIS[key] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    return _URIS[key]


def picture_keys(content: Any) -> set[str]:
    """The keys of every file picture on a sheet: a question's own, and one a matching exercise is answered from."""
    from src.lms_agents.tools import match_list

    questions = content.get("questions") if isinstance(content, dict) else None
    visuals = [q["visual"] for q in questions or [] if isinstance(q, dict) and isinstance(q.get("visual"), dict)]
    return ({str(v.get("key")) for v in visuals if v.get("type") == PICTURE_TYPE}
            | {key for key in map(match_list.picture_key, visuals) if key})


# ---------------------------------------------------------------------------
# From the reading to a quiz
# ---------------------------------------------------------------------------
_MARKER = re.compile(r"\s*\[picture \d+\]\s*", re.IGNORECASE)


def _line(value: Any, limit: int) -> str:
    """One line of plain text. The templates print a question's words as they are stored and the PDF is
    drawn on the server, so words from a file are kept the way a teacher's typed words are (decision 59):
    nothing in them can be read as a tag."""
    from src.lms_agents.tools.sheet_editor import clean_text
    return clean_text(_MARKER.sub(" ", str(value if value is not None else "")), limit)


def _block(value: Any, limit: int) -> str:
    """Plain text that keeps its paragraphs (a passage)."""
    paragraphs = [_line(p, limit) for p in re.split(r"\n\s*\n", str(value if value is not None else "").replace("\r", ""))]
    return "\n\n".join(p for p in paragraphs if p)[:limit]


def table_visual(raw: Any) -> Optional[dict]:
    """A table a question needs, as the data_table drawing: up to 8 columns and 20 rows of plain words."""
    if not isinstance(raw, dict) or not isinstance(raw.get("headers"), list) or not isinstance(raw.get("rows"), list):
        return None
    headers = [_line(h, 80) for h in raw["headers"][:8]]
    rows = [[_line(c, 80) for c in row[:len(headers)]] for row in raw["rows"][:20] if isinstance(row, list)]
    rows = [row + [""] * (len(headers) - len(row)) for row in rows if any(row)]
    if len(headers) < 2 or not any(headers) or not rows:
        return None
    return {"type": "data_table", "headers": headers, "rows": rows}


_LETTERED = re.compile(r"^\(?([A-Ja-j])[\).:]\s+(?=\S)")


def _unlettered(lines: list[str]) -> list[str]:
    """Lines without "A." in front, when every one of them has its own letter, in order."""
    letters = [_LETTERED.match(c) for c in lines]
    if len(lines) >= 2 and all(letters) and [m.group(1).upper() for m in letters] == [chr(65 + i) for i in range(len(lines))]:
        return [c[m.end():].strip() for c, m in zip(lines, letters)]
    return lines


_NUMBERED = re.compile(r"^\(?(\d{1,2})[\).:]\s+(?=\S)")


def _unnumbered(lines: list[str]) -> list[str]:
    """Lines without "1." in front, when every one of them has its own number, counting up by one."""
    numbers = [_NUMBERED.match(c) for c in lines]
    if len(lines) >= 2 and all(numbers):
        first = int(numbers[0].group(1))
        if [int(m.group(1)) for m in numbers] == list(range(first, first + len(lines))):
            return [c[m.end():].strip() for c, m in zip(lines, numbers)]
    return lines


def clean_choices(raw: Any) -> list[str]:
    """The choices as text, in order, once each, without "A." in front when every one has its letter."""
    items = _unlettered([c for c in (_line(c, 300) for c in (raw if isinstance(raw, list) else [])) if c])
    out, seen = [], set()
    for c in items:
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out[:10]


# A matching exercise kept as one question (Phase 201): see ``match_list``.
MATCH_NOTE = "A matching exercise: the same share of the points for each part that is right."
_BLANK = re.compile(r"^\s*_{2,}\s*|\s*_{2,}\s*$")           # an item's own blank, before or after its words


def match_pairs(q: dict) -> list[tuple[str, str]]:
    """A matching exercise's items, each with the answer the reader gave it, in the file's order."""
    from src.lms_agents.tools import match_list

    raw = q.get("items") if isinstance(q.get("items"), list) else []
    spare = q.get("answers") if isinstance(q.get("answers"), list) else []      # a reader may list them apart
    words, answers = [], []
    for index, entry in enumerate(raw[:match_list.MAX_ITEMS * 2]):
        text, answer = (entry.get("text") or entry.get("item"), entry.get("answer")) if isinstance(entry, dict) else (entry, None)
        if answer in (None, "") and index < len(spare):
            answer = spare[index]
        text = _BLANK.sub("", _line(text, 400)).strip()
        if text:
            words.append(text)
            answers.append(_line(answer, 300))
    # An item's own "a)" or "1." goes: the page and the Form letter the parts themselves. A blank after it goes too.
    words = [_BLANK.sub("", text).strip() or text for text in _unnumbered(_unlettered(words))]
    return list(zip(words, answers))[:match_list.MAX_ITEMS]


def _parts(labels: list[str]) -> str:
    """"part b", "parts b and c", "parts a, b and c"."""
    if len(labels) == 1:
        return f"part {labels[0]}"
    return "parts " + ", ".join(labels[:-1]) + " and " + labels[-1]


def many_answers(choices: list[str], answer: str) -> Optional[list[str]]:
    """Which choices a "select all that apply" key names, in the choices' order; None when any part matches none."""
    from src.lms_agents.tools.google_exports import _choice_answers
    return _choice_answers(choices, answer)


def _points(value: Any) -> float:
    try:
        points = float(value or 1)
    except (TypeError, ValueError):
        points = 1.0
    return min(100.0, max(0.5, round(points * 2) / 2))


def _grade(value: Any) -> str:
    text = _line(value, 20).lower()
    if text.startswith("k") or "kinder" in text:
        return "K"
    m = re.search(r"\d{1,2}", text)
    return m.group(0) if m and 1 <= int(m.group(0)) <= 12 else ""


def build(raw: dict, source: Source, *, save_picture: Optional[Callable[[int, bytes], Optional[str]]] = None,
          grade: str = "", subject: str = "") -> dict:
    """The reading as a quiz: ``{content, rubric, notes, worked_out, pictures, about, key_from}``.

    ``content`` is in the shape every sheet has, ``rubric`` its key, ``notes`` what the teacher should look
    at (``{question number: why}``), ``worked_out`` the numbers whose answer Lulia worked out itself.
    ``save_picture(question number, jpeg)`` keeps a picture and returns its key; with none, pictures are left out."""
    from src.lms_agents.tools import match_list
    from src.lms_agents.tools.google_exports import _choice_answer

    questions: list[dict] = []
    items: list[dict] = []
    notes: dict[int, str] = {}
    worked_out: list[int] = []
    from_key = 0
    pictures = 0
    for q in [q for q in (raw.get("questions") if isinstance(raw.get("questions"), list) else []) if isinstance(q, dict)]:
        text = _line(q.get("text"), 1500)
        if not text or len(questions) >= MAX_QUESTIONS:
            continue
        number = len(questions) + 1
        kind = q.get("kind") if q.get("kind") in KINDS else "short"
        choices = clean_choices(q.get("choices")) if kind in ("choice", "choices", "match") else []
        answer = _line(q.get("answer"), 500)
        pairs = match_pairs(q) if kind == "match" else []
        if kind == "match" and len(pairs) == 1 and len(choices) >= 2:
            # One item to match is a question with choices.
            kind, text, answer, pairs = "choice", _line(f"{text} {pairs[0][0]}", 1500), pairs[0][1], []
        elif kind == "match" and (len(pairs) < 2 or len(choices) < 2):
            # Nothing to choose from, or nothing to match: a written answer, with what was read kept in its words.
            said = [given for _, given in pairs]
            text = _line(" ".join([text] + [f"{match_list.label(i)}. {words}" for i, (words, _) in enumerate(pairs)]), 1500)
            kind, answer, choices, pairs = "open", answer or (match_list.key_text(said) if any(said) else ""), [], []
        if kind in ("choice", "choices") and len(choices) < 2:
            kind, choices = "short", []
        why = _line(q.get("unsure"), 200) or None
        if kind == "match":
            # One key line, an answer a part: the page prints it, a teacher can correct it, the Form reads it.
            rights = [_choice_answer(choices, given) for _, given in pairs]
            answer = match_list.key_text([right or given for right, (_, given) in zip(rights, pairs)])
            unmatched = [i for i, right in enumerate(rights) if not right]
            if unmatched:
                named = _parts([match_list.label(i) for i in unmatched])
                why = why or (f"No answer was found for {named}." if not any(pairs[i][1] for i in unmatched)
                              else f"The answer to {named} is not one of the choices as printed.")
        elif kind == "choice":
            right = _choice_answer(choices, answer)
            if right:
                answer = right
            else:
                why = why or ("No answer was found for this question." if not answer
                              else "The answer is not one of the choices as printed.")
        elif kind == "choices":
            right_ones = many_answers(choices, answer)
            if right_ones:
                answer = " ; ".join(right_ones)
            else:
                why = why or ("No answer was found for this question." if not answer
                              else "The answers are not all among the choices as printed.")
        elif kind == "short" and not answer:
            why = why or "No answer was found for this question."
        elif kind == "open" and not answer:
            answer = OPEN_ANSWER
        alternatives = [a for a in (_line(a, 200) for a in (q.get("alternatives") if isinstance(q.get("alternatives"), list) else [])[:8])
                        if a and a.lower() != answer.lower()] if kind == "short" else []

        item: dict[str, Any] = {"question_number": number, "question_text": text, "question_type": QUESTION_TYPES[kind],
                                "answer": answer or "(no answer yet)", "difficulty": "medium", "standard_code": None}
        if choices and kind != "match":                  # a matching exercise keeps its choices in its drawing
            item["options"] = choices
        if q.get("picture") not in (None, "", False):
            jpeg = _picture_for(q.get("picture"), source)
            key = save_picture(number, jpeg) if jpeg is not None and save_picture is not None and pictures < MAX_PICTURES else None
            if key:
                item["visual"] = {"type": PICTURE_TYPE, "key": key, "alt": f"The picture for question {number}"}
                pictures += 1
            else:
                why = why or "This question needs a picture from your file that Lulia could not bring over."
        table = table_visual(q.get("table")) if "visual" not in item else None
        if table:
            item["visual"] = table
        points = _points(q.get("points"))
        if kind == "match":
            # The items and the list they are answered from are the question's drawing. A picture the exercise
            # is answered from sits inside it; a question has one drawing, so a table beside it is left out.
            drawing: dict[str, Any] = {"type": match_list.TYPE, "items": [words for words, _ in pairs], "choices": choices}
            held = item.get("visual") or {}
            if held.get("type") == PICTURE_TYPE:
                drawing["picture"] = {"key": held["key"], "alt": held["alt"]}
            elif held:
                why = why or "This question has a table in your file that Lulia could not bring over."
            item["visual"] = drawing
            # A whole number of points a part, so the Form's parts add up to the question's points.
            if points < len(pairs) or points % len(pairs):
                points = float(len(pairs))
        questions.append(item)
        items.append({"question_number": number, "correct_answer": item["answer"], "acceptable_alternatives": alternatives,
                      "points": points,
                      "scoring_notes": OPEN_NOTE if kind == "open" else MATCH_NOTE if kind == "match" else ""})
        if why:
            notes[number] = why
        keyed = any(given for _, given in pairs) if kind == "match" else bool(answer)
        if q.get("from_key") is True and keyed:
            from_key += 1
        elif kind != "open":
            worked_out.append(number)

    title = _line(raw.get("title"), 200) or os.path.splitext(os.path.basename(source.name or ""))[0][:200] or "Quiz"
    content: dict[str, Any] = {"title": title, "instructions": _line(raw.get("instructions"), 600), "questions": questions}
    passage = raw.get("passage") if isinstance(raw.get("passage"), dict) else None
    passage_text = _block((passage or {}).get("text"), MAX_PASSAGE)
    if len(passage_text) >= 80:
        content["passage"] = {"title": _line(passage.get("title"), 200), "text": passage_text, "source": ""}
    from src.lms_agents.tools.assignment_refiner import _recompute_total_points
    answered = sum(1 for q in questions if q["question_type"] != "open_response")
    return {
        "content": content, "rubric": _recompute_total_points({"answer_key": items}), "notes": notes,
        "worked_out": worked_out, "pictures": pictures, "about": _line(raw.get("about"), 200),
        "key_from": "file" if answered and from_key >= answered else "lulia" if not from_key else "both",
        "grade": grade or _grade(raw.get("grade")), "subject": subject or _line(raw.get("subject"), 40),
    }


def _picture_for(raw: Any, source: Source) -> Optional[bytes]:
    """The picture a question points at, as a JPEG, or None when it points at none that can be had."""
    if raw in (None, "", False):
        return None
    if source.kind == "word":
        try:
            number = int(str(raw.get("picture") if isinstance(raw, dict) else raw).strip())
        except (TypeError, ValueError):
            return None
        if not 1 <= number <= len(source.pictures):
            return None
        try:
            return _jpeg(source.pictures[number - 1])
        except Exception:  # noqa: BLE001
            return None
    found = picture_box(raw, source.pages)
    return cut_picture(source.pdf, found[0], found[1]) if found and source.pdf else None


def second_look(built: dict, *, client=None, teacher_id: Optional[str] = None) -> dict[int, str]:
    """The answers Lulia worked out, checked once more by text. ``{question number: what may be wrong}``.
    A question that needs its picture is left to the teacher: this check cannot see it."""
    from src.lms_agents.tools import match_list
    from src.lms_agents.tools.assignment_refiner import check_changed_answers
    from src.lms_agents.tools.claude_client import get_client, llm_api_key
    from src.lms_agents.tools.llm_usage import usage_context

    worked_out = set(built["worked_out"])
    payload = []
    for q in built["content"]["questions"]:
        visual = q.get("visual") if isinstance(q.get("visual"), dict) else {}
        pictured = visual.get("type") == PICTURE_TYPE or match_list.picture_key(visual)
        if q["question_number"] not in worked_out or pictured or q["question_number"] in built["notes"]:
            continue
        text = q["question_text"] + ("\nChoices: " + " | ".join(q["options"]) if q.get("options") else "")
        matched = match_list.read(visual)
        if matched:                                      # a matching exercise: its items and what they are answered from
            text += ("\n" + "\n".join(f"{match_list.label(i)}. {words}" for i, words in enumerate(matched[0]))
                     + "\nChoices: " + " | ".join(matched[1]))
        entry = {"question_number": q["question_number"], "question_text": text, "answer": q["answer"]}
        if visual.get("type") == "data_table":          # the table it is answered from goes with it
            entry["visual"] = visual
        payload.append(entry)
    if not payload or (client is None and not llm_api_key()):
        return {}
    try:
        with usage_context(agent="file_quiz_key_check", teacher_id=teacher_id):
            verdict = check_changed_answers(client or get_client(api_key=llm_api_key()), payload,
                                            built.get("grade") or "", built.get("subject") or "")
    except Exception as exc:  # noqa: BLE001 - the teacher still sees every answer
        log.warning(f"[FileQuiz] key check failed: {exc}")
        return {}
    out: dict[int, str] = {}
    numbers = {p["question_number"] for p in payload}
    for problem in verdict.get("problems") or []:
        try:
            number = int(problem.get("question_number"))
        except (TypeError, ValueError):
            continue
        if number in numbers:
            issue = _line(problem.get("issue"), 200) or "This answer may be wrong."
            suggested = _line(problem.get("suggested_answer"), 120)
            out[number] = issue + (f" Lulia's second answer: {suggested}." if suggested else "")
    return out


# ---------------------------------------------------------------------------
# The daily limit
# ---------------------------------------------------------------------------
def daily_limit() -> int:
    raw = (os.environ.get("FILE_QUIZ_DAILY_READS") or "").strip()
    try:
        return int(raw) if raw else DEFAULT_DAILY_READS
    except ValueError:
        return DEFAULT_DAILY_READS


def reads_today(conn, teacher_id: str) -> int:
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) AS n FROM llm_usage WHERE teacher_id = %s::uuid AND agent = %s "
                    "AND created_at >= date_trunc('day', NOW())", (str(teacher_id), AGENT))
        row = cur.fetchone()
        return int((row["n"] if isinstance(row, dict) else row[0]) or 0)
    except Exception:  # noqa: BLE001 - bookkeeping never stops a reading
        conn.rollback()
        return 0
    finally:
        cur.close()


# ---------------------------------------------------------------------------
# Making one
# ---------------------------------------------------------------------------
def create(conn, *, teacher_id: str, class_id: Optional[str], files: list[tuple[str, bytes]],
           key_files: Optional[list[tuple[str, bytes]]] = None, grade: str = "", subject: str = "",
           client=None) -> dict:
    """Read the teacher's file and store it as a quiz. Returns ``{assignment_id, title, questions, key_from,
    check_these, pictures, file_name}``, or ``{assignment_id: None, about, file_name}`` when the file holds no
    questions. SYNC: one or two model calls and storage; call it off the event loop."""
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools.assignment_refiner import render_views

    limit = daily_limit()
    if client is None and reads_today(conn, teacher_id) >= limit:
        raise FileQuizError(f"You have had Lulia read {limit} files today, which is the limit for now. It starts again tomorrow.")
    source = load(files)
    if source is None:
        raise FileQuizError("Choose the quiz: a PDF, a Word file, or a photo of each page.")
    key = load(key_files or [])
    raw = read(source, key, teacher_id=teacher_id, client=client)

    batch = uuid.uuid4().hex

    def save(number: int, jpeg: bytes) -> Optional[str]:
        try:
            return store_picture(str(teacher_id), batch, number, jpeg)
        except Exception as exc:  # noqa: BLE001 - the quiz is still worth having
            log.warning(f"[FileQuiz] a picture could not be kept: {exc}")
            return None

    built = build(raw, source, save_picture=save, grade=grade, subject=subject)
    content, rubric = built["content"], built["rubric"]
    if not content["questions"]:
        return {"assignment_id": None, "about": built["about"], "file_name": source.name}

    notes = dict(built["notes"])
    for number, issue in second_look(built, client=client, teacher_id=teacher_id).items():
        notes.setdefault(number, issue)
    crew.fold_unprinted_options(content)          # choices print in boxes to circle, or in the question's own words
    check_these = [{"question": n, "what": notes[n]} for n in sorted(notes)]
    work_order = {
        "work_order_id": f"FILE-{batch[:10]}", "teacher_id": str(teacher_id), "class_id": class_id or None,
        "output_template_id": TEMPLATE, "output_format": "html", "design_theme": "retro_earth", "standards_ids": [],
        "subject": built["subject"] or "General", "grade_level": built["grade"] or "5", "topic": content["title"],
        "question_count": len(content["questions"]), "source": SOURCE, "file_name": _line(source.name, 200),
    }
    qa_report = {"from_file": {
        "name": _line(source.name, 200), "key_from": built["key_from"],
        "questions": len(content["questions"]), "pictures": built["pictures"], "check_these": check_these,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }}
    views = render_views(TEMPLATE, content, rubric, "retro_earth", work_order=work_order)
    assignment_id = crew._store_assignment(work_order, content, rubric, qa_report, views, version=1)
    cur = conn.cursor()
    try:                                           # the store logs a failed insert and carries on: look for the row
        cur.execute("SELECT 1 FROM assignments WHERE assignment_id = %s::uuid", (str(assignment_id),))
        saved = cur.fetchone() is not None
    finally:
        cur.close()
    if not saved:
        raise FileQuizError("Lulia read the file but could not save the quiz. Try again.")
    log.info(f"[FileQuiz] {assignment_id}: {len(content['questions'])} questions from a {source.kind} file, "
             f"key from {qa_report['from_file']['key_from']}, {built['pictures']} pictures, {len(check_these)} to check")
    return {"assignment_id": assignment_id, "title": content["title"], "questions": len(content["questions"]),
            "key_from": qa_report["from_file"]["key_from"], "check_these": check_these, "pictures": built["pictures"],
            "file_name": source.name}
