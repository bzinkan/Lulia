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

Two kinds of file are known by their headings. i-Ready's lesson file becomes a column a week (the lessons each
student passed against the class's goal) and a column for each lesson the teacher assigned, because a column a lesson
would be a hundred columns of a student or two. A test's levels (a scale score, a percentile, a Lexile) are never
offered: they say where a student stands, and are not grades. An i-Ready Diagnostic file is refused for that reason.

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
from datetime import date, datetime, timedelta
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
LEVELS_ONLY = ("Lulia found the students, but the numbers in that file are test levels (scale scores, percentiles and "
               "the like). They say what level a student is working at. They are not grades, so Lulia does not put "
               "them in the gradebook.")
IREADY_DIAGNOSTIC = ("This is an i-Ready Diagnostic file. Its numbers are scale scores and placement levels: they say "
                     "what level a student is working at. They are not grades, so Lulia does not put them in the "
                     "gradebook. For gradebook scores, download Personalized Instruction by Lesson from i-Ready and "
                     "choose that file.")
NO_HEADINGS = "Lulia found no headings in that file to send."
IREADY = "i-Ready"
IREADY_GOAL = 2             # lessons passed in a week, until the teacher says otherwise
IREADY_WORTH = 10.0         # what a week is worth to start with, as an IXL skill is
HEADINGS_A_DAY = 10         # files a teacher can send the headings of in a day
MAX_HEADINGS = 250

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
               "birthday", "birthdate", "dob", "age", "rank", "ranking", "place", "position"}
# A test's level: where a student stands on a scale or against other students. A measure, never a grade, so a column
# of them is never offered for the gradebook (a 516 scale score is not 516 points).
LEVEL_WORDS = {"percentile", "percentiles", "stanine", "stanines", "lexile", "quantile", "rit", "nce", "grouping"}
LEVEL_PARTS = ("scalescore", "scaledscore", "percentile", "stanine", "lexile", "quantile", "gradeequivalent",
               "growthmeasure", "typicalgrowth", "stretchgrowth", "standarderror")
LEVEL_HEADS = {"ritscore", "testritscore", "ge"}
# The grade a lesson or a student is at, which a heading with "grade" in it can mean instead of a score.
GRADE_LEVEL_HEADS = {"grade level", "grade lvl", "student grade", "lesson grade", "lesson grade level", "lesson level",
                     "enrolled grade", "current grade"}
GRADE_LETTERS = {"k", "pk", "tk", "kg", "prek", "pre k", "kindergarten"}
SCORE_WORDS = {"score", "scores", "percent", "percentage", "pct", "points", "pts", "result", "results", "accuracy",
               "mark", "marks", "smartscore", "overall", "final", "grade", "mastery", "proficiency", "total"}
# In a file with a row a try and more than one column of numbers, a heading with one of these is the score.
PLAIN_SCORE_WORDS = {"score", "scores", "percent", "percentage", "pct", "points", "pts", "result", "results",
                     "accuracy", "smartscore"}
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


def share(raw, out_of: Optional[float], cap: bool = False) -> Optional[float]:
    """The part of full marks a score is: "85%" is 0.85, "8/10" is 0.8, and 17 out of 20 is 0.85. With ``cap`` what
    it is out of is a goal, and passing the goal is full marks and no more (3 lessons against a goal of 2)."""
    got = parse(raw)
    if got is None:
        return None
    kind, value, whole = got
    if kind == "percent":
        part = value / 100
    elif kind == "fraction":
        part = value / whole
    elif out_of and out_of > 0:
        part = value / out_of
    else:
        return None
    return min(part, 1.0) if cap else part


def tenths(value: float) -> float:
    """Half up to one decimal place, the way a teacher rounds (7.25 is 7.3)."""
    return math.floor(value * 10 + 0.5 + 1e-9) / 10


