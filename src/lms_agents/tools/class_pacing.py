"""Teacher-owned pacing metadata. Imports never store a file or call a model."""
from __future__ import annotations

import csv
import io
import re
from contextlib import closing, contextmanager
from datetime import date
from urllib.parse import urlsplit
from uuid import uuid4

from src.lms_agents.tools.grade_levels import grade_overlap_sql
from src.lms_agents.tools.standards_match import CODE_KEY_SQL, code_key, standards_subject

FEATURE_KEY = "class_pacing"
MAX_CSV_CHARS = 250_000
MAX_CSV_LESSONS = 500
MAX_UNITS = 100
MAX_LESSONS = 1_000
MAX_PERIODS = 30
_CSV_REQUIRED = {"unit", "title", "objective", "periods"}
_CSV_FIELDS = _CSV_REQUIRED | {"target_standards", "review_standards", "hmh_url", "kind"}
# A teacher's own pacing sheet names its columns its own way (Phase 74). Each field
# takes the first column whose header is one of these; other columns are ignored.
# Only a unit and a lesson are needed: a missing objective is the lesson's title and
# missing periods are one.
_HEADER_NAMES = {
    "unit": ("unit", "unit name", "unit title", "module", "module name", "chapter", "unit/module", "topic area", "strand"),
    "title": ("title", "lesson", "lesson title", "lesson name", "topic", "lesson topic", "lessons", "skill"),
    "objective": ("objective", "objectives", "learning target", "learning targets", "learning objective", "i can",
                  "i can statement", "i can statements", "goal", "description", "focus"),
    "periods": ("periods", "days", "class periods", "number of days", "# of days", "# days", "days needed",
                "duration", "length"),
    "target_standards": ("target_standards", "target standards", "standards", "standard", "ccss", "standards addressed",
                         "state standards", "state standard", "codes", "standard codes"),
    "review_standards": ("review_standards", "review standards", "spiral review"),
    "hmh_url": ("hmh_url", "hmh url", "hmh link"),
    "kind": ("kind", "type", "lesson type"),
    "planned_date": ("planned_date", "date", "dates", "week", "week of", "start date", "start", "taught on"),
}
_HEADER_ROWS = 10
_MONTHS = {name: number for number, names in enumerate((
    ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"),
    ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
    ("dec", "december"),
), start=1) for name in names}


def _header_key(value: str) -> str:
    return " ".join(value.strip().strip(":").lower().replace("_", " ").split())


def _header_map(fields: list[str]) -> dict[str, int] | None:
    """Column index of each field this header names, or None when it names no unit and lesson."""
    found: dict[str, int] = {}
    for index, field in enumerate(fields):
        key = _header_key(field)
        for name, aliases in _HEADER_NAMES.items():
            if name not in found and key in {_header_key(alias) for alias in aliases}:
                found[name] = index
                break
    return found if {"unit", "title"} <= found.keys() else None


def school_year_start(today: date | None = None) -> int:
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


def planned_date(value: str, first_year: int) -> str | None:
    """The first date a pacing cell names, as YYYY-MM-DD: 2026-12-01, 12/1/2026, 12/1, Dec 1."""
    value = value.strip()
    if not value:
        return None
    if match := re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", value):
        year, month, day = (int(part) for part in match.groups())
    elif match := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", value):
        month, day = int(match.group(1)), int(match.group(2))
        year = int(match.group(3)) if match.group(3) else None
        if year is not None and year < 100:
            year += 2000
    elif match := re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})\b", value):
        month, day, year = _MONTHS.get(match.group(1).lower()), int(match.group(2)), None
        if month is None:
            return None
    else:
        return None
    if year is None:
        year = first_year if month >= 7 else first_year + 1
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None
_ED_FRAGMENT = re.compile(
    r"/(?:discover/[A-Za-z0-9_-]+|allResources/[A-Za-z0-9_-]+/pCID/[A-Fa-f0-9]{32})"
)


class PacingProblem(ValueError):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def _required_text(value: str, field: str, limit: int) -> str:
    value = " ".join(value.split())
    if not value or len(value) > limit:
        raise PacingProblem(f"{field} must contain 1 to {limit} characters.")
    return value


