"""Teacher-selected Google source refreshes. Raw content is processed transiently."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import re
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import partial
from urllib.parse import quote, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from psycopg2.extras import execute_values, Json, RealDictCursor

from src.lms_agents.tools import calendar_grid, office_reader, unit_guide
from src.lms_agents.tools.db import bind_google_scheduler, get_connection

log = logging.getLogger(__name__)
DRIVE = "https://www.googleapis.com/drive/v3"
CLASSROOM = "https://classroom.googleapis.com/v1"
MAX_SOURCE_BYTES = 8_000_000
DRIVE_DOC = "application/vnd.google-apps.document"
DRIVE_SHEET = "application/vnd.google-apps.spreadsheet"
DRIVE_FOLDER = "application/vnd.google-apps.folder"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TABLE_MIMES = {DRIVE_SHEET, EXCEL, "text/csv"}   # read as rows; every other file is read as a document
PARSED_MIMES = {WORD, EXCEL, "application/pdf"}
MIMES = TABLE_MIMES | PARSED_MIMES | {DRIVE_DOC}
DRIVE_FIELDS = "id,name,mimeType,version,modifiedTime,trashed"
DATE_PATTERN = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
STANDARD_PATTERN = re.compile(
    r"(?<![\w.])(?:(?:[A-Z]{1,5}\.)?(?:K|\d{1,2})(?:-[A-Z]{1,5})?"
    r"(?:\.[A-Z][A-Z0-9]*|\.[0-9]+){1,4}|(?:K|[1-5]|MS|HS)-[A-Z]+[0-9]+-[0-9]+)(?![\w.])"
)
LESSON_PATTERN = re.compile(
    r"^\s*(?:#{1,6}\s+|(?:unit|week|lesson|day|module|chapter)\s+\d+\b|"
    r"(?:lesson(?: plan| title)?|topic|learning objective)\s*:\s*\S)", re.I,
)


class SyncError(ValueError):
    detail = ""      # Google's own words for a refusal (`_google_reason`): for a log, never for the teacher

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.status = status


@contextmanager
def transaction():
    with closing(get_connection()) as connection, connection:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            yield cursor


def daily_local_date(now: datetime, timezone_name: str) -> date | None:
    try:
        local_time = now.astimezone(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError:
        return None
    return local_time.date() if local_time.hour == 6 else None


def _date(value) -> date | None:
    try:
        if isinstance(value, dict):
            return date(value["year"], value["month"], value["day"])
        return date.fromisoformat(value[:10])
    except (TypeError, ValueError, KeyError):
        return None


def classwork_window(item: dict, today: date) -> tuple[bool, bool]:
    created = _date(item.get("creationTime"))
    due = _date(item.get("dueDate"))
    return (
        created is not None and today - timedelta(days=28) <= created <= today,
        due is not None and today <= due <= today + timedelta(days=7),
    )


def aggregate_returned_grades(submissions: list[dict], max_points: int | float) -> dict:
    points = max_points if type(max_points) in (int, float) and math.isfinite(max_points) else 0
    if points <= 0:
        return {"graded": 0, "below_70": 0}
    grades = [
        score for submission in submissions
        if submission.get("state") == "RETURNED"
        and type(score := submission.get("assignedGrade")) in (int, float)
        and math.isfinite(score) and score >= 0
    ]
    return {"graded": len(grades), "below_70": sum(score < points * 0.7 for score in grades)}


def grade_recommendation(counts: dict) -> str | None:
    total, below = counts["graded"], counts["below_70"]
    if total >= 5 and below * 4 >= total:
        return f"{below} of {total} returned grades are below 70%. Review the assignment in Google Classroom."
    return None


def _stable_draft(draft: dict) -> dict | None:
    """A parsed pacing draft without its editing ids, or None when it has no lessons.
    Repeated reads should not look like changes because the parser assigns fresh ids."""
    if not draft["units"]:
        return None
    for unit in draft["units"]:
        unit.pop("id", None)
        for lesson in unit["lessons"]:
            lesson.pop("id", None)
    return draft


def drive_signals(content: str, *, is_csv: bool = False) -> dict:
    """Retain compact planning metadata and validated pacing rows, never the entire document."""
    from src.lms_agents.tools.class_pacing import parse_import

    dates, standards, lessons = [], [], []
    for match in DATE_PATTERN.finditer(content):
        value = match.group()
        if _date(value) and value not in dates:
            dates.append(value)
        if len(dates) == 100:
            break
    for match in STANDARD_PATTERN.finditer(content):
        if match.group() not in standards:
            standards.append(match.group())
        if len(standards) == 100:
            break
    pacing, guide = None, None
    if is_csv and len(content) <= 250_000:
        reader = csv.DictReader(io.StringIO(content.removeprefix("\ufeff")))
        for index, row in enumerate(reader):
            if index == 100:
                break
            row = {key.strip().lower(): value for key, value in row.items() if key and value}
            title = row.get("title") or row.get("lesson") or row.get("topic")
            if title:
                lessons.append({"title": " ".join(title.split())[:160]})
        pacing = _stable_draft(parse_import(content))
        # A guide with one row a unit names the teacher's units (Phase 81).
        guide = None if pacing else unit_guide.read_unit_guide(content)
    elif len(content) <= 250_000:
        # A pacing table inside a Doc reads like a pacing sheet (Phase 80), or a unit guide (Phase 81).
        for table in calendar_grid.plain_tables(content):
            if pacing := _stable_draft(parse_import(calendar_grid.table_csv(table))):
                break
            guide = guide or unit_guide.read_unit_guide(calendar_grid.table_csv(table))
        if pacing:
            guide = None
    if not is_csv:
        for line in content.splitlines():
            stripped = line.strip()
            match = LESSON_PATTERN.match(stripped)
            if match and len(stripped) <= 160:
                heading = re.sub(r"^#{1,6}\s+", "", stripped).strip()
                if heading:
                    lessons.append({"title": heading})
            if len(lessons) == 100:
                break
    return {"dates": dates, "standards": standards, "lessons": lessons, "pacing": pacing,
            **({"units_guide": guide} if guide else {})}


CALENDAR_WORDS = re.compile(
    r"\b(no school|no classes|school closed|holidays?|break|vacation|in-?service|teacher work ?day|"
    r"professional development|pd day|early dismissal|calamity|first day|last day|conferences?)\b", re.I,
)
MONTH_DAY = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+\d{1,2}(?:st|nd|rd|th)?\b"
    r"|\b\d{1,2}/\d{1,2}\b", re.I,
)
MONTH_NAME = re.compile(
    r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I,
)
SCHOOL_YEAR = re.compile(r"\b(?:20)?(\d{2})\s*[-–/]\s*(?:20)?(\d{2})\b")


def looks_like_school_calendar(content: str, name: str) -> bool:
    """A school calendar: a file named one that names any month or date, or a file that
    names many dates and the days school is out (Phase 74; Phase 79 reads a named
    calendar whatever its date style, and the calendar reader decides)."""
    if "calendar" in name.lower():
        return bool(MONTH_NAME.search(content) or MONTH_DAY.search(content) or DATE_PATTERN.search(content))
    dates = len(MONTH_DAY.findall(content)) + len(DATE_PATTERN.findall(content))
    words = len(CALENDAR_WORDS.findall(content))
    return words >= 3 and dates >= 6


def calendar_school_year(name: str, content: str, today: date | None = None) -> str:
    """'2026-2027' from the file's name or text (26-27, 2026-27), else this school year."""
    for text in (name, content[:2000]):
        for first, second in SCHOOL_YEAR.findall(text):
            if int(second) == int(first) + 1:
                return f"20{first}-20{second}"
    today = today or date.today()
    start = today.year if today.month >= 7 else today.year - 1
    return f"{start}-{start + 1}"


def _drive_calendar(teacher_id: str, name: str, content: str) -> dict | None:
    """Days off from a school calendar in Drive, for the teacher to review. One cheap
    model call a file version; names on the teacher's class lists are hidden first."""
    from src.lms_agents.tools.claude_client import llm_api_key
    from src.lms_agents.tools.roster_privacy import load_roster
    from src.lms_agents.tools.school_calendar import parse_school_calendar_with_haiku
    if not llm_api_key():
        return None
    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
    school_year = calendar_school_year(name, content)
    try:
        entries = parse_school_calendar_with_haiku(roster.hide(content), school_year)
    except Exception as exc:  # a calendar that cannot be read is not a failed check
        log.warning("drive_calendar_unreadable", extra={"category": type(exc).__name__})
        return None
    return {"school_year": school_year, "entries": entries[:400]} if entries else None


def coursework_payload(title: str, *, link: str | None = None, file_id: str | None = None,
                       make_student_copy: bool = False) -> dict:
    title = title.strip()[:300]
    if not title or bool(link) == bool(file_id):
        raise ValueError("Give the draft a title and one student-ready attachment.")
    if link:
        parsed = urlsplit(link)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Use a student-ready HTTPS link.")
        materials = [{"link": {"url": link}}]
    else:
        share_mode = "STUDENT_COPY" if make_student_copy else "VIEW"
        materials = [{"driveFile": {"driveFile": {"id": file_id}, "shareMode": share_mode}}]
    return {"title": title, "workType": "ASSIGNMENT", "state": "DRAFT", "materials": materials}


def _q(value: str) -> str:
    return quote(str(value), safe="")


def drive_file(raw: dict) -> dict:
    mime = raw.get("mimeType")
    if (mime not in MIMES and mime != DRIVE_FOLDER) or raw.get("trashed") or not raw.get("id"):
        raise SyncError("unsupported_file", "Choose a folder, Google Doc, Google Sheet, Word or Excel file, CSV, or text PDF.")
    file_id = str(raw["id"])
    return {
        "id": file_id, "name": str(raw.get("name", "Drive file"))[:300],
        "mime_type": mime, "url": f"https://drive.google.com/open?id={_q(file_id)}",
        "version": str(raw.get("version") or raw.get("modifiedTime") or ""),
        "modified_at": raw.get("modifiedTime"),
    }


def course_row(raw: dict) -> dict:
    course_id = str(raw["id"])
    return {
        "id": course_id, "name": str(raw.get("name", "Classroom course"))[:300],
        "section": str(raw.get("section") or "")[:300], "url": f"https://classroom.google.com/c/{_q(course_id)}",
    }


def course_label(course: dict) -> str:
    """A course's name with its section, so two periods of one course read apart."""
    return f"{course['name']} — {course['section']}" if course.get("section") else course["name"]


def _google_error(status: int) -> SyncError:
    code, message = {
        400: ("google_invalid_request", "Google declined this request. Review the item or attachment."),
        401: ("reconnect", "Reconnect your Google account."),
        403: ("permission", "Google denied access. Check the sharing and school permissions."),
        404: ("not_found", "This Google item is unavailable."),
    }.get(status, ("google_unavailable", "Google could not finish the request."))
    return SyncError(code, message, status if status in {400, 401, 403, 404} else 502)


async def _google_reason(response: httpx.Response) -> str:
    """Why Google refused, in its own words: the status and message of its error body, on one line and no
    longer than 300 characters. Kept on the error as ``detail`` and written nowhere here, so a caller decides
    whether it belongs in its log. Without it a refused Form said only "400", and nobody could tell what Google
    would not take (2026-12-09)."""
    body = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > 16_000:
                break
        error = json.loads(bytes(body).decode("utf-8", "replace")).get("error")
    except Exception:  # noqa: BLE001 - an error body that is not Google's usual JSON says nothing
        return ""
    if not isinstance(error, dict):
        return ""
    return " ".join(f"{error.get('status') or ''} {error.get('message') or ''}".split())[:300]


def google_file_host(url: str) -> bool:
    """An address of Google's own that a file export link may lead to, so the token may be sent there."""
    try:
        parts = urlsplit(str(url or ""))
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host in {"docs.google.com", "drive.google.com", "www.googleapis.com"}
                                       or host.endswith(".googleusercontent.com"))


class GoogleAPI:
    """Small bounded transport so Google errors cannot leak payloads into logs."""

    def __init__(self, token: str):
        self.token = token
        self.check_current = None
        self.max_bytes = MAX_SOURCE_BYTES

    async def google_file(self, url: str, *, timeout: float = 60, hops: int = 5) -> bytes:
        """The file at a Google export link, such as an earlier version of a Slides file (Phase 158). Google
        answers such a link with a redirect to another of its own addresses that still wants the token, which
        httpx drops on any redirect to another host, so redirects are followed here and the token goes only
        to Google's own addresses (``google_file_host``); a redirect anywhere else is refused."""
        for _ in range(hops + 1):
            if not google_file_host(url):
                raise SyncError("not_google", "Lulia downloads this only from Google.", 502)
            if self.check_current is not None and not await self.check_current():
                raise SyncError("stale", "The Google connection changed.", 409)
            try:
                async with httpx.AsyncClient(timeout=timeout, headers={"Authorization": f"Bearer {self.token}"},
                                             follow_redirects=False) as client:
                    async with client.stream("GET", url) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            location = response.headers.get("location")
                            if not location:
                                raise SyncError("google_unavailable", "Google could not finish the request.", 502)
                            url = str(httpx.URL(url).join(location))
                            continue
                        if response.status_code >= 400:
                            raise _google_error(response.status_code)
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > self.max_bytes:
                                raise SyncError("too_large", "This Google source is too large to read.")
                        return bytes(body)
            except httpx.HTTPError:
                raise SyncError("google_unavailable", "Google did not confirm the request.", 502) from None
        raise SyncError("google_unavailable", "Google sent the download round too many times.", 502)

    async def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        if self.check_current is not None and not await self.check_current():
            raise SyncError("stale", "The Google connection changed.", 409)
        try:
            async with httpx.AsyncClient(timeout=20, headers={"Authorization": f"Bearer {self.token}"}) as client:
                async with client.stream(method, url, **kwargs) as response:
                    if response.status_code >= 400:
                        refused = _google_error(response.status_code)
                        refused.detail = await _google_reason(response)
                        raise refused
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > self.max_bytes:
                            raise SyncError("too_large", "This Google source is too large to read.")
                    # Iteration has already decoded any content encoding. Set only
                    # the media type so httpx recalculates the decoded length.
                    headers = {"content-type": response.headers["content-type"]} if "content-type" in response.headers else {}
                    return httpx.Response(response.status_code, content=bytes(body), headers=headers)
        except httpx.HTTPError:
            raise SyncError("google_unavailable", "Google did not confirm the request.", 502) from None

    async def json(self, method: str, url: str, **kwargs) -> dict:
        response = await self.request(method, url, **kwargs)
        try:
            value = response.json()
        except ValueError:
            raise SyncError("google_unavailable", "Google returned an unreadable response.", 502) from None
        if not isinstance(value, dict):
            raise SyncError("google_unavailable", "Google returned an unreadable response.", 502)
        return value

    async def pages(self, url: str, key: str, params: dict) -> list[dict]:
        rows = []
        page_token = None
        for _ in range(25):
            page_params = {**params, **({"pageToken": page_token} if page_token else {})}
            result = await self.json("GET", url, params=page_params)
            if result.get("incompleteSearch"):
                raise SyncError("incomplete_search", "Google returned a partial listing. Refresh the folder again.", 502)
            rows.extend(result.get(key, []))
            page_token = result.get("nextPageToken")
            if not page_token:
                return rows
        raise SyncError("too_many_results", "This Google source has too many results to review safely.")