def points_for(raw, out_of: Optional[float], worth: float, cap: bool = False) -> Optional[float]:
    """The points a score earns in a column worth ``worth``; None when it is not a score."""
    part = share(raw, out_of, cap)
    if part is None:
        return None
    return min(tenths(part * float(worth)), MAX_POINTS)


def _out_of_from_head(head: str) -> Optional[float]:
    match = _OUT_OF_HEAD.search(" ".join(str(head or "").lower().split()))
    if not match:
        return None
    value = float(match.group(1) or match.group(2))
    return value if 0 < value <= 100000 else None


def is_level_head(head: str) -> bool:
    """A folded heading that names a test's level: a scale score, a percentile, a Lexile, a growth measure."""
    squashed = head.replace(" ", "")
    return bool(set(head.split()) & LEVEL_WORDS) or squashed in LEVEL_HEADS or any(p in squashed for p in LEVEL_PARTS)


def _never_score(head: str, filled: list[str]) -> bool:
    words = set(head.split())
    if words & NEVER_WORDS or head in GRADE_LEVEL_HEADS or is_level_head(head) or head in {
            "student number", "student no", "number", "no", "perm", "local id", "permanent id"}:
        return True
    if "grade" in words and any(fold(v) in GRADE_LETTERS for v in filled):
        return True                                     # K beside 1 to 5: the grade a lesson is at, not a score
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


def iready_kind(heads: list[str]) -> Optional[str]:
    """"lessons" for i-Ready's Personalized Instruction by Lesson export and "diagnostic" for either Diagnostic
    export, told from the folded headings alone: the file's name can be anything."""
    if {"lesson name", "passed or not passed", "completion date", "score"} <= set(heads):
        return "lessons"
    if any("overall scale score" in h for h in heads) and any("overall placement" in h for h in heads):
        return "diagnostic"
    return None


def _subject_family(text: Optional[str]) -> Optional[str]:
    """"math" or "reading" for a class's subject or i-Ready's Subject column; None for anything else."""
    folded = fold(text or "")
    words = set(folded.split())
    if words & {"math", "maths", "mathematics", "algebra", "geometry"}:
        return "math"
    if words & {"reading", "ela", "english", "literacy"} or "language arts" in folded:
        return "reading"
    return None