def safe_hmh_url(value: str | None) -> str | None:
    """Allow a normal Ed bookmark only, with neither URL credentials nor queries."""
    if not value or not (value := value.strip()):
        return None
    if not re.fullmatch(r"[!-~]+", value) or "\\" in value:
        raise PacingProblem("Use a link to an HMH Ed lesson or program.")
    try:
        url = urlsplit(value)
    except ValueError:
        raise PacingProblem("Use a link to an HMH Ed lesson or program.") from None
    if (
        url.scheme != "https"
        or url.netloc.lower() not in {"hmhco.com", "www.hmhco.com"}
        or url.path != "/ui/"
        or "?" in value
        or not _ED_FRAGMENT.fullmatch(url.fragment)
    ):
        raise PacingProblem("Use a link to an HMH Ed lesson or program.")
    return value


def _codes(values: list[str]) -> list[str]:
    values = list(dict.fromkeys(value.strip() for value in values if value.strip()))
    if len(values) > 20 or any(len(value) > 80 for value in values):
        raise PacingProblem("Enter at most 20 standards codes, up to 80 characters each.")
    return values


def _lesson(value: dict) -> dict:
    periods = value["periods"]
    if not 1 <= periods <= MAX_PERIODS:
        raise PacingProblem(f"Estimated periods must be between 1 and {MAX_PERIODS}.")
    kind = value.get("kind") or "lesson"
    if kind not in {"lesson", "assessment"}:
        raise PacingProblem("Kind must be lesson or assessment.")
    return {
        "id": value.get("id") or str(uuid4()),
        "title": _required_text(value["title"], "Lesson title", 160),
        "objective": _required_text(value["objective"], "Objective", 600),
        "periods": periods,
        "target_standards": _codes(value.get("target_standards", [])),
        "review_standards": _codes(value.get("review_standards", [])),
        "hmh_url": safe_hmh_url(value.get("hmh_url")),
        "kind": kind,
        "archived": value.get("archived", False),
        **({"source": "google_drive"} if value.get("source") == "google_drive" else {}),
        **({"planned_date": value["planned_date"]} if _iso_date(value.get("planned_date")) else {}),
        **({"planned_dates": dates} if (dates := _planned_dates(value.get("planned_dates"), periods)) else {}),
    }


def _planned_dates(value, periods: int) -> list[str] | None:
    """Every day a calendar dates one lesson on (Phase 83), when there is one per period."""
    if not isinstance(value, list) or len(value) < 2 or len(value) != periods:
        return None
    if not all(_iso_date(day) for day in value) or sorted(set(value)) != value:
        return None
    return list(value)


def _iso_date(value) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


_ASSESSMENT = re.compile(r"\b(test|quiz|assessment|exam|check ?point|cfa)\b", re.I)


def _kind(value: str, title: str = "") -> str:
    """lesson or assessment: from a Kind/Type column, else from a title like "Module 3 Quiz"."""
    value = value.strip().lower()
    if value in {"lesson", "assessment"}:
        return value
    if value:
        return "assessment" if _ASSESSMENT.search(value) else "lesson"
    return "assessment" if _ASSESSMENT.search(title) else ""


def _csv_row(row: dict, first_year: int) -> tuple[str, dict]:
    raw_periods = (row.get("periods") or "").strip()
    if not raw_periods:
        periods = 1
    elif raw_periods.isdigit() or (raw_periods.startswith("-") and raw_periods[1:].isdigit()):
        periods = int(raw_periods)
    elif match := re.search(r"\d+", raw_periods):
        periods = int(match.group())
    else:
        raise PacingProblem("Estimated periods must be a whole number.")
    name = _required_text(row.get("unit") or "", "Unit name", 160)
    title = " ".join((row.get("title") or "").split())
    lesson = _lesson({
        **row,
        "title": title,
        "objective": (row.get("objective") or "").strip() or title,
        "periods": periods,
        "kind": _kind(row.get("kind", ""), title),
        "target_standards": re.split(r"[,;]", row.get("target_standards", "")),
        "review_standards": re.split(r"[,;]", row.get("review_standards", "")),
        "planned_date": planned_date(row.get("planned_date") or "", first_year),
    })
    return name, lesson


