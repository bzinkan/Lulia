"""Build private, local, all-or-nothing lesson archives from approved structured materials."""
from __future__ import annotations

import io
import logging
import time
from dataclasses import dataclass
from zipfile import ZIP_DEFLATED, ZipFile

from src.lms_agents.tools import week_exports, week_materials
from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES
from src.lms_agents.tools.lesson_downloads import Kit, Material, TOO_LARGE, Unavailable
from src.lms_agents.tools.visual_images import BROKEN_IMAGE, has_placeholder, reuse_drawings

log = logging.getLogger(__name__)
MAX_BYTES = 48 * 1024 * 1024
MAX_HTML = 72 * 1024 * 1024
MAX_SECONDS = 120
# Formal quizzes, unit tests and exams all use quiz_test. Future formats must
# be explicitly reviewed before they enter a practice download.
_PRACTICE = frozenset({
    "warm_up", "worksheet", "student_slides", "exit_ticket", "slide_deck",
    "key_terms", "study_guide", "task_cards", "vocab_cards", "homework_packet",
})


def render_budget(files_count: int) -> int:
    """Keep short exports at 42 seconds. Leave a minute of the ALB idle limit for transit."""
    return min(MAX_SECONDS, max(42, 3 * files_count))


@dataclass
class File:
    path: str
    material: Material
    teacher: bool
    board_pages: int = 0
    rectangle_record: dict | None = None


def _rectangle_sheets(kit):
    """Use only the approved dimensions on ordinary illustrated math worksheets."""
    from src.lms_agents.tools import lesson_collection, rectangle_plate
    from src.lms_agents.tools.assessment_plan import subject_family

    records = []
    for material in kit.materials:
        if material.template != "worksheet" or material.profile:
            continue
        order = material.row.get("work_order") or {}
        if (order.get("package_mode") != "unit" or not order.get("illustrate_worksheet")
                or subject_family(order.get("subject"), order.get("course_name")) != "math"):
            continue
        table = lesson_collection.table_fields(order.get("lesson_collection"))
        if not table or table["record"] in records or not rectangle_plate.supports(table):
            continue
        records.append(table["record"])
        yield File(f"Class files/Shared diagrams/{len(records):02d} Rectangle grids.pdf",
                   material, False, rectangle_record={"record": table["record"]})


def files(kit: Kit, teacher: bool):
    """Use only server-owned folder and filename components. A class ZIP contains no private index."""
    version = 0
    for index, m in enumerate(kit.materials, 1):
        kind = m.template
        name = f"{week_materials.DAY_NAMES[m.day]}/{index:02d} {week_materials.LABELS[kind].capitalize()}"
        if m.profile:
            if not teacher:
                continue
            version += 1
            name = f"Version {version:02d}/{name}"
        if kind != "teacher_guide":
            folder = "Private/Separate copies" if m.profile else "Class files"
            ext = "pptx" if kind in ("student_slides", "slide_deck") else "pdf"
            yield File(f"{folder}/{name}.{ext}", m, False)
        if teacher and kind != "vocab_cards":
            if kind == "teacher_guide":
                yield File(f"Private/Guides/{name}.pdf", m, True)
            elif kind == "slide_deck":
                yield File(f"Private/Teaching notes/{name} with answers.pptx", m, True)
            else:
                suffix = "filled" if kind == "key_terms" else "key"
                yield File(f"Private/Keys/{name} {suffix}.pdf", m, True)
    yield from _rectangle_sheets(kit)


_CUES = {
    "answer_given_away": "Check whether a hint or example reveals the answer to {items}.",
    "cannot_answer": "Make sure students can find the directions and evidence for {items}.",
    "off_topic": "Check the vocabulary and lesson goal for {items}.",
    "picture_mismatch": "Check the image and labels against {items}.",
    "above_grade": "Review the reading level and vocabulary in {items}.",
    "polish": "Compare {items} with the key. Does the prompt ask for everything you score?",
}


def _review_cues(kit: Kit):
    """Only share fixed guidance and bounded question numbers. Never copy the reviewer's text."""
    cues = {}
    for item in kit.materials:
        if item.profile or not item.needs_review:
            continue
        defects = (item.row.get("qa_report") or {}).get("defects") or []
        prompts = []
        for kind, cue in _CUES.items():
            clues = [d.get("question") for d in defects if isinstance(d, dict) and d.get("kind") == kind]
            if not clues:
                continue
            numbers = sorted({n for n in clues if type(n) is int and 1 <= n <= 100})
            which = ("question " if len(numbers) == 1 else "questions ") + ", ".join(map(str, numbers))
            prompts.append(cue.format(items=which if numbers else "the activity"))
        if prompts:
            cues[item.label] = " ".join(prompts)
    return cues


def _practice_file(item: File) -> bool:
    """Select student views from validated slots, independent of filename, title and scheduled day."""
    return not item.teacher and not item.material.profile and item.material.template in _PRACTICE