async def api_for(teacher_id: str, provider: str, *, expected_revision=None, require_write=False,
                  require_roster=False) -> GoogleAPI:
    from src.lms_agents.tools.google_connections import get_access_token
    token = await get_access_token(
        teacher_id, provider, require_write=require_write, expected_revision=expected_revision,
        require_roster=require_roster,
    )
    return GoogleAPI(token)


async def list_files(teacher_id: str) -> list[dict]:
    api = await api_for(teacher_id, "drive")
    types = " or ".join(f"mimeType = '{mime}'" for mime in sorted(MIMES | {DRIVE_FOLDER}))
    rows = await api.pages(f"{DRIVE}/files", "files", {
        "q": f"trashed = false and ({types})", "pageSize": 100,
        "fields": f"nextPageToken,incompleteSearch,files({DRIVE_FIELDS})",
        "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
    })
    return [drive_file(raw) for raw in rows]


async def active_courses(api: GoogleAPI) -> list[dict]:
    rows = await api.pages(f"{CLASSROOM}/courses", "courses", {
        "teacherId": "me", "courseStates": "ACTIVE", "pageSize": 100,
        "fields": "nextPageToken,courses(id,name,section)",
    })
    return [course_row(row) for row in rows]


async def list_courses(teacher_id: str) -> list[dict]:
    return await active_courses(await api_for(teacher_id, "classroom"))


def connection_state(cursor, teacher_id: str, provider: str, *, lock=False) -> dict:
    cursor.execute(
        "SELECT google_subject, revision, timezone, status, daily_enabled "
        "FROM google_integration_connections WHERE teacher_id = %s AND provider = %s"
        + (" FOR UPDATE" if lock else ""),
        (teacher_id, provider),
    )
    row = cursor.fetchone()
    if not row:
        raise SyncError("disconnected", "Connect this Google service first.", 409)
    if row["status"] != "connected":
        raise SyncError("reconnect", "Reconnect this Google service first.", 409)
    return dict(row)


def assert_connection(cursor, teacher_id: str, provider: str, revision) -> None:
    if connection_state(cursor, teacher_id, provider, lock=True)["revision"] != revision:
        raise SyncError("stale", "The Google connection changed. Try again.", 409)


def source_row(source: dict) -> dict:
    result = {key: source[key] for key in (
        "id", "provider", "class_id", "external_id", "name", "url",
        "version", "last_success_at", "error",
    )}
    data = source.get("data") or {}
    pacing = data.get("pacing") or {}
    result["has_pacing"] = bool(pacing.get("units")) and not pacing.get("errors", [])
    result["kind"] = "folder" if source["is_drive_folder"] else ("course" if source["provider"] == "classroom" else "file")
    result["drive_folder_id"] = source["drive_folder_id"]
    result["directly_selected"] = source["directly_selected"]
    if source["is_drive_folder"]:
        result["folder_file_count"] = data.get("file_count", 0)
    return result


def list_sources(teacher_id: str) -> list[dict]:
    from src.lms_agents.tools.google_connections import provider_enabled
    with transaction() as cur:
        cur.execute("SELECT * FROM google_integration_sources WHERE teacher_id = %s ORDER BY name", (teacher_id,))
        return [source_row(row) for row in cur.fetchall() if provider_enabled(row["provider"])]


async def add_source(teacher_id: str, provider: str, class_id: str, external_id: str) -> dict:
    with transaction() as cur:
        state = connection_state(cur, teacher_id, provider)
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s AND teacher_id = %s", (class_id, teacher_id))
        if not cur.fetchone():
            raise SyncError("class_not_found", "Class not found.", 404)
    api = await api_for(teacher_id, provider, expected_revision=state["revision"])
    if provider == "drive":
        remote = await api.json("GET", f"{DRIVE}/files/{_q(external_id)}", params={
            "fields": DRIVE_FIELDS, "supportsAllDrives": "true",
        })
        item = drive_file(remote)
    else:
        item = next((course for course in await active_courses(api) if course["id"] == external_id), None)
        if not item:
            raise SyncError("course_not_found", "Choose an active Classroom course you teach.", 404)
    with transaction() as cur:
        assert_connection(cur, teacher_id, provider, state["revision"])
        cur.execute("SELECT 1 FROM classes WHERE class_id = %s AND teacher_id = %s FOR KEY SHARE", (class_id, teacher_id))
        if not cur.fetchone():
            raise SyncError("class_not_found", "Class not found.", 404)
        # A class may hold several courses (one per section) and a course several
        # classes (one homeroom course for every subject), so linking adds a pair.
        cur.execute(
            """INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, is_drive_folder)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (teacher_id,provider,class_id,external_id) DO UPDATE
               SET name=EXCLUDED.name,url=EXCLUDED.url,directly_selected=TRUE
               RETURNING *""",
            (str(uuid4()), teacher_id, provider, class_id, item["id"],
             course_label(item) if provider == "classroom" else item["name"], item["url"],
             item.get("mime_type") == DRIVE_FOLDER),
        )
        result = source_row(cur.fetchone())
        if provider == "classroom":
            from src.lms_agents.tools.slides_watch import restore_link
            restore_link(cur, teacher_id, class_id, item["id"])
        return result


async def link_courses(teacher_id: str, links: list[dict]) -> list[dict]:
    """Set the Lulia classes of each listed Classroom course in one save.

    ``links`` is ``[{"course_id": ..., "class_ids": [...]}]``. Every listed course
    ends with exactly those classes (none unlinks it); courses not listed keep
    their links. Courses must be active ones the teacher teaches, and classes
    the teacher's own.
    """
    if not links:
        raise SyncError("no_courses", "Choose at least one course.", 400)
    wanted: dict[str, list[str]] = {}
    for link in links:
        course_id = str(link["course_id"])
        class_ids = list(dict.fromkeys(str(class_id) for class_id in link.get("class_ids") or []))
        if course_id in wanted:
            raise SyncError("duplicate_course", "Each course can appear once.", 400)
        wanted[course_id] = class_ids
    every_class = sorted({class_id for class_ids in wanted.values() for class_id in class_ids})

    def owned(cur, lock=False) -> None:
        if not every_class:
            return
        cur.execute(
            "SELECT class_id::text AS class_id FROM classes WHERE teacher_id = %s AND class_id = ANY(%s::uuid[])"
            + (" FOR KEY SHARE" if lock else ""),
            (teacher_id, every_class),
        )
        if len(cur.fetchall()) != len(every_class):
            raise SyncError("class_not_found", "Class not found.", 404)

    with transaction() as cur:
        state = connection_state(cur, teacher_id, "classroom")
        owned(cur)
    api = await api_for(teacher_id, "classroom", expected_revision=state["revision"])
    active = {course["id"]: course for course in await active_courses(api)}
    if any(course_id not in active for course_id in wanted):
        raise SyncError("course_not_found", "Choose active Classroom courses you teach.", 404)
    with transaction() as cur:
        assert_connection(cur, teacher_id, "classroom", state["revision"])
        owned(cur, lock=True)
        from src.lms_agents.tools.slides_watch import restore_link
        for course_id, class_ids in wanted.items():
            course = active[course_id]
            cur.execute(
                """DELETE FROM google_integration_sources
                   WHERE teacher_id=%s AND provider='classroom' AND external_id=%s
                     AND NOT (class_id = ANY(%s::uuid[]))""",
                (teacher_id, course_id, class_ids),
            )
            for class_id in class_ids:
                cur.execute(
                    """INSERT INTO google_integration_sources (id, teacher_id, provider, class_id, external_id, name, url, is_drive_folder)
                       VALUES (%s,%s,'classroom',%s,%s,%s,%s,FALSE)
                       ON CONFLICT (teacher_id,provider,class_id,external_id) DO UPDATE
                       SET name=EXCLUDED.name,url=EXCLUDED.url,directly_selected=TRUE""",
                    (str(uuid4()), teacher_id, class_id, course_id, course_label(course), course["url"]),
                )
                restore_link(cur, teacher_id, class_id, course_id)
        from src.lms_agents.tools.lulia_watchers import touch
        touch(cur, teacher_id)   # a linked course changes what Lulia's list can offer
        cur.execute(
            "SELECT * FROM google_integration_sources WHERE teacher_id=%s AND provider='classroom' ORDER BY name",
            (teacher_id,),
        )
        return [source_row(row) for row in cur.fetchall()]


MAX_CLASS_NUMBER = 99


def _name_key(name: str | None) -> str:
    return " ".join(str(name or "").split()).casefold()


def _student_name(raw: dict) -> tuple[str, str, str]:
    name = (raw.get("profile") or {}).get("name") or {}
    full = " ".join(str(name.get("fullName") or "").split())[:80]
    return full, str(name.get("familyName") or "").casefold(), str(name.get("givenName") or "").casefold()


def _free_numbers(used: set[int], count: int) -> list[int]:
    """The next unused class numbers, after the highest in use, then any gap left."""
    top = max([number for number in used if number > 0], default=0)
    after = [n for n in range(top + 1, MAX_CLASS_NUMBER + 1) if n not in used]
    gaps = [n for n in range(1, top) if n not in used]
    return (after + gaps)[:count]


async def _course_people(api, course_id: str) -> list[tuple[str, str, str]]:
    """A course's students as (full name, family name, given name), from Classroom's own list."""
    rows = await api.pages(f"{CLASSROOM}/courses/{_q(course_id)}/students", "students", {
        "pageSize": 100, "fields": "nextPageToken,students(profile(name(fullName,givenName,familyName)))",
    })
    return [person for person in map(_student_name, rows) if person[0]]


async def classroom_class_list(teacher_id: str, class_id: str) -> dict:
    """The students of the Classroom courses linked to one class, A to Z by last name, for the class list page to
    set beside its own list (Phase 163). The page shows what would change and saves only when the teacher does, so
    nothing is written here. Names go only to the teacher's own browser and never reach a model (decision 10)."""
    with transaction() as cur:
        state = connection_state(cur, teacher_id, "classroom")
        cur.execute(
            """SELECT s.external_id FROM google_integration_sources s
                 JOIN classes c ON c.class_id = s.class_id AND c.teacher_id = s.teacher_id
                WHERE s.teacher_id = %s AND s.provider = 'classroom' AND s.class_id = %s
                ORDER BY s.name, s.external_id""",
            (teacher_id, class_id),
        )
        courses = list(dict.fromkeys(row["external_id"] for row in cur.fetchall()))
    if not courses:
        raise SyncError("no_linked_courses", "Link a Classroom course to this class first.", 409)
    api = await api_for(teacher_id, "classroom", expected_revision=state["revision"], require_roster=True)
    people: dict[str, tuple[str, str, str]] = {}
    for course_id in courses:
        for person in await _course_people(api, course_id):
            people.setdefault(_name_key(person[0]), person)
    ordered = sorted(people.values(), key=lambda p: (p[1], p[2], p[0].casefold()))
    return {"class_id": class_id, "courses": len(courses), "students": [{"name": p[0]} for p in ordered]}