def parse_import(csv_text: str, validate_standards=None, *, today: date | None = None) -> dict:
    """Parse an editable draft. Invalid rows are reported by source line.

    The header may sit below a title row or two, columns may use the teacher's own
    names, and a unit cell may be left blank under the first lesson of its unit.
    """
    units: dict[str, dict] = {}
    errors = []
    first_year = school_year_start(today)
    reader = csv.reader(io.StringIO(csv_text.removeprefix("\ufeff")), strict=True)
    try:
        columns = None
        for _ in range(_HEADER_ROWS):
            header = next(reader, None)
            if header is None:
                break
            if columns := _header_map(header):
                break
        if not columns:
            return {"units": [], "errors": [{"row": 1, "message":
                "Lulia needs a Unit column and a Lesson (or Title) column. Objective, days, standards and dates are optional."}]}
        next_row = reader.line_num + 1
        lesson_count = 0
        last_unit = ""
        for values in reader:
            row_number, next_row = next_row, reader.line_num + 1
            if not any(value.strip() for value in values):
                continue
            row = {name: values[index] if index < len(values) else "" for name, index in columns.items()}
            if not row["title"].strip():
                continue   # a heading, a note or a blank week: not a lesson
            row["unit"] = row["unit"].strip() or last_unit
            last_unit = row["unit"]
            lesson_count += 1
            if lesson_count > MAX_CSV_LESSONS:
                errors.append({"row": row_number, "message": f"Import up to {MAX_CSV_LESSONS} lessons at a time."})
                break
            try:
                name, lesson = _csv_row(row, first_year)
                key = name.casefold()
                if key not in units:
                    if len(units) >= MAX_UNITS:
                        raise PacingProblem(f"A pacing map holds up to {MAX_UNITS} units.")
                    units[key] = {"id": str(uuid4()), "name": name, "lessons": []}
                units[key]["lessons"].append((row_number, lesson))
            except PacingProblem as exc:
                errors.append({"row": row_number, "message": str(exc)})
    except csv.Error:
        errors.append({"row": max(1, reader.line_num), "message": "Check the CSV quotation marks and column breaks."})

    if validate_standards:
        validate_standards(units, errors)
    result = [{**unit, "lessons": [lesson for _, lesson in unit["lessons"]]}
              for unit in units.values() if unit["lessons"]]
    if not result and not errors:
        errors.append({"row": 2, "message": "Enter at least one lesson."})
    return {"units": result, "errors": sorted(errors, key=lambda error: error["row"])}


def _kept_dates(lesson: dict, saved: dict) -> dict:
    """The stored days of a lesson whose draft names none. Every day of a lesson (``planned_dates``) is kept only
    while there is still one per period."""
    if lesson.get("planned_date") or lesson.get("planned_dates"):
        return {}
    kept = {"planned_date": saved["planned_date"]} if _iso_date(saved.get("planned_date")) else {}
    if dates := _planned_dates(saved.get("planned_dates"), lesson.get("periods")):
        kept["planned_dates"] = dates
    return kept


def reconcile_units(draft: list[dict], existing: list[dict], *, keep_dates: bool = True) -> list[dict]:
    """Keep durable lesson progress when a definition is edited or archived.

    The Curriculum editor sends no dates, so a lesson keeps the ones its Drive calendar gave it. A Drive re-sync
    turns ``keep_dates`` off: its calendar is the whole word on dates, including a date it no longer has.
    """
    saved_lessons = {lesson["id"]: lesson for unit in existing for lesson in unit["lessons"]}
    saved_ids = set()
    by_unit: dict[str, dict] = {}
    for unit in draft:
        if unit["id"] in by_unit:
            raise PacingProblem("Each unit needs a distinct ID.")
        lessons = []
        for lesson in unit["lessons"]:
            if lesson["id"] in saved_ids:
                raise PacingProblem("Each lesson needs a distinct ID.")
            saved_ids.add(lesson["id"])
            saved = saved_lessons.get(lesson["id"], {})
            lessons.append({
                **lesson,
                **(_kept_dates(lesson, saved) if keep_dates else {}),
                "periods_taught": saved.get("periods_taught", 0),
                "status": saved.get("status", "pending"),
                **({"source": "google_drive"} if saved.get("source") == "google_drive" else {}),
            })
        by_unit[unit["id"]] = {**unit, "lessons": lessons}
    for unit in existing:
        archived = [{**lesson, "archived": True} for lesson in unit["lessons"] if lesson["id"] not in saved_ids]
        if archived:
            current = by_unit.setdefault(unit["id"], {**unit, "lessons": []})
            current["lessons"].extend(archived)
    return list(by_unit.values())