def _iready_lessons(heads: list[str], lines: list[tuple[str, list[str]]], people: list[dict], where: dict,
                    subject: Optional[str], roles: dict) -> dict:
    """i-Ready's lesson file as gradebook columns. Most of its lessons are each student's own path, so a column a
    lesson would be a hundred columns with a student or two in each. Instead there is one column a week, holding the
    lessons each student passed that week against a goal, and one for each lesson the teacher assigned, holding the
    best score. A student who finished no lesson in a week has nothing in that week: that is missing work, which the
    teacher decides about, where a student who finished lessons and passed none has a 0."""
    at: dict[str, int] = {}
    for i, head in enumerate(heads):
        at.setdefault(head, i)
    get = lambda row, head: row[at[head]].strip() if head in at and at[head] < len(row) else ""   # noqa: E731
    weeks: dict[tuple[date, str], dict[str, set]] = {}
    lessons: dict[tuple[str, str], dict] = {}
    undated = 0
    for person, row in lines:
        name = " ".join(get(row, "lesson name").split())[:200]
        if not name:
            continue
        day = day_of(get(row, "completion date"))
        if day is None:
            undated += 1
            continue
        topic = " ".join(get(row, "subject").split())[:40]
        key = (topic, fold(get(row, "lesson id")) or fold(name))
        passed = weeks.setdefault((day - timedelta(days=day.weekday()), topic), {}).setdefault(person, set())
        if fold(get(row, "passed or not passed")) == "passed":
            passed.add(key[1])                          # a lesson passed twice in a week is one lesson
        lesson = lessons.setdefault(key, {"name": name, "lines": [], "assigned": set(), "last": day})
        lesson["lines"].append((person, row))
        lesson["last"] = max(lesson["last"], day)
        if get(row, "teacher assigned lesson").upper() in {"Y", "YES", "TRUE"}:
            lesson["assigned"].add(person)

    family = _subject_family(subject)
    fits = lambda topic: family is None or _subject_family(topic) in (None, family)                # noqa: E731
    columns: list[dict] = []
    more = 0
    for (monday, topic), passed in sorted(weeks.items(), key=lambda kv: (-kv[0][0].toordinal(), kv[0][1])):
        if len(columns) >= MAX_COLUMNS:
            more += 1
            continue
        label = f"{topic} lessons passed" if topic else "Lessons passed"
        columns.append({
            "id": f"w{len(columns) + 1}", "part": "week", "subject": topic,
            # The heading is how a later file finds this week's column again, so it carries the whole date.
            "heading": f"{label}, week of {monday.isoformat()}", "title": f"{label}, week of {monday:%b} {monday.day}",
            "kind": "number", "out_of": float(IREADY_GOAL), "sure": True, "plain": True, "cap": True,
            "worth": IREADY_WORTH, "scores": len(passed), "not_scores": 0, "default": fits(topic),
            "values": {person: str(len(done)) for person, done in passed.items()}, "tries": {},
            "date": (monday + timedelta(days=4)).isoformat(),
        })
    students = len({person for person, _ in lines})
    listed = 0
    for (topic, _), lesson in sorted(lessons.items(), key=lambda kv: (-kv[1]["last"].toordinal(), kv[1]["name"])):
        if not lesson["assigned"]:
            continue
        values, tries = _best(lesson["lines"], lambda row: get(row, "score"), 100.0)
        scores = sum(1 for raw in values.values() if parse(raw))
        if not scores:
            continue
        listed += 1
        if len(columns) >= MAX_COLUMNS:
            more += 1
            continue
        columns.append({
            "id": f"l{listed}", "part": "lesson", "subject": topic, "heading": lesson["name"],
            "title": lesson["name"][:120], "kind": "number", "out_of": 100.0, "sure": True, "plain": True,
            "scores": scores, "not_scores": len(values) - scores, "values": values, "tries": tries,
            # Assigned to a few students is a small group's work: offered, and ticked only by the teacher.
            "default": fits(topic) and 2 * len(lesson["assigned"]) >= students, "assigned": len(lesson["assigned"]),
            "date": lesson["last"].isoformat(),
        })
    topics = sorted({topic for _, topic in weeks if topic})
    roles = {**roles, **{at[h]: label for h, label in (("lesson name", "activity"), ("score", "scores"),
                                                       ("completion date", "date")) if h in at}}
    return {"layout": "iready", "score_columns": [], "score_column": None, "columns": columns, "more_columns": more,
            "people": people, "header_row": where["header"] + 1, "left_out": [], "_roles": roles,
            "iready": {"goal": IREADY_GOAL, "weeks": len(weeks), "lessons": len(lessons), "listed": listed,
                       "undated": undated, "subjects": topics,
                       "other_subjects": [topic for topic in topics if not fits(topic)],
                       "class_subject": " ".join(str(subject or "").split())[:60] if family else None}}