async def copy_class_lists(teacher_id: str, class_ids: list[str] | None = None) -> list[dict]:
    """Add the students of each linked Classroom course to its Lulia class list.

    Names already on the list keep their numbers, a name on the list but retired
    comes back on its own number, and a new name gets the next free number, so no
    number (and so no scan code or mark) moves to another child. Nothing is removed.
    The names stay in Lulia's class list and never reach a model (decision 10).
    """
    with transaction() as cur:
        state = connection_state(cur, teacher_id, "classroom")
        cur.execute(
            """SELECT s.class_id::text AS class_id, s.external_id, c.name AS class_name
                 FROM google_integration_sources s
                 JOIN classes c ON c.class_id = s.class_id AND c.teacher_id = s.teacher_id
                WHERE s.teacher_id = %s AND s.provider = 'classroom'
                  AND (%s::uuid[] IS NULL OR s.class_id = ANY(%s::uuid[]))
                ORDER BY c.name""",
            (teacher_id, class_ids, class_ids),
        )
        links = cur.fetchall()
    if not links:
        raise SyncError("no_linked_courses", "Link a Classroom course to this class first.", 409)
    api = await api_for(teacher_id, "classroom", expected_revision=state["revision"], require_roster=True)
    roster: dict[str, list[tuple[str, str, str]]] = {}
    for course_id in dict.fromkeys(link["external_id"] for link in links):
        roster[course_id] = await _course_people(api, course_id)
    classes: dict[str, dict] = {}
    for link in links:
        classes.setdefault(link["class_id"], {"name": link["class_name"], "courses": []})["courses"].append(link["external_id"])
    results = []
    with transaction() as cur:
        assert_connection(cur, teacher_id, "classroom", state["revision"])
        for class_id, info in classes.items():
            cur.execute("SELECT 1 FROM classes WHERE class_id = %s AND teacher_id = %s FOR UPDATE", (class_id, teacher_id))
            if not cur.fetchone():
                continue
            people = {}
            for course_id in info["courses"]:
                for person in roster[course_id]:
                    people.setdefault(_name_key(person[0]), person)
            cur.execute("SELECT class_number, display_name, active FROM students WHERE class_id = %s", (class_id,))
            existing = cur.fetchall()
            used = {row["class_number"] for row in existing}
            listed = {}
            for row in sorted(existing, key=lambda r: r["active"]):     # an active student wins over a retired one
                if row["display_name"]:
                    listed[_name_key(row["display_name"])] = row
            already = returning = 0
            new = []
            for key, person in sorted(people.items(), key=lambda item: (item[1][1], item[1][2], item[1][0].casefold())):
                row = listed.get(key)
                if row and row["active"]:
                    already += 1
                elif row and row["class_number"] > 0:
                    cur.execute("UPDATE students SET active = true WHERE class_id = %s AND class_number = %s",
                                (class_id, row["class_number"]))
                    returning += 1
                else:
                    # A student retired below zero (their number went to another child) comes back with their own
                    # record on a free number, like a new name (Phase 163).
                    new.append((person[0], row))
            numbers = _free_numbers(used, len(new))
            for number, (name, row) in zip(numbers, new):
                if row:
                    cur.execute("UPDATE students SET class_number = %s, active = true WHERE class_id = %s AND class_number = %s",
                                (number, class_id, row["class_number"]))
                    returning += 1
                else:
                    cur.execute("INSERT INTO students (class_id, class_number, display_name, active) VALUES (%s, %s, %s, true)",
                                (class_id, number, name))
            added = sum(1 for _, row in new[:len(numbers)] if not row)
            results.append({
                "class_id": class_id, "class_name": info["name"], "courses": len(info["courses"]),
                "added": added, "returned": returning, "already": already, "skipped": len(new) - len(numbers),
            })
        from src.lms_agents.tools.lulia_watchers import touch
        touch(cur, teacher_id)   # Lulia's list looks again at once (Phase 78)
    return results


def remove_source(teacher_id: str, source_id: str) -> None:
    with transaction() as cur:
        # Lock in refresh order so unlinking a folder cannot race a membership update.
        cur.execute("""SELECT 1 FROM google_integration_connections c JOIN google_integration_sources s
                       USING (teacher_id, provider) WHERE s.teacher_id=%s AND s.id=%s FOR UPDATE OF c""",
                    (teacher_id, source_id))
        cur.execute("SELECT * FROM google_integration_sources WHERE teacher_id=%s AND id=%s FOR UPDATE",
                    (teacher_id, source_id))
        source = cur.fetchone()
        if not source:
            raise SyncError("not_found", "Source not found.", 404)
        if source["drive_folder_id"]:
            if not source["directly_selected"]:
                raise SyncError("linked_folder", "Remove the selected folder to stop following its files.", 409)
            cur.execute("UPDATE google_integration_sources SET directly_selected=FALSE WHERE id=%s", (source_id,))
            return
        if source["is_drive_folder"]:
            cur.execute("""UPDATE google_integration_sources SET drive_folder_id=NULL
                           WHERE drive_folder_id=%s AND directly_selected""", (source_id,))
        cur.execute("DELETE FROM google_integration_sources WHERE id=%s", (source_id,))
        if source["provider"] == "drive":
            _prune_drive_knowledge(cur, teacher_id)


def pacing_preview(teacher_id: str, source_id: str) -> dict:
    from src.lms_agents.tools.google_connections import provider_enabled
    if not provider_enabled("drive"):
        raise SyncError("disabled", "Google Drive is unavailable.", 404)
    with transaction() as cur:
        cur.execute(
            "SELECT class_id,version,data FROM google_integration_sources "
            "WHERE id = %s AND teacher_id = %s AND provider = 'drive'", (source_id, teacher_id),
        )
        source = cur.fetchone()
        guide, guide_version = _class_unit_guide(cur, teacher_id, source["class_id"]) if source else (None, "")
    data = (source or {}).get("data") or {}
    if not data.get("pacing"):
        raise SyncError("no_pacing", "No compatible pacing rows have been read for this file.", 404)
    # A unit guide in the same class names the units this file only numbers (Phase 81),
    # and a calendar's days of one lesson become that lesson's days (Phase 83).
    preview = {**data["pacing"], "units": _drive_units(data, guide)}
    for unit in preview["units"]:
        unit["id"] = str(uuid4())
        for lesson in unit["lessons"]:
            lesson["id"] = str(uuid4())
    return {
        "preview": preview, "class_id": source["class_id"],
        "version": _pacing_version(source["version"], guide_version if guide else None, bool(data.get("planner"))),
        "signals": {key: data[key] for key in ("lessons", "dates", "standards", "changes") if key in data},
    }


def _class_unit_guide(cur, teacher_id: str, class_id) -> tuple[dict | None, str]:
    """The class's linked unit guide (Phase 81) and its file version, or (None, "")."""
    cur.execute(
        """SELECT data -> 'units_guide' AS guide, version FROM google_integration_sources
            WHERE teacher_id = %s AND class_id = %s AND provider = 'drive' AND NOT is_drive_folder
              AND jsonb_typeof(data #> '{units_guide,units}') = 'array'
            ORDER BY last_success_at DESC NULLS LAST, name LIMIT 1""",
        (teacher_id, class_id),
    )
    row = cur.fetchone()
    return (row["guide"], row["version"] or "") if row else (None, "")


PLANNER_NAMING = "n3"   # bump when name_units or join_lesson_days changes a calendar's lessons


def _drive_units(data: dict, guide: dict | None) -> list[dict]:
    """A Drive file's pacing units as Lulia offers them: a month-grid calendar's days of
    one lesson joined into that lesson (Phase 83), then named from the unit guide."""
    units = data["pacing"]["units"]
    if data.get("planner"):
        units = calendar_grid.join_lesson_days(units)
    return unit_guide.name_units(units, guide)


def _pacing_version(version: str | None, guide_version: str | None, planner: bool = False) -> str:
    """The version a Drive pacing map is kept at: the file's, the unit guide's that
    named its units, and for a month-grid calendar how Lulia names its lessons, so a
    changed guide or naming offers "Update from Drive" too."""
    parts = [version or ""]
    if guide_version is not None:
        parts.append(guide_version)
    if planner:
        parts.append(PLANNER_NAMING)
    return "|".join(parts)[:120]


def _week_lessons(units: list[dict], week_start: date) -> dict | None:
    """The lessons a dated pacing gives the school week from ``week_start``, else the
    next ones it dates after it: what Next Week recommends before the teacher taps."""
    end = week_start + timedelta(days=4)
    dated = []
    for index, (unit, lesson) in enumerate((u, l) for u in units for l in u["lessons"]):
        if lesson.get("archived"):
            continue
        days = lesson.get("planned_dates") or ([lesson["planned_date"]] if lesson.get("planned_date") else [])
        for number, value in enumerate(days, start=1):
            # A lesson over several days shows each of them (Phase 83).
            title = f"{lesson['title']} (day {number} of {len(days)})" if len(days) > 1 else lesson["title"]
            dated.append((date.fromisoformat(value), index, unit["name"], title, lesson.get("kind") or "lesson"))
    dated.sort(key=lambda item: (item[0], item[1]))
    chosen = [item for item in dated if week_start <= item[0] <= end]
    when = "this_week"
    if not chosen:
        chosen, when = [item for item in dated if item[0] > end][:5], "next"
    if not chosen:
        return None
    return {"when": when, "days": [
        {"date": day.isoformat(), "unit": unit_name, "title": title, "kind": kind}
        for day, _, unit_name, title, kind in chosen[:5]
    ]}


def drive_calendar(teacher_id: str, source_id: str) -> dict:
    """The days off read from a Drive school calendar, shaped like the Calendar's upload preview."""
    from src.lms_agents.tools.google_connections import provider_enabled
    if not provider_enabled("drive"):
        raise SyncError("disabled", "Google Drive is unavailable.", 404)
    with transaction() as cur:
        cur.execute(
            "SELECT name, data FROM google_integration_sources WHERE id = %s AND teacher_id = %s AND provider = 'drive'",
            (source_id, teacher_id),
        )
        row = cur.fetchone()
    calendar = ((row or {}).get("data") or {}).get("calendar")
    if not calendar:
        raise SyncError("no_calendar", "Lulia found no school calendar in this file.", 404)
    return {"school_year": calendar["school_year"], "entries": calendar["entries"],
            "total": len(calendar["entries"]), "source_name": row["name"]}


def _drive_pacing_source(cur, teacher_id: str, class_id: str):
    cur.execute(
        """SELECT id::text AS id, name, version, data FROM google_integration_sources
            WHERE teacher_id = %s AND class_id = %s AND provider = 'drive' AND NOT is_drive_folder
              AND jsonb_typeof(data -> 'pacing' -> 'units') = 'array'
              AND jsonb_array_length(data -> 'pacing' -> 'units') > 0
            ORDER BY jsonb_path_exists(data, '$.pacing.units[*].lessons[*].planned_date') DESC,
                     last_success_at DESC NULLS LAST, name LIMIT 1""",
        (teacher_id, class_id),
    )
    return cur.fetchone()


def drive_pacing_offer(teacher_id: str, class_id: str, week_start: date | None = None) -> dict | None:
    """A linked Drive pacing sheet Next Week can plan from (Phase 74), or None.

    status: new (no map yet, or one from another sheet), changed (the sheet, or the
    unit guide that names its units, changed since it became the map), in_use, or
    map_exists (a map made another way, which the teacher reviews on Curriculum).
    Given ``week_start``, a dated sheet also says which lessons it gives that week
    (``week``), named from the class's unit guide (Phase 81).
    """
    from src.lms_agents.tools.class_pacing import load_pacing
    from src.lms_agents.tools.google_connections import provider_enabled
    if not provider_enabled("drive"):
        return None
    with transaction() as cur:
        row = _drive_pacing_source(cur, teacher_id, class_id)
        guide, guide_version = _class_unit_guide(cur, teacher_id, class_id) if row else (None, "")
    if not row:
        return None
    version = _pacing_version(row["version"], guide_version if guide else None, bool(row["data"].get("planner")))
    current = load_pacing(class_id)
    drive = current.get("drive_source") or {}
    if not current["revision"] or current.get("textbook_source") or (drive and drive.get("id") != row["id"]):
        status = "new"           # a plan made from HMH lessons gives way to the teacher's own calendar (Phase 124)
    elif drive.get("id") == row["id"]:
        status = "in_use" if drive.get("version") == version else "changed"
    else:
        status = "map_exists"
    units = _drive_units(row["data"], guide)
    lessons = [lesson for unit in units for lesson in unit["lessons"]]
    offer = {
        "source_id": row["id"], "name": row["name"], "lessons": len(lessons),
        "dated": any(lesson.get("planned_date") for lesson in lessons), "status": status,
        **({"replaces": "hmh"} if current.get("textbook_source") else {}),
    }
    if status == "changed" and (drive.get("version") or "").split("|")[0] == (row["version"] or ""):
        offer["why"] = "details"   # the file is the same; its unit names or lesson names are newer
    if week_start and (week := _week_lessons(units, week_start)):
        offer["week"] = week
    return offer


def use_drive_pacing(teacher_id: str, source_id: str) -> dict:
    """Make a linked Drive pacing sheet the class's pacing map (Phase 74).

    Lessons that keep their unit and title keep their progress. Codes the class's
    standards catalog does not know are left off instead of refusing the sheet. A
    map made another way is never replaced from here: the teacher reviews the sheet
    on Curriculum instead.
    """
    from src.lms_agents.tools import class_pacing
    preview = pacing_preview(teacher_id, source_id)
    class_id = str(preview["class_id"])
    current = class_pacing.load_pacing(class_id, teacher_id)
    if current["revision"] and not current.get("drive_source") and not current.get("textbook_source"):
        raise SyncError("pacing_exists", "This class already has a pacing map. Review the Drive sheet on Curriculum.", 409)
    lessons = [lesson for unit in preview["preview"]["units"] for lesson in unit["lessons"]]
    target, review = class_pacing.known_codes(
        class_id, teacher_id,
        sorted({code for lesson in lessons for code in lesson["target_standards"]}),
        sorted({code for lesson in lessons for code in lesson["review_standards"]}),
    )
    kept = {(unit["name"].casefold(), lesson["title"].casefold()): (unit["id"], lesson["id"])
            for unit in current["units"] for lesson in unit["lessons"] if not lesson.get("archived")}
    used_units, used_lessons, units = set(), set(), []
    for unit in preview["preview"]["units"]:
        pairs = [kept.get((unit["name"].casefold(), lesson["title"].casefold())) for lesson in unit["lessons"]]
        unit_id = next((pair[0] for pair in pairs if pair and pair[0] not in used_units), unit["id"])
        used_units.add(unit_id)
        unit_lessons = []
        for lesson, pair in zip(unit["lessons"], pairs):
            lesson_id = pair[1] if pair and pair[1] not in used_lessons else lesson["id"]
            used_lessons.add(lesson_id)
            unit_lessons.append({
                **lesson, "id": lesson_id, "source": "google_drive",
                "target_standards": [code for code in lesson["target_standards"] if code in target],
                "review_standards": [code for code in lesson["review_standards"] if code in review],
            })
        units.append({"id": unit_id, "name": unit["name"], "lessons": unit_lessons})
    with transaction() as cur:
        cur.execute("SELECT name FROM google_integration_sources WHERE id = %s AND teacher_id = %s", (source_id, teacher_id))
        name = (cur.fetchone() or {}).get("name") or "Google Drive pacing guide"
    try:
        return class_pacing.save_pacing(class_id, teacher_id, {
            "program": name[:160], "edition": "Google Drive", "units": units, "revision": current["revision"],
            "drive_source": {"id": source_id, "version": preview["version"]},
        })
    except class_pacing.PacingProblem as exc:
        raise SyncError("pacing_invalid", str(exc), exc.status_code) from None


