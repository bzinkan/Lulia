"""Lulia's files in a teacher's Google Drive: Google Docs, Sheets, Slides and Forms.

Everything goes through the Drive connection's one permission (``drive.file``):
Lulia can create files and see only the files it created. A Word file, an Excel
file or a PowerPoint is uploaded and Google converts it (Docs, Sheets, Slides). A
quiz becomes a Google Form through the Forms API, with the key's answers set so
choice and short answers grade themselves. No model is called, and nothing is
read back from a Form.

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
from uuid import uuid4

from src.lms_agents.tools.math_notation import has_math, plain_math
from src.lms_agents.tools.google_integration_sync import SyncError, api_for, transaction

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
TEXT_LIMIT = 4000            # Longer sources span multiple text items.
NO_ANSWER = ("(open response)", "(no answer yet)")      # what a sheet writes where its key has no answer
LONG_ANSWER_WORDS = re.compile(r"\b(explain|describe|why|how do you know|justify|compare|show your work|tell how)\b", re.I)


def drive_subject(teacher_id: str) -> str | None:
    """The Google account the teacher's Drive connection uses, if it is connected."""
    with transaction() as cur:
        cur.execute("""SELECT google_subject FROM google_integration_connections
                       WHERE teacher_id=%s AND provider='drive' AND status='connected'""", (str(teacher_id),))
        row = cur.fetchone()
    return row["google_subject"] if row else None


def existing(teacher_id: str, kind: str, *, subject: str | None, assignment_id: str | None = None,
             class_id: str | None = None, variant: str = "student", version: int | None = None,
             plan_id: str | None = None, fingerprint: str | None = None) -> dict | None:
    """The file already saved for this sheet (or class, or week), version and Google account.
    A week's file also matches its fingerprint, so a changed week gets a new file."""
    with transaction() as cur:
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
            fingerprint=None) -> None:
    with transaction() as cur:
        cur.execute(
            """INSERT INTO google_exports (teacher_id, assignment_id, class_id, kind, variant, version,
                                           google_subject, google_file_id, url, responder_url, plan_id, fingerprint)
               VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s::uuid, %s)""",
            (str(teacher_id), assignment_id, class_id, kind, variant, version, subject, file_id, url, responder_url,
             plan_id, fingerprint),
        )


def _safe_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "Lulia file")).strip()[:180] or "Lulia file"


async def upload_office_file(teacher_id: str, kind: str, name: str, data: bytes, *, assignment_id=None,
                             class_id=None, variant: str = "student", version=None, plan_id=None,
                             fingerprint=None, drive_session=None) -> dict:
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
    await asyncio.to_thread(_record, teacher_id, kind, file_id, url, subject=subject, assignment_id=assignment_id,
                            class_id=class_id, variant=variant, version=version, plan_id=plan_id,
                            fingerprint=fingerprint)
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


def _choices(q: dict) -> list[str] | None:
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
    if not any(has_math(t) for t in texts) and len({_norm(t) for t in texts}) != len(texts):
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
    except (TypeError, ValueError):
        return 1


