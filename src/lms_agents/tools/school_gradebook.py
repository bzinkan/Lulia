"""Grades from Lulia's gradebook into the school's own gradebook, with no browser extension (Phase 101).

A teacher who grades in Lulia still owes the school its grades, in PowerSchool, Skyward, Infinite Campus or
whatever the school runs. Official grade sync belongs to the district; this is the teacher's own route:

* Once a class, the teacher pastes the school gradebook's student list (names, and the school's student
  numbers where the list shows them). Code pairs each line with a student on Lulia's class list, by name and
  with no model, and the teacher confirms the pairs. The school's order is kept, gaps and all.
* For each column, Lulia gives the scores back in the school's shape: a file for a gradebook that imports
  scores (joined on the school's student number), or the column in the school's own order to paste or type.
* Every send is recorded, so the next one can say which scores have changed since.

Only approved and typed scores leave (decision 40 and 52): a draft, a blank and a student Lulia could not pair
go out empty and are named in the preview. Nothing here reaches a model.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

COUNTING = ("approved", "typed")
MAX_ROWS = 80                      # a class list longer than this is not one class
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
# Words that head a column of a pasted list, never a student.
HEADER_WORDS = {"student", "students", "name", "names", "last", "first", "middle", "id", "number", "no", "student id",
                "student number", "grade", "gender", "homeroom", "section", "period", "points", "score", "total", "#",
                "lastname", "firstname", "perm", "local", "state", "sis", "email", "lunch", "seq"}
# A line under the students that sums them up.
SUMMARY = re.compile(r"^(?:class |section |grand )?(?:average|avg|mean|median|total|totals|summary|count|high|low)\b")
_ID = re.compile(r"^(?:[A-Za-z]{0,3}-?)?\d{3,12}$")
_ID_INSIDE = re.compile(r"(?<![\w.])(?:\(|#|id[:\s]*)?([A-Za-z]{0,2}\d{4,12})\)?(?![\w.])", re.I)


def fold(text: str) -> str:
    """Lower case, no accents, no punctuation: how two spellings of one name are compared."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.replace("’", "").replace("'", "")).split())


def name_words(name: str) -> list[str]:
    return [w for w in fold(name).split() if w not in SUFFIXES and not w.isdigit()]


def first_last(name: str) -> tuple[str, str]:
    """("jordan", "reed") from "Reed, Jordan" or "Jordan Reed" (a middle name is dropped)."""
    raw = " ".join(str(name or "").split())
    if "," in raw:
        last, _, first = raw.partition(",")
        lw, fw = name_words(last), name_words(first)
        return (fw[0] if fw else ""), (lw[-1] if lw else "")
    words = name_words(raw)
    if not words:
        return "", ""
    return words[0], (words[-1] if len(words) > 1 else "")


# ---------------------------------------------------------------------------
# The school's list, as pasted
# ---------------------------------------------------------------------------
def _is_header(cells: list[str]) -> bool:
    words = [fold(c) for c in cells if c.strip()]
    return bool(words) and all(w in HEADER_WORDS or not re.search(r"[a-z]", w) or w.replace(" ", "") in HEADER_WORDS
                               for w in words) and any(w in HEADER_WORDS for w in words)


def _columns_from_header(cells: list[str]) -> dict:
    """Where a pasted table keeps the name parts and the student number, from its header row."""
    found = {}
    for index, cell in enumerate(cells):
        word = fold(cell).replace(" ", "")
        if word in ("lastname", "last", "surname", "familyname"):
            found["last"] = index
        elif word in ("firstname", "first", "givenname"):
            found["first"] = index
        elif word in ("student", "studentname", "name", "names", "students", "fullname"):
            found.setdefault("name", index)
        elif word in ("id", "studentid", "studentnumber", "number", "studentno", "localid", "permid", "perm", "sisid"):
            found.setdefault("id", index)
    return found