def recommendations(teacher_id: str, class_id: str | None) -> list[dict]:
    from src.lms_agents.tools.class_pacing import pacing_standard_wordings
    from src.lms_agents.tools.google_connections import provider_enabled
    with transaction() as cur:
        cur.execute(
            """SELECT r.id, r.class_id, r.provider, r.kind, r.title, r.detail, r.url, r.counts,
                      r.source_id, s.error IS NOT NULL AS stale,
                      s.data->'lessons'->0->>'title' AS drive_heading, s.data->'standards' AS drive_standards,
                      CASE WHEN s.data#>'{pacing,errors}' = '[]'::jsonb
                           THEN s.data#>'{pacing,units,0,lessons,0}' END AS drive_paced_lesson
               FROM google_integration_recommendations r
               JOIN google_integration_sources s ON s.id = r.source_id AND s.teacher_id = r.teacher_id
                    AND s.class_id = r.class_id AND s.provider = r.provider
               WHERE r.teacher_id = %s AND (%s::uuid IS NULL OR r.class_id = %s)
                 AND r.active AND r.dismissed_at IS NULL ORDER BY r.created_at DESC LIMIT 100""",
            (teacher_id, class_id, class_id),
        )
        rows = [dict(row) for row in cur.fetchall() if provider_enabled(row["provider"])]

    # Resolve each class's codes in one lookup. Source headings are for teacher
    # review only; the handoff can use catalog-matched codes and fixed guidance.
    by_class = {}
    for row in rows:
        if row["drive_paced_lesson"]:
            row["drive_standards"] = row["drive_paced_lesson"].get("target_standards") or []
        if row["provider"] == "drive" and row["drive_standards"]:
            by_class.setdefault(row["class_id"], []).extend(row["drive_standards"])
    verified = {
        key: pacing_standard_wordings(str(key), teacher_id, list(dict.fromkeys(codes)))
        for key, codes in by_class.items()
    }
    for row in rows:
        heading = row.pop("drive_heading")
        codes = row.pop("drive_standards") or []
        paced = row.pop("drive_paced_lesson") or {}
        heading = paced.get("title") or heading
        if row["kind"] == "reteach":
            row["kind"] = "performance"
            row["counts"] = {key: value for key, value in row["counts"].items() if not key.startswith("reteach_")}
            detail, retired_action, _ = row["detail"].partition(" Make a reteach for it, or review the assignment first.")
            row["detail"] = (f"{detail} Review the assignment in Google Classroom." if retired_action else
                             grade_recommendation(row["counts"]) or "Review class performance in Google Classroom.")
        row["planner_note"] = planner_note(row["kind"], row["counts"])
        if row["provider"] != "drive" or row["kind"] != "pacing":
            continue
        catalog = verified.get(row["class_id"], {})
        matched = [code for code in codes if code in catalog and STANDARD_PATTERN.fullmatch(code)][:3]
        if not heading and not matched:
            continue
        focus = ", ".join(matched) if matched else "the selected lesson"
        if paced.get("kind") == "assessment":
            instruction = f"Schedule an assessment for {focus} and plan a follow-up based on the results."
        elif paced.get("periods", 1) > 1:
            instruction = (f"Spread practice for {focus} over {paced['periods']} periods, "
                           "beginning with guided practice and ending with an independent check.")
        else:
            instruction = f"Plan guided practice for {focus}, then use a short exit ticket to check understanding."
        excerpt = f'Your guide includes “{heading}”. ' if heading else ''
        row["detail"] = f"{excerpt}{instruction} {row['detail']}"
        row["planner_note"] = instruction
    return rows


def dismiss_recommendation(teacher_id: str, recommendation_id: str) -> None:
    with transaction() as cur:
        cur.execute(
            "UPDATE google_integration_recommendations SET dismissed_at = NOW() WHERE id = %s AND teacher_id = %s",
            (recommendation_id, teacher_id),
        )
        if not cur.rowcount:
            raise SyncError("not_found", "Recommendation not found.", 404)


def _pdf_text(body: bytes) -> str:
    import fitz

    try:
        with fitz.open(stream=body, filetype="pdf") as pdf:
            if len(pdf) > 100:
                raise SyncError("too_large", "Choose a PDF with no more than 100 pages.")
            lines = [page.get_text() for page in pdf]
    except SyncError:
        raise
    except Exception:
        raise SyncError("unreadable_pdf", "Choose a readable PDF with selectable text.") from None
    if not any(line.strip() for line in lines):
        raise SyncError("unreadable_pdf", "Choose a PDF with selectable text.")
    return "\n".join(lines)


def _file_text(mime: str, body: bytes) -> str:
    """The text of a downloaded Word, Excel or PDF file. Drive exports its own formats as
    text, but cannot export an uploaded file, so Lulia reads it itself (Phase 122)."""
    try:
        if mime == WORD:
            return office_reader.word_markdown(body)
        if mime == EXCEL:
            return office_reader.excel_csv(body)
    except office_reader.OfficeFileError as exc:
        raise SyncError(exc.code, str(exc)) from None
    return _pdf_text(body)


def _calendar_card(item: dict, calendar: dict) -> dict:
    return {
        "key": f"calendar:{item['version']}", "kind": "calendar", "title": "Add your school's days off",
        "detail": f"Lulia found {len(calendar['entries'])} days off in {item['name']} for {calendar['school_year']}. "
                  "Review them before they go on your Calendar.",
        "url": item["url"], "counts": {},
    }


def _planner_result(item: dict, data: dict, previous: dict, planner: dict, content: str):
    """A month-grid planner in a Doc (Phase 80), read by code with no model call: its
    days off become a days-off card and its dated lessons the class's pacing, which
    Next Week offers as "Use my pacing guide". None of its text is kept for sheets."""
    if planner["pacing"]:
        data["pacing"] = planner["pacing"]
    lessons = sum(len(unit["lessons"]) for unit in (data["pacing"] or {}).get("units", []))
    data["planner"] = {"days": planner["days"], "lessons": lessons, "days_off": len(planner["days_off"])}
    recs = []
    if planner["days_off"]:
        data["calendar"] = {"school_year": calendar_school_year(item["name"], content), "entries": planner["days_off"][:400]}
        if data["calendar"] != previous.get("calendar"):
            recs.append(_calendar_card(item, data["calendar"]))
    if previous.get("pacing") != data["pacing"]:
        data["changes"] = {"pacing": {
            "before": sum(len(unit["lessons"]) for unit in (previous.get("pacing") or {}).get("units", [])),
            "after": lessons,
        }}
    return item, data, recs


async def _read_drive(api: GoogleAPI, source: dict) -> tuple[dict, dict | None, list[dict]]:
    base = f"{DRIVE}/files/{_q(source['external_id'])}"
    metadata = await api.json("GET", base, params={"fields": DRIVE_FIELDS + ",parents", "supportsAllDrives": "true"})
    parent = source.get("expected_folder_external_id")
    if parent and not source["directly_selected"] and parent not in metadata.get("parents", []):
        raise SyncError("moved_file", "The file moved out of the selected folder.", 409)
    item = drive_file(metadata)
    if item["version"] and source["version"] == item["version"]:
        return item, None, []
    mime = item["mime_type"]
    if mime in {DRIVE_DOC, DRIVE_SHEET}:
        response = await api.request("GET", f"{base}/export", params={
            "mimeType": "text/markdown" if mime == DRIVE_DOC else "text/csv",
        })
    else:
        response = await api.request("GET", base, params={"alt": "media", "supportsAllDrives": "true"})
    # Google's exports are already text; a file that has to be parsed is, off the event loop.
    content = await asyncio.to_thread(_file_text, mime, response.content) if mime in PARSED_MIMES else response.text
    try:
        data = drive_signals(content, is_csv=mime in TABLE_MIMES)
    except (csv.Error, ValueError):
        raise SyncError("unreadable_source", "This Google source could not be parsed.") from None
    previous = source.get("data") or {}
    planner = None if mime in TABLE_MIMES else calendar_grid.read_planner(content)
    if planner:
        return _planner_result(item, data, previous, planner, content)
    if not data["pacing"] and looks_like_school_calendar(content, item["name"]):
        # A school calendar offers its days off for the Calendar instead of planning notes.
        calendar = await asyncio.to_thread(_drive_calendar, str(source["teacher_id"]), item["name"], content)
        if calendar:
            data["calendar"] = calendar
            if calendar != previous.get("calendar"):
                return item, data, [_calendar_card(item, calendar)]
            return item, data, []
    if mime not in TABLE_MIMES and content.strip():
        data["_text"] = content   # kept for the class's knowledge base, never stored with the source
    data["changes"] = {
        key: {"before": len(previous.get(key, [])), "after": len(data[key])}
        for key in ("lessons", "dates", "standards") if previous.get(key, []) != data[key]
    }
    if previous.get("pacing") != data["pacing"]:
        data["changes"]["pacing"] = {
            "before": sum(len(unit["lessons"]) for unit in (previous.get("pacing") or {}).get("units", [])),
            "after": sum(len(unit["lessons"]) for unit in (data["pacing"] or {}).get("units", [])),
        }
    recs = []
    if data["changes"]:
        changes = ", ".join(
            f"{key} changed" if counts["before"] == counts["after"] else f"{key} {counts['before']} to {counts['after']}"
            for key, counts in data["changes"].items()
        )
        recs.append({
            "key": f"version:{item['version']}", "kind": "pacing", "title": "Review pacing updates",
            "detail": f"The selected Drive guide has updated planning information ({changes}). Review it before applying changes.",
            "url": item["url"], "counts": {},
        })
    return item, data, recs


async def _read_classroom(api: GoogleAPI, source: dict, today: date) -> tuple[dict, dict, list[dict]]:
    course_id = _q(source["external_id"])
    url = f"{CLASSROOM}/courses/{course_id}"
    item = next((course for course in await active_courses(api) if course["id"] == source["external_id"]), None)
    if not item:
        raise SyncError("course_not_found", "This active Classroom course is no longer available to you.", 404)
    item = {**item, "name": course_label(item)}
    work = await api.pages(f"{url}/courseWork", "courseWork", {
        "courseWorkStates": "PUBLISHED", "pageSize": 100, "orderBy": "updateTime desc",
        "fields": "nextPageToken,courseWork(id,title,alternateLink,creationTime,dueDate,maxPoints)",
    })
    rows, recs = [], []
    for entry in work:
        recent, upcoming = classwork_window(entry, today)
        if not recent and not upcoming:
            continue
        assignment = str(entry["id"])
        title = str(entry.get("title") or "Classroom assignment")[:300]
        source_link = entry.get("alternateLink") or item["url"]
        if not source_link.startswith("https://classroom.google.com/"):
            source_link = item["url"]
        row = {"id": assignment, "title": title, "url": source_link, "due": entry.get("dueDate")}
        if upcoming:
            recs.append({
                "key": f"due:{assignment}", "kind": "upcoming", "title": "Prepare for upcoming coursework",
                "detail": f"Review classroom materials for {title}.", "url": source_link, "counts": {},
            })
        if recent and entry.get("maxPoints"):
            # The Google response omits all student identifiers, attachments, text,
            # and unreturned scores. Only aggregate counts enter persisted data.
            submissions = await api.pages(f"{url}/courseWork/{_q(assignment)}/studentSubmissions", "studentSubmissions", {
                "states": "RETURNED", "fields": "nextPageToken,studentSubmissions(state,assignedGrade)",
            })
            counts = aggregate_returned_grades(submissions, entry["maxPoints"])
            row["counts"] = counts
            if detail := grade_recommendation(counts):
                # Name the Lulia sheet and its standards when the Classroom assignment is linked.
                sheet = None
                if source.get("teacher_id"):
                    sheet = await asyncio.to_thread(_lulia_sheet_for, str(source["teacher_id"]), source["external_id"], assignment)
                if sheet:
                    codes = [str(code) for code in sheet["standards_ids"] or [] if code][:3]
                    standards = f" ({', '.join(codes)})" if codes else ""
                    detail = (f"{counts['below_70']} of {counts['graded']} returned grades on your Lulia sheet "
                              f"“{sheet['title']}”{standards} are below 70%. Review the assignment in Google Classroom.")
                    counts = {**counts, "assignment_id": sheet["assignment_id"]}
                recs.append({
                    "key": f"results:{assignment}", "kind": "performance", "title": "Review class performance",
                    "detail": detail, "url": source_link, "counts": counts,
                })
        rows.append(row)
    return {**item, "version": None}, {"assignments": rows, "calendar": classroom_due(work, item["url"], today)}, recs


MAX_GROUNDING_CHARS = 60_000


def _drive_path(source_id) -> str:
    return f"google-drive:{source_id}"


