"""A week of Next Week as files: a spreadsheet and a Word document of the lesson plans.

The spreadsheet has the week at a glance (one row a day), every lesson's steps, and the
standards the week covers. The Word file is the week's lesson plans, one day after
another. Google Sheets and Google Docs are these same files uploaded to the teacher's
Drive and converted by Google (decision 49), so there is one layout to keep right.

Built by code from the stored plan (``lesson_plans.plan_data``), the week's materials
and the standards table; no model call. A plan never holds a student's name
(decision 47), so neither file does.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta

from psycopg2.extras import RealDictCursor

DAY_ORDER = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday",
             "sat": "Saturday", "sun": "Sunday"}
TEMPLATE_NAMES = {
    "worksheet": "Worksheet", "morning_work": "Morning work", "homework_packet": "Homework packet",
    "quiz_test": "Quiz", "exit_ticket": "Exit ticket", "warm_up": "Warm-up", "teacher_guide": "Teacher guide", "slide_deck": "Slides", "slides": "Slides",
    "student_slides": "Student slides", "reteach": "Reteach sheet", "challenge": "Challenge sheet", "fluency": "Fluency sheet",
    "task_cards": "Task cards", "study_guide": "Study guide",
    "interactive": "Online activity",
}
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEAL, INK, GREY, PAPER = "2F6F78", "2B2622", "6B625B", "F4EEE4"


class WeekNotFound(LookupError):
    """No plan with that id belongs to this teacher."""


class DiagramUnavailable(ValueError):
    """A teacher-selected drawing cannot be included in the lesson plans."""


# ---------------------------------------------------------------------------
# What both files hold
# ---------------------------------------------------------------------------
def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(t for t in (_text(v) for v in value) if t)
    return " ".join(str(value).split())


def _date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _day_key(value) -> str:
    return str(value or "").strip().lower()[:3]


def _minutes(value) -> int | None:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def long_date(value: date | None) -> str:
    return f"{value:%B} {value.day}, {value.year}" if value else ""


def _codes(values) -> list[str]:
    out: list[str] = []
    for value in values or []:
        code = _text(value.get("code") if isinstance(value, dict) else value)
        if code and code not in out:
            out.append(code)
    return out


def _current_materials(materials: list[dict]) -> list[dict]:
    """The week's materials, newest version only: a revision replaces the row it came from."""
    rows = [m for m in materials or [] if isinstance(m, dict) and str(m.get("status") or "") != "failed"]
    replaced = {str(m.get("source_assignment_id")) for m in rows if m.get("source_assignment_id")}
    return [m for m in rows if not m.get("assignment_id") or str(m["assignment_id"]) not in replaced]