def _read(rows: list[list[str]], where: dict, filename: str, score_column: Optional[int],
          subject: Optional[str] = None) -> dict:
    optionc = filename.casefold() == OPTIONC_BOOKMARK
    header = rows[where["header"]]
    heads = [fold(c) for c in header]
    iready = None if optionc else iready_kind(heads)
    if iready == "diagnostic":
        raise FileProblem(IREADY_DIAGNOSTIC)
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
    roles = {c: label for c, label in ((where["name"], "name"), (where["last"], "last name"),
                                       (where["first"], "first name"), (id_col, "id"), (date_col, "date"),
                                       (activity_col, "activity")) if c is not None}
    if iready == "lessons":
        return _iready_lessons(heads, lines, list(people.values()), where, subject, roles)

    head_of = lambda i: (header[i].strip() if i < len(header) else "") or f"Column {i + 1}"   # noqa: E731
    cell = lambda i: (lambda row: row[i] if i < len(row) else "")                              # noqa: E731
    candidates = []
    levels = []
    for i in range(width):
        if i in skip:
            continue
        values = [cell(i)(row) for _, row in lines]
        if not optionc and i < len(heads) and is_level_head(heads[i]) and any(str(v or "").strip() for v in values):
            levels.append(i)                            # a test's level ("214", "820L"): said to the teacher, never offered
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
                raise FileProblem("Lulia couldn't read the assignment details. Reopen the gradebook in OptionC and try the import again.") from exc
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

    roles.update({i: "scores" for i, _ in candidates})
    roles.update({i: "a test level, left out" for i in levels})
    out = {"layout": "wide", "score_columns": [], "score_column": None, "columns": [], "more_columns": 0,
           "people": list(people.values()), "header_row": where["header"] + 1,
           "left_out": [head_of(i)[:80] for i in levels[:12]], "_roles": roles}
    if optionc:
        keys = {(unicodedata.normalize("NFKC", c["title"]).casefold(), c["date"]) for _, c in candidates}
        if len(keys) != len(candidates):
            raise FileProblem("Two OptionC assignments have the same title and due date. Check them and try again.")
        out["optionc_export"] = True
    if activity_col is not None and candidates:
        # "Score" beats "Final grade" or "Total" wherever it sits in the row.
        by_default = sorted((i for i, p in candidates if p["default"]),
                            key=lambda i: (i >= len(heads) or not set(heads[i].split()) & PLAIN_SCORE_WORDS, i))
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


def read_scores(content: bytes, filename: str, roster: list[dict], score_column: Optional[int] = None,
                subject: Optional[str] = None) -> dict:
    """What the file holds, ready for the teacher to check: the students paired with the class list where code can
    tell, and the columns of scores. ``roster`` rows carry ``student_id`` and ``display_name``. ``subject`` is the
    class's, so a file with two subjects in it starts with only the class's own ticked."""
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
            reading = _read(rows, where, filename, score_column, subject)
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
        raise FileProblem(LEVELS_ONLY if found.get("left_out") else NO_SCORES)
    found.pop("_roles", None)
    optionc = bool(found.get("optionc_export"))
    found["people"] = _match_people(found["people"], roster, exact=optionc)
    found["hint"] = None if optionc else hint
    found["site"] = "OptionC" if optionc else IREADY if found["layout"] == "iready" else site_from(filename)
    return found


def keep_goal(reading: dict, earlier: list[dict]) -> None:
    """A class keeps its goal: the weeks of an i-Ready file start from the goal, and the points, that the class's
    newest i-Ready week was imported with. ``earlier`` is ``imported_columns``, newest first."""
    if reading.get("layout") != "iready":
        return
    last = next((e for e in earlier if e.get("cap") and e.get("out_of") and fold(e.get("site") or "") == fold(IREADY)),
                None)
    if last is None:
        return
    goal = float(last["out_of"])
    reading["iready"]["goal"] = int(goal) if goal == int(goal) else goal
    for column in reading["columns"]:
        if column.get("part") == "week":
            column["out_of"] = goal
            column["worth"] = last.get("points_possible") or column["worth"]


# ---------------------------------------------------------------------------
# A file's headings, for Lulia to learn a layout from
# ---------------------------------------------------------------------------
WRONG = {"column": "It read the wrong column", "left_out": "It left out my scores", "names": "It did not find my students",
         "refused": "It would not read the file", "other": "Something else"}
