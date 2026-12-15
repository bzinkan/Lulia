"""Scores from any site's report file, into the gradebook (Phase 139). No model call.

Most sites students practise on (i-Ready, Quizlet, Khan Academy, DeltaMath, Zearn, a Google Form, a quiz game) let a
teacher download a report as CSV or Excel. Lulia reads it with plain code:

* the heading row and the student names in it (one Name column, or Last and First);
* the columns that hold scores: a percent ("85%"), a fraction ("8/10", "8 out of 10") or plain points, which need
  what they are out of;
* a file with one row a try (Student, Lesson, Score) is turned round: one column for each lesson, a student's best
  try kept;
* names are paired with the class list by ``school_gradebook.pair`` (the same words in any order, or the same first
  and last name with a middle name between). A pairing is never guessed: the teacher pairs the rest or leaves them out.

Nothing is stored until the teacher imports. Then each chosen column becomes a gradebook column, or fills the one an
earlier import of the same heading made: points are the score's share of what it is out of, times what the column is
worth, to a tenth. A score the teacher typed is never replaced. The names stay between the file, the teacher's browser
and the class list: no model sees them, and the import itself carries only Lulia's student IDs and the scores.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from typing import Callable, Optional

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools import school_gradebook as sg
from src.lms_agents.tools.school_gradebook import FileProblem, fold

MAX_PEOPLE = 300            # more than this is a school's report, not a class's
MAX_COLUMNS = 60
MAX_ROWS = 20000
MAX_POINTS = 1000.0
READER_TABLE_SITE = "Score table"
_READER_SCORE = re.compile(r"\d{1,6}(?:\.\d{1,6})?(?:%|/\d{1,6}(?:\.\d{1,6})?)")
_READER_STATUS = {"", "Excused", "Unrecognized"}

NO_NAMES = ("Lulia could not find the students' names in that file. Check that it has a heading row with Name or "
            "Student (or Last name and First name) and a row for each student.")
IXL_FILE = ("This looks like IXL's Score Grid, with a column for each student. Use Add from IXL instead: it reads this "
            "file and grades it with your SmartScore goal.")
NO_SCORES = ("Lulia found the students but no column of scores in that file. Scores need to be numbers, percents "
             "(85%) or fractions (8/10).")

# ---------------------------------------------------------------------------
# What a heading says a column is
# ---------------------------------------------------------------------------
NAME_HEADS = {"student", "students", "student name", "name", "names", "full name", "student full name", "learner",
              "learner name", "participant", "participant name", "player", "nickname", "your name",
              "first and last name", "student first and last name", "name first and last", "last name first name",
              "student last name first name", "last first", "name last first", "student name last first",
              "student name first last", "name first last", "display name"}
LAST_HEADS = {"last name", "last", "lastname", "surname", "family name", "student last name", "last name student"}
FIRST_HEADS = {"first name", "first", "firstname", "given name", "student first name", "first name student"}
# A heading with "name" in it that is not a person's: "Teacher name", "Lesson name", "User name".
NOT_A_PERSON = {"user", "username", "teacher", "school", "class", "classroom", "course", "section", "activity", "skill",
                "lesson", "assignment", "quiz", "test", "assessment", "set", "file", "unit", "standard", "domain",
                "district", "parent", "guardian", "game", "group", "team", "period", "email", "id", "screen", "login",
                "report", "export", "sheet", "account", "organization", "product", "subject", "program", "site"}
ID_HEADS = (sg._ID_HEADS - {"student"}) | {"username", "user name", "user id", "login", "login id", "email", "e mail",
                                           "email address", "student email", "student username", "student user name",
                                           "student login", "sis id", "state id"}
ACTIVITY_HEADS = {"activity", "activity name", "activity title", "assignment", "assignment name", "assignment title",
                  "lesson", "lesson name", "lesson title", "skill", "skill name", "skill title", "quiz", "quiz name",
                  "quiz title", "test", "test name", "assessment", "assessment name", "assessment title", "set",
                  "set name", "study set", "exercise", "exercise name", "task", "task name", "game", "kahoot",
                  "kahoot name", "module", "item", "title", "practice", "mission", "lesson quiz", "video", "video title"}
DATE_WORDS = {"date", "timestamp", "completed", "submitted", "practiced", "finished", "started", "updated", "when"}
# Words that make a column never a score: who, where, when and how long.
NEVER_WORDS = {"id", "email", "username", "login", "date", "time", "timestamp", "minutes", "mins", "minute", "seconds",
               "secs", "hours", "hrs", "duration", "phone", "zip", "period", "section", "teacher", "school", "year",
               "birthday", "birthdate", "dob", "age", "lexile", "quantile", "rank", "ranking", "place", "position"}
SCORE_WORDS = {"score", "scores", "percent", "percentage", "pct", "points", "pts", "result", "results", "accuracy",
               "mark", "marks", "smartscore", "overall", "final", "grade", "mastery", "proficiency", "total"}
# Headings that say nothing about what was done: the column is named for the file instead.
GENERIC = {"score", "scores", "percent", "percentage", "points", "total", "total score", "total points", "grade",
           "result", "results", "accuracy", "overall", "overall score", "final score", "mark", "percent correct",
           "correct", "smartscore", "smart score", "pct", "pts", "final grade", "score percent", "percent score"}

SITES = (("iready", "i-Ready"), ("i ready", "i-Ready"), ("quizlet", "Quizlet"), ("khan", "Khan Academy"),
         ("deltamath", "DeltaMath"), ("delta math", "DeltaMath"), ("zearn", "Zearn"), ("ixl", "IXL"),
         ("kahoot", "Kahoot!"), ("blooket", "Blooket"), ("gimkit", "Gimkit"), ("quizizz", "Quizizz"),
         ("wayground", "Wayground"), ("edpuzzle", "Edpuzzle"), ("newsela", "Newsela"), ("freckle", "Freckle"),
         ("prodigy", "Prodigy"), ("nearpod", "Nearpod"), ("formative", "Formative"), ("readworks", "ReadWorks"),
         ("commonlit", "CommonLit"), ("lexia", "Lexia"), ("dreambox", "DreamBox"), ("mathia", "MATHia"),
         ("schoology", "Schoology"), ("canvas", "Canvas"), ("powerschool", "PowerSchool"), ("savvas", "Savvas"),
         ("mcgraw", "McGraw Hill"), ("hmh", "HMH"), ("form responses", "Google Forms"), ("google form", "Google Forms"),
         ("google classroom", "Google Classroom"), ("optionc", "OptionC"))
OPTIONC_BOOKMARK = "optionc bookmark grades.csv"
_OPTIONC_CATEGORIES = {"classwork", "homework", "quiz", "test", "exit_ticket"}
_OPTIONC_POINTS = re.compile(r"(\d+(?:\.\d+)?)(?:\s+(\d+(?:\.\d+)?)\s*%)?")


def _words(head: str) -> list[str]:
    return fold(head).split()


def _is_name_head(head: str) -> bool:
    if head in NAME_HEADS:
        return True
    if head in LAST_HEADS or head in FIRST_HEADS:
        return False
    words = set(head.split())
    return bool(words & {"name", "names"}) and not words & NOT_A_PERSON and not words & {"first", "last"}


def _is_date_head(head: str) -> bool:
    return bool(set(head.split()) & DATE_WORDS)


def _name_words(filename: str) -> list[str]:
    """A file name's words: "iReady_LessonQuiz-2026.csv" is iready, lessonquiz, 2026, csv."""
    return re.sub(r"[^a-z0-9]+", " ", (filename or "").lower()).split()


