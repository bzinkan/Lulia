"""Word and Excel planning files from Drive, read by code (Phase 122). No model, no network.

Drive exports a Google Doc as markdown and a Google Sheet's first tab as CSV, but it
cannot export a Word or Excel file a teacher uploaded: Lulia downloads the file and
reads it here. ``word_markdown`` gives a .docx the text a Doc gives (headings,
paragraphs, lists and tables) and ``excel_csv`` gives a .xlsx the CSV a Sheet gives,
so one set of readers (pacing, unit guide, month grid, school calendar, lesson
passages) follows either.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime, time

from src.lms_agents.tools.calendar_grid import WEEKDAY

# Both formats are zip files. A small download can unpack to something enormous, so
# the unpacked size is checked before anything is parsed.
MAX_UNPACKED_BYTES = 60_000_000
MAX_SHEET_ROWS = 5_000
MAX_SHEET_COLUMNS = 100


class OfficeFileError(ValueError):
    """A file that cannot be read, with a plain reason for the teacher."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _check_package(body: bytes, code: str, message: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as package:
            size = sum(entry.file_size for entry in package.infolist())
    except Exception:   # a password-protected or old .doc/.xls file is not a zip, and a damaged one fails its own way
        raise OfficeFileError(code, message) from None
    if size > MAX_UNPACKED_BYTES:
        raise OfficeFileError("too_large", "This file is too large to read.")


# ---------------------------------------------------------------- Word

_WORD_UNREADABLE = "Choose a Word file (.docx) that opens without a password."
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_WRAPPERS = {_W + name for name in ("sdt", "sdtContent", "customXml", "ins", "moveTo", "smartTag")}
# Not words on the page: formatting, deleted or moved-away text, pictures and text boxes.
_SILENT = {_W + name for name in ("pPr", "rPr", "del", "moveFrom", "drawing", "pict", "object", "sdtPr")}
_SILENT.add(_MC + "AlternateContent")
_HEADING = re.compile(r"^heading (\d)$", re.I)


def _placeholder(sdt) -> bool:
    """A form field nobody filled in ("Click or tap here to enter text.")."""
    return sdt.find(f"{_W}sdtPr/{_W}showingPlcHdr") is not None


def _math(node) -> str:
    """An equation on one line: a fraction as 1/2, a power as 3^2."""
    if node.tag == _M + "t":
        return node.text or ""
    if node.tag == _M + "f":
        return "/".join(_math(part) for name in ("num", "den") if (part := node.find(_M + name)) is not None)
    if node.tag == _M + "sSup":
        return "^".join(_math(part) for name in ("e", "sup") if (part := node.find(_M + name)) is not None)
    return "".join(_math(child) for child in node)


def _words(node) -> str:
    parts = []
    for child in node:
        tag = child.tag
        if tag in _SILENT or (tag == _W + "sdt" and _placeholder(child)):
            continue
        if tag == _W + "t":
            parts.append(child.text or "")
        elif tag == _W + "tab":
            parts.append(" ")
        elif tag == _W + "noBreakHyphen":
            parts.append("-")
        elif tag in {_W + "br", _W + "cr"}:
            if child.get(_W + "type") in {None, "textWrapping"}:
                parts.append("\n")
        elif tag == _M + "oMath":
            parts.append(_math(child))
        else:
            parts.append(_words(child))
    return "".join(parts)


def _blocks(parent, *names):
    """The children with these tags, through the wrappers Word puts around them."""
    wanted = {_W + name for name in names}
    for child in parent:
        if child.tag in wanted:
            yield child
        elif child.tag in _WRAPPERS and not ("p" in names and child.tag == _W + "sdt" and _placeholder(child)):
            yield from _blocks(child, *names)


def _unfilled(cell) -> bool:
    """A table cell that is itself an unfilled form field: it keeps its column, empty."""
    parent = cell.getparent()
    return parent.tag == _W + "sdtContent" and _placeholder(parent.getparent())