def _sections(text: str) -> list[dict]:
    """Split a Doc's or Word file's markdown, or a PDF's text, at its headings, for chunking."""
    sections, heading, lines = [], None, []
    for line in text.splitlines():
        match = re.match(r"^\s*#{1,6}\s+(.+)", line)
        if match:
            if any(part.strip() for part in lines):
                sections.append({"page": None, "heading": heading, "text": "\n".join(lines).strip()})
            heading, lines = match.group(1).strip()[:200], []
        else:
            lines.append(line)
    if any(part.strip() for part in lines):
        sections.append({"page": None, "heading": heading, "text": "\n".join(lines).strip()})
    return sections


def ground_drive_text(teacher_id: str, source: dict, item: dict, text: str) -> int:
    """Keep a linked Doc's, Word file's or PDF's text in the class's own knowledge base, so sheets
    for the class can follow the teacher's plans (Phase 77).

    Names on the teacher's class lists become STUDENT_ tokens before anything is
    stored, so no stored passage, and no prompt built from one, carries a name
    (decision 10). The old copy of the file is replaced. Returns the chunks stored.
    """
    from src.lms_agents.tools.content_ingestion_core import ingest_sections
    from src.lms_agents.tools.roster_privacy import load_roster
    with transaction() as cur:
        roster = load_roster(cur, teacher_id)
        cur.execute("SELECT grade_level, subject FROM classes WHERE class_id = %s AND teacher_id = %s",
                    (source["class_id"], teacher_id))
        cls = cur.fetchone() or {}
        cur.execute("DELETE FROM knowledge_sources WHERE teacher_id = %s AND upload_lane = 'google_drive' AND original_path = %s",
                    (teacher_id, _drive_path(source["id"])))
    sections = _sections(roster.hide(text[:MAX_GROUNDING_CHARS]))
    result = ingest_sections(
        sections, name=f"{item['name']} · Drive {source['id']}", teacher_id=teacher_id,
        subject=cls.get("subject"), grade_level=cls.get("grade_level"), upload_lane="google_drive",
        file_type="google_drive", original_path=_drive_path(source["id"]), class_id=str(source["class_id"]), scope="class",
    )
    return int(result.get("chunk_count") or 0)


def _drop_grounding(teacher_id: str, source: dict) -> None:
    with transaction() as cur:
        cur.execute("DELETE FROM knowledge_sources WHERE teacher_id = %s AND upload_lane = 'google_drive' AND original_path = %s",
                    (teacher_id, _drive_path(source["id"])))


async def _ground(teacher_id: str, source: dict, item: dict, text: str) -> None:
    """Store a file's text for the class; if that fails, read the file again next check."""
    try:
        await asyncio.to_thread(ground_drive_text, teacher_id, source, item, text)
    except Exception as exc:
        log.warning("drive_grounding_failed", extra={"category": type(exc).__name__})
        with transaction() as cur:
            cur.execute("UPDATE google_integration_sources SET version = NULL WHERE id = %s AND teacher_id = %s",
                        (source["id"], teacher_id))


def _prune_drive_knowledge(cur, teacher_id: str) -> int:
    cur.execute(
        """DELETE FROM knowledge_sources ks
            WHERE ks.teacher_id = %s AND ks.upload_lane = 'google_drive'
              AND NOT EXISTS (SELECT 1 FROM google_integration_sources s
                               WHERE s.teacher_id = ks.teacher_id AND s.provider = 'drive'
                                 AND s.class_id = ks.class_id AND ks.original_path = 'google-drive:' || s.id::text)""",
        (teacher_id,),
    )
    return cur.rowcount


def prune_drive_knowledge(teacher_id: str) -> int:
    """Drop stored Drive passages whose file is no longer linked (removed, unlinked
    with its folder, or disconnected)."""
    with transaction() as cur:
        return _prune_drive_knowledge(cur, teacher_id)