def parse_school_list(text: str) -> list[dict]:
    """The school gradebook's students in its own order: [{position, name, school_id}].

    Takes what a teacher copies from a gradebook page or a roster export: one student a line, cells split by tabs
    (a copied table) or commas, with or without a header row, "Last, First" or "First Last", the student number in
    its own cell or beside the name. Lines with no name (a heading, a total) are skipped.
    """
    lines = [line for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]
    rows: list[dict] = []
    layout: dict = {}
    for line in lines[: MAX_ROWS + 5]:
        if "\t" in line:
            cells = [c.strip() for c in line.split("\t")]
        elif line.count(",") >= 2 or (line.count(",") == 1 and _ID.match(line.split(",")[-1].strip() or "x")):
            cells = [c.strip() for c in line.split(",")]
        else:
            cells = [line.strip()]
        if not rows and _is_header(cells):
            layout = _columns_from_header(cells)
            continue
        if _is_header(cells):
            continue
        school_id, name = None, ""
        if layout:
            pick = lambda key: cells[layout[key]] if key in layout and layout[key] < len(cells) else ""   # noqa: E731
            if pick("id") and _ID.match(pick("id")):
                school_id = pick("id")
            if pick("last") or pick("first"):
                name = (pick("last") + ", " + pick("first")).strip(", ") if pick("last") else pick("first")
            elif pick("name"):
                name = pick("name")
        if not name:
            named = []
            for cell in cells:
                if not cell:
                    continue
                if _ID.match(cell):
                    school_id = school_id or cell
                    continue
                if re.search(r"[^\W\d_]", cell):
                    named.append(cell)
            # Two plain name cells side by side, as a table of Last and First copies.
            if len(named) >= 2 and all(len(name_words(n)) == 1 for n in named[:2]) and "," not in named[0]:
                name = named[0] + ", " + named[1]
            elif named:
                name = named[0]
        if not school_id:
            inside = _ID_INSIDE.search(name)
            if inside and re.search(r"\d", inside.group(1)):
                school_id = inside.group(1)
                name = (name[: inside.start()] + name[inside.end():])
        name = " ".join(re.sub(r"[()#]", " ", name).split()).strip(" ,-")
        if not re.search(r"[^\W\d_]", name) or SUMMARY.match(fold(name)):
            continue
        rows.append({"position": len(rows) + 1, "name": name[:120], "school_id": (school_id or None) and school_id[:32]})
        if len(rows) >= MAX_ROWS:
            break
    return rows


# ---------------------------------------------------------------------------
# Pairing the school's list with Lulia's class list
# ---------------------------------------------------------------------------
def _key(name: str) -> str:
    return " ".join(sorted(name_words(name)))


def pair(school_rows: list[dict], roster: list[dict]) -> list[dict]:
    """Each school row with the Lulia student it is, where code can tell: ``how`` is "same" (the same words in any
    order), "close" (same first and last name with a middle name or initial between) or None. A pairing is never
    guessed: two candidates, or none, leave the row for the teacher."""
    named = [s for s in roster if (s.get("display_name") or "").strip()]
    by_key: dict[str, list[dict]] = {}
    for s in named:
        by_key.setdefault(_key(s["display_name"]), []).append(s)
    taken: set[str] = set()
    out = [dict(row, student_id=None, how=None) for row in school_rows]
    # The same name, written in either order.
    keys = [_key(r["name"]) for r in school_rows]
    for row, key in zip(out, keys):
        hits = by_key.get(key, [])
        if key and len(hits) == 1 and keys.count(key) == 1:
            row["student_id"], row["how"] = hits[0]["student_id"], "same"
            taken.add(hits[0]["student_id"])
    # The same first and last name, with a middle name or an initial on one side.
    for row in out:
        if row["student_id"]:
            continue
        first, last = first_last(row["name"])
        if not first:
            continue
        hits = []
        for s in named:
            if s["student_id"] in taken:
                continue
            f2, l2 = first_last(s["display_name"])
            if f2 != first:
                continue
            if last and l2 and (l2 == last or (len(l2) == 1 and last.startswith(l2)) or (len(last) == 1 and l2.startswith(last))):
                hits.append(s)
        if len(hits) == 1:
            # Another line of the school's list, or another Lulia student, with the same first name and initial
            # could be the same person: "Maya F." beside a "Maya Fields". Then the teacher decides.
            others = [r for r in out if r is not row and not r["student_id"] and first_last(r["name"])[0] == first
                      and first_last(r["name"])[1][:1] == last[:1]]
            twins = [s for s in named if s is not hits[0] and first_last(s["display_name"])[0] == first
                     and first_last(s["display_name"])[1][:1] == last[:1]]
            if not others and not twins:
                row["student_id"], row["how"] = hits[0]["student_id"], "close"
                taken.add(hits[0]["student_id"])
    return out