class _Word:
    def __init__(self, document):
        self.document = document
        self.styles: dict[str | None, tuple[str, str]] = {}

    def style(self, paragraph) -> tuple[str, int]:
        """(kind, heading level): heading, list, contents or text."""
        properties = paragraph.find(_W + "pPr")
        style_id = outline = None
        numbered = False
        if properties is not None:
            style = properties.find(_W + "pStyle")
            style_id = style.get(_W + "val") if style is not None else None
            level = properties.find(_W + "outlineLvl")
            outline = level.get(_W + "val") if level is not None else None
            number = properties.find(f"{_W}numPr/{_W}numId")
            numbered = number is not None and number.get(_W + "val") != "0"
        if style_id not in self.styles:
            self.styles[style_id] = self._style(style_id)
        kind, level = self.styles[style_id]
        if kind == "text" and outline is not None and outline.isdigit() and int(outline) < 9:
            return "heading", int(outline) + 1
        return ("list", 0) if kind == "text" and numbered else (kind, level)

    def _style(self, style_id: str | None) -> tuple[str, int]:
        from docx.enum.style import WD_STYLE_TYPE
        style, seen = self.document.styles.get_by_id(style_id, WD_STYLE_TYPE.PARAGRAPH), set()
        while style is not None and style.style_id not in seen:   # a custom style may be based on a heading
            seen.add(style.style_id)
            name = (style.name or "").lower()
            if match := _HEADING.match(name):
                return "heading", max(1, int(match.group(1)))
            if name == "title":
                return "heading", 1
            if name.startswith("toc"):
                return "contents", 0
            if name.startswith("list"):
                return "list", 0
            style = style.base_style
        return "text", 0

    def paragraph(self, element) -> str:
        kind, level = self.style(element)
        lines = [" ".join(line.split()) for line in _words(element).split("\n")]
        lines = [line for line in lines if line]
        if not lines or kind == "contents":   # a table of contents would repeat every heading
            return ""
        if kind == "heading":
            return f"{'#' * min(level, 6)} {' '.join(lines)}"
        if kind == "list":
            return f"* {' '.join(lines)}"
        # A line that only happens to start like a heading or a table row ("# of days") is text.
        return "\n".join(re.sub(r"^([#|])", r"\\\1", line) for line in lines)

    def table(self, element) -> list[str]:
        """A table as the lines above it (a title row across the whole table, such as a
        month's name) and its rows, each with the same number of cells."""
        rows = []
        for row in _blocks(element, "tr"):
            properties = row.find(_W + "trPr")
            if properties is not None and properties.find(_W + "del") is not None:
                continue
            before = properties.find(_W + "gridBefore") if properties is not None else None
            cells = [("", int(before.get(_W + "val") or 0))] if before is not None else []
            for cell in _blocks(row, "tc"):
                merge, span = cell.find(f"{_W}tcPr/{_W}vMerge"), cell.find(f"{_W}tcPr/{_W}gridSpan")
                continued = merge is not None and merge.get(_W + "val") != "restart"
                text = "" if continued or _unfilled(cell) else self.cell(cell)
                cells.append((text, int(span.get(_W + "val") or 1) if span is not None else 1))
            rows.append((cells, row))
        out = []
        while rows and len(rows[0][0]) <= 1:
            cell = next(iter(_blocks(rows.pop(0)[1], "tc")), None)
            out += self.lines(cell) if cell is not None else []
        if not rows:
            return out
        # On a month grid a box merged across days ("Winter Break") means each of its days.
        # Anywhere else a merged cell is its first cell, as it is in a spreadsheet.
        month_grid = sum(bool(WEEKDAY.match(text)) for text, _ in rows[0][0]) >= 5
        grid = [[text if index == 0 or month_grid else "" for text, span in cells for index in range(span)]
                for cells, _ in rows]
        width = max(len(row) for row in grid)
        lines = []
        for number, row in enumerate(grid):
            # The reader counts the header's bars to know the width, so the header keeps none of its own.
            row = [text.replace("|", "/" if number == 0 else "\\|") for text in row] + [""] * (width - len(row))
            lines.append(f"| {' | '.join(row)} |")
            if number == 0:
                lines.append(f"| {' | '.join(['-----'] * width)} |")
        return [*out, "\n".join(lines)]

    def cell(self, element) -> str:
        parts = []
        for block in _blocks(element, "p", "tbl"):
            if block.tag == _W + "p":
                parts.append(" ".join(_words(block).split()))
            else:
                parts += [self.cell(inner) for row in _blocks(block, "tr") for inner in _blocks(row, "tc")]
        return " ".join(part for part in parts if part)

    def lines(self, parent) -> list[str]:
        out = []
        for block in _blocks(parent, "p", "tbl"):
            if block.tag == _W + "p":
                out += [text] if (text := self.paragraph(block)) else []
                continue
            table = self.table(block)
            # Two tables with nothing between them stay two tables.
            if table and out and out[-1].startswith("| ") and table[0].startswith("| "):
                out.append("<!-- -->")
            out += table
        return out


def word_markdown(body: bytes) -> str:
    """A .docx as the markdown Drive gives for a Google Doc."""
    from docx import Document

    _check_package(body, "unreadable_word", _WORD_UNREADABLE)
    try:
        document = Document(io.BytesIO(body))
        text = "\n\n".join(_Word(document).lines(document.element.body))
    except Exception:
        raise OfficeFileError("unreadable_word", _WORD_UNREADABLE) from None
    if not text.strip():
        raise OfficeFileError("unreadable_word", "Choose a Word file with text in it.")
    return text


_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_V = "{urn:schemas-microsoft-com:vml}"