def week_view(plan: dict, class_row: dict | None, materials: list[dict] | None = None,
              descriptions: dict[str, str] | None = None) -> dict:
    """Everything the two files hold, in the order they hold it."""
    pdata = plan.get("plan_data") if isinstance(plan.get("plan_data"), dict) else {}
    week_start = _date(plan.get("week_start_date"))
    class_name = _text((class_row or {}).get("name")) or "My class"
    descriptions = descriptions or {}
    current = _current_materials(materials or [])
    practice = [p for p in pdata.get("practice") or [] if isinstance(p, dict)]

    raw_days = [d for d in pdata.get("daily_plans") or [] if isinstance(d, dict)]
    raw_days.sort(key=lambda d: (DAY_ORDER.index(_day_key(d.get("day"))) if _day_key(d.get("day")) in DAY_ORDER else 9,
                                 str(d.get("date") or "")))
    days = []
    for d in raw_days:
        key = _day_key(d.get("day"))
        when = _date(d.get("date"))
        if not when and week_start and key in DAY_ORDER:
            when = week_start + timedelta(days=DAY_ORDER.index(key))
        steps = []
        for p in d.get("procedures") or []:
            if not isinstance(p, dict):
                continue
            steps.append({"phase": _text(p.get("phase")) or "Step", "minutes": _minutes(p.get("duration_minutes")),
                          "description": _text(p.get("description")),
                          "standards": _codes(p.get("standards_addressed"))})
        made = [m for m in current if _day_key(m.get("day")) == key]
        if made:
            mats = []
            for item in made:
                kind = _text(item.get("template"))
                label = TEMPLATE_NAMES.get(kind, kind.replace("_", " ").capitalize() or "Material")
                title = _text(item.get("title")) or "untitled"
                labeled = (title.casefold().startswith(label.casefold() + ":")
                           or title.casefold().endswith(" — " + label.casefold())
                           or title.casefold() == label.casefold())
                mats.append(title if labeled else f"{label}: {title}")
        else:
            mats = [TEMPLATE_NAMES.get(str(wo.get("output_template_id") or ""), "Material") + " (not made yet)"
                    for wo in d.get("work_orders") or [] if isinstance(wo, dict)]
        online = []
        for line in practice:
            if _day_key(line.get("day")) != key or not _text(line.get("what")):
                continue
            site = _text(line.get("site_name") or line.get("site")) or "Practice"
            ref = f" ({_text(line.get('ref'))})" if line.get("ref") else ""
            online.append(f"{site}: {_text(line.get('what'))}{ref}")
        pacing = d.get("pacing_lesson") if isinstance(d.get("pacing_lesson"), dict) else {}
        days.append({
            "key": key,
            "day": DAY_NAMES.get(key, _text(d.get("day")) or "Day"),
            "date": when.isoformat() if when else "",
            "date_label": f"{when:%b} {when.day}" if when else "",
            "title": _text(d.get("title")) or "Lesson",
            "topic": _text(d.get("topic")),
            "pacing": _text(pacing.get("title")),
            "objectives": [t for t in (_text(o) for o in d.get("learning_objectives") or []) if t],
            "standards": _codes(d.get("standards")),
            "minutes": sum(s["minutes"] or 0 for s in steps) or None,
            "steps": steps,
            "materials": mats,
            "practice": online,
        })

    week_codes: list[str] = []
    for day in days:
        for code in day["standards"] + [c for s in day["steps"] for c in s["standards"]]:
            if code not in week_codes:
                week_codes.append(code)
    label = f"Week of {long_date(week_start)}" if week_start else "This week"
    # Pin the Doc's presentation in its Drive fingerprint, excluding image
    # bytes, prompts, teacher notes and the rest of the unpublished plan.
    block = pdata.get("figures")
    diagrams = []
    if isinstance(block, dict) and block.get("source") == "library":
        diagrams = [{key: item.get(key) for key in ("diagram", "letter", "days", "key", "display")}
                    if isinstance(item, dict) else {} for item in block.get("items") or []]
    return {
        "plan_id": str(plan.get("plan_id") or ""),
        "class_id": str(plan.get("class_id") or (class_row or {}).get("class_id") or "") or None,
        "class_name": class_name,
        "week_start": week_start.isoformat() if week_start else "",
        "label": label,
        "title": f"{class_name} · {label}",
        "rationale": _text(pdata.get("rationale")),
        "days": days,
        **({"shared_diagrams": diagrams} if diagrams else {}),
        "standards": [{"code": c, "description": _text(descriptions.get(c))} for c in week_codes],
    }