def site_from(filename: str) -> Optional[str]:
    """The site a report came from, when its file name says it: "iready_scores.csv" is i-Ready. A word must start
    with the site's name, so "six lesson" is not IXL."""
    words = _name_words(filename)
    joined = " " + " ".join(words) + " "
    for needle, label in SITES:
        if (" " in needle and f" {needle} " in joined) or (" " not in needle and any(w.startswith(needle) for w in words)):
            return label
    return None


# ---------------------------------------------------------------------------
# A score, written any of the usual ways
# ---------------------------------------------------------------------------
_PERCENT = re.compile(r"^(\d+(?:\.\d+)?)\s*%$")
_FRACTION = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:/|out of|of)\s*(\d+(?:\.\d+)?)$")
_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
_DATEISH = re.compile(r"^(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{2,4})(?:[ T,].*)?$")
_TIMEISH = re.compile(r"^\d{1,3}:\d{2}(?::\d{2})?(?:\s*[ap]\.?m\.?)?$")
_OUT_OF_HEAD = re.compile(r"(?:out of|/|max(?:imum)?|possible)\s*(\d+(?:\.\d+)?)\s*(?:pts?|points?)?\s*\)?\s*$|"
                          r"\(\s*(\d+(?:\.\d+)?)\s*(?:pts?|points?)\s*\)\s*$")
# A line under the students that sums them up. Only the whole name: "Low, Jordan" is a student.
SUMMARY_LINE = re.compile(r"^(?:class |section |group |grand |overall )?(?:average|avg|mean|median|total|totals|summary|"
                          r"count|high|low|highest|lowest|max|min)(?: score| scores| smartscore| percent)?$")


def parse(raw) -> Optional[tuple[str, float, Optional[float]]]:
    """("percent", 85, None), ("fraction", 8, 10) or ("number", 8, None); None when it is not a score."""
    text = " ".join(str(raw or "").split()).lower().lstrip("+")
    text = re.sub(r"\s*(?:pts?|points?)\.?$", "", text)
    if not text:
        return None
    match = _PERCENT.match(text)
    if match:
        return "percent", float(match.group(1)), None
    match = _FRACTION.match(text)
    if match:
        whole = float(match.group(2))
        return ("fraction", float(match.group(1)), whole) if whole > 0 else None
    if _NUMBER.match(text):
        return "number", float(text), None
    return None


def share(raw, out_of: Optional[float]) -> Optional[float]:
    """The part of full marks a score is: "85%" is 0.85, "8/10" is 0.8, and 17 out of 20 is 0.85."""
    got = parse(raw)
    if got is None:
        return None
    kind, value, whole = got
    if kind == "percent":
        return value / 100
    if kind == "fraction":
        return value / whole
    return value / out_of if out_of and out_of > 0 else None


def tenths(value: float) -> float:
    """Half up to one decimal place, the way a teacher rounds (7.25 is 7.3)."""
    return math.floor(value * 10 + 0.5 + 1e-9) / 10


def points_for(raw, out_of: Optional[float], worth: float) -> Optional[float]:
    """The points a score earns in a column worth ``worth``; None when it is not a score."""
    part = share(raw, out_of)
    if part is None:
        return None
    return min(tenths(part * float(worth)), MAX_POINTS)


def _out_of_from_head(head: str) -> Optional[float]:
    match = _OUT_OF_HEAD.search(" ".join(str(head or "").lower().split()))
    if not match:
        return None
    value = float(match.group(1) or match.group(2))
    return value if 0 < value <= 100000 else None