@contextmanager
def _cursor():
    from psycopg2.extras import RealDictCursor

    from src.lms_agents.tools.db import get_connection

    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        yield cur


def _class_info(cur, class_id: str, teacher_id: str, *, lock: bool = False) -> dict:
    sql = """SELECT c.class_id, c.course_id, c.teacher_id, c.name, c.grade_level, c.subject, t.state_code
               FROM classes c LEFT JOIN teachers t ON t.teacher_id = c.teacher_id
              WHERE c.class_id = %s::uuid"""
    cur.execute(sql + (" FOR UPDATE OF c" if lock else ""), (class_id,))
    row = cur.fetchone()
    if row is None:
        raise PacingProblem("Class not found.", 404)
    if str(row["teacher_id"]) != str(teacher_id):
        raise PacingProblem("This class belongs to another teacher.", 403)
    return row


def _load_stored(cur, class_id: str) -> dict:
    """The map as the teacher saved it, with nothing filled in. Only this is ever written back: writing a filled
    map kept HMH's and Lulia's standards as if the teacher had typed them, so a later reading could not change them."""
    cur.execute("SELECT revision, map_data FROM class_pacing_maps WHERE class_id = %s::uuid", (class_id,))
    row = cur.fetchone()
    if row:
        return {"revision": row["revision"], **row["map_data"]}
    return {"revision": 0, "program": "", "edition": "", "units": []}


def _load(cur, class_id: str) -> dict:
    loaded = _load_stored(cur, class_id)
    if loaded["revision"]:
        # A lesson that names a textbook lesson the teacher's bookmark read takes its HMH link, standards and
        # I Can where it has none of its own (Phase 106); a value the teacher entered is never replaced.
        from src.lms_agents.tools import class_textbook, lesson_standards, textbook_match, textbook_standards
        units = loaded.get("units") or []
        rows, pages, use = class_textbook.textbook_for(cur, class_id)
        class_textbook.enrich_units(units, rows, pages, use, textbook_match.links_for(cur, class_id),
                                    textbook_standards.kept_for(cur, class_id))
        # What is still without standards takes the ones matched from its words, or the teacher's pick (Phase 109).
        lesson_standards.enrich_units(units, lesson_standards.rows_for(cur, class_id))
    return loaded


def load_pacing(class_id: str, teacher_id: str | None = None) -> dict:
    """Return pacing metadata. Internal callers may authorize the class beforehand."""
    with _cursor() as cur:
        if teacher_id is not None:
            _class_info(cur, class_id, teacher_id)
        return _load(cur, class_id)


def made_from(class_id: str, teacher_id: str) -> str | None:
    """"drive", "hmh" or "lulia" when this teacher's class has a pacing map made from their own Drive file, HMH lessons
    (Phase 123) or the lessons Lulia suggested (Phase 145). Next Week always plans from one, so Curriculum shows it
    whether or not the class_pacing switch is on."""
    with _cursor() as cur:
        cur.execute(
            """SELECT CASE WHEN m.map_data ? 'textbook_source' THEN 'hmh' WHEN m.map_data ? 'drive_source' THEN 'drive'
                           WHEN m.map_data ? 'lulia_source' THEN 'lulia' END AS made
                 FROM class_pacing_maps m JOIN classes c ON c.class_id = m.class_id
                WHERE m.class_id = %s::uuid AND c.teacher_id = %s::uuid""",
            (class_id, teacher_id),
        )
        row = cur.fetchone()
        return row["made"] if row else None


def _standard_key(value: str, state: str | None, subject: str) -> str:
    # Ed exposes labels such as OH.Math.6.NS.1 while the state catalog uses 6.NS.1.
    if state:
        prefix = f"{state}.{subject.replace(' ', '')}."
        if value.casefold().startswith(prefix.casefold()):
            value = value[len(prefix):]
    return code_key(value)