def form_plan(row: dict) -> dict:
    """What the Form holds, in order, with image sources keyed by question position."""
    from src.lms_agents.tools.answer_rules import grading_key
    from src.lms_agents.tools.assignment_docx import check_exportable
    from src.lms_agents.tools.slide_artwork import question_art
    from src.lms_agents.tools.sheet_text import notation, question_lines, secondary
    from src.lms_agents.tools.humanities_export import reading_pages, rubric_criteria, rubric_lines, rubric_title
    from src.lms_agents.tools.humanities_sources import read_sources

    content = check_exportable(row)
    key = {str(item["question_number"]): item for item in grading_key({**row, "content_json": content})}
    title = plain_math(str(content.get("title") or row.get("title") or "Quiz")).strip()[:300]
    items: list[dict] = [{
        "title": "Your name",
        "questionItem": {"question": {"required": True, "textQuestion": {"paragraph": False}}},
    }]
    instructions = plain_math(str(content.get("instructions") or "")).strip()
    for start in range(TEXT_LIMIT, len(instructions), TEXT_LIMIT):
        items.append({"title": "Directions (continued)", "textItem": {},
                      "description": instructions[start:start + TEXT_LIMIT]})
    from src.lms_agents.tools.humanities_export import cited_content
    content = cited_content(content)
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

    pictures: list[tuple[int, dict]] = []
    graded = manual = 0
    work_order = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    from_file = work_order.get("source") == "teacher_file"       # a quiz read from the teacher's own file (Phase 162)
    for q in content.get("questions") or []:
        if not isinstance(q, dict):
            continue
        number = q.get("question_number")
        entry = key.get(str(number)) or {}
        answer = str(entry.get("correct_answer") or "").strip()
        if answer.lower() in NO_ANSWER:
            answer = ""
        points = _points(entry.get("points", 1))
        stem = str(q.get("question_text") or q.get("text") or "").strip()
        kind = str(q.get("question_type") or "")
        options = _choices(q)
        math_options = any(has_math(option) for option in options or [])
        stem = question_lines(stem, options, form=True)
        if secondary(work_order.get("grade_level")) and not content.get("sources"):
            stem = notation(stem, work_order.get("grade_level"))
        stem = plain_math(stem)
        if options:
            options = [plain_math(option) for option in options]
        duplicate_labels = math_options and len({_math_choice(o) for o in options}) < len(options)
        if duplicate_labels:
            # Forms requires unique values. Preserve position and send the ambiguous key to teacher review.
            options = [f"{chr(65 + i)}. {label}" for i, label in enumerate(options)]
        title_text = f"{number}. {stem}" if number not in (None, "") else stem
        if len(title_text) > 2000:
            heading = f"Question {number}" if number is not None else "Question"
            for start in range(0, len(stem), TEXT_LIMIT):
                items.append({"title": heading, "description": stem[start:start + TEXT_LIMIT], "textItem": {}})
            title_text = f"{heading} — response"
        item: dict = {"title": title_text}
        right = None
        if options and not duplicate_labels:
            right = _named_choice(options, answer, _math_choice) if math_options else _choice_answer(options, answer)
        if entry.get("analytic_rubric"):
            question = {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": points}}
            manual += 1
        elif options and kind == "multi_select":      # "select all that apply": boxes to tick, marked only by a whole key
            rights = _choice_answers(options, answer, _math_choice if math_options else _norm) if not duplicate_labels else None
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
        elif kind != "open_response" and entry.get("symbolic_answer"):
            # Forms compares literal strings and cannot recognize equivalent typed expressions.
            question = {"required": True, "textQuestion": {"paragraph": False}, "grading": {"pointValue": points}}
            manual += 1
        elif kind != "open_response" and answer and len(answer) <= SHORT_ANSWER and "\n" not in answer \
                and not LONG_ANSWER_WORDS.search(stem):
            # A key the teacher fixed keeps only the fixed answer: the old alternatives were for the old one.
            fixed = str(number) in (row.get("key_corrections") or {})
            accepted = [answer] + ([] if fixed else [
                str(a).strip() for a in entry.get("acceptable_alternatives") or []
                if str(a).strip() and len(str(a)) <= SHORT_ANSWER])
            question = {"required": True, "textQuestion": {"paragraph": False},
                        "grading": {"pointValue": points,
                                    "correctAnswers": {"answers": [{"value": a} for a in dict.fromkeys(accepted)]}}}
            graded += 1
        else:
            question = {"required": False, "textQuestion": {"paragraph": True}, "grading": {"pointValue": points}}
            manual += 1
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
        elif art := _figure_art(content, q):         # the week's figures it names (Phase 175)
            pictures.append((len(items), {"artwork": art}))
        items.append(item)
    return {"title": title, "description": instructions[:TEXT_LIMIT],
            "items": items, "pictures": pictures, "graded": graded, "manual": manual}


def _figure_art(content: dict, q: dict) -> str:
    from src.lms_agents.tools import week_figures
    return week_figures.question_art(content, q.get("question_text") or q.get("text"))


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
    from src.lms_agents.tools.visual_images import draw, sheet_css
    from src.lms_agents.tools.visual_renderer import render_visual

    if not visuals or not storage.presigned_get(bucket_name(), "probe").startswith("https://"):
        return [None] * len(visuals)          # Google cannot fetch from a local address
    work_order = row.get("work_order") if isinstance(row.get("work_order"), dict) else {}
    css, body = sheet_css(looks.meta_from(work_order), row.get("design_theme"))
    try:
        warm({"questions": [{"visual": v} for v in visuals]}, tr._current_theme)
    except Exception:  # noqa: BLE001 - a diagram that cannot be drawn falls back to HTML
        pass
    drawn = draw([render_visual(tr._visual_for({"visual": v}, False)) or ""
                  if v.get("type") and v["type"] != PICTURE_TYPE else "" for v in visuals],
                 css=css + SCREEN_CSS, body_class=body)
    urls: list[str | None] = []
    batch = uuid4().hex[:10]
    for n, (visual, picture) in enumerate(zip(visuals, drawn, strict=True)):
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
    return "source-and-art-v3" if revised_export(row) or long_item else None


async def make_form(teacher_id: str, assignment_id: str, row: dict) -> dict:
    """Create the Form in the teacher's Drive. Returns {url, responder_url, graded, manual, pictures_missing}."""
    plan = await asyncio.to_thread(form_plan, row)
    drawing_positions = {position for position, visual in plan["pictures"] if visual.get("type")}
    subject = await asyncio.to_thread(drive_subject, teacher_id)
    api = await api_for(teacher_id, "drive")
    publication = {"params": {"unpublished": "true"}} if drawing_positions else {}
    created = await api.json("POST", FORMS, json={"info": {"title": plan["title"], "documentTitle": plan["title"]}},
                             **publication)
    form_id = created.get("formId")
    if not form_id:
        raise SyncError("form_unconfirmed", "Google did not confirm the Form. Check your Drive before trying again.", 502)
    responder = created.get("responderUri") or f"https://docs.google.com/forms/d/{form_id}/viewform"
    requests: list[dict] = [{"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}},
                                                "updateMask": "quizSettings.isQuiz"}}]
    if plan["description"]:
        requests.append({"updateFormInfo": {"info": {"description": plan["description"]}, "updateMask": "description"}})
    for index, item in enumerate(plan["items"]):
        requests.append({"createItem": {"item": item, "location": {"index": index}}})
    await api.json("POST", f"{FORMS}/{form_id}:batchUpdate", json={"requests": requests})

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
        for position, url in added:
            item = plan["items"][position]
            question_item = {**item["questionItem"], "image": {
                "sourceUri": url, "altText": captions.get(position, "Reference image for this question")}}
            updated = {**item, "questionItem": question_item}
            mask = "questionItem.image"
            if position in captions:
                updated["description"] = captions[position]
                mask += ",description"
            pictures.append({"updateItem": {"item": updated, "location": {"index": position}, "updateMask": mask}})
        if pictures:
            try:
                await api.json("POST", f"{FORMS}/{form_id}:batchUpdate", json={"requests": pictures})
                attached.update(position for position, _ in added)
            except SyncError as exc:
                log.warning(f"[google_exports] drawings not added to form: {exc.code}")
                missing = len(plan["pictures"])
    drawings_pending = bool(drawing_positions - attached)
    if not drawings_pending:
        try:
            await api.json("POST", f"{FORMS}/{form_id}:setPublishSettings", json={
                "publishSettings": {"publishState": {"isPublished": True, "isAcceptingResponses": True}},
                "updateMask": "publishState"})
        except SyncError:
            pass
    else:
        responder = None
    url = OPEN_URLS["form"].format(id=form_id)
    await asyncio.to_thread(_record, teacher_id, "form", form_id, url, subject=subject, assignment_id=assignment_id,
                            version=row.get("version"), responder_url=responder, fingerprint=source_export_fingerprint(row))
    return {"url": url, "responder_url": responder, "graded": plan["graded"], "manual": plan["manual"],
            "pictures_missing": missing, "drawings_pending": drawings_pending, "existing": False}