def summary(kit: Kit):
    items = list(files(kit, False))
    return {"ready": True, "revision": kit.revision, "week": str(kit.plan["week_start_date"]),
            "practice_files": sum(_practice_file(item) for item in items),
            "assessment_files": sum(item.material.template == "quiz_test" for item in items),
            "class_files": len(items), "handouts": sum(item.path.endswith(".pdf") for item in items),
            "teaching_slides": sum(item.material.template == "slide_deck" for item in items),
            "response_slides": sum(item.material.template == "student_slides" for item in items),
            "support_copies": sum(bool(m.profile) for m in kit.materials),
            "review_materials": list(dict.fromkeys(m.label for m in kit.materials if m.needs_review and not m.profile)),
            "review_cues": _review_cues(kit),
            "guides": sum(m.template == "teacher_guide" for m in kit.materials),
            "keys": sum(f.teacher and f.material.template != "teacher_guide" for f in files(kit, True))}


def _letter_pages(item: File):
    from src.lms_agents.crews.assignment_crew import render_python_view
    from src.lms_agents.tools.teacher_guide_pages import render_guide

    row = item.material.row
    if item.material.template == "teacher_guide":
        if not item.teacher:
            raise Unavailable("The guide belongs in the private kit.")
        return render_guide(row["content_json"], row["work_order"])
    return render_python_view(row["output_template_id"], row["content_json"], row["answer_key"],
                              row["design_theme"], item.teacher, row["work_order"])


def _slides(item: File):
    from src.lms_agents.tools.assignment_pptx import build_editable_pptx_bytes
    from src.lms_agents.tools.student_slides import build_student_slides_bytes

    if item.material.template == "slide_deck":
        data, count = build_editable_pptx_bytes(item.material.row, "teacher" if item.teacher else "student")
    else:
        data, count = build_student_slides_bytes(item.material.row)
    if not count:
        raise Unavailable(f"Check the slides for {item.material.label}.")
    return data


def _pdf(page, html: str, item: File):
    # Reuse one offline Chromium session for a unit's Letter pages. Never navigate to stored URLs.
    page.set_content(html, wait_until="load", timeout=6000)
    if (has_placeholder(html) or page.locator("img").evaluate_all(BROKEN_IMAGE)
            or page.locator("iframe, object, embed, script, meta[http-equiv=refresh]").count()):
        raise Unavailable(f"Check the pictures and content in {item.material.label}.")
    if not item.teacher and page.locator(".answer-key-answer, .key-answer, [data-kind=answer_key]").count():
        raise Unavailable(f"Check the student copy of {item.material.label} before sharing.")
    if item.board_pages:
        board_error = f"Check the board pictures for {item.material.label}."
        if (page.locator(".slide").count() != item.board_pages
                or page.locator(".slide").evaluate_all(
                    """slides => slides.some(s => {
                      const r = s.getBoundingClientRect();
                      const title = s.querySelector(':scope > h1')?.getBoundingClientRect();
                      // A misconception precedes its drawing. A worked result follows it.
                      const line = s.querySelector(':scope > .line');
                      const bounds = line?.getBoundingClientRect();
                      const first = line?.classList.contains('first');
                      return Array.from(s.querySelectorAll('h1, p, img, table, .question-visual, .mid > *')).some(el => {
                        const b = el.getBoundingClientRect();
                        const inMiddle = el.closest('.mid');
                        return b.width && b.height && ((inMiddle && title && b.top < title.bottom-1) ||
                               (inMiddle && bounds && (first ? b.top < bounds.bottom-1 : b.bottom > bounds.top+1)) ||
                               b.x < r.x-1 || b.y < r.y-1 ||
                               b.bottom > r.bottom+1 || b.right > r.right+1);
                      });
                    })""")):
            raise Unavailable(board_error)
    margin = "0" if "@page" in html else "0.3in"
    data = page.pdf(format="Letter", print_background=True, prefer_css_page_size=True,
                    margin=dict.fromkeys(("top", "bottom", "left", "right"), margin))
    if item.board_pages:
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if len(pdf) != item.board_pages or any(abs(p.rect.width / p.rect.height - 16 / 9) > .01 for p in pdf):
                raise Unavailable(board_error)
    elif item.material.template in ("study_guide", "exit_ticket"):
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            for sheet in pdf:
                if _broken_text_page(sheet.get_text()):
                    raise Unavailable(f"Review the printed layout of {item.material.label} on page {sheet.number + 1}.")
    return data


def _broken_text_page(text: str) -> bool:
    """A stranded credit line or a paragraph rendered as single-letter vocabulary bullets."""
    if " ".join(text.split()) == "Made with Lulia Lesson Lab":
        return True
    run = 0
    for line in text.splitlines():
        word = line.strip(" \t•·")
        if not word:
            continue
        run = run + 1 if len(word) == 1 and word.isalpha() else 0
        if run >= 12:
            return True
    return False


def _teacher_plan(kit: Kit):
    made = [{"day": m.day, "template": m.template, "title": m.row["title"]}
            for m in kit.materials if not m.profile]
    return week_exports.week_docx(week_exports.week_view(kit.plan, {"name": kit.plan["name"]}, made))