def word_markdown_with_pictures(body: bytes, keep=None, limit: int = 30) -> tuple[str, list[bytes]]:
    """A .docx as ``word_markdown`` gives it, with ``[picture N]`` where each picture sits in the
    text, and the pictures' own bytes in that order (Phase 162). ``keep`` says which pictures count
    (a Word file can hold drawings no browser shows); the others leave no mark."""
    from docx import Document

    _check_package(body, "unreadable_word", _WORD_UNREADABLE)
    pictures: list[bytes] = []
    try:
        document = Document(io.BytesIO(body))
        root = document.element.body
        for node in list(root.iter(_W + "drawing", _W + "pict")):
            if len(pictures) >= limit:
                break
            if any(up.tag in _SILENT for up in node.iterancestors()):     # deleted text, or a shape's second copy
                continue
            blip = next(iter(node.iter(_A + "blip")), None)
            rel = blip.get(_R + "embed") if blip is not None else None
            if rel is None:
                data = next(iter(node.iter(_V + "imagedata")), None)
                rel = data.get(_R + "id") if data is not None else None
            part = document.part.related_parts.get(rel) if rel else None
            blob = getattr(part, "blob", None)
            if not blob or (keep is not None and not keep(blob)):
                continue
            pictures.append(blob)
            marker = node.makeelement(_W + "t", {})
            marker.text = f" [picture {len(pictures)}] "
            node.getparent().replace(node, marker)
        text = "\n\n".join(_Word(document).lines(root))
    except OfficeFileError:
        raise
    except Exception:
        raise OfficeFileError("unreadable_word", _WORD_UNREADABLE) from None
    if not text.strip():
        raise OfficeFileError("unreadable_word", "Choose a Word file with text in it.")
    return text, pictures


# ---------------------------------------------------------------- Excel

_EXCEL_UNREADABLE = "Choose an Excel file (.xlsx) that opens without a password."
_FORMAT_NOISE = re.compile(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.')
_FIXED_DECIMALS = re.compile(r"^#?,?#*0\.(0+)$")


def _date_text(value: date, number_format: str) -> str:
    """A date as the sheet shows it. Excel stores a year behind every date, even one
    typed as 8/24 or shown as a month name, so a year the sheet does not show is left
    out and the pacing reader works out the school year."""
    shown = _FORMAT_NOISE.sub("", number_format or "").split(";")[0].lower()
    has_year, has_month, has_day = "y" in shown, "m" in shown, bool(re.search(r"(?<!d)d{1,2}(?!d)", shown))
    if "h" in shown and not has_year and not has_day:   # a time of day, where "m" is minutes
        return value.strftime("%H:%M")
    if has_month and not has_day:
        return value.strftime("%B %Y") if has_year else value.strftime("%B")
    if has_month and has_day and not has_year:
        return f"{value.month}/{value.day}"
    if "ddd" in shown and not has_month and not has_year:
        return value.strftime("%A")
    return date(value.year, value.month, value.day).isoformat()


def _cell_text(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, date):   # a datetime too
        return _date_text(value, cell.number_format)
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
            value = int(value)
        if match := _FIXED_DECIMALS.match(cell.number_format or ""):   # "5.10" is stored as 5.1
            return f"{value:.{len(match.group(1))}f}"
        return str(value) if isinstance(value, int) else f"{value:.12g}"
    text = str(value).strip()
    return "" if cell.data_type == "e" else text   # a formula error such as #REF!


def excel_csv(body: bytes) -> str:
    """The first sheet of a .xlsx that is not hidden, as the CSV Drive gives for a
    Google Sheet's first tab. A formula gives the value Excel last saved for it."""
    from openpyxl import load_workbook

    _check_package(body, "unreadable_excel", _EXCEL_UNREADABLE)
    try:
        book = load_workbook(io.BytesIO(body), read_only=True, data_only=True, keep_links=False)
        try:
            sheets = [sheet for sheet in book.worksheets if sheet.sheet_state == "visible"] or book.worksheets
            sheet = sheets[0]
            sheet.reset_dimensions()   # some programs save the wrong size, and rows past it would be lost
            rows = []
            for row in sheet.iter_rows(max_row=MAX_SHEET_ROWS, max_col=MAX_SHEET_COLUMNS):
                cells = [_cell_text(cell) for cell in row]
                while cells and not cells[-1]:
                    cells.pop()
                rows.append(cells)
        finally:
            book.close()
    except Exception:
        raise OfficeFileError("unreadable_excel", _EXCEL_UNREADABLE) from None
    while rows and not rows[-1]:
        rows.pop()
    if not rows:
        raise OfficeFileError("unreadable_excel", "Choose an Excel file with something on its first sheet.")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    width = max(len(row) for row in rows)
    writer.writerows(row + [""] * (width - len(row)) for row in rows)
    return out.getvalue()