def _standards(cur, info: dict, codes: list[str], *, target: bool) -> dict:
    if not codes:
        return {}
    subject = standards_subject(info["subject"])
    state = info["state_code"]
    keys = dict.fromkeys(_standard_key(code, state, subject) for code in codes)
    grade_sql, grade_values = grade_overlap_sql("s.grade_level", info["grade_level"]) if target else ("TRUE", [])
    cur.execute(
        f"""SELECT DISTINCT ON (code_key) {CODE_KEY_SQL} AS code_key, s.code, s.description, s.grade_level
              FROM standards s JOIN standards_frameworks f ON f.framework_id = s.framework_id
             WHERE f.is_active = true AND s.subject ILIKE %s AND {grade_sql}
               AND ((f.tier = 'custom' AND f.uploaded_by = %s::uuid)
                    OR (f.tier = 'state' AND f.state_code = %s)
                    OR f.tier = 'national')
               AND {CODE_KEY_SQL} = ANY(%s)
             ORDER BY code_key, CASE f.tier WHEN 'custom' THEN 1 WHEN 'state' THEN 2 ELSE 3 END,
                      f.priority, f.framework_id, s.standard_id""",
        (subject, *grade_values, str(info["teacher_id"]), state, list(keys)),
    )
    indexed = {row["code_key"]: row for row in cur.fetchall()}
    return {code: indexed[key] for code in codes if (key := _standard_key(code, state, subject)) in indexed}


def known_codes(class_id: str, teacher_id: str, target: list[str], review: list[str]) -> tuple[set[str], set[str]]:
    """The target and review codes the class's standards catalog knows, as written."""
    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        return (set(_standards(cur, info, target, target=True)), set(_standards(cur, info, review, target=False)))


def pacing_standard_wordings(class_id: str, teacher_id: str, codes: list[str], *, any_grade: bool = False) -> dict[str, str]:
    """The wording of each code. ``any_grade`` also finds a code of another grade, which a lesson takes when its
    skill is that grade's (Phase 109: "GCF/LCM" in a 5th grade class is 6.NS.4)."""
    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        found = _standards(cur, info, codes, target=True)
        if any_grade:
            found = {**_standards(cur, info, [code for code in codes if code not in found], target=False), **found}
        return {code: row["description"] for code, row in found.items()}


def _standard_maps(cur, info: dict, lessons: list[dict]) -> dict:
    return {
        field: _standards(
            cur, info, list(dict.fromkeys(code for lesson in lessons for code in lesson[field])),
            target=field == "target_standards",
        )
        for field in ("target_standards", "review_standards")
    }


def _apply_standards(lesson: dict, maps: dict) -> None:
    for field, matches in maps.items():
        missing = [code for code in lesson[field] if code not in matches]
        if missing:
            label = "target" if field == "target_standards" else "review"
            raise PacingProblem(f"Check the {label} standards for {lesson['title']}: {', '.join(missing)}.")
        lesson[field] = list(dict.fromkeys(matches[code]["code"] for code in lesson[field]))
    lesson["review_standards"] = [
        code for code in lesson["review_standards"] if code not in lesson["target_standards"]
    ]


def preview_import(class_id: str, teacher_id: str, csv_text: str) -> dict:
    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id)
        if _load(cur, class_id)["revision"]:
            raise PacingProblem("This class already has a pacing map. Edit its lessons in Lulia.", 409)

        def validate(units, errors):
            maps = _standard_maps(cur, info, [lesson for unit in units.values() for _, lesson in unit["lessons"]])
            for unit in units.values():
                valid = []
                for row, lesson in unit["lessons"]:
                    try:
                        _apply_standards(lesson, maps)
                    except PacingProblem as exc:
                        errors.append({"row": row, "message": str(exc)})
                    else:
                        valid.append((row, lesson))
                unit["lessons"] = valid

        return parse_import(csv_text, validate)


def _check_revision(current: dict, revision: int) -> None:
    if current["revision"] != revision:
        raise PacingProblem("The pacing map changed. Reload it before saving again.", 409)


def _write(cur, class_id: str, revision: int, map_data: dict) -> dict:
    from psycopg2.extras import Json

    cur.execute(
        """INSERT INTO class_pacing_maps (class_id, revision, map_data)
           VALUES (%s::uuid, %s, %s)
           ON CONFLICT (class_id) DO UPDATE SET revision = EXCLUDED.revision, map_data = EXCLUDED.map_data""",
        (class_id, revision + 1, Json(map_data)),
    )
    return {"revision": revision + 1, **map_data}


