"""Create a teacher's courses and attach periods to ordinary class records."""
from contextlib import contextmanager
from uuid import UUID

from psycopg2.errors import UniqueViolation

from fastapi import HTTPException

from src.lms_agents.tools.grade_levels import grade_label
from src.lms_agents.tools.standards_match import standards_subject


@contextmanager
def distinct_period():
    """Surface a concurrent, reassigned or restored section's period collision."""
    try:
        yield
    except UniqueViolation as exc:
        if exc.diag.constraint_name == "studio_section_period":
            raise HTTPException(409, "Another class already uses that period in this course.") from None
        raise


def same_subject(left: str, right: str) -> bool:
    return (standards_subject(left) or "").casefold() == (standards_subject(right) or "").casefold()


def _name(value, limit: int, label: str) -> str:
    text = " ".join(value.split()) if isinstance(value, str) else ""
    if not text or len(text) > limit:
        raise HTTPException(400, f"Enter a {label} of up to {limit} characters.")
    return text


def _clean_courses(rows) -> list[dict]:
    if not isinstance(rows, list) or not rows:
        raise HTTPException(400, "Add a course and at least one period.")
    courses = []
    names, linked = set(), set()
    for raw in rows:
        course = raw if isinstance(raw, dict) else {}
        name = _name(course.get("name"), 80, "course name")
        subject = _name(course.get("subject"), 60, "subject")
        if name.casefold() in names:
            raise HTTPException(400, f"List {name} once and add its periods underneath.")
        names.add(name.casefold())
        if not isinstance(course.get("sections"), list) or not course["sections"]:
            raise HTTPException(400, f"Add a period to {name}.")
        sections, periods = [], set()
        for raw_section in course["sections"]:
            row = raw_section if isinstance(raw_section, dict) else {}
            period = _name(row.get("period"), 60, "period name")
            grade = str(row.get("grade_level") or "").strip()
            if grade not in {"9", "10", "11", "12"}:
                raise HTTPException(400, "Choose a grade from 9 to 12 for each period.")
            if period.casefold() in periods:
                raise HTTPException(400, f"Give each period of {name} a distinct name.")
            periods.add(period.casefold())
            class_id = row.get("class_id")
            if class_id is not None:
                try:
                    class_id = str(UUID(str(class_id)))
                except ValueError:
                    raise HTTPException(400, "Choose an existing class from your list.") from None
                if class_id in linked:
                    raise HTTPException(400, "Link an existing class to just one period.")
                linked.add(class_id)
            sections.append({"period": period, "grade_level": grade, "class_id": class_id})
        courses.append({"name": name, "subject": subject, "sections": sections})
    return courses


def save_courses(cur, teacher_id: str, rows, school_year: str, limit: int | None) -> None:
    """The caller locks the teacher row and commits the whole batch together."""
    courses = _clean_courses(rows)
    cur.execute("SELECT COUNT(*) FROM classes WHERE teacher_id = %s AND archived_at IS NULL", (teacher_id,))
    active_count = cur.fetchone()[0]
    for course in courses:
        cur.execute("""INSERT INTO teacher_courses (teacher_id, name, subject) VALUES (%s, %s, %s)
                       ON CONFLICT (teacher_id, lower(name)) DO NOTHING""",
                    (teacher_id, course["name"], course["subject"]))
        cur.execute("""SELECT course_id, name, subject FROM teacher_courses
                       WHERE teacher_id = %s AND lower(name) = lower(%s)""", (teacher_id, course["name"]))
        course_id, name, subject = cur.fetchone()
        if not same_subject(subject, course["subject"]):
            raise HTTPException(409, f"{name} is already saved with the subject {subject}.")
        for section in course["sections"]:
            period, grade, class_id = section["period"], section["grade_level"], section["class_id"]
            if class_id:
                cur.execute("""SELECT course_id, grade_level, subject FROM classes
                               WHERE teacher_id = %s AND class_id = %s AND archived_at IS NULL FOR UPDATE""",
                            (teacher_id, class_id))
                existing = cur.fetchone()
                if not existing:
                    raise HTTPException(404, "That class is unavailable.")
                if existing[0] and existing[0] != course_id:
                    raise HTTPException(409, "That class already belongs to another course.")
                if grade_label(existing[1]) != grade or not same_subject(existing[2], subject):
                    raise HTTPException(400, "The course subject and period grade must match the chosen class.")
                cur.execute("""UPDATE classes SET course_id = %s, period = %s, updated_at = NOW()
                               WHERE teacher_id = %s AND class_id = %s""", (course_id, period, teacher_id, class_id))
                continue
            cur.execute("""SELECT grade_level FROM classes
                           WHERE teacher_id = %s AND course_id = %s AND school_year = %s
                             AND lower(btrim(period)) = lower(%s) AND archived_at IS NULL""",
                        (teacher_id, course_id, school_year, period))
            existing = cur.fetchone()
            if existing:
                if grade_label(existing[0]) != grade:
                    raise HTTPException(409, f"{name}, {period} is already saved with a different grade.")
                continue
            if limit is not None and active_count >= limit:
                raise HTTPException(402, f"Your plan includes {limit} active class(es). Each new period adds a class.")
            cur.execute("""INSERT INTO classes (teacher_id, course_id, name, subject, grade_level, period, school_year)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (teacher_id, course_id, f"{name} · {period}", subject, grade, period, school_year))
            active_count += 1