def _never_score(head: str, filled: list[str]) -> bool:
    words = set(head.split())
    if words & NEVER_WORDS or head in {"student number", "student no", "number", "no", "grade level", "grade lvl",
                                        "student grade", "perm", "local id", "permanent id"}:
        return True
    if sum(bool(_DATEISH.match(v) or _TIMEISH.match(v)) for v in filled) >= 0.6 * len(filled):
        return True
    numbers = [p[1] for p in (parse(v) for v in filled) if p and p[0] == "number"]
    if len(numbers) >= 3 and all(n >= 1000 and n == int(n) for n in numbers) and not words & SCORE_WORDS:
        return True                                     # student numbers, not scores (a game's 9200 points is a score)
    if "grade" in words and numbers and all(n == int(n) and n <= 12 for n in numbers) and len(set(numbers)) <= 3:
        return True                                     # the students' grade level
    return False


def profile(head: str, values: list[str]) -> Optional[dict]:
    """What a column holds, as a score: its kind, what it is out of, whether Lulia is sure of that, and whether it is
    ticked to import at first. None when it is not a column of scores."""
    filled = [v for v in values if str(v).strip()]
    if not filled:
        return None
    folded = fold(head)
    if _never_score(folded, filled):
        return None
    scores = [p for p in (parse(v) for v in filled) if p]
    if not scores or len(scores) < 0.6 * len(filled):
        return None
    kinds = Counter(p[0] for p in scores)
    kind = kinds.most_common(1)[0][0]
    numbers = [p[1] for p in scores if p[0] == "number"]
    words = set(folded.split())
    percentish = "%" in str(head) or bool(words & {"percent", "percentage", "pct", "accuracy"}) \
        or folded.replace(" ", "") == "smartscore"
    stated = _out_of_from_head(head)
    if kind == "percent":
        out_of, sure = 100.0, True
    elif stated:
        out_of, sure = stated, True
    elif numbers and max(numbers) <= 1 and any(n != int(n) for n in numbers):
        out_of, sure = 1.0, True                       # 0.85 written as a share, even under "Accuracy"
    elif percentish:
        out_of, sure = 100.0, True
    elif kind == "fraction":
        out_of, sure = Counter(p[2] for p in scores if p[0] == "fraction").most_common(1)[0][0], True
    elif numbers and max(numbers) <= 100:
        out_of, sure = 100.0, False
    else:
        out_of, sure = float(math.ceil(max(numbers or [100.0]))), False
    scoreish = bool(words & SCORE_WORDS) or percentish or kind in ("percent", "fraction")
    return {"kind": kind, "out_of": out_of, "sure": sure, "plain": bool(numbers), "scores": len(scores),
            "not_scores": len(filled) - len(scores), "default": scoreish}


# ---------------------------------------------------------------------------
# Reading the file
# ---------------------------------------------------------------------------
def _cell(cell) -> str:
    value = getattr(cell, "value", None)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and "%" in str(getattr(cell, "number_format", "") or ""):
        percent = round(float(value) * 100, 2)
        return f"{int(percent) if percent == int(percent) else percent}%"
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, date):
        return value.isoformat()
    return sg._cell_text(value)


def tables(content: bytes, filename: str) -> list[tuple[str, list[list[str]]]]:
    """[(sheet name, rows as text)]: every sheet of a workbook (a quiz game puts its scores on the second), or the one
    table of a CSV."""
    if not content:
        raise FileProblem("That file is empty.")
    if len(content) > sg.MAX_FILE:
        raise FileProblem("That file is too large to be one class's scores. Download the report for one class and try again.")
    if content[:4] == b"%PDF":
        raise FileProblem("That is a PDF. Download the report as a CSV or Excel file instead, and choose that.")
    name = (filename or "").lower()
    if name.endswith(".xlsx") or content[:2] == b"PK":
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as error:  # noqa: BLE001 - any unreadable workbook
            raise FileProblem("Lulia could not open that spreadsheet.") from error
        out = []
        try:
            for sheet in book.worksheets[:12]:
                rows = []
                for row in sheet.iter_rows():
                    rows.append([_cell(c) for c in row])
                    if len(rows) >= MAX_ROWS:
                        break
                out.append((sheet.title, rows))
        finally:
            book.close()
        return out
    try:
        _, rows, _ = sg.read_table(content, filename)
    except FileProblem:
        raise
    except Exception as error:  # noqa: BLE001 - text Lulia cannot decode
        raise FileProblem("Lulia could not read that file. Save it as CSV or Excel (.xlsx) and try again.") from error
    return [("", rows[:MAX_ROWS])]


def _lettered(rows: list[list[str]], col: int) -> bool:
    values = [r[col] for r in rows if col < len(r) and r[col].strip()]
    return bool(values) and sum(bool(re.search(r"[^\W\d_]", v)) for v in values) >= 0.6 * len(values)


def find_heading(rows: list[list[str]]) -> Optional[dict]:
    """The heading row and the columns that name the student, or None."""
    for index, row in enumerate(rows[:25]):
        heads = [fold(c) for c in row]
        body = [r for r in rows[index + 1: index + 41] if any(c.strip() for c in r)]
        if not body:
            continue
        name = next((i for i, h in enumerate(heads) if h and _is_name_head(h) and _lettered(body, i)), None)
        last = next((i for i, h in enumerate(heads) if h in LAST_HEADS and _lettered(body, i)), None)
        first = next((i for i, h in enumerate(heads) if h in FIRST_HEADS and _lettered(body, i)), None)
        if name is None and last is None and first is None:
            continue
        if name is not None and (last is not None and first is not None):
            name = None                                 # Last and First beat a Name column that may hold either
        return {"header": index, "name": name, "last": last, "first": first}
    return None