def _private_index(kit: Kit):
    lines = ["Private teacher kit", "", "Share only the files you choose from Class files.",
             "Review the keys before use. Keep this archive and the Private folder to yourself."]
    formats = {m.template for m in kit.materials}
    if "quiz_test" in formats and formats.intersection({"slide_deck", "student_slides"}):
        lines += ["", "For independent assessment, close the slides and share only the quiz and permitted aids.",
                  "Worked examples may use the same data. Keep solutions private until everyone has finished."]
    if any(_rectangle_sheets(kit)):
        lines += ["", "Print the rectangle grids in Shared diagrams for tracing, shading and labeling.",
                  "Use the sheet that matches the table for that day. Check which aids the quiz allows."]
    if any(m.template == "teacher_guide" for m in kit.materials):
        lines += ["", "When a guide calls for board pictures, open its Board pictures PDF in Guides.",
                  "Project one page at a time. Keep the guide itself private."]
    reviews = [m for m in kit.materials if m.needs_review and not m.profile]
    if reviews:
        cues = _review_cues(kit)
        lines += ["", "Double-check these materials before use",
                  *[(m.label + "  " + cues.get(m.label, "")).strip() for m in reviews]]
    extras = [m for m in kit.materials if m.profile]
    if extras:
        lines += ["", "Review each separate copy and its matching key before giving it out individually.", ""]
        for index, m in enumerate(extras, 1):
            lines.append(f"Version {index:02d}  •  {m.label}  •  {DEFAULT_PROFILES[m.profile]['name']}")
    return "\r\n".join(lines).encode("utf-8")


def archive(kit: Kit, teacher: bool, *, practice_only: bool = False) -> bytes:
    """Return only a finished ZIP. No uploads, temporary archive, model call or credit charge."""
    from playwright.sync_api import sync_playwright

    if practice_only and teacher:
        raise Unavailable("Choose either the practice files or the private teacher kit.")
    items = [item for item in files(kit, teacher) if not practice_only or _practice_file(item)]
    if practice_only and not items:
        raise Unavailable("This plan has no practice files for the whole class.")
    if not items:
        raise Unavailable("This plan has no files for the whole class.")
    buffer = io.BytesIO()
    deadline = time.monotonic() + render_budget(len(items))
    size = html_size = 0
    pending = []

    def check_time():
        if time.monotonic() > deadline:
            raise Unavailable("This pack took too long to build. Download individual materials below.")

    def put(path, body):
        nonlocal size
        size += len(body)
        if not body or size > MAX_BYTES:
            raise Unavailable(TOO_LARGE)
        result.writestr(path, body)
        check_time()

    try:
        with ZipFile(buffer, "w", compression=ZIP_DEFLATED, compresslevel=2) as result:
            with reuse_drawings():
                if teacher:
                    put("Private/Teaching plan.docx", _teacher_plan(kit))
                    put("Read first - private.txt", _private_index(kit))
                # Draw diagrams and slides before starting the PDF browser. Some renderers start Playwright.
                for item in items:
                    check_time()
                    if item.rectangle_record:
                        pending.append((item, None))
                    elif item.path.endswith(".pptx"):
                        put(item.path, _slides(item))
                    else:
                        html = _letter_pages(item)
                        if not html.strip():
                            raise Unavailable(f"Check the printable copy of {item.material.label}.")
                        html_size += len(html.encode())
                        if item.material.template == "teacher_guide":
                            from src.lms_agents.tools.teacher_guide_pages import board_print_document, measured_guide
                            board, count = board_print_document(measured_guide(
                                item.material.row["content_json"], item.material.row["work_order"]))
                            if count:
                                companion = item.path.removesuffix(".pdf") + " - Board pictures.pdf"
                                html_size += len(board.encode())
                                pending.append((File(companion, item.material, True, board_pages=count), board))
                        if html_size > MAX_HTML:
                            raise Unavailable(TOO_LARGE)
                        pending.append((item, html))
            if pending:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(args=["--no-sandbox"], timeout=8000)
                    try:
                        page = browser.new_page(java_script_enabled=False, offline=True, service_workers="block")
                        page.route("**/*", lambda route: route.abort())
                        page.emulate_media(media="print")
                        page.set_default_timeout(6000)
                        for item, html in pending:
                            check_time()
                            if item.rectangle_record:
                                from src.lms_agents.tools import rectangle_plate
                                sheet = rectangle_plate.render(item.rectangle_record, page=page)
                                if not sheet:
                                    raise Unavailable("Check the rectangle dimensions before printing.")
                                put(item.path, sheet)
                            else:
                                put(item.path, _pdf(page, html, item))
                    finally:
                        browser.close()
        if buffer.tell() > MAX_BYTES:
            raise Unavailable(TOO_LARGE)
        return buffer.getvalue()
    except Unavailable:
        raise
    except Exception as exc:
        log.warning("Lesson archive stopped (%s)", type(exc).__name__)
        raise Unavailable("One file could not be made. Check the individual downloads and try again.") from exc