def lulia_links(roster: list[dict]) -> list[dict]:
    """Lulia's own class list standing in for the school's: each student as their own line, in last-name order, the
    way most gradebooks list a class. ``roster`` rows carry ``student_id`` and ``name``."""
    ordered = sorted(roster, key=lambda s: (first_last(s["name"])[1] or first_last(s["name"])[0], first_last(s["name"])[0],
                                            s.get("class_number") or 0))
    return [{"position": i, "name": s["name"], "school_id": None, "student_id": s["student_id"]}
            for i, s in enumerate(ordered, start=1)]


def clean_pairs(rows: list[dict], roster_ids: set[str]) -> list[dict]:
    """What the teacher saved, checked: each Lulia student at most once, only students of this class, and the
    school's order kept as given."""
    seen: set[str] = set()
    out = []
    for position, row in enumerate(rows[:MAX_ROWS], start=1):
        name = " ".join(str(row.get("name") or "").split())[:120]
        if not name:
            continue
        sid = row.get("student_id") or None
        if sid and (sid not in roster_ids or sid in seen):
            sid = None
        if sid:
            seen.add(sid)
        school_id = str(row.get("school_id") or "").strip()[:32] or None
        if school_id and not _ID.match(school_id):
            school_id = None
        out.append({"position": position, "name": name, "school_id": school_id, "student_id": sid})
    return out


# ---------------------------------------------------------------------------
# One column, in the school's order
# ---------------------------------------------------------------------------
def points_text(value) -> str:
    if value is None:
        return ""
    value = round(float(value), 2)
    return str(int(value)) if value == int(value) else f"{value:g}"


def column_rows(data: dict, column_key: str, links: list[dict]) -> list[dict]:
    """The column as the school's gradebook lists it: one row per line of the school's list, in its order, with the
    score Lulia may send and, where it sends none, why."""
    students = {s["student_id"]: s for s in data.get("students", [])}
    out = []
    for link in sorted(links, key=lambda r: r["position"]):
        student = students.get(link.get("student_id")) if link.get("student_id") else None
        cell = (student or {}).get("cells", {}).get(column_key) or {}
        state = cell.get("state")
        value, note = "", ""
        if not link.get("student_id"):
            note = "Not paired with a Lulia student"
        elif student is None:
            note = "No longer on Lulia's class list"
        elif state in COUNTING:
            value = points_text(cell.get("earned"))
        elif state == "excused":
            note = "Excused"
        elif state == "missing":
            classroom = any(c.get("key") == column_key and c.get("classroom") for c in data.get("columns", []))
            note = ("Marked missing" if cell.get("auto") is False
                    else "Not turned in on Classroom" if classroom else "No paper scanned")
        elif state == "turned_in":
            note = "Turned in, not graded yet"
        elif state == "slides_ready":
            note = "Answers found in Slides, not turned in"
        elif state in ("draft", "ready", "needs_you"):
            note = "Waiting for your approval"
        else:
            note = "No score"
        out.append({"position": link["position"], "name": link["name"], "school_id": link.get("school_id"),
                    "student_id": link.get("student_id"), "value": value, "state": state or "", "note": note})
    return out


def copy_text(rows: list[dict]) -> str:
    """One line per student in the school's order, blank where Lulia sends nothing, so the lines stay level with
    the school's rows when pasted."""
    return "\n".join(r["value"] for r in rows)


def changed_since(rows: list[dict], last_sent: Optional[dict]) -> list[dict]:
    """Rows whose score differs from what the last send of this column carried, keyed by Lulia student."""
    if not last_sent:
        return []
    before = last_sent.get("scores") or {}
    return [r for r in rows if r.get("student_id") and r["value"] and before.get(r["student_id"], "") != r["value"]]