# Words a heading is built from. A heading leaves only when it has one of them: one with none cannot be told from a
# person's name by code. Words that are also given names (Mark, Max, Norm) are left out on purpose.
_FILLER = frozenset("a an and are as at by for from in is it its my no not of on or out per that the this to up with your".split())
HEADING_WORDS = (frozenset(
    word for group in (NAME_HEADS, LAST_HEADS, FIRST_HEADS, ID_HEADS, ACTIVITY_HEADS, DATE_WORDS, NEVER_WORDS,
                       LEVEL_WORDS, SCORE_WORDS, GENERIC, NOT_A_PERSON, GRADE_LEVEL_HEADS)
    for head in group for word in head.split()) | frozenset("""
    academic accuracy activities aloud annual answered arts assessments assigned assignments attempt attempted attempts
    average avg baseline best class classes code complete completed completion correct count current data day days
    diagnostic domains due duration earned economically ela end ended english enrolled equivalent error fail failed
    final finish flag gain gender goal grades growth highest hispanic incorrect instruction instructional items kind
    language latest latino learner lessons level levels literacy lowest mastered math mathematics maximum mean measure
    median migrant minimum missed modules most name names number numbers objective objectives operations overall
    pass passed percentage personalized placement possible practice proficient progress quarter question questions
    quizzes race range rate raw reading recent relative remaining response responses right rush scale scaled science
    semester sex skills social special standards start state status stretch studies subjects submission task tasks
    term tests tier time title topic topics total totals tries try type typical units usage week weeks window writing
    wrong""".split())) - _FILLER - {"mark", "marks", "max", "min", "norm", "read", "may", "will", "art", "grant"}


def _said_words(text: str) -> set[str]:
    """A text's words for finding a name in it: "Reed's" is both "reeds" and "reed"."""
    return set(fold(text).split()) | set(fold(re.sub(r"['’]", " ", text)).split())


def _safe_heading(raw, class_names: list[frozenset], strict: bool) -> str:
    """One heading as it may leave: itself, or what kind of thing stood there. An email, a number, a date and a
    name on the class list never leave, and neither do words code cannot tell from a name. ``strict`` is for a row
    Lulia is not sure is the heading row (it may be a row of students): then every word must be a known one."""
    text = " ".join(str(raw or "").split())[:80]
    if not text:
        return ""
    if "@" in text:
        return "(email)"
    if _DATEISH.match(text) or _TIMEISH.match(text):
        return "(date)"
    lettered = {w for w in fold(text).split() if re.search(r"[a-z]", w)}
    if parse(text) is not None or not lettered:
        return "(number)"
    if any(name <= _said_words(text) for name in class_names):
        return "(name)"
    known = lettered & HEADING_WORDS
    if not known or (strict and known | (lettered & _FILLER) != lettered):
        return "(words)"
    return text


def heading_report(content: bytes, filename: str, roster: list[dict], subject: Optional[str] = None) -> dict:
    """What Send Lulia this file's headings sends, worked out here from the file itself so the page cannot add to it:
    the heading row of each table, what Lulia took each column for, and counts. Nothing under the heading row is
    copied, so no score and no row of students leaves; the file's name and its sheets' names do not leave either.
    ``roster`` may hold students no longer on the list (``active`` false): their names are hidden like any other."""
    class_names = [name for name in (frozenset(sg.name_words(s.get("display_name") or "")) for s in roster) if name]
    sheets = tables(content, filename)
    found = []
    for _, rows in sheets[:4]:
        where = find_heading(rows)
        index = where["header"] if where else next(
            (i for i, row in enumerate(rows[:25]) if sum(bool(c.strip()) for c in row) >= 2), None)
        if index is None:
            continue
        roles, layout = {}, None
        if where:
            try:
                reading = _read(rows, where, filename, None, subject)
                roles, layout = reading.get("_roles") or {}, reading["layout"]
            except FileProblem:
                pass                                    # what Lulia said about the file is in "read" below
        cells = [_safe_heading(c, class_names, strict=not where) for c in rows[index][:MAX_HEADINGS]]
        while cells and not cells[-1]:
            cells.pop()
        found.append({"rows_under": max(len(rows) - index - 1, 0), "sure": bool(where), "layout": layout,
                      "headings": [{"text": text, "role": roles.get(i)} for i, text in enumerate(cells)]})
    if not any(table["headings"] for table in found):
        raise FileProblem(NO_HEADINGS)
    try:
        reading = read_scores(content, filename, [s for s in roster if s.get("active", True)], None, subject)
        read = {"layout": reading["layout"], "site": reading["site"], "students": len(reading["people"]),
                "paired": sum(1 for p in reading["people"] if p.get("student_id")),
                "columns": len(reading["columns"]), "more_columns": reading["more_columns"]}
    except FileProblem as problem:
        read = {"problem": str(problem)}
    kind = "Excel" if (filename or "").lower().endswith(".xlsx") or content[:2] == b"PK" else "CSV"
    return {"kind": kind, "sheets": len(sheets), "tables": found, "read": read}