def person_name(row: list[str], where: dict) -> str:
    get = lambda col: row[col].strip() if col is not None and col < len(row) else ""   # noqa: E731
    if where.get("name") is not None:
        name = get(where["name"])
    else:
        last, first = get(where.get("last")), get(where.get("first"))
        name = f"{last}, {first}" if last and first else (last or first)
    name = " ".join(name.split())
    if not re.search(r"[^\W\d_]", name) or SUMMARY_LINE.match(fold(name)):
        return ""
    return name[:120]


def day_of(text: str) -> Optional[date]:
    text = (text or "").strip()
    match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if match:
        year, month, day = map(int, match.groups())
    else:
        match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})", text)
        if not match:
            return None
        month, day, year = map(int, match.groups())
        year += 2000 if year < 100 else 0
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _best(lines: list[tuple[str, list[str]]], get: Callable[[list[str]], str], out_of: Optional[float]) -> tuple[dict, dict]:
    """({person: the raw score kept}, {person: tries, when more than one}): a student's best try, or the words in the
    cell when no try is a score ("Not started")."""
    best: dict[str, tuple[float, str]] = {}
    words: dict[str, str] = {}
    tries: Counter = Counter()
    for person, row in lines:
        raw = get(row).strip()
        if not raw:
            continue
        part = share(raw, out_of)
        if part is None:
            words.setdefault(person, raw[:40])
            continue
        tries[person] += 1
        if person not in best or part > best[person][0]:
            best[person] = (part, raw[:40])
    values = {person: raw for person, (_, raw) in best.items()}
    values.update({person: raw for person, raw in words.items() if person not in values})
    return values, {person: n for person, n in tries.items() if n > 1}


def _latest(lines: list[tuple[str, list[str]]], date_col: Optional[int]) -> Optional[str]:
    if date_col is None:
        return None
    days = [day_of(row[date_col]) for _, row in lines if date_col < len(row)]
    days = [d for d in days if d]
    return max(days).isoformat() if days else None


def title_for(heading: str, filename: str) -> str:
    """A column's name: its heading, or for a heading like "Score" the file's name without dates and "export"."""
    clean = " ".join(str(heading or "").split())
    if fold(clean) not in GENERIC and clean:
        return clean[:120]
    stem = re.sub(r"\.[a-z0-9]{2,5}$", "", (filename or "").strip(), flags=re.I)
    stem = re.sub(r"\(\d+\)|\d{4}[-_]\d{1,2}[-_]\d{1,2}|\d{1,2}[-_]\d{1,2}[-_]\d{2,4}|\d{8,}", " ", stem)
    stem = re.sub(r"[_\-.]+", " ", stem)
    stem = " ".join(w for w in stem.split() if w.lower() not in {"export", "report", "download", "data", "csv", "xlsx",
                                                                  "copy", "of", "file", "scores", "results"})
    return (stem[:120] or clean[:120] or "Imported scores")


def _optionc_score(raw: str, total: float) -> str:
    """OptionC writes the earned points beside a rounded percentage in one Excel cell."""
    if raw.upper() in {"", "X", "M", "E", "H", "C", "I"}:
        return ""
    match = _OPTIONC_POINTS.fullmatch(raw)
    if not match or len(raw) > 40 or float(match[1]) > MAX_POINTS:
        raise FileProblem("Lulia couldn't read a score. Download a fresh All Assignments report from OptionC.")
    earned, percent = match.groups()
    if percent is not None:
        tolerance = 0.5 * 10 ** -len(percent.partition(".")[2]) + 1e-9
        if abs(float(earned) * 100 / total - float(percent)) > tolerance:
            raise FileProblem("The points and percentage disagree in OptionC. Check the scores and export again.")
    return earned


def _optionc_export(rows: list[list[str]]) -> Optional[dict]:
    """Turn the All Assignments grid into the same assignment headers and scores as OptionC Reader."""
    start = next((i for i, row in enumerate(rows[:25]) if len(row) >= 3 and re.fullmatch(r"C\s*\*", row[1], re.I)
                  and (not row[0] or _is_name_head(fold(row[0])))
                  and any(r and fold(r[0]) == "included in c" for r in rows[i + 1:i + 6])), None)
    if start is None:
        return None
    titles = rows[start]
    metadata = rows[start + 1:start + 6]
    labels = [fold(row[0]) if row else "" for row in metadata]
    if (labels != ["included in c", "category", "due date", "total points", "average"]
            or any(len(row) != len(titles) for row in metadata)):
        raise FileProblem("Download the full All Assignments report for one class from OptionC.")
    _, categories, dates, totals, _ = metadata
    header = ["Student Name"]
    possible = []
    for title, kind, written_date, points in zip(titles[2:], categories[2:], dates[2:], totals[2:]):
        due = day_of(written_date)
        if not title or len(title) > 120 or (written_date and not due):
            raise FileProblem("Check the assignment titles and due dates in OptionC and export again.")
        total = float(points) if _NUMBER.fullmatch(points) else 0
        if not 0 < total <= MAX_POINTS:
            raise FileProblem("Check Total Points in OptionC. Each assignment needs a total above 0 and at most 1000.")
        possible.append(total)
        details = [title, total, due.isoformat() if due else None]
        category = fold(kind).replace(" ", "_")
        if category in _OPTIONC_CATEGORIES:
            details.append(category)
        header.append(json.dumps(details))

    normalized = [header]
    for row in rows[start + 6:]:
        if not any(row[1:]) or SUMMARY_LINE.fullmatch(fold(row[0])):
            continue                                    # blank lines, totals and the report footer
        if not row[0] or len(row[0]) > 120 or len(row) != len(titles):
            raise FileProblem("The names and scores in OptionC aren't lined up. Export one class again.")
        scores = [_optionc_score(raw, total) for raw, total in zip(row[2:], possible)]
        normalized.append([row[0], *scores])
    where = {"header": 0, "name": 0, "first": None, "last": None}
    reading = _read(normalized, where, OPTIONC_BOOKMARK, None)
    reading["header_row"] = start + 1
    return reading