# ---------------------------------------------------------------------------
# The school's gradebooks, and how each takes scores
# ---------------------------------------------------------------------------
# What each import expects comes from the vendors' help pages and district guides read on 2026-11-28
# (research notes: gradebook_import_formats.md). Every import joins on the school's student number, never on a
# name. Where a layout is not published, the teacher's own exported file is filled in instead (fill_file).
SYSTEMS: dict[str, dict] = {
    "powerteacher_pro": {
        "label": "PowerSchool (PowerTeacher Pro)", "short": "PowerTeacher Pro", "file": "powerteacher",
        "own_file": "Export Score Template",
        "list_hint": "Copy the rows with names and student numbers from that file or from your class roster.",
        "tips": ["Open Grading > Assignment List and select the assignment. Give it the same points as in Lulia.",
                 "Open the gear menu and choose Import Scores, then pick the file from Lulia.",
                 "Set Format to CSV. Leave Include First Row unticked: the file has a header row.",
                 "Choose the Score column and Import. If scores are already there, choose to keep or overwrite them.",
                 "Check the scores, then press Save."],
    },
    "eschoolplus": {
        "label": "eSchoolPLUS (Teacher Access Center)", "short": "eSchoolPLUS", "file": "eschoolplus", "own_file": None,
        "list_hint": "In Teacher Access Center, open the class roster and copy the rows with names and student IDs.",
        "tips": ["Open Gradebook > Entry and click the assignment's mass update icon, then Import Scores From File.",
                 "Pick the file from Lulia. File Format: CSV. Student ID is column 1 and Score is column 2.",
                 "Tick File has Header Row. Tick Override Existing Scores only to replace scores already there.",
                 "Import, read the summary, then Save."],
    },
    "skyward_sms": {
        "label": "Skyward (SMS 2.0)", "short": "Skyward", "file": "skyward", "own_file": "Create File for Score Entry",
        "list_hint": "Copy the rows with names and IDs from that file or from your class roster.",
        "tips": ["Easiest: in Gradebook > Assignments > Advanced Export/Import Assignments, tick the assignment and "
                 "choose Create File for Score Entry, then drop that file into Lulia here.",
                 "Import the file Lulia gives back with Import Scores From File on the same page.",
                 "The other file is for Import Assignment Scores (Last Name, First Name, ID, Score). If that menu "
                 "item is missing, your Skyward administrator can turn it on."],
    },
    "skyward_qmlativ": {
        "label": "Skyward (Qmlativ)", "short": "Skyward", "file": "generic", "own_file": "an assignment export",
        "list_hint": "In Skyward Qmlativ, copy the class roster with student numbers (Skyward's Student Number, "
                     "not its Student ID).",
        "tips": ["Qmlativ imports scores through a template your district sets up, and an administrator has to "
                 "allow Assignment Import for teachers.",
                 "If your template takes Student Number and Score, use the file from Lulia. If it expects other "
                 "columns, export a file from Qmlativ and drop it into Lulia to fill it in."],
    },
    "aeries": {
        "label": "Aeries", "short": "Aeries", "file": "aeries", "own_file": None,
        "list_hint": "In the Aeries gradebook, turn on Display Student ID, then copy the rows with names and IDs.",
        "tips": ["Open Scores by Assignment for the assignment. Give it the same points as in Lulia.",
                 "Click Import Scores from File, pick the file from Lulia and tick Include Header?",
                 "Upload, and check Stu Id and # Correct (Score) are matched to their columns.",
                 "Import Scores. Aeries replaces any score already there."],
    },
    "infinite_campus": {
        "label": "Infinite Campus", "short": "Infinite Campus", "file": None, "own_file": None,
        "list_hint": "In the Grade Book, select the student names down the left side and copy them.",
        "tips": ["Infinite Campus has no score import for teachers, and a pasted column lands in one box.",
                 "Open the Grade Book, click the first student's score for the assignment, type it and press Enter "
                 "to go down to the next student. The list here is by last name, as the Grade Book lists students unless you sorted it.",
                 "If your school links Google Classroom to Infinite Campus, scores returned in Classroom sync over."],
    },
    "facts": {
        "label": "FACTS SIS (RenWeb)", "short": "FACTS", "file": None, "own_file": None,
        "list_hint": "In the FACTS gradebook, select the student names down the left side and copy them.",
        "tips": ["FACTS has no score import for teachers that we know of, and a pasted column lands in one box.",
                 "Type the scores in the order shown here: click a student's cell, type, and press Enter.",
                 "If your class is linked to Google Classroom, Load Google Grades brings in grades returned there."],
    },
    "gradelink": {
        "label": "Gradelink", "short": "Gradelink", "file": None, "own_file": None,
        "list_hint": "On the GradeSheet tab, select the student names and copy them.",
        "tips": ["Gradelink has no score import for teachers that we know of, and a pasted column lands in one box.",
                 "On the GradeSheet tab click the assignment's Grade button, type each score in the order shown here, "
                 "then Submit.",
                 "If your school uses Gradelink's Google Classroom sync, grades returned in Classroom come over."],
    },
    "optionc": {
        # Tried on a real OptionC Assignment Grades page on 2026-11-28 (a teacher's own test assignment, nothing saved):
        # a pasted column lands in one box; a score and Enter, or Tab, goes to the next student's Points box; a box
        # filled by code is what Save Grades reads. So OptionC gets the 🟧 Lulia Fill bookmark.
        "label": "OptionC", "short": "OptionC", "file": None, "own_file": None, "bookmark": True,
        "list_hint": "Open the assignment's grades page, select the student names down the left side and copy them.",
        "tips": ["Fastest: press Copy for Lulia Fill here, open the assignment's grades page in OptionC and click "
                 "the 🟧 Lulia Fill bookmark. Check the yellow boxes, then press Save Grades.",
                 "A school-managed Chrome may block bookmarks that run code: clicking it then does nothing. Use a Chrome "
                 "profile your school does not manage, or type the scores.",
                 "Or type them: click the first Points box, type a score and press Enter or Tab to go to the next "
                 "student. A pasted column does not work in OptionC: it lands in one box."],
    },
    "other": {
        "label": "Another gradebook", "short": "your gradebook", "file": "generic", "own_file": "a file your gradebook exports",
        "list_hint": "Copy the student rows from your gradebook, with student numbers if it shows them.",
        "tips": ["If your gradebook imports scores from a file, try the file from Lulia (Student Number, Student "
                 "Name, Score), or drop a file your gradebook exported into Lulia to fill it in.",
                 "If it does not, type the scores in the order shown here."],
    },
}