def _leave_filled_values_out(cur, class_id: str, teacher_id: str, units: list[dict], stored: list[dict], *, typed: bool) -> None:
    """The Curriculum page shows standards HMH or Lulia filled in, and sends them back on every save. A lesson whose
    codes come back as they were shown keeps what the teacher had (none). Codes the teacher changed there (``typed``;
    a Drive re-sync is not typing) are their own from now on, and codes they took out stay out."""
    from src.lms_agents.tools import lesson_standards
    own = {lesson["id"]: lesson for unit in stored for lesson in unit["lessons"]}
    shown = {lesson["id"]: (unit, lesson) for unit in _load(cur, class_id)["units"] for lesson in unit["lessons"]}
    for unit in units:
        for lesson in unit["lessons"]:
            if lesson["id"] not in shown:
                continue
            shown_unit, was = shown[lesson["id"]]
            for field in ("target_standards", "review_standards"):
                before = list(was.get(field) or [])
                if list(lesson[field]) == before:
                    lesson[field] = list(own[lesson["id"]].get(field) or [])
                elif typed and field == "target_standards":
                    lesson_standards.typed_on_curriculum(
                        cur, class_id, teacher_id, shown_unit.get("name"), was.get("title"), emptied=not lesson[field])


def save_pacing(class_id: str, teacher_id: str, draft: dict) -> dict:
    program = _required_text(draft["program"], "Program", 160)
    edition = _required_text(draft["edition"], "Edition", 120)
    units = [
        {"id": unit.get("id") or str(uuid4()), "name": _required_text(unit["name"], "Unit name", 160),
         "lessons": [_lesson(lesson) for lesson in unit["lessons"]]}
        for unit in draft["units"]
    ]
    with _cursor() as cur:
        info = _class_info(cur, class_id, teacher_id, lock=True)
        current = _load_stored(cur, class_id)
        _check_revision(current, draft["revision"])
        book = draft.get("textbook_source")
        typed = draft.get("drive_source") is None and book is None
        _leave_filled_values_out(cur, class_id, teacher_id, units, current["units"], typed=typed)
        units = reconcile_units(units, current["units"], keep_dates=typed)
        # What the teacher chose for a lesson is kept by its words, so it moves with a lesson they reworded.
        from src.lms_agents.tools import lesson_standards, textbook_match
        changes = textbook_match.reworded(current["units"], units)
        textbook_match.follow_rewording(cur, class_id, changes)
        lesson_standards.follow_rewording(cur, class_id, changes)
        lessons = [lesson for unit in units for lesson in unit["lessons"]]
        if len(units) > MAX_UNITS or len(lessons) > MAX_LESSONS:
            raise PacingProblem(f"A pacing map holds up to {MAX_UNITS} units and {MAX_LESSONS} lessons.")
        active_lessons = [lesson for lesson in lessons if not lesson["archived"]]
        maps = _standard_maps(cur, info, active_lessons)
        for lesson in active_lessons:
            _apply_standards(lesson, maps)
        map_data = {"program": program, "edition": edition, "units": units}
        # A map made from a teacher's Drive pacing sheet remembers which file and
        # version, so Next Week can offer the sheet again when it changes.
        drive = draft.get("drive_source")
        if drive is None and any(lesson.get("source") == "google_drive" for lesson in active_lessons):
            drive = current.get("drive_source")   # edited on Curriculum: still the teacher's Drive sheet
        if isinstance(drive, dict) and isinstance(drive.get("id"), str) and isinstance(drive.get("version"), str):
            map_data["drive_source"] = {"id": drive["id"], "version": drive["version"][:120]}
        elif book or (typed and current.get("textbook_source")):      # edited on Curriculum: still planned from HMH
            map_data["textbook_source"] = {"publisher": str((book or current["textbook_source"]).get("publisher") or "")[:40]}
        elif draft.get("lulia_source") or (typed and current.get("lulia_source")):   # Lulia's lessons (Phase 145)
            map_data["lulia_source"] = {"made": True}
        return _write(cur, class_id, draft["revision"], map_data)


def save_progress(class_id: str, teacher_id: str, lesson_id: str, update: dict) -> dict:
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id, lock=True)
        current = _load_stored(cur, class_id)
        _check_revision(current, update["revision"])
        lesson = next(
            (lesson for unit in current["units"] for lesson in unit["lessons"]
             if lesson["id"] == lesson_id and not lesson["archived"]),
            None,
        )
        if lesson is None:
            raise PacingProblem("Lesson not found in this pacing map.", 404)
        lesson.update(periods_taught=update["periods_taught"], status=update["status"])
        revision = current.pop("revision")
        _write(cur, class_id, revision, current)
        return _load(cur, class_id)