def _read(rows: list[list[str]], where: dict, filename: str, score_column: Optional[int]) -> dict:
    optionc = filename.casefold() == OPTIONC_BOOKMARK
    header = rows[where["header"]]
    heads = [fold(c) for c in header]
    width = max((len(r) for r in rows[where["header"]:]), default=0)
    named = {c for c in (where["name"], where["last"], where["first"]) if c is not None}
    body = rows[where["header"] + 1:]
    id_col = next((i for i, h in enumerate(heads) if i not in named and h in ID_HEADS), None)
    date_col = next((i for i, h in enumerate(heads) if i not in named and _is_date_head(h)), None)
    activity_col = next((i for i, h in enumerate(heads) if i not in named and h in ACTIVITY_HEADS
                         and _lettered(body, i) and not any(_DATEISH.match(r[i]) for r in body[:20] if i < len(r))), None)
    skip = named | {c for c in (id_col, date_col, activity_col) if c is not None}
    if optionc:
        # The bookmark already selected the visible grade columns and put the student name first.
        id_col = date_col = activity_col = None
        skip = named

    people: dict[str, dict] = {}
    lines: list[tuple[str, list[str]]] = []
    for row in body:
        name = person_name(row, where)
        if not name:
            continue
        if not optionc and not any(c.strip() for i, c in enumerate(row) if i not in named):
            continue                                    # a line under the table: a note, a date, nothing else
        ident = row[id_col].strip() if id_col is not None and id_col < len(row) else ""
        key = "id:" + fold(ident) if ident else "name:" + " ".join(sorted(sg.name_words(name)))
        if optionc and key in people:
            raise FileProblem("Two names in OptionC look the same. Check the class gradebook and try again.")
        if key not in people:
            if len(people) >= MAX_PEOPLE:
                raise FileProblem("That file has more than 300 students in it. Download the report for one class and "
                                  "try again.")
            people[key] = {"key": f"p{len(people) + 1}", "name": name}
        lines.append((people[key]["key"], row))
    if not lines:
        raise FileProblem(NO_NAMES)

    head_of = lambda i: (header[i].strip() if i < len(header) else "") or f"Column {i + 1}"   # noqa: E731
    cell = lambda i: (lambda row: row[i] if i < len(row) else "")                              # noqa: E731
    candidates = []
    for i in range(width):
        if i in skip:
            continue
        values = [cell(i)(row) for _, row in lines]
        found = profile("Score" if optionc else head_of(i), values)
        if found and optionc:
            try:
                details = json.loads(head_of(i))
                if not isinstance(details, list):
                    raise ValueError("assignment details")
                title, points, written_date, *extra = details
                if extra:
                    if len(extra) != 1 or extra[0] not in _OPTIONC_CATEGORIES:
                        raise ValueError("assignment category")
                    found["category"] = extra[0]
                if not isinstance(title, str) or not title.strip() or len(title) > 120:
                    raise ValueError("assignment title")
                due = day_of(written_date)
            except (TypeError, ValueError, AttributeError) as exc:
                raise FileProblem("Lulia couldn't read the assignment details. Click the OptionC bookmark again.") from exc
            if type(points) in (int, float) and 0 < points <= MAX_POINTS:
                found.update(out_of=points, sure=True, worth=points)
            elif found["plain"]:
                found.update(out_of=None, sure=False)
            elif found["kind"] == "percent":
                found["worth"] = None
            # Keep the same source heading when the assignment's points change.
            heading = f"[{due.isoformat() if due else 'Undated'}] {title}"
            found.update(heading=heading, title=title, date=due.isoformat() if due else None, default=True)
        if found:
            candidates.append((i, found))

    out = {"layout": "wide", "score_columns": [], "score_column": None, "columns": [], "more_columns": 0,
           "people": list(people.values()), "header_row": where["header"] + 1}
    if optionc:
        keys = {(unicodedata.normalize("NFKC", c["title"]).casefold(), c["date"]) for _, c in candidates}
        if len(keys) != len(candidates):
            raise FileProblem("Two OptionC assignments have the same title and due date. Check them and try again.")
        out["optionc_export"] = True
    if activity_col is not None and candidates:
        by_default = [i for i, p in candidates if p["default"]]
        chosen = score_column if any(i == score_column for i, _ in candidates) else (by_default or [candidates[0][0]])[0]
        out.update(layout="long", score_column=chosen, activity_heading=head_of(activity_col),
                   score_columns=[{"index": i, "heading": head_of(i)} for i, _ in candidates])
        order: list[str] = []
        groups: dict[str, list] = {}
        for person, row in lines:
            activity = " ".join(cell(activity_col)(row).split())[:200]
            if not activity:
                continue
            if activity not in groups:
                order.append(activity)
                groups[activity] = []
            groups[activity].append((person, row))
        base = next(p for i, p in candidates if i == chosen)
        for activity in order:
            here = [cell(chosen)(row) for _, row in groups[activity]]
            if not any(parse(v) for v in here):
                continue                                # nobody has a score on it yet
            # A lesson most of the class has not started is still a column of scores: the file said so already.
            found = profile(head_of(chosen), here) or dict(base)
            if len(out["columns"]) >= MAX_COLUMNS:
                out["more_columns"] += 1
                continue
            values, tries = _best(groups[activity], cell(chosen), found["out_of"])
            out["columns"].append({"id": f"a{len(out['columns']) + 1}", "heading": activity, "title": activity[:120],
                                   **found, "default": True, "values": values, "tries": tries,
                                   "date": _latest(groups[activity], date_col)})
        return out
    for i, found in candidates:
        if len(out["columns"]) >= MAX_COLUMNS:
            out["more_columns"] += 1
            continue
        values, tries = _best(lines, cell(i), found["out_of"])
        out["columns"].append({"id": f"c{i}", "heading": head_of(i), "title": title_for(head_of(i), filename),
                               "values": values, "tries": tries, "date": _latest(lines, date_col), **found})
    if out["columns"] and not any(c["default"] for c in out["columns"]) and len(out["columns"]) == 1:
        out["columns"][0]["default"] = True
    return out