def systems() -> list[dict]:
    return [{"id": key, "label": s["label"], "short": s["short"], "file": s["file"] is not None, "own_file": s["own_file"],
             "bookmark": bool(s.get("bookmark")),
             "list_hint": s["list_hint"]} for key, s in SYSTEMS.items()]


def first_then_last(name: str) -> str:
    """ "Jordan Reed" from "Reed, Jordan": a name with no comma in it, safe in any CSV."""
    raw = " ".join(str(name or "").split())
    if "," in raw:
        last, _, first = raw.partition(",")
        raw = f"{first.strip()} {last.strip()}".strip()
    return raw.replace(",", " ").replace('"', "")


def _csv(rows: list[list[str]], bom: bool = False) -> bytes:
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerows(rows)
    return (("﻿" if bom else "") + out.getvalue()).encode("utf-8")


def file_rows(rows: list[dict]) -> list[dict]:
    """The rows a file carries: a score to send and the school's number to join it on."""
    return [r for r in rows if r["value"] and r.get("school_id")]


def file_for(system: str, column: dict, rows: list[dict]) -> tuple[bytes, str, str]:
    """(body, media type, extension) of the file the school's gradebook imports. Rows with no score are left out,
    so the import leaves those students' cells as they are."""
    kind = SYSTEMS[system]["file"]
    sending = file_rows(rows)
    if kind == "eschoolplus":
        # Quotes are not allowed in an eSchoolPLUS file, so no field may hold a comma: numbers only.
        return _csv([["Student ID", "Score"]] + [[r["school_id"], r["value"]] for r in sending]), "text/csv", "csv"
    if kind == "aeries":
        return _csv([["Stu Id", "# Correct"]] + [[r["school_id"], r["value"]] for r in sending]), "text/csv", "csv"
    if kind == "skyward":
        lines = [["Last Name", "First Name", "ID", "Score"]]
        for r in sending:
            first, _, last = first_then_last(r["name"]).rpartition(" ")
            lines.append([last or first, first if last else "", r["school_id"], r["value"]])
        return _csv(lines), "text/csv", "csv"
    # PowerTeacher Pro and any other: Student Number, Student Name, Score, saved as CSV UTF-8.
    return _csv([["Student Number", "Student Name", "Score"]] +
                [[r["school_id"], first_then_last(r["name"]), r["value"]] for r in sending], bom=True), "text/csv", "csv"