def safe_site(site: Optional[str], roster: list[dict]) -> Optional[str]:
    """The site the teacher typed, unless it holds a name on the class list."""
    text = " ".join(str(site or "").split())[:60]
    words = _said_words(text)
    names = (frozenset(sg.name_words(s.get("display_name") or "")) for s in roster)
    return None if not text or "@" in text or any(name and name <= words for name in names) else text


def heading_ticket(report: dict, wrong: Optional[str], site: Optional[str]) -> tuple[str, str]:
    """(subject, message) of the note a sent file's headings are filed as. Built from ``heading_report`` alone."""
    read = report["read"]
    site = site or read.get("site")
    count = sum(len(table["headings"]) for table in report["tables"])
    lines = [f"What the teacher said: {WRONG.get(wrong or '', 'Nothing chosen')}",
             f"File: {report['kind']}, {report['sheets']} sheet(s). Site: {site or 'not said'}."]
    if read.get("problem"):
        lines.append(f"Lulia refused it: {read['problem']}")
    else:
        lines.append(f"Lulia read it as: {read['layout']} layout, {read['students']} students ({read['paired']} paired), "
                     f"{read['columns']} columns offered, {read['more_columns']} more not shown.")
    for number, table in enumerate(report["tables"], start=1):
        sure = "heading row found" if table["sure"] else "no heading row found, first row shown with unknown words hidden"
        lines.append("")
        lines.append(f"Table {number}: {sure}; {table['rows_under']} rows under it; layout {table['layout'] or 'none'}.")
        for position, heading in enumerate(table["headings"], start=1):
            role = f"   <- {heading['role']}" if heading.get("role") else ""
            lines.append(f"{position}. {heading['text'] or '(blank)'}{role}")
    return f"File layout: {site or 'a report file'} ({report['kind']}, {count} headings)"[:200], "\n".join(lines)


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
def source_for(site: Optional[str], heading: str, out_of: float, today: date, cap: bool = False) -> dict:
    """What a column remembers of the file it came from. ``cap`` marks one whose scores are counted against a goal."""
    return {"provider": "file", "site": site, "heading": heading[:200], "out_of": out_of, "read": today.isoformat(),
            **({"cap": True} if cap else {})}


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
             "out_of": (r["source"] or {}).get("out_of"), "cap": bool((r["source"] or {}).get("cap")),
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
    [{student_id, raw}], and ``cap`` when what it is out of is a goal. A score the teacher typed or an excuse they
    gave stays. With ``mark_missing`` every student on the class list with no score in a column is marked missing
    there."""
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
            worth, out_of, cap = float(column["points_possible"]), float(column["out_of"]), bool(column.get("cap"))
            title = " ".join(str(column["title"]).split())[:120]
            source = source_for(site, " ".join(str(column["heading"]).split()), out_of, today, cap)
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
                points = points_for(raw, out_of, worth, cap)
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
                              "read": today.isoformat(), **({"cap": True} if cap else {})}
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