def read_scores(content: bytes, filename: str, roster: list[dict], score_column: Optional[int] = None) -> dict:
    """What the file holds, ready for the teacher to check: the students paired with the class list where code can
    tell, and the columns of scores. ``roster`` rows carry ``student_id`` and ``display_name``."""
    hint = "ixl" if any(w.startswith("ixl") for w in _name_words(filename)) else None
    found, problem = None, None
    for sheet, rows in tables(content, filename):
        gradebook = _optionc_export(rows)
        if gradebook is not None:
            found = {**gradebook, "sheet": sheet}
            break
        if hint is None and any("smartscore" in fold(c).replace(" ", "") for r in rows[:25] for c in r):
            hint = "ixl"
        where = find_heading(rows)
        if where is None:
            continue
        try:
            reading = _read(rows, where, filename, score_column)
        except FileProblem as error:
            problem = problem or error
            continue
        reading["sheet"] = sheet
        if reading["columns"]:
            found = reading
            break
        found = found or reading
    if found is None:
        if problem is not None and str(problem) != NO_NAMES:
            raise problem
        raise FileProblem(IXL_FILE if hint == "ixl" else NO_NAMES)
    if not found["columns"]:
        raise FileProblem(NO_SCORES)
    optionc = bool(found.get("optionc_export"))
    found["people"] = _match_people(found["people"], roster, exact=optionc)
    found["hint"] = None if optionc else hint
    found["site"] = "OptionC" if optionc else site_from(filename)
    return found


def _match_people(people: list[dict], roster: list[dict], *, exact: bool) -> list[dict]:
    paired = sg.pair([{"position": n, "name": p["name"]} for n, p in enumerate(people, start=1)], roster)
    return [
        {**person, "student_id": None, "how": None}
        if exact and row["how"] == "close"
        else {**person, "student_id": row["student_id"], "how": row["how"]}
        for person, row in zip(people, paired)
    ]


def _reader_name_key(name: str) -> str:
    if any(char.isalpha() and not char.isascii() for char in unicodedata.normalize("NFKD", name)):
        return "unicode:" + " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    return " ".join(sorted(sg.name_words(name)))


def read_score_table(content: bytes, title: str, roster: list[dict]) -> dict:
    """Read the Reader's selected columns without guessing scales, titles, or repeated names."""
    title = " ".join(title.split())
    problem = "Lulia couldn't read those score columns. Return to the report and select them again."
    if not title or len(title) > 120 or len(content) > sg.MAX_FILE:
        raise FileProblem(problem)
    try:
        reader = csv.reader(io.StringIO(content.decode("utf-8"), newline=""), strict=True)
        if next(reader, None) != ["Student Name", "Score"]:
            raise FileProblem(problem)
        entries = []
        for position, row in enumerate(reader):
            if position >= MAX_PEOPLE or len(row) != 2 or not row[0].strip() or len(row[0]) > 120:
                raise FileProblem(problem)
            name, raw = row
            if raw not in _READER_STATUS and not _READER_SCORE.fullmatch(raw):
                raise FileProblem(problem)
            if not any(char.isalpha() for char in name) or SUMMARY_LINE.match(fold(name)):
                continue
            key = _reader_name_key(name)
            entries.append((key, name, raw))
    except (UnicodeError, csv.Error) as error:
        raise FileProblem(problem) from error

    counts = Counter(key for key, _, _ in entries)
    conflicts, people, values, scales = [], [], {}, set()
    for person_key, name, raw in entries:
        if counts[person_key] > 1:
            conflicts.append(name)
            continue
        person = {"key": f"p{len(people) + 1}", "name": name}
        people.append(person)
        if raw:
            values[person["key"]] = raw
        if raw in _READER_STATUS:
            continue
        parsed = parse(raw)
        if parsed is None:
            raise FileProblem(problem)
        kind, _, denominator = parsed
        scales.add((kind, denominator if kind == "fraction" else 100.0))
    if len(scales) != 1:
        if not scales and conflicts:
            raise FileProblem("No scores could be read after skipping repeated student names. Check the report or import a file.")
        raise FileProblem("Choose scores for one assignment with the same points possible, or use a file import.")
    kind, maximum = scales.pop()
    if not 0 < maximum <= MAX_POINTS:
        raise FileProblem(problem)
    ignored = sum(value in _READER_STATUS for value in values.values())
    # The file name matcher normalizes Latin names. Keep other scripts for explicit pairing.
    auto = [person for person in people if not _reader_name_key(person["name"]).startswith("unicode:")]
    latin_roster = [student for student in roster if not _reader_name_key(student.get("display_name") or "").startswith("unicode:")]
    matches = {person["key"]: person for person in _match_people(auto, latin_roster, exact=True)}
    return {
        "layout": "wide", "score_columns": [], "score_column": None, "more_columns": 0, "sheet": "",
        "header_row": 1, "hint": None, "site": READER_TABLE_SITE, "reader_table": True,
        "conflicts": list(dict.fromkeys(conflicts)),
        "people": [matches.get(person["key"], dict(person, student_id=None, how=None)) for person in people],
        "columns": [{
            "id": "c1", "heading": title, "title": title, "kind": kind, "out_of": maximum, "sure": True,
            "plain": False, "default": True, "values": values, "tries": {}, "date": None,
            "scores": len(values) - ignored, "not_scores": ignored,
        }],
    }