def _lulia_sheet_for(teacher_id: str, course_id: str, coursework_id: str) -> dict | None:
    """The Lulia sheet a Classroom assignment was sent from, if it was (its draft receipt)."""
    with transaction() as cur:
        cur.execute(
            """SELECT a.assignment_id::text AS assignment_id, a.title, a.standards_ids
                 FROM google_classroom_draft_receipts r
                 JOIN assignments a ON a.assignment_id = r.assignment_id AND a.teacher_id = r.teacher_id
                WHERE r.teacher_id = %s AND r.course_id = %s AND r.google_draft_id = %s AND r.status = 'created'
                ORDER BY r.version DESC LIMIT 1""",
            (teacher_id, course_id, coursework_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None



_SMALL_WORDS = frozenset("""about after again also and any are because been before being both but can could did
does each from had has have her here his how into its just like make more most much must not only other our out over
own same she should some such than that the their them then there these they this those through too under very was
were what when where which while who why will with would your practice review worksheet sheet quiz test homework
lesson day week unit module chapter part assignment activity""".split())


def _topic_words(text: str) -> set[str]:
    words = set()
    for word in re.findall(r"[a-z]+", str(text).lower()):
        if len(word) < 4 or word in _SMALL_WORDS:
            continue
        words.add(word[:-1] if len(word) > 4 and word.endswith("s") else word)
    return words


def topic_matches(topic: str, title: str) -> bool:
    """A Classroom title on the same topic: two shared words, or one long one ("fractions")."""
    shared = _topic_words(topic) & _topic_words(title)
    return len(shared) >= 2 or any(len(word) >= 6 for word in shared)


def classroom_work_like(teacher_id: str, class_id: str, topic: str, limit: int = 2) -> list[dict]:
    """Coursework the class's linked Classroom courses already have on this topic, newest
    first, from what Lulia last read (no Google call). Never raises: it is only a note."""
    from src.lms_agents.tools.google_connections import provider_enabled
    try:
        if not topic or not provider_enabled("classroom"):
            return []
        with transaction() as cur:
            cur.execute(
                """SELECT data FROM google_integration_sources
                   WHERE teacher_id = %s AND class_id = %s AND provider = 'classroom'""",
                (teacher_id, class_id),
            )
            rows = cur.fetchall()
    except Exception as exc:
        log.warning("classroom_work_like_failed", extra={"category": type(exc).__name__})
        return []
    found = {}
    for row in rows:
        data = row["data"] or {}
        for work in (data.get("calendar") or []) + (data.get("assignments") or []):
            title = str(work.get("title") or "")
            if work.get("id") in found or not topic_matches(topic, title):
                continue
            due = _date(work.get("due"))
            found[work.get("id") or title] = {
                "title": title, "due": due.isoformat() if due else "",
                "when": f"due {due.strftime('%b')} {due.day}" if due else "assigned",
            }
    return sorted(found.values(), key=lambda work: work["due"], reverse=True)[:limit]


def classroom_due(work: list[dict], course_url: str, today: date) -> list[dict]:
    """Published coursework with a due date from six weeks back to six months ahead,
    for the Calendar and for Create's "already in Classroom" note (Phase 75).
    Titles, links and dates only."""
    due = []
    for entry in work:
        day = _date(entry.get("dueDate"))
        if day is None or not today - timedelta(days=45) <= day <= today + timedelta(days=183):
            continue
        link = entry.get("alternateLink") or course_url
        due.append({
            "id": str(entry["id"]), "title": str(entry.get("title") or "Classroom assignment")[:300],
            "url": link if str(link).startswith("https://classroom.google.com/") else course_url,
            "due": day.isoformat(),
        })
    return sorted(due, key=lambda entry: entry["due"])[:300]


def _claim_refresh(teacher_id: str, provider: str, daily_day: date | None, source_id: str | None = None):
    with transaction() as cur:
        if source_id:
            cur.execute("SELECT * FROM google_integration_sources WHERE id=%s AND teacher_id=%s AND provider=%s",
                        (source_id, teacher_id, provider))
            target = cur.fetchone()
            if not target:
                raise SyncError("not_found", "Source not found.", 404)
            # Folder-only files must still be members before they can be checked.
            if not target["directly_selected"]:
                source_id = target["drive_folder_id"]
        state = connection_state(cur, teacher_id, provider, lock=True)
        if daily_day is not None and not state["daily_enabled"]:
            return None
        lease = str(uuid4())
        cur.execute(
            """INSERT INTO google_integration_refresh (teacher_id,provider,daily_date,lease_id,lease_until)
               VALUES (%s,%s,%s,%s,NOW() + INTERVAL '15 minutes')
               ON CONFLICT (teacher_id,provider) DO UPDATE SET
                   lease_id=EXCLUDED.lease_id, lease_until=EXCLUDED.lease_until,
                   daily_date=COALESCE(EXCLUDED.daily_date,google_integration_refresh.daily_date)
               WHERE (google_integration_refresh.lease_until IS NULL OR google_integration_refresh.lease_until < NOW())
                   AND (EXCLUDED.daily_date IS NULL
                        OR EXCLUDED.daily_date IS DISTINCT FROM google_integration_refresh.daily_date)
               RETURNING lease_id""",
            (teacher_id, provider, daily_day, lease),
        )
        if not cur.fetchone():
            return None
        cur.execute("""SELECT s.*, parent.external_id AS expected_folder_external_id FROM google_integration_sources s
                       LEFT JOIN google_integration_sources parent ON parent.id=s.drive_folder_id
                       WHERE s.teacher_id=%s AND s.provider=%s AND (%s::uuid IS NULL OR s.id=%s) ORDER BY s.id""",
                    (teacher_id, provider, source_id, source_id))
        return state, lease, [dict(row) for row in cur.fetchall()]


def _assert_refresh(cur, teacher_id, provider, revision, lease):
    assert_connection(cur, teacher_id, provider, revision)
    cur.execute("SELECT 1 FROM google_integration_refresh WHERE teacher_id=%s AND provider=%s AND lease_id=%s",
                (teacher_id, provider, lease))
    if not cur.fetchone():
        raise SyncError("stale", "This refresh is no longer active.", 409)


def _drive_membership_matches(cur, teacher_id, source):
    cur.execute("""SELECT 1 FROM google_integration_sources
                   WHERE id=%s AND teacher_id=%s AND provider='drive' AND class_id=%s
                   AND is_drive_folder=%s AND directly_selected=%s
                   AND drive_folder_id IS NOT DISTINCT FROM %s::uuid""",
                (source["id"], teacher_id, source["class_id"], source["is_drive_folder"],
                 source["directly_selected"], source["drive_folder_id"]))
    return bool(cur.fetchone())


def _check_drive_source(teacher_id, revision, lease, source):
    with transaction() as cur:
        _assert_refresh(cur, teacher_id, "drive", revision, lease)
        if not _drive_membership_matches(cur, teacher_id, source):
            raise SyncError("source_changed", "This Drive source changed during the check.", 409)
        return True


def _write_source(teacher_id, provider, revision, lease, source, item=None, data=None, recs=(), error=None) -> bool:
    with transaction() as cur:
        _assert_refresh(cur, teacher_id, provider, revision, lease)
        if provider == "drive" and not _drive_membership_matches(cur, teacher_id, source):
            return False
        if error:
            cur.execute("UPDATE google_integration_sources SET error=%s WHERE id=%s AND teacher_id=%s",
                        (error, source["id"], teacher_id))
            return bool(cur.rowcount)
        cur.execute(
            """UPDATE google_integration_sources SET name=%s, url=%s, version=%s,
                   data=COALESCE(%s,data), error=NULL, last_success_at=NOW()
               WHERE id=%s AND teacher_id=%s""",
            (item["name"], item["url"], item["version"], Json(data) if data is not None else None,
             source["id"], teacher_id),
        )
        if not cur.rowcount:
            return False
        if provider == "classroom" or recs:
            cur.execute("UPDATE google_integration_recommendations SET active=false WHERE source_id=%s", (source["id"],))
        for rec in recs:
            cur.execute(
                """INSERT INTO google_integration_recommendations
                   (id,source_id,teacher_id,class_id,provider,dedupe_key,kind,title,detail,url,counts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (source_id,dedupe_key) DO UPDATE SET active=true,kind=EXCLUDED.kind,title=EXCLUDED.title,
                       detail=EXCLUDED.detail,url=EXCLUDED.url,counts=EXCLUDED.counts""",
                (str(uuid4()), source["id"], teacher_id, source["class_id"], provider, rec["key"],
                 rec["kind"], rec["title"], rec["detail"], rec["url"], Json(rec["counts"])),
            )
        return True


def _finish_refresh(teacher_id, provider, revision, lease, updated, empty):
    with transaction() as cur:
        # Use the same lock order as disconnect and the cascading source tables.
        cur.execute(
            "SELECT 1 FROM google_integration_connections WHERE teacher_id=%s AND provider=%s AND revision=%s FOR UPDATE",
            (teacher_id, provider, revision),
        )
        if not cur.fetchone():
            return
        cur.execute(
            """UPDATE google_integration_refresh r SET lease_id=NULL, lease_until=NULL
               WHERE r.teacher_id=%s AND r.provider=%s AND r.lease_id=%s AND EXISTS (
                   SELECT 1 FROM google_integration_connections c
                   WHERE c.teacher_id=r.teacher_id AND c.provider=r.provider AND c.revision=%s
               )""",
            (teacher_id, provider, lease, revision),
        )
        if cur.rowcount and (updated or empty):
            cur.execute(
                "UPDATE google_integration_connections SET last_success_at=NOW() "
                "WHERE teacher_id=%s AND provider=%s AND revision=%s AND status='connected'",
                (teacher_id, provider, revision),
            )


def _mark_reconnect(teacher_id, provider, revision):
    with transaction() as cur:
        cur.execute(
            "UPDATE google_integration_connections SET status='reconnect',updated_at=NOW() "
            "WHERE teacher_id=%s AND provider=%s AND revision=%s",
            (teacher_id, provider, revision),
        )
        if cur.rowcount:
            cur.execute("UPDATE google_integration_sources SET error='reconnect' WHERE teacher_id=%s AND provider=%s",
                        (teacher_id, provider))


def _connection_is_current(teacher_id, provider, revision):
    with transaction() as cur:
        return connection_state(cur, teacher_id, provider)["revision"] == revision


async def _read_folder(api: GoogleAPI, source: dict) -> tuple[dict, list[dict]]:
    external_id = source["external_id"]
    raw = await api.json("GET", f"{DRIVE}/files/{_q(external_id)}", params={
        "fields": DRIVE_FIELDS + ",driveId", "supportsAllDrives": "true",
    })
    folder = drive_file(raw)
    if folder["mime_type"] != DRIVE_FOLDER:
        raise SyncError("not_found", "This Drive folder is unavailable.", 404)
    # Validate before interpolating a Drive query literal. The source was
    # originally selected by ID, and a shared drive ID only sets the corpus.
    if not re.fullmatch(r"[A-Za-z0-9_-]+", external_id):
        raise SyncError("invalid_folder", "Invalid Drive folder ID.")
    types = " or ".join(f"mimeType = '{mime}'" for mime in sorted(MIMES))
    params = {
        "q": f"'{external_id}' in parents and trashed = false and ({types})",
        "fields": f"nextPageToken,incompleteSearch,files({DRIVE_FIELDS})",
        "pageSize": 100, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
    }
    if raw.get("driveId"):
        params.update(corpora="drive", driveId=raw["driveId"])
    children = await api.pages(f"{DRIVE}/files", "files", params)
    return folder, [drive_file(child) for child in children if child.get("mimeType") in MIMES and not child.get("trashed")]


def _reconcile_drive_folders(teacher_id, revision, lease, listings, failures, *, scoped):
    """Reconcile complete listings under the same lease used by file reads."""
    with transaction() as cur:
        _assert_refresh(cur, teacher_id, "drive", revision, lease)
        folder_ids = [source["id"] for source, _, _ in listings] + [source["id"] for source, _ in failures]
        cur.execute("""SELECT id FROM google_integration_sources WHERE teacher_id=%s AND is_drive_folder
                       AND id=ANY(%s::uuid[]) FOR UPDATE""", (teacher_id, folder_ids))
        live = {row["id"] for row in cur.fetchall()}
        checked = []
        for source, folder, children in listings:
            if source["id"] not in live:
                continue
            # A file mapped directly or moved between tracked folders keeps its
            # stable source ID, pacing preview, and dismissed recommendations.
            children = {child["id"]: child for child in children}
            checked.append((source["id"], list(children)))
            if children:
                execute_values(
                    cur,
                    """INSERT INTO google_integration_sources
                           (id,teacher_id,provider,class_id,external_id,name,url,drive_folder_id,directly_selected)
                       VALUES %s ON CONFLICT (teacher_id,provider,class_id,external_id) DO UPDATE
                       SET name=EXCLUDED.name,url=EXCLUDED.url,drive_folder_id=EXCLUDED.drive_folder_id""",
                    [(str(uuid4()), teacher_id, "drive", source["class_id"], child["id"], child["name"],
                      child["url"], source["id"], False) for child in children.values()],
                )
            cur.execute("""UPDATE google_integration_sources SET name=%s,url=%s,version=%s,data=%s,
                           last_success_at=NOW(),error=NULL WHERE id=%s""",
                        (folder["name"], folder["url"], folder["version"], Json({"file_count": len(children)}), source["id"]))
        # Apply all moves before removing old memberships, whichever order the
        # folders were returned in. A listing error never authorizes removal.
        for folder_id, child_ids in checked:
            cur.execute("""UPDATE google_integration_sources SET drive_folder_id=NULL WHERE drive_folder_id=%s
                           AND directly_selected AND NOT (external_id=ANY(%s::text[]))""", (folder_id, child_ids))
            cur.execute("""DELETE FROM google_integration_sources WHERE drive_folder_id=%s AND NOT directly_selected
                           AND NOT (external_id=ANY(%s::text[]))""", (folder_id, child_ids))
        for source, error in failures:
            cur.execute("""UPDATE google_integration_sources SET error=%s WHERE teacher_id=%s
                           AND (id=%s OR (drive_folder_id=%s AND NOT directly_selected))""",
                        (error, teacher_id, source["id"], source["id"]))
        checked_ids = [folder_id for folder_id, _ in checked]
        cur.execute("""SELECT s.*, parent.external_id AS expected_folder_external_id FROM google_integration_sources s
                       LEFT JOIN google_integration_sources parent ON parent.id=s.drive_folder_id
                       WHERE s.teacher_id=%s AND s.provider='drive' AND NOT s.is_drive_folder
                       AND (s.drive_folder_id=ANY(%s::uuid[]) OR (%s AND s.directly_selected))
                       ORDER BY s.id""", (teacher_id, checked_ids, not scoped))
        return [dict(row) for row in cur.fetchall()], len(checked)


async def refresh_sources(
    teacher_id: str, provider: str, *, daily_day: date | None = None, source_id: str | None = None,
) -> dict:
    from src.lms_agents.tools.google_connections import GoogleConnectionError, provider_enabled
    if not provider_enabled(provider):
        raise SyncError("disabled", "This Google connection is unavailable.", 404)
    claim = await asyncio.to_thread(_claim_refresh, teacher_id, provider, daily_day, source_id)
    if not claim:
        return {"updated": 0, "failed": 0, "skipped": True}
    state, lease, sources = claim
    revision = state["revision"]
    updated, failed = 0, 0
    try:
        if not sources:
            return {"updated": 0, "failed": 0}
        api = await api_for(teacher_id, provider, expected_revision=revision)
        api.check_current = lambda: asyncio.to_thread(_connection_is_current, teacher_id, provider, revision)
        folders = [row for row in sources if row["is_drive_folder"]]
        if folders:
            listings, failures = [], []
            for folder in folders:
                try:
                    api.check_current = partial(asyncio.to_thread, _check_drive_source, teacher_id, revision, lease, folder)
                    item, children = await _read_folder(api, folder)
                    listings.append((folder, item, children))
                except SyncError as exc:
                    if exc.code == "source_changed":
                        continue
                    if exc.code in {"reconnect", "stale", "disconnected"}:
                        if exc.code == "reconnect":
                            await asyncio.to_thread(_mark_reconnect, teacher_id, provider, revision)
                        raise
                    failures.append((folder, exc.code))
            sources, updated = await asyncio.to_thread(
                _reconcile_drive_folders, teacher_id, revision, lease, listings, failures, scoped=source_id is not None,
            )
            failed += len(failures)
        try:
            today = datetime.now(ZoneInfo(state["timezone"])).date()
        except ZoneInfoNotFoundError:
            today = datetime.now(timezone.utc).date()
        for source in sources:
            try:
                text = None
                if provider == "drive":
                    api.check_current = partial(asyncio.to_thread, _check_drive_source, teacher_id, revision, lease, source)
                    result = await _read_drive(api, source)
                    text = result[1].pop("_text", None) if result[1] else None
                    if result[1] and (result[1].get("calendar") or result[1].get("planner")):
                        # A school calendar or a month-grid planner is not a lesson plan:
                        # keep none of its text for sheets (its lessons are the pacing).
                        await asyncio.to_thread(_drop_grounding, teacher_id, source)
                else:
                    result = await _read_classroom(api, source, today)
                if await asyncio.to_thread(_write_source, teacher_id, provider, revision, lease, source, *result):
                    updated += 1
                    if text:
                        await _ground(teacher_id, source, result[0], text)
            except SyncError as exc:
                if exc.code == "source_changed":
                    continue
                if exc.code in {"stale", "disconnected"}:
                    break
                if exc.code == "reconnect":
                    await asyncio.to_thread(_mark_reconnect, teacher_id, provider, revision)
                    failed += 1
                    break
                try:
                    if await asyncio.to_thread(_write_source, teacher_id, provider, revision, lease, source, error=exc.code):
                        failed += 1
                except SyncError as write_error:
                    if write_error.code in {"stale", "disconnected", "reconnect"}:
                        break
                    raise
    except GoogleConnectionError as exc:
        if exc.code == "reconnect":
            # The credential service marks the connection stale and retains data.
            # Do not let an old refresh mark a replacement connection's sources.
            await asyncio.to_thread(_mark_reconnect, teacher_id, provider, revision)
        raise
    finally:
        await asyncio.to_thread(_finish_refresh, teacher_id, provider, revision, lease, updated, not claim[2])
        if provider == "drive":
            try:
                await asyncio.to_thread(prune_drive_knowledge, teacher_id)
            except Exception as exc:  # cleanup only; the next check tries again
                log.warning("drive_knowledge_prune_failed", extra={"category": type(exc).__name__})
    log.info("Google refresh finished: provider=%s updated=%s failed=%s", provider, updated, failed)
    return {"updated": updated, "failed": failed}


def daily_candidates() -> list[list[str]]:
    from src.lms_agents.tools.google_connections import provider_enabled
    now = datetime.now(timezone.utc)
    with transaction() as cur:
        bind_google_scheduler(cur)
        cur.execute("SELECT * FROM security.google_schedules() ORDER BY teacher_id, provider")
        result = []
        for row in cur.fetchall():
            if provider_enabled(row["provider"]):
                day = daily_local_date(now, row["timezone"])
                if day is not None and day != row["daily_date"]:
                    result.append([str(row["teacher_id"]), row["provider"], day.isoformat()])
        return result


def planner_note(kind: str, counts: dict) -> str | None:
    if kind == "calendar":
        return None   # days off go on the Calendar, not into a week's note
    if kind == "performance":
        return grade_recommendation(counts) or "Review class performance in the linked Google Classroom assignment."
    if kind == "upcoming":
        return "Allow time to prepare for upcoming work in Google Classroom."
    return "Review the updated planning information from the selected Google Drive source."


def _load_material(cur, teacher_id, assignment_id):
    cur.execute(
        """SELECT a.assignment_id,a.class_id,a.file_paths,a.version,a.status,a.title,a.output_template_id,a.content_json,
                  a.work_order,a.design_theme,a.answer_key,a.key_corrections,a.qa_report,
                  ARRAY(SELECT u.class_id::text FROM assignment_class_uses u
                        WHERE u.assignment_id=a.assignment_id AND u.class_id IS NOT NULL) AS used_class_ids,
                  (SELECT ia.access_url FROM interactive_activities ia
                   WHERE ia.assignment_id=a.assignment_id AND ia.teacher_id=a.teacher_id
                     AND ia.is_active AND ia.status IN ('ready','active','live')
                     AND (ia.expires_at IS NULL OR ia.expires_at > NOW())
                   ORDER BY ia.created_at DESC LIMIT 1) student_link,
                  (SELECT json_build_object('url', ge.responder_url, 'fingerprint', ge.fingerprint,
                                            'version', ge.version, 'subject', ge.google_subject)
                   FROM google_exports ge
                   WHERE ge.assignment_id=a.assignment_id AND ge.teacher_id=a.teacher_id
                     AND ge.kind='form' AND ge.variant='student'
                   ORDER BY ge.created_at DESC LIMIT 1) form_receipt,
                  (SELECT gc.google_subject FROM google_integration_connections gc
                   WHERE gc.teacher_id=a.teacher_id AND gc.provider='drive' AND gc.status='connected') drive_subject
           FROM assignments a WHERE a.assignment_id=%s AND a.teacher_id=%s""",
        (assignment_id, teacher_id),
    )
    assignment = cur.fetchone()
    if not assignment:
        raise SyncError("assignment_not_found", "Material not found.", 404)
    if assignment["status"] not in {"complete", "completed", "ready"}:
        raise SyncError("material_unavailable", "Wait until the material is ready before creating a draft.", 409)
    from src.lms_agents.tools.trust import assessment_hold
    if reason := assessment_hold(assignment):
        raise SyncError("assessment_review", reason, 409)
    material = dict(assignment)
    _verify_form_link(material)
    return material


def _verify_form_link(material):
    """An unpublished replacement must suppress the previous student's link."""
    from src.lms_agents.tools.google_exports import source_export_fingerprint
    receipt = material.pop("form_receipt", None)
    account = material.pop("drive_subject", None)
    if receipt:
        material["file_paths"] = {k: v for k, v in (material.get("file_paths") or {}).items() if k != "responder_url"}
        material["form_link"] = None
        if (receipt.get("version") == material.get("version")
                and receipt.get("fingerprint") == source_export_fingerprint(material)
                and (not account or account == receipt.get("subject"))):
            material["form_link"] = receipt.get("url")


def _student_link(assignment):
    files = assignment["file_paths"] or {}
    url = (assignment.get("student_link") or files.get("activity_url") or files.get("responder_url")
           or assignment.get("form_link"))   # a Google Form made from this sheet
    if not isinstance(url, str):
        return None
    try:
        coursework_payload("Student link", link=url)
    except ValueError:
        return None
    return url


def _has_student_slides(assignment: dict) -> bool:
    from src.lms_agents.tools.slide_artwork import encoded_art

    content = assignment.get("content_json") or {}
    return bool(content.get("questions") and (
        (assignment.get("output_template_id") == "slide_deck" and content.get("deck"))
        or (assignment.get("work_order") or {}).get("delivery") == "student_slides"
        or encoded_art(content)
    ))


def _classroom_for_drafts(cur, teacher_id):
    """The teacher's Classroom connection, and whether Drive is the same Google account."""
    from src.lms_agents.tools.google_connections import provider_enabled

    classroom = connection_state(cur, teacher_id, "classroom")
    cur.execute(
        """SELECT google_subject FROM google_integration_connections
           WHERE teacher_id=%s AND provider='drive' AND status='connected'""",
        (teacher_id,),
    )
    drive = cur.fetchone()
    return classroom, bool(provider_enabled("drive") and drive and drive["google_subject"] == classroom["google_subject"])


def _draft_courses(cur, teacher_id, class_id):
    cur.execute(
        """SELECT external_id AS id,name,url,class_id FROM google_integration_sources
           WHERE teacher_id=%s AND provider='classroom' AND (%s::uuid IS NULL OR class_id=%s)
           ORDER BY name""",
        (teacher_id, class_id, class_id),
    )
    return list(map(dict, cur.fetchall()))


def _student_attachments(assignment, same_drive, question_text):
    from src.lms_agents.tools.assignment_pdf import html_for
    from src.lms_agents.tools.classroom_publication import student_question_text

    attachments = []
    if same_drive and _has_student_slides(assignment):
        attachments.append({"type": "slides", "label": "Google Slides · A copy for each student"})
    if link := _student_link(assignment):
        label = "Google Form quiz" if link == assignment.get("form_link") else "Student activity link"
        attachments.append({"type": "link", "label": label, "url": link})
    if same_drive and html_for(assignment, "student").strip():
        attachments.append({"type": "pdf", "label": "Private student PDF"})
    if question_text and student_question_text(assignment):
        attachments.append({"type": "student_text", "label": "Student questions in Classroom instructions"})
    return attachments


def _review_class(assignment, class_id):
    if not class_id or not assignment["class_id"]:
        return assignment["class_id"]
    if str(class_id) not in assignment["used_class_ids"]:
        raise SyncError("material_not_in_class", "Add this material to the class before sending it to Classroom.", 409)
    return class_id


def draft_attachments(teacher_id, assignment_id, class_id=None):
    from src.lms_agents.config.feature_flags import browser_assistant_enabled
    from src.lms_agents.tools.google_connections import provider_enabled

    if not provider_enabled("classroom"):
        raise SyncError("disabled", "Google Classroom is unavailable.", 404)
    with transaction() as cur:
        assignment = _load_material(cur, teacher_id, assignment_id)
        _, same_drive = _classroom_for_drafts(cur, teacher_id)
        class_id = _review_class(assignment, class_id)
        courses = _draft_courses(cur, teacher_id, class_id)
    return {
        "attachments": _student_attachments(assignment, same_drive, browser_assistant_enabled(teacher_id)),
        "version": assignment["version"],
        "courses": courses, "course_ids": list(dict.fromkeys(course["id"] for course in courses)),
        # The class a course gets linked to from the draft window.
        "class_id": str(class_id) if class_id else None,
    }


def draft_choices(teacher_id, assignment_ids, target_class_id=None):
    """Several materials at once (Phase 125): what each can attach, and what Classroom already
    has of this version. Nothing is sent here; each draft is still made by `create_draft`."""
    from src.lms_agents.config.feature_flags import browser_assistant_enabled
    from src.lms_agents.tools.google_connections import provider_enabled

    if not provider_enabled("classroom"):
        raise SyncError("disabled", "Google Classroom is unavailable.", 404)
    question_text = browser_assistant_enabled(teacher_id)
    materials, class_ids, courses = [], set(), None
    with transaction() as cur:
        classroom, same_drive = _classroom_for_drafts(cur, teacher_id)
        cur.execute(
            """SELECT assignment_id,version,course_id,status,url FROM google_classroom_draft_receipts
               WHERE teacher_id=%s AND google_subject=%s AND assignment_id=ANY(%s::uuid[])""",
            (teacher_id, classroom["google_subject"], list(assignment_ids)),
        )
        receipts = {}
        for row in cur.fetchall():
            receipts.setdefault((str(row["assignment_id"]), row["version"]), []).append(
                {"course_id": row["course_id"], "status": row["status"], "url": row["url"]})
        for assignment_id in dict.fromkeys(map(str, assignment_ids)):
            try:
                assignment = _load_material(cur, teacher_id, assignment_id)
                class_id = _review_class(assignment, target_class_id)
            except SyncError as exc:
                materials.append({"assignment_id": assignment_id, "attachments": [], "drafts": [],
                                  "problem": str(exc)})
                continue
            if class_id not in class_ids:
                class_ids.add(class_id)
                linked = _draft_courses(cur, teacher_id, class_id)
                ids = {course["id"] for course in linked}
                # A course every one of them may go to.
                courses = linked if courses is None else [c for c in courses if c["id"] in ids]
            materials.append({
                "assignment_id": assignment_id, "title": assignment["title"], "version": assignment["version"],
                "attachments": _student_attachments(assignment, same_drive, question_text),
                "drafts": receipts.get((assignment_id, assignment["version"]), []), "problem": None,
            })
    only_class = next(iter(class_ids)) if len(class_ids) == 1 else None
    return {
        "materials": materials, "drive_ready": same_drive,
        "courses": list({course["id"]: course for course in courses or []}.values()),
        "class_id": str(only_class) if only_class else None,
    }


def _require_linked_course(cur, teacher_id, assignment_id, primary_class_id, course_id):
    cur.execute("""
        SELECT s.class_id FROM google_integration_sources s
        WHERE s.teacher_id=%s AND s.provider='classroom' AND s.external_id=%s
          AND (%s::uuid IS NULL OR EXISTS (SELECT 1 FROM assignment_class_uses u
               WHERE u.assignment_id=%s AND u.class_id=s.class_id)) FOR SHARE OF s
        """, (teacher_id, course_id, primary_class_id, assignment_id))
    if not cur.fetchone():
        raise SyncError("unlinked_course", "Link a destination course to this class in Settings.", 409)


def _draft_context(teacher_id, assignment_id, course_id, attachment, expected_version):
    with transaction() as cur:
        classroom = connection_state(cur, teacher_id, "classroom")
        drive = connection_state(cur, teacher_id, "drive") if attachment in {"pdf", "slides"} else None
        if drive and drive["google_subject"] != classroom["google_subject"]:
            raise SyncError("account_mismatch", "Connect Drive and Classroom with the same Google account for this attachment.", 409)
        assignment = _load_material(cur, teacher_id, assignment_id)
        if attachment == "slides" and not _has_student_slides(assignment):
            raise SyncError("slides_unavailable", "Choose a material with student slides.", 409)
        if expected_version is not None and assignment["version"] != expected_version:
            raise SyncError("material_changed", "The material changed. Review it before creating a draft.", 409)
        _require_linked_course(cur, teacher_id, assignment_id, assignment["class_id"], course_id)
    return classroom, drive, assignment

def _validate_draft_destination(cur, key, classroom, drive):
    teacher_id, _, course_id, assignment_id, version = key
    assert_connection(cur, teacher_id, "classroom", classroom["revision"])
    if drive:
        assert_connection(cur, teacher_id, "drive", drive["revision"])
    cur.execute("SELECT class_id,version FROM assignments WHERE assignment_id=%s AND teacher_id=%s FOR SHARE",
                (assignment_id, teacher_id))
    material = cur.fetchone()
    if not material or material["version"] != version:
        raise SyncError("material_changed", "The material changed. Review it before creating a draft.", 409)
    _require_linked_course(cur, teacher_id, assignment_id, material["class_id"], course_id)


def _reserve_draft(key, classroom, drive, attempt_id, title, attachment=None) -> dict | None:
    with transaction() as cur:
        _validate_draft_destination(cur, key, classroom, drive)
        cur.execute(
            """INSERT INTO google_classroom_draft_receipts
               (teacher_id,google_subject,course_id,assignment_id,version,status,attempt_id,title)
               VALUES (%s,%s,%s,%s,%s,'creating',%s,%s) ON CONFLICT DO NOTHING RETURNING status""",
            (*key, attempt_id, title),
        )
        if cur.fetchone():
            return None
        cur.execute(
            """SELECT status,google_draft_id,url,material FROM google_classroom_draft_receipts
               WHERE teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s AND version=%s""",
            key,
        )
        existing = cur.fetchone()
        if existing and existing["status"] == "created":
            material = existing.get("material") or {}
            if attachment == "slides" and (material.get("driveFile") or {}).get("shareMode") != "STUDENT_COPY":
                raise SyncError("draft_attachment_changed", "This version already has a Classroom draft in a different format.", 409)
            return {"id": existing["google_draft_id"], "url": existing["url"], "status": "existing"}
        raise SyncError("draft_uncertain", "Check the course in Classroom before retrying. A draft request may already have reached Google.", 409)


def _refresh_prepared_pdf_draft(key, classroom, drive, attempt_id):
    # A slow PDF render must neither send an old material version nor start
    # uploading after the teacher reconciled an expired attempt.
    with transaction() as cur:
        _validate_draft_destination(cur, key, classroom, drive)
        cur.execute(
            """UPDATE google_classroom_draft_receipts SET created_at=NOW(),updated_at=NOW()
               WHERE teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s
                 AND version=%s AND attempt_id=%s AND status='creating'""",
            (*key, attempt_id),
        )
        if not cur.rowcount:
            raise SyncError("stale", "The Classroom draft attempt is no longer active.", 409)


def _complete_draft(key, attempt_id, status, google_id=None, url=None):
    with transaction() as cur:
        cur.execute(
            """UPDATE google_classroom_draft_receipts SET status=%s,google_draft_id=%s,url=%s,updated_at=NOW()
               WHERE teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s
                 AND version=%s AND attempt_id=%s AND status='creating'""",
            (status, google_id, url, *key, attempt_id),
        )


def _record_draft_material(key, attempt_id, material):
    with transaction() as cur:
        cur.execute(
            """UPDATE google_classroom_draft_receipts SET material=%s
               WHERE teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s
                 AND version=%s AND attempt_id=%s AND status='creating'""",
            (Json(material), *key, attempt_id),
        )
        if not cur.rowcount:
            raise SyncError("stale", "The Classroom draft attempt is no longer active.", 409)


def _student_pdf(assignment_id, assignment):
    from src.lms_agents.tools import assignment_pdf, storage

    with io.BytesIO() as file:
        artifact = assignment_pdf.ensure_pdf(str(assignment_id), assignment, "student")
        storage.get_to_fileobj(assignment_pdf.bucket_name(), artifact["key"], file)
        content = file.getvalue()
    if not content.startswith(b"%PDF-") or len(content) > MAX_SOURCE_BYTES:
        raise SyncError("pdf_unavailable", "The student PDF is unreadable or exceeds the supported size.", 422)
    return content


def _release_draft(key, attempt_id):
    with transaction() as cur:
        cur.execute(
            """DELETE FROM google_classroom_draft_receipts WHERE teacher_id=%s AND google_subject=%s
               AND course_id=%s AND assignment_id=%s AND version=%s AND attempt_id=%s AND status='creating'""",
            (*key, attempt_id),
        )


async def _upload_private_pdf(api: GoogleAPI, title: str, content: bytes) -> str:
    import json

    boundary = uuid4().hex
    metadata = json.dumps({"name": f"{title}.pdf", "mimeType": "application/pdf"})
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n"
        f"--{boundary}\r\nContent-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    result = await api.json(
        "POST", "https://www.googleapis.com/upload/drive/v3/files",
        params={"uploadType": "multipart", "fields": "id"},
        headers={"Content-Type": f"multipart/related; boundary={boundary}"}, content=body,
    )
    if not result.get("id"):
        raise SyncError("upload_unconfirmed", "Google did not confirm the private PDF upload.", 502)
    return result["id"]


def _slides_points(assignment) -> int | None:
    """What a set of student slides is worth, from its key. A teaching deck has no answers to mark."""
    from src.lms_agents.tools.answer_rules import grading_key, key_is_usable

    if assignment.get("output_template_id") == "slide_deck":
        return None
    try:
        items = grading_key(assignment)
        return max(1, round(sum(item["points"] for item in items))) if key_is_usable(items) else None
    except Exception as exc:  # noqa: BLE001 - a draft without points is still a draft
        log.warning(f"[google] no points for a slides draft: {exc}")
        return None


async def _classroom_slides(teacher_id, assignment_id, assignment, drive):
    from src.lms_agents.tools import google_exports, student_slides
    from src.lms_agents.tools.assignment_pptx import PptxUnavailable, pptx_bytes, slides_export_variant

    is_deck = assignment["output_template_id"] == "slide_deck"
    variant = (slides_export_variant(assignment, "classroom-deck") if is_deck
               else student_slides.drive_variant(assignment).replace("chromebook", "classroom", 1))
    version = assignment["version"]
    found = await asyncio.to_thread(
        google_exports.existing, teacher_id, "slides", subject=drive["google_subject"],
        assignment_id=assignment_id, variant=variant, version=version,
    )
    if found:
        return found["google_file_id"]
    try:
        if is_deck:
            data = await asyncio.to_thread(pptx_bytes, assignment_id, assignment, "student", "editable")
        else:
            data = await asyncio.to_thread(student_slides.student_slides_bytes, assignment_id, assignment)
    except (PptxUnavailable, student_slides.StudentSlidesUnavailable) as exc:
        raise SyncError("slides_unavailable", str(exc), 422) from None
    api = await api_for(teacher_id, "drive", expected_revision=drive["revision"])
    api.check_current = lambda: asyncio.to_thread(_connection_is_current, teacher_id, "drive", drive["revision"])
    result = await google_exports.upload_office_file(
        teacher_id, "slides", assignment["title"], data, assignment_id=assignment_id,
        variant=variant, version=version, drive_session=(api, drive["google_subject"]),
    )
    return result["file_id"]


def _draft_connections_current(teacher_id, classroom_revision, drive_revision=None):
    expected = {"classroom": str(classroom_revision)}
    if drive_revision is not None:
        expected["drive"] = str(drive_revision)
    with transaction() as cur:
        cur.execute(
            """SELECT provider,revision FROM google_integration_connections
               WHERE teacher_id=%s AND status='connected' AND provider=ANY(%s)""",
            (teacher_id, list(expected)),
        )
        return {row["provider"]: str(row["revision"]) for row in cur.fetchall()} == expected


async def create_draft(teacher_id, assignment_id, course_id, title, attachment, expected_version=None, *, due_at=None):
    from src.lms_agents.tools.assignment_pdf import PdfUnavailable
    from src.lms_agents.config.feature_flags import browser_assistant_enabled
    from src.lms_agents.tools.classroom_publication import set_due_time, student_question_text, text_receipt
    from src.lms_agents.tools.google_connections import GoogleConnectionError

    classroom, drive, assignment = await asyncio.to_thread(
        _draft_context, teacher_id, assignment_id, course_id, attachment, expected_version,
    )
    title = title.strip()[:300]
    if not title:
        raise SyncError("title_required", "Give the draft a title.")
    api = await api_for(teacher_id, "classroom", expected_revision=classroom["revision"], require_write=True)
    api.check_current = lambda: asyncio.to_thread(
        _draft_connections_current, teacher_id, classroom["revision"], drive["revision"] if drive else None,
    )
    drive_api, pdf = None, None
    if attachment == "pdf":
        drive_api = await api_for(teacher_id, "drive", expected_revision=drive["revision"])
        drive_api.check_current = lambda: asyncio.to_thread(_connection_is_current, teacher_id, "drive", drive["revision"])
        payload = None
    elif attachment == "slides":
        payload = None
    elif attachment == "student_text":
        description = student_question_text(assignment) if browser_assistant_enabled(teacher_id) else None
        if not description:
            raise SyncError("text_unavailable", "Choose an attachment that preserves the student activity.", 409)
        payload = {"title": title, "description": description, "workType": "ASSIGNMENT", "state": "DRAFT"}
    else:
        try:
            payload = coursework_payload(title, link=_student_link(assignment))
        except ValueError:
            raise SyncError("link_unavailable", "This material has no student-ready link. Choose a private student PDF if available.") from None
    key = (teacher_id, classroom["google_subject"], course_id, assignment_id, assignment["version"])
    attempt_id = str(uuid4())
    reservation = (key, classroom, drive, attempt_id, title)
    existing = await asyncio.to_thread(_reserve_draft, *reservation, **({"attachment": "slides"} if attachment == "slides" else {}))
    if existing:
        return existing
    if drive_api:
        # Rendering can be slow. Only the request that reserved the draft
        # needs a PDF; no Google file exists yet if preparation fails.
        try:
            pdf = await asyncio.to_thread(_student_pdf, assignment_id, assignment)
            await asyncio.to_thread(_refresh_prepared_pdf_draft, key, classroom, drive, attempt_id)
        except PdfUnavailable:
            await asyncio.to_thread(_release_draft, key, attempt_id)
            raise SyncError("pdf_unavailable", "This material has no student PDF yet.", 422) from None
        except asyncio.CancelledError:
            await asyncio.shield(asyncio.to_thread(_release_draft, key, attempt_id))
            raise
        except Exception:
            await asyncio.to_thread(_release_draft, key, attempt_id)
            raise
    file_id = None
    try:
        async with asyncio.timeout(90):
            if drive_api:
                file_id = await _upload_private_pdf(drive_api, title, pdf)
                payload = coursework_payload(title, file_id=file_id)
            elif attachment == "slides":
                slides_id = await _classroom_slides(teacher_id, assignment_id, assignment, drive)
                payload = coursework_payload(title, file_id=slides_id, make_student_copy=True)
            # Keep the assessment's point scale for Classroom, whatever the delivery format.
            if attachment == "slides" or (assignment.get("work_order") or {}).get("assessment_plan"):
                if points := await asyncio.to_thread(_slides_points, assignment):
                    payload["maxPoints"] = points
            set_due_time(payload, due_at)
            marker = text_receipt(payload["description"]) if attachment == "student_text" else payload["materials"][0]
            await asyncio.to_thread(_record_draft_material, key, attempt_id, marker)
            draft = await api.json("POST", f"{CLASSROOM}/courses/{_q(course_id)}/courseWork", json=payload)
            draft_id = draft.get("id")
            if not draft_id:
                raise SyncError("google_unavailable", "Google did not return a Classroom draft ID.", 502)
    except SyncError as exc:
        if attachment == "slides" and payload is None:
            await asyncio.to_thread(_release_draft, key, attempt_id)
            raise
        if exc.status in {400, 401, 403, 404} or exc.code in {"stale", "disconnected", "reconnect"}:
            if file_id:
                try:
                    await drive_api.request("DELETE", f"{DRIVE}/files/{_q(file_id)}")
                except SyncError:
                    log.info("Google did not remove the unattached private draft PDF")
            await asyncio.to_thread(_release_draft, key, attempt_id)
            raise
        await asyncio.to_thread(_complete_draft, key, attempt_id, "uncertain")
        raise SyncError("draft_uncertain", "Google did not confirm the draft. Check the course in Classroom before retrying.", 409) from None
    except GoogleConnectionError:
        await asyncio.to_thread(_release_draft, key, attempt_id)
        raise
    except TimeoutError:
        if attachment == "slides" and payload is None:
            await asyncio.to_thread(_release_draft, key, attempt_id)
            raise SyncError("slides_unavailable", "Google could not prepare the Slides file. Try again.", 502) from None
        await asyncio.to_thread(_complete_draft, key, attempt_id, "uncertain")
        raise SyncError("draft_uncertain", "Google did not confirm the draft. Check the course in Classroom before retrying.", 409) from None
    except asyncio.CancelledError:
        if attachment == "slides" and payload is None:
            await asyncio.shield(asyncio.to_thread(_release_draft, key, attempt_id))
        else:
            await asyncio.shield(asyncio.to_thread(_complete_draft, key, attempt_id, "uncertain"))
        raise
    url = draft.get("alternateLink") or f"https://classroom.google.com/c/{_q(course_id)}"
    if not url.startswith("https://classroom.google.com/"):
        url = f"https://classroom.google.com/c/{_q(course_id)}"
    await asyncio.to_thread(_complete_draft, key, attempt_id, "created", str(draft_id), url)
    return {"id": str(draft_id), "url": url, "status": "created"}


def draft_recovery_ready(status: str, checked_at: datetime, *, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return status in {"creating", "uncertain"} and now - checked_at >= timedelta(minutes=3)


def _coursework_created(coursework: dict) -> datetime | None:
    try:
        created = datetime.fromisoformat(coursework["creationTime"].replace("Z", "+00:00"))
        return created if created.tzinfo else None
    except (KeyError, AttributeError, TypeError, ValueError):
        return None


def possible_draft_receipt_match(coursework: dict, course_id: str, receipt: dict) -> bool:
    if not (
        receipt["title"] and coursework.get("id") and coursework.get("associatedWithDeveloper") is True
        and str(coursework.get("courseId")) == course_id and coursework.get("title") == receipt["title"]
        and coursework.get("state") in {"DRAFT", "PUBLISHED"}
    ):
        return False
    created = _coursework_created(coursework)
    attempted = receipt["created_at"]
    # An exact creation time is needed to link the item. If Google leaves it
    # out, still block a potentially duplicative retry.
    return created is None or attempted - timedelta(seconds=15) <= created <= attempted + timedelta(minutes=3)


def _google_form_key(value: str | None) -> tuple[str, str] | None:
    if not value or not isinstance(value, str):
        return None
    try:
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc != "docs.google.com":
            return None
    except ValueError:
        return None
    match = re.fullmatch(r"/forms/(?:u/\d+/)?d/(e/)?([A-Za-z0-9_-]+)(?:/(?:viewform|edit|formResponse))?/?", url.path)
    return (match.group(1) or "", match.group(2)) if match else None


def matches_draft_receipt(coursework: dict, course_id: str, receipt: dict) -> bool:
    expected = receipt["material"]
    if not (expected and possible_draft_receipt_match(coursework, course_id, receipt) and _coursework_created(coursework)):
        return False
    materials = coursework.get("materials") or []
    if "student_text_sha256" in expected:
        from src.lms_agents.tools.classroom_publication import text_receipt
        return not materials and text_receipt(coursework.get("description") or "") == expected
    if len(materials) != 1:
        return False
    actual = materials[0]
    if "link" in expected:
        link_url = (actual.get("link") or {}).get("url")
        form_url = (actual.get("form") or {}).get("formUrl")
        source_url = expected["link"]["url"]
        if link_url == source_url or form_url == source_url:
            return True
        source_form = _google_form_key(source_url)
        return bool(source_form and source_form == _google_form_key(form_url or link_url))
    if "driveFile" in expected:
        actual_drive = actual.get("driveFile") or {}
        expected_drive = expected["driveFile"]
        return (
            (actual_drive.get("driveFile") or {}).get("id") == expected_drive["driveFile"]["id"]
            and actual_drive.get("shareMode", "VIEW") == expected_drive.get("shareMode", "VIEW")
        )
    return False


def _get_draft_receipt(key):
    with transaction() as cur:
        cur.execute(
            """SELECT attempt_id,status,title,material,created_at,updated_at,google_draft_id,url
               FROM google_classroom_draft_receipts WHERE teacher_id=%s AND google_subject=%s
                 AND course_id=%s AND assignment_id=%s AND version=%s""", key,
        )
        return cur.fetchone()


def _reconcile_draft_receipt(key, revision, receipt, draft=None):
    teacher_id, _, course_id, assignment_id, version = key
    values = (*key, receipt["attempt_id"], receipt["updated_at"])
    where = (
        " WHERE teacher_id=%s AND google_subject=%s AND course_id=%s AND assignment_id=%s "
        "AND version=%s AND attempt_id=%s AND updated_at=%s AND status IN ('creating','uncertain')"
    )
    with transaction() as cur:
        assert_connection(cur, teacher_id, "classroom", revision)
        cur.execute(
            "SELECT class_id FROM assignments WHERE teacher_id=%s AND assignment_id=%s AND version=%s FOR SHARE",
            (teacher_id, assignment_id, version),
        )
        material = cur.fetchone()
        if not material:
            raise SyncError("material_changed", "The material changed. Review it before creating a draft.", 409)
        _require_linked_course(cur, teacher_id, assignment_id, material["class_id"], course_id)
        if draft:
            google_id = str(draft["id"])
            url = _classroom_draft_url(draft, course_id)
            cur.execute(
                "UPDATE google_classroom_draft_receipts SET status='created',google_draft_id=%s,url=%s,updated_at=NOW()"
                + where,
                (google_id, url, *values),
            )
        else:
            cur.execute("DELETE FROM google_classroom_draft_receipts" + where, values)
        if not cur.rowcount:
            raise SyncError("draft_changed", "The draft attempt changed. Close this dialog and check again.", 409)
    return {"id": google_id, "url": url, "status": "existing"} if draft else {"status": "retry_allowed"}


def _classroom_draft_url(draft, course_id):
    course_url = f"https://classroom.google.com/c/{_q(course_id)}"
    url = draft.get("alternateLink") or course_url
    return url if isinstance(url, str) and url.startswith("https://classroom.google.com/") else course_url


async def reconcile_draft(teacher_id, assignment_id, course_id, version, resolution, coursework_id=None):
    classroom, _, _ = await asyncio.to_thread(
        _draft_context, teacher_id, assignment_id, course_id, "link", version,
    )
    key = (teacher_id, classroom["google_subject"], course_id, assignment_id, version)
    receipt = await asyncio.to_thread(_get_draft_receipt, key)
    if not receipt:
        raise SyncError("draft_not_found", "There is no unresolved draft attempt for this material.", 404)
    if receipt["status"] == "created":
        return {"id": receipt["google_draft_id"], "url": receipt["url"], "status": "existing"}
    if not draft_recovery_ready(receipt["status"], receipt["updated_at"]):
        raise SyncError("draft_wait", "Wait three minutes after the last attempt, then check Classroom again.", 409)
    api = await api_for(teacher_id, "classroom", expected_revision=classroom["revision"])
    api.check_current = lambda: asyncio.to_thread(_connection_is_current, teacher_id, "classroom", classroom["revision"])
    course_work = f"{CLASSROOM}/courses/{_q(course_id)}/courseWork"
    fields = "id,courseId,title,materials,creationTime,alternateLink,state,associatedWithDeveloper"
    if (receipt.get("material") or {}).get("student_text_sha256"):
        fields += ",description"
    draft = None
    if resolution == "found":
        if not coursework_id:
            raise SyncError("draft_id_required", "Enter the Classroom assignment ID.")
        draft = await api.json("GET", f"{course_work}/{_q(coursework_id)}", params={"fields": fields})
        if str(draft.get("id")) != coursework_id or not matches_draft_receipt(draft, course_id, receipt):
            raise SyncError("draft_mismatch", "The Classroom item does not match this draft attempt.", 409)
    elif receipt["material"]:
        rows = await api.pages(course_work, "courseWork", {
            "courseWorkStates": ["DRAFT", "PUBLISHED"], "pageSize": 100,
            "orderBy": "updateTime desc", "fields": f"nextPageToken,courseWork({fields})",
        })
        matches = [row for row in rows if matches_draft_receipt(row, course_id, receipt)]
        if len(matches) > 1:
            raise SyncError("draft_multiple", "There are multiple possible matches. Confirm the correct Classroom assignment ID.", 409)
        if matches:
            draft = matches[0]
        elif any(possible_draft_receipt_match(row, course_id, receipt) for row in rows):
            raise SyncError("draft_ambiguous", "Classroom has a possible match. Review that item before attempting another draft.", 409)
    return await asyncio.to_thread(_reconcile_draft_receipt, key, classroom["revision"], receipt, draft)
