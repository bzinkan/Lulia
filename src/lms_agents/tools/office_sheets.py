"""Excel files for a class: its gradebook and its class list.

Built with openpyxl from rows the app already has (``class_folder.gradebook_table``,
``sheet_codes.roster``); no model, no network. Numbers stay numbers, so a teacher
can sort and total them. Every text cell is stored as text, never as a formula,
because a student's name can start like one ("=", "+", "-", "@").
"""
from __future__ import annotations

import io

TEAL, PAPER = "2F6F78", "F4EEE4"


def _text(ws, row: int, col: int, value) -> None:
    cell = ws.cell(row=row, column=col)
    cell.value = "" if value is None else str(value)
    cell.data_type = "s"          # a name like "=SUM(A1)" stays a name


def _header(ws, labels: list[str]) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill
    for col, label in enumerate(labels, 1):
        _text(ws, 1, col, label)
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=TEAL)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = "C2" if len(labels) > 2 else "A2"


def _save(wb) -> bytes:
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _sheet_title(name: str, fallback: str) -> str:
    """Excel allows 31 characters and no []:*?/\\ in a sheet name."""
    cleaned = "".join(ch for ch in (name or "") if ch not in '[]:*?/\\').strip()[:31]
    return cleaned or fallback


def gradebook_xlsx(class_name: str, head: list[str], rows: list[list]) -> bytes:
    """One row per student, one column per sheet, then totals and a percent."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = _sheet_title(class_name, "Gradebook")
    _header(ws, head)
    for r, row in enumerate(rows, 2):
        for c, value in enumerate(row, 1):
            if c == 2:
                _text(ws, r, c, value)
            elif value is not None:
                ws.cell(row=r, column=c, value=value)
        if row and row[-1] is not None:
            ws.cell(row=r, column=len(row)).number_format = "0.0"
    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 24
    for c in range(3, len(head) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 16
    if not rows:
        _text(ws, 2, 2, "No approved grades yet.")
        ws.cell(row=2, column=2).font = Font(italic=True)
    return _save(wb)


def class_list_xlsx(class_name: str, roster: list[dict]) -> bytes:
    """Class numbers and names, in class-number order."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = _sheet_title(class_name, "Class list")
    _header(ws, ["Class number", "Student"])
    students = sorted(roster, key=lambda s: (s.get("class_number") is None, s.get("class_number") or 0))
    for r, student in enumerate(students, 2):
        number = student.get("class_number")
        if number is not None and number >= 0:
            ws.cell(row=r, column=1, value=number)
        _text(ws, r, 2, (student.get("display_name") or "").strip())
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 30
    return _save(wb)