# ---------------------------------------------------------------------------
# Importing what the teacher chose
# ---------------------------------------------------------------------------
def source_for(site: Optional[str], heading: str, out_of: float, today: date) -> dict:
    return {"provider": "file", "site": site, "heading": heading[:200], "out_of": out_of, "read": today.isoformat()}


def matches(existing: list[dict], site: Optional[str], columns: list[dict], *, optionc_bookmark: bool = False) -> dict:
    """{column id: the key of the gradebook column an earlier import of the same heading from the same site made}."""
    out = {}
    for column in columns:
        if optionc_bookmark:
            # Assignment titles can repeat across terms. Without a date, let the teacher choose the destination.
            if not column.get("date"):
                continue
            same = [e for e in existing if e.get("site") == site and e.get("heading") == column["heading"]]
            if len(same) == 1:
                out[column["id"]] = same[0]["key"]
            continue
        want = (fold(column["heading"]), fold(site or ""))
        hit = next((e for e in existing if (fold(e.get("heading") or ""), fold(e.get("site") or "")) == want), None)
        if hit:
            out[column["id"]] = hit["key"]
    return out


def imported_columns(cur, class_id: str, teacher_id: str) -> list[dict]:
    """The class's columns an import made, with the heading and site each came from."""
    cur.execute(
        """SELECT column_id::text, title, points_possible, source, due_date, category FROM gradebook_columns
           WHERE class_id = %s::uuid AND teacher_id = %s::uuid AND assignment_id IS NULL AND source->>'provider' = 'file'
           ORDER BY created_at DESC""",
        (class_id, teacher_id),
    )
    return [{"key": f"c:{r['column_id']}", "title": r["title"], "heading": (r["source"] or {}).get("heading"),
             "site": (r["source"] or {}).get("site"), "due_date": r["due_date"], "category": r["category"],
             "points_possible": float(r["points_possible"]) if r["points_possible"] else None} for r in cur.fetchall()]


class ChangedReview(ValueError):
    """The destination no longer matches the teacher's preview."""


def _destination_id(key: str) -> str:
    if not re.fullmatch(r"c:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", key or ""):
        raise LookupError("That column is not one an import can fill.")
    return key[2:]


def attach_reviews(cur, class_id: str, teacher_id: str, choices: list[dict], *, lock: bool = False) -> None:
    """Attach existing marks and an opaque revision to a teacher's possible destinations, in two queries."""
    if not choices:
        return
    ids = [_destination_id(c["key"]) for c in choices]
    cur.execute("SELECT column_id::text, points_possible, xmin::text AS rev FROM gradebook_columns "
                "WHERE class_id = %s::uuid AND teacher_id = %s::uuid AND column_id = ANY(%s::uuid[]) "
                "ORDER BY column_id" + (" FOR UPDATE" if lock else ""), (class_id, teacher_id, ids))
    columns = cur.fetchall()
    revisions = {row["column_id"]: [row["rev"]] for row in columns}
    maximum = {row["column_id"]: float(row["points_possible"] or 0) for row in columns}
    marks = {cid: {} for cid in revisions}
    cur.execute("SELECT column_id::text, student_id::text, xmin::text AS rev, status, points, detail IS NULL AS typed "
                "FROM gradebook_marks WHERE teacher_id = %s::uuid AND column_id = ANY(%s::uuid[]) "
                "ORDER BY column_id, student_id" + (" FOR UPDATE" if lock else ""), (teacher_id, list(revisions)))
    for row in cur.fetchall():
        cid, sid = row["column_id"], row["student_id"]
        marks[cid][sid] = {"status": row["status"], "points": row["points"], "typed": row["typed"]}
        revisions[cid].extend([sid, row["rev"]])
    for choice in choices:
        cid = choice["key"][2:]
        if cid not in revisions or (maximum[cid] and float(choice.get("points_possible") or 0) != maximum[cid]):
            raise ChangedReview("The destination changed. Reopen the report to review the latest grades.")
        choice["marks"] = marks[cid]
        choice["review_token"] = hashlib.sha256(":".join([cid, *revisions[cid]]).encode()).hexdigest()


def _fillable(cur, class_id: str, teacher_id: str, key: str) -> str:
    """The column an import may fill: one the teacher added, or an earlier import made. A sheet's column and one read
    from IXL are not."""
    ident = _destination_id(key)
    cur.execute("SELECT column_id::text, source FROM gradebook_columns WHERE column_id = %s::uuid AND class_id = %s::uuid "
                "AND teacher_id = %s::uuid AND assignment_id IS NULL", (ident, class_id, teacher_id))
    row = cur.fetchone()
    if not row or (row["source"] or {}).get("provider") not in (None, "file"):
        raise LookupError("That column is not one an import can fill.")
    return row["column_id"]