def file_name(title: str, extension: str) -> str:
    words = re.sub(r"[^A-Za-z0-9 ._-]+", " ", str(title or "scores"))
    return (" ".join(words.split())[:60] or "scores") + " scores." + extension


# ---------------------------------------------------------------------------
# Filling the file the school's gradebook exported
# ---------------------------------------------------------------------------
MAX_FILE = 2_000_000
_ID_HEADS = {"id", "student id", "studentid", "student number", "student no", "student", "stu id", "local id",
             "perm id", "permanent id", "student num", "sis id", "id number", "student id number"}
_NAME_HEADS = {"student", "student name", "name", "student s name", "full name", "students"}
_LAST_HEADS = {"last name", "last", "lastname", "surname", "family name"}
_FIRST_HEADS = {"first name", "first", "firstname", "given name"}
_SCORE_HEADS = {"points", "score", "scores", "correct", "correct score", "percent", "percent correct", "grade",
                "mark", "points earned", "raw score"}


class FileProblem(ValueError):
    """A file Lulia cannot fill, in words for the teacher."""


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def read_table(content: bytes, filename: str) -> tuple[str, list[list[str]], dict]:
    """("csv" | "xlsx", rows as text, what is needed to write it back the same way)."""
    if len(content) > MAX_FILE:
        raise FileProblem("That file is too large to be one class's scores.")
    name = (filename or "").lower()
    if name.endswith(".xls"):
        raise FileProblem("Lulia cannot open an old .xls file. Save it as .xlsx or .csv and try again.")
    if name.endswith(".xlsx") or content[:2] == b"PK":
        import io

        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(content))
        except Exception as error:  # noqa: BLE001 - any unreadable workbook
            raise FileProblem("Lulia could not open that spreadsheet.") from error
        sheet = book.worksheets[0]
        rows = [[_cell_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
        return "xlsx", rows, {"book": book}
    import csv
    import io
    bom = content.startswith(b"\xef\xbb\xbf")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4000]
    delimiter = "\t" if sample.count("\t") > sample.count(",") else ";" if sample.count(";") > sample.count(",") else ","
    rows = [[_cell_text(c) for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    return "csv", rows, {"bom": bom, "delimiter": delimiter, "quoted": '"' in text}


def find_columns(rows: list[list[str]], title: str = "") -> dict:
    """Where the header row is, and which columns hold the student number, the name and the score."""
    want = fold(title)
    for index, row in enumerate(rows[:25]):
        heads = [fold(c).replace("#", "").strip() for c in row]
        id_col = next((i for i, h in enumerate(heads) if h in _ID_HEADS and h != "student"), None)
        name_col = next((i for i, h in enumerate(heads) if h in _NAME_HEADS), None)
        last_col = next((i for i, h in enumerate(heads) if h in _LAST_HEADS), None)
        first_col = next((i for i, h in enumerate(heads) if h in _FIRST_HEADS), None)
        if id_col is None and name_col is None and last_col is None:
            continue
        below = [r for r in rows[index + 1: index + 6] if any(r)]
        if id_col is None and name_col is not None and below and all(_ID.match(r[name_col]) for r in below if len(r) > name_col and r[name_col]):
            id_col, name_col = name_col, None          # a column headed "Student" that holds numbers
        if id_col is None and name_col is None and last_col is None:
            continue
        # The score column: one headed with this assignment's name, else one headed like a score.
        score_col = None
        if want:
            score_col = next((i for i, h in enumerate(heads) if h and (h == want or (len(want) > 3 and want in h))), None)
        if score_col is None:
            score_col = next((i for i, h in enumerate(heads) if h in _SCORE_HEADS or h.startswith("correct")), None)
        return {"header": index, "id": id_col, "name": name_col, "last": last_col, "first": first_col, "score": score_col,
                "score_head": rows[index][score_col] if score_col is not None else None}
    raise FileProblem("Lulia could not find a column of student numbers or names in that file.")


def fill_file(content: bytes, filename: str, title: str, rows: list[dict], roster: list[dict]) -> tuple[bytes, str, dict]:
    """The teacher's own exported file with this column's scores written in, and a report of what was filled.

    A file row is matched on the school's student number where the saved list knows it, else on the same name in
    any order (never a close or a guessed name). A row Lulia has no score for is left exactly as it was.
    """
    kind, table, keep = read_table(content, filename)
    where = find_columns(table, title)
    by_number = {r["school_id"]: r for r in rows if r.get("school_id")}
    by_student = {r["student_id"]: r for r in rows if r.get("student_id")}
    names = {}
    for s in roster:
        if (s.get("display_name") or "").strip():
            names.setdefault(" ".join(sorted(name_words(s["display_name"]))), []).append(s["student_id"])
    score_col = where["score"]
    added = score_col is None
    if added:
        score_col = max(len(r) for r in table[: where["header"] + 1])
        table[where["header"]] = table[where["header"]] + [""] * (score_col - len(table[where["header"]])) + ["Score"]
    report = {"score_column": "Score (a new column)" if added else (where["score_head"] or f"column {score_col + 1}"),
              "filled": 0, "no_score": 0, "unknown": [], "lines": []}
    for index in range(where["header"] + 1, len(table)):
        line = table[index]
        get = lambda col: line[col] if col is not None and col < len(line) else ""   # noqa: E731
        number = get(where["id"])
        if where["name"] is not None:
            name = get(where["name"])
        else:
            name = ", ".join(p for p in (get(where["last"]), get(where["first"])) if p)
        if not number and not name:
            continue
        if not re.search(r"[^\W\d_]", name) and not _ID.match(number or "x"):
            continue                                   # a total, a blank, a note under the table
        match = by_number.get(number) if number else None
        if match is not None and not match.get("student_id"):
            match = None                               # on the school's list, but not paired with a Lulia student
        if match is None and name:
            ids = names.get(" ".join(sorted(name_words(name))), [])
            if len(ids) == 1:
                match = by_student.get(ids[0])
        if match is None:
            report["unknown"].append(name or number)
            report["lines"].append({"name": name, "number": number, "value": "", "note": "Not a student Lulia could match"})
            continue
        if not match["value"]:
            report["no_score"] += 1
            report["lines"].append({"name": name, "number": number, "value": "", "note": match["note"] or "No score"})
            continue
        while len(line) <= score_col:
            line.append("")
        line[score_col] = match["value"]
        report["filled"] += 1
        report["lines"].append({"name": name, "number": number, "value": match["value"], "note": ""})
        if kind == "xlsx":
            keep["book"].worksheets[0].cell(row=index + 1, column=score_col + 1, value=_number(match["value"]))
    if kind == "xlsx":
        import io
        sheet = keep["book"].worksheets[0]
        if added:
            sheet.cell(row=where["header"] + 1, column=score_col + 1, value="Score")
        out = io.BytesIO()
        keep["book"].save(out)
        return out.getvalue(), "xlsx", report
    import csv
    import io
    out = io.StringIO()
    csv.writer(out, delimiter=keep["delimiter"], lineterminator="\r\n",
               quoting=csv.QUOTE_MINIMAL).writerows(table)
    return (("﻿" if keep["bom"] else "") + out.getvalue()).encode("utf-8"), "csv", report


def _number(value: str):
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number