def fingerprint(view: dict) -> str:
    """Same plan, same files: a save that would hold the same thing reopens the earlier file."""
    return hashlib.sha256(json.dumps(view, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def file_name(view: dict, what: str) -> str:
    """'5th Math - Week of Nov 30, 2026 - lesson plans', with no characters a file system refuses."""
    start = _date(view.get("week_start"))
    when = f"Week of {start:%b} {start.day}, {start.year}" if start else "This week"
    name = f"{view.get('class_name') or 'Class'} - {when} - {what}"
    return re.sub(r'[\\/:*?"<>|]+', " ", name).strip()


def load_week(plan_id: str, teacher_id: str, conn=None) -> dict:
    """The view for one of this teacher's plans, or WeekNotFound."""
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.standards_match import lookup_standard_descriptions

    own = conn is None
    conn = conn or get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cur.execute("SELECT plan_id, class_id, teacher_id, week_start_date, plan_data FROM lesson_plans "
                        "WHERE plan_id = %s::uuid", (str(plan_id),))
            plan = cur.fetchone()
            if not plan or str(plan.get("teacher_id")) != str(teacher_id):
                raise WeekNotFound("Plan not found.")
            cls = None
            if plan.get("class_id"):
                cur.execute("SELECT class_id, name FROM classes WHERE class_id = %s::uuid AND teacher_id = %s::uuid",
                            (str(plan["class_id"]), str(teacher_id)))
                cls = cur.fetchone()
            pdata = plan.get("plan_data") if isinstance(plan.get("plan_data"), dict) else {}
            progress = pdata.get("generation_progress") if isinstance(pdata.get("generation_progress"), dict) else {}
            materials = [m for m in progress.get("assignments") or [] if isinstance(m, dict)]
            sources = {str(m.get("assignment_id")): m for m in progress.get("materials") or []
                       if isinstance(m, dict) and m.get("assignment_id")}
            for m in materials:
                extra = sources.get(str(m.get("assignment_id"))) or {}
                if m.get("source_assignment_id") is None and extra.get("source_assignment_id"):
                    m["source_assignment_id"] = extra["source_assignment_id"]
            view = week_view(dict(plan), dict(cls) if cls else None, materials)
            codes = [s["code"] for s in view["standards"]]
            if codes:
                # A saved focus preserves the teacher's chosen wording, even after
                # another edition is loaded or the course selection changes.
                focus = pdata.get("focus") or {}
                descriptions = {s["code"]: s["description"] for s in focus.get("course_standards", focus.get("standards", []))
                                if isinstance(s, dict) and s.get("code") and s.get("description")}
                missing = [code for code in codes if code not in descriptions]
                if missing:
                    descriptions.update(lookup_standard_descriptions(
                        cur, missing, teacher_id=teacher_id, class_id=view["class_id"],
                    ))
                for item in view["standards"]:
                    item["description"] = _text(descriptions.get(item["code"]))
            return view
        finally:
            cur.close()
    finally:
        if own:
            conn.close()


# ---------------------------------------------------------------------------
# The spreadsheet
# ---------------------------------------------------------------------------
def week_xlsx(view: dict) -> bytes:
    """Three sheets: the week (one row a day), each lesson's steps, the standards."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    from src.lms_agents.tools.office_sheets import _header, _save, _sheet_title, _text as text_cell

    wrap = Alignment(wrap_text=True, vertical="top")
    wb = Workbook()
    wb.properties.title = view["title"]
    wb.properties.creator = "Lulia Lesson Lab"

    week = wb.active
    week.title = _sheet_title(view["label"], "Week")
    head = ["Day", "Date", "Lesson", "Topic", "I can", "Standards", "Minutes", "Lesson steps", "Materials",
            "Practice online"]
    _header(week, head)
    for r, day in enumerate(view["days"], 2):
        steps = "\n".join(f"{s['phase']}" + (f" ({s['minutes']} min)" if s["minutes"] else "") +
                          (f": {s['description']}" if s["description"] else "") for s in day["steps"])
        values = [day["day"], None, day["title"], day["topic"] or day["pacing"], "\n".join(day["objectives"]),
                  ", ".join(day["standards"]), None, steps, "\n".join(day["materials"]), "\n".join(day["practice"])]
        for c, value in enumerate(values, 1):
            if value is not None:
                text_cell(week, r, c, value)
            week.cell(row=r, column=c).alignment = wrap
        when = _date(day["date"])
        if when:
            week.cell(row=r, column=2, value=when).number_format = "ddd mmm d"
        if day["minutes"]:
            week.cell(row=r, column=7, value=day["minutes"])
    for col, width in zip("ABCDEFGHIJ", (11, 11, 28, 24, 34, 18, 9, 60, 34, 30)):
        week.column_dimensions[col].width = width
    if not view["days"]:
        text_cell(week, 2, 3, "This week has no lessons yet.")
        week.cell(row=2, column=3).font = Font(italic=True)

    steps_ws = wb.create_sheet("Lesson steps")
    _header(steps_ws, ["Day", "Step", "Minutes", "What students do", "Standards"])
    row = 2
    for day in view["days"]:
        for step in day["steps"]:
            text_cell(steps_ws, row, 1, f"{day['day']} {day['date_label']}".strip())
            text_cell(steps_ws, row, 2, step["phase"])
            if step["minutes"]:
                steps_ws.cell(row=row, column=3, value=step["minutes"])
            text_cell(steps_ws, row, 4, step["description"])
            text_cell(steps_ws, row, 5, ", ".join(step["standards"]))
            for c in range(1, 6):
                steps_ws.cell(row=row, column=c).alignment = wrap
            row += 1
    for col, width in zip("ABCDE", (16, 22, 9, 70, 20)):
        steps_ws.column_dimensions[col].width = width

    codes_ws = wb.create_sheet("Standards")
    _header(codes_ws, ["Standard", "What it says"])
    for r, item in enumerate(view["standards"], 2):
        text_cell(codes_ws, r, 1, item["code"])
        text_cell(codes_ws, r, 2, item["description"])
        codes_ws.cell(row=r, column=2).alignment = wrap
    codes_ws.column_dimensions["A"].width = 20
    codes_ws.column_dimensions["B"].width = 90
    return _save(wb)


# ---------------------------------------------------------------------------
# The lesson plans
# ---------------------------------------------------------------------------
def _append_diagrams(doc, view):
    """The teacher's board copies, in their chosen display. Student papers still print in ink."""
    import base64

    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches

    from src.lms_agents.tools import week_diagrams, week_figures

    items = view["shared_diagrams"]
    unavailable = "A shared drawing is unavailable. Review the diagrams in Week Plan before exporting."
    if len(items) > week_figures.MAX_PER_DAY:
        raise DiagramUnavailable(unavailable)
    start = doc.add_heading("Shared science diagrams", level=2)
    start.paragraph_format.page_break_before = True
    if len(items) > 1:
        doc.add_paragraph(week_figures.NOT_SAME_SCALE)
    for letter, item in zip(week_figures.LETTERS, items):
        days = item.get("days")
        if (item.get("letter") != letter or not isinstance(item.get("diagram"), str)
                or not isinstance(days, list) or not days
                or days != [day["key"] for day in view["days"] if day["key"] in days and day["key"] in DAY_NAMES]
                or not (uri := week_diagrams.uri(item))):
            raise DiagramUnavailable(unavailable)
        art = week_diagrams._art(item["diagram"])
        title = f"Figure {letter} · {art['title'].capitalize()}"
        doc.add_heading(f"{title}   /   {', '.join(DAY_NAMES[d] for d in days)}", level=3)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # Bound both dimensions while preserving the native aspect ratio. The
        # complete pair of diagrams fits on a single Letter page.
        max_height = 2.7 if len(items) > 1 else 6.0
        width = Inches(min(5.8, max_height * art["width"] / art["height"]))
        raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
        image = p.add_run().add_picture(io.BytesIO(raw), width=width)
        image._inline.docPr.set("descr", f"{title}. Unlabeled drawing showing {', '.join(art['parts'])}.")


def week_docx(view: dict) -> bytes:
    """The week's lesson plans as a Word file (Google Docs converts the same file)."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.shared import Inches, Pt

    from src.lms_agents.tools.assignment_docx import _rgb, _run, _shade

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.left_margin = section.right_margin = Inches(0.8)
    section.top_margin = section.bottom_margin = Inches(0.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(11)
    normal.font.color.rgb = _rgb(INK)
    normal.paragraph_format.space_after = Pt(3)
    for name, size in (("Heading 1", 20), ("Heading 2", 15), ("Heading 3", 12)):
        style = doc.styles[name]
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.color.rgb = _rgb(TEAL if name != "Heading 1" else INK)
    doc.core_properties.title = f"{view['title']} - lesson plans"
    doc.core_properties.author = "Lulia Lesson Lab"

    _run(doc.add_paragraph(), "LULIA LESSON LAB · LESSON PLANS", size=9, bold=True, color=TEAL)
    doc.add_heading(view["label"], level=1)
    _run(doc.add_paragraph(), view["class_name"], size=12, color=GREY)
    if view["rationale"]:
        _run(doc.add_paragraph(), view["rationale"], italic=True)

    def table(head: list[str], rows: list[list[str]], widths: list[float]):
        if "Standards" in head:
            column = head.index("Standards")
            if not any(values[column] for values in rows):
                # Give that space back to the lesson description. Never drop a specified code.
                head.pop(column)
                widths[column-1] += widths.pop(column)
                for values in rows:
                    values.pop(column)
        grid = doc.add_table(rows=1, cols=len(head))
        grid.style = "Table Grid"
        grid.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for i, width in enumerate(widths):
            grid.columns[i].width = Inches(width)
        for i, label in enumerate(head):
            cell = grid.rows[0].cells[i]
            cell.text = ""
            _run(cell.paragraphs[0], label, size=10, bold=True, color="FFFFFF")
            _shade(cell, TEAL)
        for values in rows:
            cells = grid.add_row().cells
            for i, value in enumerate(values):
                cells[i].text = ""
                _run(cells[i].paragraphs[0], value, size=10)
        for row in grid.rows:
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for i, width in enumerate(widths):
                row.cells[i].width = Inches(width)
        return grid

    if view["days"]:
        doc.add_heading("The week at a glance", level=2)
        table(["Day", "Lesson", "Standards", "Minutes"],
              [[f"{d['day']} {d['date_label']}".strip(), d["title"], ", ".join(d["standards"]),
                str(d["minutes"] or "")] for d in view["days"]],
              [1.3, 3.2, 1.7, 0.7])
    else:
        _run(doc.add_paragraph(), "This week has no lessons yet.", italic=True, color=GREY)

    for day in view["days"]:
        heading = f"{day['day']}" + (f", {long_date(_date(day['date']))}" if day["date"] else "")
        start = doc.add_heading(heading, level=2)
        if len(view["days"]) > 1:
            start.paragraph_format.page_break_before = True
        _run(doc.add_paragraph(), day["title"], size=13, bold=True)
        about = day["topic"] or day["pacing"]
        if about and about != day["title"]:
            _run(doc.add_paragraph(), about, color=GREY)
        if day["objectives"]:
            doc.add_heading("Learning objectives", level=3)
            for line in day["objectives"]:
                doc.add_paragraph(line, style="List Bullet")
        if day["standards"]:
            p = doc.add_paragraph()
            _run(p, "Standards: ", bold=True)
            _run(p, ", ".join(day["standards"]))
        if day["steps"]:
            doc.add_heading("Lesson", level=3)
            table(["Step", "Minutes", "What students do", "Standards"],
                  [[s["phase"], str(s["minutes"] or ""), s["description"], ", ".join(s["standards"])]
                   for s in day["steps"]],
                  [1.3, 0.7, 3.6, 1.3])
        if day["materials"]:
            doc.add_heading("Materials", level=3)
            for line in day["materials"]:
                doc.add_paragraph(line, style="List Bullet")
        if day["practice"]:
            doc.add_heading("Practice online", level=3)
            for line in day["practice"]:
                doc.add_paragraph(line, style="List Bullet")

    if view["standards"]:
        doc.add_heading("Standards this week", level=2)
        for item in view["standards"]:
            p = doc.add_paragraph()
            _run(p, item["code"], bold=True)
            if item["description"]:
                _run(p, f": {item['description']}")
    if view.get("shared_diagrams"):
        _append_diagrams(doc, view)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