def apply(conn, teacher_id: str, class_id: str, site: Optional[str], columns: list[dict], mark_missing: bool,
          today: Optional[date] = None, *, reader_import_id: Optional[str] = None) -> dict:
    """Fill a gradebook column for each chosen column of the file, in one transaction. ``columns`` carry heading,
    title, category, points_possible, out_of, due_date, column_key (or None for a new column) and cells:
    [{student_id, raw}]. A score the teacher typed or an excuse they gave stays. With ``mark_missing`` every student on
    the class list with no score in a column is marked missing there."""
    today = today or date.today()
    site = " ".join(str(site or "").split())[:60] or None
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT student_id::text, active FROM students WHERE class_id = %s::uuid", (class_id,))
        listed = cur.fetchall()
        active = {r["student_id"] for r in listed if r["active"]}
        if {str(c["student_id"]) for column in columns for c in column["cells"]} - active:
            raise ValueError("A student in this file is not in this class.")
        checked = [{"key": c["column_key"], "expected": c["review_token"], "points_possible": c["points_possible"]}
                   for c in columns if c.get("column_key") and c.get("review_token")]
        attach_reviews(cur, class_id, teacher_id, checked, lock=True)
        if any(c["review_token"] != c["expected"] for c in checked):
            raise ChangedReview("The destination changed. Reopen the report to review the latest grades.")
        out = []
        for column in columns:
            worth, out_of = float(column["points_possible"]), float(column["out_of"])
            title = " ".join(str(column["title"]).split())[:120]
            source = source_for(site, " ".join(str(column["heading"]).split()), out_of, today)
            due = column.get("due_date") or today
            if column.get("column_key"):
                # A column the teacher chose to fill keeps its name, kind and date: only its points and source change.
                column_id = _fillable(cur, class_id, teacher_id, column["column_key"])
                cur.execute("UPDATE gradebook_columns SET points_possible = %s, source = %s, hidden = false "
                            "WHERE column_id = %s::uuid RETURNING title", (worth, Json(source), column_id))
                title = cur.fetchone()["title"] or title
                made = False
            else:
                cur.execute(
                    """INSERT INTO gradebook_columns
                       (column_id, teacher_id, class_id, title, category, points_possible, due_date, source)
                       VALUES (COALESCE(%s::uuid, uuid_generate_v4()), %s::uuid, %s::uuid, %s, %s, %s, %s, %s)
                       ON CONFLICT (column_id) DO NOTHING RETURNING column_id::text""",
                    (reader_import_id, teacher_id, class_id, title, column["category"], worth, due, Json(source)),
                )
                created = cur.fetchone()
                if not created:
                    # A lost response can be retried without adding grades a second time.
                    cur.execute(
                        """SELECT title FROM gradebook_columns WHERE column_id = %s::uuid
                           AND teacher_id = %s::uuid AND class_id = %s::uuid AND source->>'site' = %s""",
                        (reader_import_id, teacher_id, class_id, READER_TABLE_SITE),
                    )
                    prior = cur.fetchone()
                    if not prior:
                        raise LookupError("This score-table import is unavailable. Open the source report again.")
                    out.append({"key": f"c:{reader_import_id}", "title": prior["title"], "new": False, "filled": 0,
                                "missing": 0, "kept": 0, "not_scores": 0})
                    continue
                column_id = created["column_id"]
                made = True
            cur.execute("SELECT student_id::text, detail FROM gradebook_marks WHERE column_id = %s::uuid", (column_id,))
            typed = {r["student_id"] for r in cur.fetchall() if r["detail"] is None}
            scores, words = {}, {}
            for cell in column["cells"]:
                sid, raw = str(cell["student_id"]), " ".join(str(cell.get("raw") or "").split())[:40]
                points = points_for(raw, out_of, worth)
                if points is None:
                    words[sid] = raw
                else:
                    scores[sid] = (points, raw)
            filled = missing = kept = 0
            targets = set(scores) | ((active - set(scores)) if mark_missing else set())
            for sid in sorted(targets):
                if sid in typed:
                    kept += 1                           # the teacher's own: theirs to change
                    continue
                if sid in scores:
                    status, points = "score", scores[sid][0]
                    detail = {"source": "file", "site": site, "raw": scores[sid][1], "out_of": out_of,
                              "read": today.isoformat()}
                else:
                    status, points = "missing", None
                    detail = {"source": "file", "site": site, "raw": words.get(sid, ""), "read": today.isoformat()}
                cur.execute(
                    """INSERT INTO gradebook_marks (teacher_id, column_id, student_id, status, points, detail)
                       VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s)
                       ON CONFLICT (column_id, student_id) DO UPDATE SET status = EXCLUDED.status, points = EXCLUDED.points,
                         detail = EXCLUDED.detail, updated_at = NOW()
                       WHERE gradebook_marks.detail IS NOT NULL""",
                    (teacher_id, column_id, sid, status, points, Json(detail)),
                )
                if not cur.rowcount:
                    kept += 1
                elif status == "score":
                    filled += 1
                else:
                    missing += 1
            out.append({"key": f"c:{column_id}", "title": title, "new": made, "filled": filled, "missing": missing,
                        "kept": kept, "not_scores": sum(1 for sid in words if sid not in scores)})
        conn.commit()
        return {"site": site, "columns": out}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
