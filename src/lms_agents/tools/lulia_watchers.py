"""Lulia's list and the morning note (Phase 57). No model is called here.

Watchers read what is already stored and say what needs the teacher: a stack waiting
for approval, students missing from one, a mistake a class shares, a lesson with no
sheet or one not printed, next week not planned, a class with no list. They run after
a scan, a print or an approval (``touch`` marks the list stale) and on the first open
of the teacher's day. Each finding has a ``repeat_key``, so a thing the teacher dealt
with or waved off is not raised again.

Lulia reads and suggests. Nothing here prints, files or changes a grade.
"""
from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.routers.teacher_calendar import PLAN_STATUSES, lessons_by_date
from src.lms_agents.tools.answer_rules import has_key, parse_number, tidy
from src.lms_agents.tools.grade_review import CREDIT_LINE
from src.lms_agents.tools.school_calendar import get_school_days

log = logging.getLogger(__name__)

RANKS = {"stack": 10, "mistake": 20, "tomorrow": 30, "missing": 40, "next_week": 50, "no_list": 60}
MIN_PAPERS = 5                  # fewer approved papers than this is not a class pattern
MIN_SAME = 3                    # students who must share the same wrong answer
MIN_SHARE = 0.25                # and the part of the class they must be
MISTAKE_DAYS = 21
MISSING_DAYS = 7
STALE_AFTER = timedelta(minutes=5)
NOTE_LINES = 5
SHEET_TEMPLATES_NOT = ("slide_deck", "label_diagram", "teacher_guide")


# ---------------------------------------------------------------------------
# Small pieces, no database
# ---------------------------------------------------------------------------
def zone(name: Optional[str]):
    try:
        return ZoneInfo(name) if name else timezone.utc
    except Exception:  # noqa: BLE001 - a bad or unknown name is just UTC
        return timezone.utc


def valid_zone(name: Optional[str]) -> bool:
    if not name or len(name) > 64:
        return False
    try:
        ZoneInfo(name)
        return True
    except Exception:  # noqa: BLE001
        return False


def plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def number_list(numbers: list[int], limit: int = 6) -> str:
    """#4 and #12, or the first few and how many more."""
    shown = [f"#{n}" for n in sorted(numbers)]
    if len(shown) > limit:
        return ", ".join(shown[:limit]) + f" and {len(shown) - limit} more"
    if len(shown) < 2:
        return "".join(shown)
    return ", ".join(shown[:-1]) + f" and {shown[-1]}"


def next_school_day(days: list[dict], after: date) -> Optional[date]:
    for day in sorted(days, key=lambda d: str(d["date"])):
        when = date.fromisoformat(str(day["date"])[:10])
        if when > after and day.get("is_school_day"):
            return when
    return None


def _answer_group(text: str) -> str:
    number = parse_number(text)
    if number is not None:
        return f"n:{number.value}:{number.unit or ''}"
    return "t:" + " ".join(text.casefold().split())


def shared_mistakes(rows: list[dict], *, min_papers: int = MIN_PAPERS, min_same: int = MIN_SAME,
                    min_share: float = MIN_SHARE) -> list[dict]:
    """Questions where enough of a class gave the same wrong answer. 2/4 and 1/2 are one answer."""
    papers = {r["student_id"] for r in rows}
    if len(papers) < min_papers:
        return []
    by_question: dict[int, dict[str, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    keys: dict[int, str] = {}
    for row in rows:
        number = row["question_number"]
        if has_key(row.get("correct_answer")):
            keys[number] = tidy(row["correct_answer"])
        if float(row.get("points_earned") or 0) >= float(row.get("points_possible") or 1) * CREDIT_LINE:
            continue
        text = tidy(row.get("student_response"))
        if not has_key(text) or text.casefold() in ("blank", "no answer"):
            continue
        by_question[number][_answer_group(text)][row["student_id"]] = text
    out = []
    for number, groups in by_question.items():
        if number not in keys:
            continue
        group, students = max(groups.items(), key=lambda kv: (len(kv[1]), kv[0]))
        if len(students) >= min_same and len(students) / len(papers) >= min_share:
            shown = Counter(students.values()).most_common(1)[0][0]
            out.append({"question_number": number, "wrong_answer": shown, "group": group, "count": len(students),
                        "papers": len(papers), "correct_answer": keys[number]})
    return sorted(out, key=lambda m: (-m["count"], m["question_number"]))


def build_note(now: datetime, school_today: bool, lessons: list[dict], items: list[dict],
               class_name: Optional[str] = None) -> dict:
    """The morning note: a greeting and up to five true lines, written by code. `class_name` when it is one class's."""
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    headline = f"Good {part}. " + ("Here is your day." if school_today else "No school today.")
    lines = [f"{l['class_name']} has {l['title']} today." for l in lessons[:2]] if school_today else []
    for item in items:
        if len(lines) >= NOTE_LINES:
            break
        if item.get("note_line"):
            lines.append(item["note_line"])
    return {"day": now.strftime("%A"), "headline": headline,
            "lines": lines or [f"Nothing is waiting in {class_name}." if class_name else "Nothing is waiting for you."]}


def _day_word(when: date) -> str:
    return when.strftime("%A")


# ---------------------------------------------------------------------------
# Watchers
# ---------------------------------------------------------------------------
def _classes(cur, teacher_id: str) -> list[dict]:
    cur.execute("SELECT class_id::text, name, grade_level, subject FROM classes "
                "WHERE teacher_id = %s::uuid AND archived_at IS NULL ORDER BY name", (teacher_id,))
    return [dict(r) for r in cur.fetchall()]


def _rosters(cur, class_ids: list[str]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = defaultdict(dict)
    if class_ids:
        cur.execute("SELECT class_id::text, student_id::text, class_number FROM students "
                    "WHERE class_id = ANY(%s::uuid[]) AND active AND class_number IS NOT NULL", (class_ids,))
        for row in cur.fetchall():
            out[row["class_id"]][row["student_id"]] = row["class_number"]
    return out


def _stack_items(cur, teacher_id: str, rosters: dict) -> list[dict]:
    cur.execute(
        """SELECT a.assignment_id::text AS assignment_id, a.title, c.class_id::text AS class_id, c.name AS class_name,
                  COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE s.approved_at IS NULL) AS waiting,
                  COUNT(*) FILTER (WHERE s.approved_at IS NULL AND s.status = 'graded') AS ready,
                  MIN(s.submission_id::text) FILTER (WHERE s.approved_at IS NULL AND s.status <> 'graded') AS first_flagged,
                  MIN(s.submission_id::text) FILTER (WHERE s.approved_at IS NULL) AS first_waiting,
                  COUNT(*) FILTER (WHERE s.submission_method = 'scan_batch') AS scanned,
                  MAX(s.created_at) AS last_paper,
                  MAX(s.created_at) >= NOW() - make_interval(days => %s) AS recent,
                  ARRAY_AGG(DISTINCT s.student_id::text) FILTER (WHERE s.student_id IS NOT NULL) AS students
           FROM submissions s
           JOIN assignments a ON a.assignment_id = s.assignment_id
           JOIN classes c ON c.class_id = COALESCE(s.class_id, a.class_id)
           WHERE a.teacher_id = %s::uuid AND c.teacher_id = %s::uuid AND c.archived_at IS NULL
           GROUP BY a.assignment_id, a.title, c.class_id, c.name
           HAVING COUNT(*) FILTER (WHERE s.approved_at IS NULL) > 0
               OR MAX(s.created_at) >= NOW() - make_interval(days => %s)""",
        (MISSING_DAYS, teacher_id, teacher_id, MISSING_DAYS),
    )
    out = []
    for row in cur.fetchall():
        roster = rosters.get(row["class_id"], {})
        have = set(row["students"] or [])
        missing = [n for sid, n in roster.items() if sid not in have] if row["scanned"] else []
        total, waiting, ready = int(row["total"]), int(row["waiting"]), int(row["ready"])
        needs = waiting - ready
        title = f"{row['class_name']}, {row['title']}"
        facts = {"assignment_id": row["assignment_id"], "total": total, "waiting": waiting, "ready": ready,
                 "needs_you": needs, "missing": sorted(missing), "last_paper": row["last_paper"].isoformat()}
        if waiting:
            lead = f"{plural(total, 'paper')} {'is' if total == 1 else 'are'} graded." if waiting == total \
                else f"{waiting} of {plural(total, 'paper')} still wait for you."
            split = f" {ready} {'is' if ready == 1 else 'are'} ready and {needs} need{'s' if needs == 1 else ''} you." \
                if ready and needs else (" All need you." if needs and waiting > 1 else " It needs you." if needs
                                         else " All are ready." if waiting > 1 else " It is ready.")
            tail = f" Still missing: {number_list(missing)}." if missing else ""
            target = row["first_flagged"] or row["first_waiting"]
            out.append({
                "kind": "stack", "key": f"stack:{row['assignment_id']}:{row['class_id']}:{total}",
                "class_id": row["class_id"], "title": title, "body": lead + split + tail,
                "note_line": f"{plural(waiting, row['title'] + ' paper')} {'is' if waiting == 1 else 'are'} waiting for you.",
                "action": {"type": "link", "label": f"Review {plural(waiting, 'paper')}", "href": f"/grades/{target}"},
                "facts": facts,
            })
        elif missing and row["recent"] and len(missing) < len(roster):
            names = tuple(sorted(missing))
            out.append({
                "kind": "missing", "key": f"missing:{row['assignment_id']}:{row['class_id']}:{names}",
                "class_id": row["class_id"], "title": title,
                "body": f"Still missing from this stack: {number_list(missing)}.",
                "note_line": None,
                "action": {"type": "link", "label": "Open the grades", "href": f"/classes/{row['class_id']}?tab=grades"},
                "facts": facts,
            })
    return out


def _mistake_items(cur, teacher_id: str) -> list[dict]:
    cur.execute(
        """SELECT s.assignment_id::text AS assignment_id, c.class_id::text AS class_id, c.name AS class_name, a.title,
                  s.student_id::text AS student_id, g.question_number, g.student_response,
                  g.points_earned, g.points_possible, g.correct_answer
           FROM grades g
           JOIN submissions s ON s.submission_id = g.submission_id
           JOIN assignments a ON a.assignment_id = s.assignment_id
           JOIN classes c ON c.class_id = COALESCE(s.class_id, a.class_id)
           WHERE a.teacher_id = %s::uuid AND c.teacher_id = %s::uuid AND c.archived_at IS NULL
             AND s.approved_at IS NOT NULL AND s.approved_at >= NOW() - make_interval(days => %s)
             AND s.student_id IS NOT NULL""",
        (teacher_id, teacher_id, MISTAKE_DAYS),
    )
    sheets: dict[tuple, list[dict]] = defaultdict(list)
    for row in cur.fetchall():
        sheets[(row["assignment_id"], row["class_id"], row["class_name"], row["title"])].append(dict(row))
    found = []
    for (assignment_id, class_id, class_name, sheet), rows in sheets.items():
        mistakes = shared_mistakes(rows)
        if mistakes:
            found.append((assignment_id, class_id, class_name, sheet, mistakes[0]))
    found.sort(key=lambda f: -f[4]["count"] / f[4]["papers"])
    out = []
    for assignment_id, class_id, class_name, sheet, m in found[:3]:
        n, wrong, key = m["question_number"], m["wrong_answer"], m["correct_answer"]
        out.append({
            "kind": "mistake", "key": f"mistake:{assignment_id}:{class_id}:{n}:{m['group']}",
            "class_id": class_id, "title": f"{class_name}, {sheet}",
            "body": f"{m['count']} of {m['papers']} students wrote {wrong} on question {n}. The key says {key}.",
            "note_line": f"{m['count']} of {m['papers']} students wrote {wrong} on question {n} of {sheet}.",
            "action": {"type": "reteach", "label": "Make a reteach"},
            "facts": {"assignment_id": assignment_id, "question_number": n, "wrong_answer": wrong,
                      "correct_answer": key, "count": m["count"], "papers": m["papers"], "sheet": sheet},
        })
    return out


def _plans(cur, teacher_id: str, class_ids: list[str], last: date) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    if not class_ids:
        return out
    cur.execute(
        """SELECT class_id::text AS class_id, plan_id, status, week_start_date, plan_data
           FROM lesson_plans
           WHERE class_id = ANY(%s::uuid[]) AND teacher_id = %s::uuid AND status = ANY(%s)
             AND week_start_date IS NOT NULL AND week_start_date <= %s AND week_start_date >= %s
           ORDER BY COALESCE(approved_at, created_at) ASC, created_at ASC""",
        (class_ids, teacher_id, list(PLAN_STATUSES), last, last - timedelta(days=366)),
    )
    for row in cur.fetchall():
        out[row["class_id"]].append(dict(row))
    return out


def lessons_on(cur, teacher_id: str, classes: list[dict], day: date) -> list[dict]:
    plans = _plans(cur, teacher_id, [c["class_id"] for c in classes], day)
    out = []
    for cls in classes:
        lesson = lessons_by_date(plans.get(cls["class_id"], []), day, day).get(day.isoformat())
        if lesson:
            out.append({**lesson, "class_id": cls["class_id"], "class_name": cls["name"]})
    return out


def _sheets_for_day(cur, teacher_id: str, class_ids: list[str], day: date) -> dict[str, list[dict]]:
    """What is dated to this day, plus later versions of it (a refine has no date of its own)."""
    out: dict[str, list[dict]] = defaultdict(list)
    if not class_ids:
        return out
    cur.execute(
        """WITH RECURSIVE fam AS (
               SELECT a.assignment_id, a.class_id, 0 AS depth FROM assignments a
               WHERE a.teacher_id = %s::uuid AND a.class_id = ANY(%s::uuid[]) AND a.assigned_date = %s
                 AND a.status IN ('generating', 'complete', 'ready')
             UNION ALL
               SELECT c.assignment_id, fam.class_id, fam.depth + 1 FROM assignments c
               JOIN fam ON c.source_assignment_id = fam.assignment_id
               WHERE c.teacher_id = %s::uuid AND c.assigned_date IS NULL
                 AND c.status IN ('generating', 'complete', 'ready') AND fam.depth < 25
           )
           SELECT fam.class_id::text AS class_id, a.assignment_id::text AS assignment_id, a.title, a.status,
                  a.output_template_id, COALESCE(a.version, 1) AS version,
                  (EXISTS (SELECT 1 FROM sheet_codes sc WHERE sc.assignment_id = a.assignment_id AND sc.class_id = fam.class_id)
                   OR EXISTS (SELECT 1 FROM assignment_events e WHERE e.assignment_id = a.assignment_id AND e.kind = 'pdf'
                              AND e.meta->>'class_id' = fam.class_id::text)) AS printed
           FROM fam JOIN assignments a ON a.assignment_id = fam.assignment_id
           ORDER BY version DESC, a.created_at DESC""",
        (teacher_id, class_ids, day, teacher_id),
    )
    for row in cur.fetchall():
        out[row["class_id"]].append(dict(row))
    return out


def _shelf_pick(conn, teacher_id: str, cls: dict, lesson: dict) -> Optional[dict]:
    if not lesson.get("standards"):
        return None
    try:
        from src.lms_agents.tools.create_orchestrator import shelf_cards
        cards = shelf_cards(conn, teacher_id, lesson["standards"], str(cls.get("grade_level") or "") or None,
                            cls.get("subject"), limit=1)
    except Exception as exc:  # noqa: BLE001 - a suggestion is never worth failing the list
        log.warning(f"[lulia] shelf lookup failed: {exc}")
        return None
    return cards[0] if cards else None


def _tomorrow_items(conn, cur, teacher_id: str, classes: list[dict], today: date) -> list[dict]:
    upcoming = get_school_days(teacher_id, today + timedelta(days=1), today + timedelta(days=10))
    day = next_school_day(upcoming, today)
    if not day:
        return []
    word = _day_word(day)
    lessons = lessons_on(cur, teacher_id, classes, day)
    sheets = _sheets_for_day(cur, teacher_id, [l["class_id"] for l in lessons], day)
    by_class = {c["class_id"]: c for c in classes}
    out = []
    for lesson in lessons:
        cid, lesson_title = lesson["class_id"], lesson["title"]
        cls = by_class[cid]
        rows = sheets.get(cid, [])
        rows = [r for r in rows if r["output_template_id"] != "teacher_guide"]     # the teacher's own, not the class's
        printable = [r for r in rows if r["output_template_id"] not in SHEET_TEMPLATES_NOT]
        base = {"kind": "tomorrow", "key": f"tomorrow:{cid}:{day.isoformat()}", "class_id": cid,
                "title": f"{cls['name']}, {word}"}
        facts = {"date": day.isoformat(), "lesson": lesson_title}
        if any(r["printed"] for r in printable):
            continue
        if printable:
            sheet = next((r for r in printable if r["status"] != "generating"), None)
            if sheet is None:
                out.append({**base, "body": f"{word}'s {lesson_title} sheet is being made.", "note_line": None,
                            "action": {"type": "none"}, "facts": facts})
            else:
                out.append({**base, "body": f"{word}'s {lesson_title} sheet is not printed yet.",
                            "note_line": f"{cls['name']} has a sheet to print for {word}.",
                            "action": {"type": "print", "label": f"Print for {word}",
                                       "assignment_id": sheet["assignment_id"], "sheet_title": sheet["title"]},
                            "facts": facts})
            continue
        if rows:                            # slides or an activity are ready, and they need no printing
            continue
        pick = _shelf_pick(conn, teacher_id, cls, lesson)
        if pick:
            out.append({**base, "body": f"{word}'s {lesson_title} lesson has no sheet. "
                                        f"{pick.get('title')} from your shelf fits.",
                        "note_line": f"{cls['name']} has no sheet for {word}.",
                        "action": {"type": "use_shelf", "label": "Use it", "activity_id": str(pick["activity_id"]),
                                   "sheet_title": pick.get("title")},
                        "facts": facts})
        else:
            out.append({**base, "body": f"{word}'s {lesson_title} lesson has no sheet.",
                        "note_line": f"{cls['name']} has no sheet for {word}.",
                        "action": {"type": "make_sheet", "label": "Make a sheet"}, "facts": facts})
    return out


def _next_week_items(cur, teacher_id: str, classes: list[dict], today: date) -> list[dict]:
    """From Thursday on, for classes that use the planner."""
    if today.weekday() < 3 or not classes:
        return []
    monday = today + timedelta(days=7 - today.weekday())
    friday = monday + timedelta(days=4)
    if not any(d["is_school_day"] for d in get_school_days(teacher_id, monday, friday)):
        return []
    plans = _plans(cur, teacher_id, [c["class_id"] for c in classes], friday)
    out = []
    for cls in classes:
        mine = plans.get(cls["class_id"], [])
        if mine and not lessons_by_date(mine, monday, friday):
            out.append({
                "kind": "next_week", "key": f"next_week:{cls['class_id']}:{monday.isoformat()}",
                "class_id": cls["class_id"], "title": cls["name"],
                "body": f"Next week is not planned yet ({monday.strftime('%b')} {monday.day}).",
                "note_line": f"{cls['name']} has no plan for next week.",
                # It names the week: before Friday afternoon Next Week opens on the one under way.
                "action": {"type": "link", "label": "Plan next week", "href": f"/next-week?week={monday.isoformat()}"},
                "facts": {"monday": monday.isoformat()},
            })
    return out


def _no_list_items(cur, teacher_id: str, classes: list[dict], rosters: dict) -> list[dict]:
    empty = [c for c in classes if not rosters.get(c["class_id"])]
    if not empty:
        return []
    cur.execute("SELECT DISTINCT class_id::text AS class_id FROM assignments WHERE teacher_id = %s::uuid "
                "AND class_id = ANY(%s::uuid[]) AND status IN ('complete', 'ready')",
                (teacher_id, [c["class_id"] for c in empty]))
    used = {r["class_id"] for r in cur.fetchall()}
    courses = _linked_courses(cur, teacher_id, [c["class_id"] for c in empty if c["class_id"] in used])
    out = []
    for c in empty:
        if c["class_id"] not in used:
            continue
        course = courses.get(c["class_id"])
        if course:
            # A linked Classroom course can fill the list in one tap (Phase 78).
            body = f"This class has no class list yet. Its Google Classroom course “{course}” can fill it in."
            action = {"type": "copy_class_list", "label": "Copy from Classroom", "class_id": c["class_id"]}
        else:
            body = "This class has no class list, so its papers cannot be sorted by student."
            action = {"type": "link", "label": "Add the list", "href": f"/classes/{c['class_id']}?tab=students"}
        out.append({"kind": "no_list", "key": f"no_list:{c['class_id']}", "class_id": c["class_id"],
                    "title": c["name"], "body": body, "note_line": None, "action": action, "facts": {}})
    return out


def _linked_courses(cur, teacher_id: str, class_ids: list[str]) -> dict[str, str]:
    """The first linked Classroom course of each class, when Classroom is on and connected."""
    from src.lms_agents.tools.google_connections import provider_enabled
    if not class_ids or not provider_enabled("classroom"):
        return {}
    cur.execute(
        """SELECT DISTINCT ON (s.class_id) s.class_id::text AS class_id, s.name
             FROM google_integration_sources s
             JOIN google_integration_connections c ON c.teacher_id = s.teacher_id AND c.provider = s.provider
            WHERE s.teacher_id = %s::uuid AND s.provider = 'classroom' AND c.status = 'connected'
              AND s.class_id = ANY(%s::uuid[])
            ORDER BY s.class_id, s.name""",
        (teacher_id, class_ids),
    )
    return {row["class_id"]: row["name"] for row in cur.fetchall()}


def watch(conn, cur, teacher_id: str, today: date) -> list[dict]:
    """Everything that needs the teacher right now, most important first."""
    classes = _classes(cur, teacher_id)
    rosters = _rosters(cur, [c["class_id"] for c in classes])
    found: list[dict] = []
    for run in (lambda: _stack_items(cur, teacher_id, rosters),
                lambda: _mistake_items(cur, teacher_id),
                lambda: _tomorrow_items(conn, cur, teacher_id, classes, today),
                lambda: _next_week_items(cur, teacher_id, classes, today),
                lambda: _no_list_items(cur, teacher_id, classes, rosters)):
        found.extend(run())
    for item in found:
        item["rank"] = RANKS[item["kind"]]
    return sorted(found, key=lambda i: (i["rank"], i["title"]))


def sync_items(cur, teacher_id: str, found: list[dict], today: date) -> None:
    """Store what was found. What the teacher did with an item survives; what has gone away is resolved."""
    for item in found:
        cur.execute(
            """INSERT INTO lulia_items (teacher_id, class_id, kind, repeat_key, title, body, note_line, action, facts, rank)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (teacher_id, repeat_key) DO UPDATE SET
                 title = EXCLUDED.title, body = EXCLUDED.body, note_line = EXCLUDED.note_line,
                 action = EXCLUDED.action, facts = lulia_items.facts || EXCLUDED.facts, rank = EXCLUDED.rank,
                 updated_at = NOW(),
                 status = CASE WHEN lulia_items.status = 'resolved' THEN 'open'
                               WHEN lulia_items.status = 'snoozed' AND lulia_items.snooze_until <= %s THEN 'open'
                               ELSE lulia_items.status END,
                 snooze_until = CASE WHEN lulia_items.status = 'snoozed' AND lulia_items.snooze_until <= %s THEN NULL
                                     ELSE lulia_items.snooze_until END""",
            (teacher_id, item.get("class_id"), item["kind"], item["key"], item["title"], item["body"],
             item.get("note_line"), Json(item.get("action") or {}), Json(item.get("facts") or {}), item["rank"],
             today, today),
        )
    cur.execute(
        "UPDATE lulia_items SET status = 'resolved', updated_at = NOW() "
        "WHERE teacher_id = %s::uuid AND status IN ('open', 'snoozed') "
        "AND kind <> 'browser_coaching' AND NOT (repeat_key = ANY(%s))",
        (teacher_id, [i["key"] for i in found]),
    )


def touch(cur, teacher_id: str) -> None:
    """Something changed: the next open reads the classes again."""
    cur.execute("UPDATE teachers SET lulia_checked_at = NULL WHERE teacher_id = %s::uuid", (str(teacher_id),))


def touch_quietly(conn, teacher_id: Any) -> None:
    """For a request whose own work is already committed. Never fails it."""
    cur = conn.cursor()
    try:
        touch(cur, str(teacher_id))
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        log.warning(f"[lulia] could not mark the list stale: {exc}")
    finally:
        cur.close()


def refresh(conn, teacher_id: str, today: date) -> bool:
    """Run the watchers once. Two tabs opening at once do the work once."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS got", (f"lulia:{teacher_id}",))
        if not cur.fetchone()["got"]:
            conn.rollback()
            return False
        found = watch(conn, cur, teacher_id, today)
        sync_items(cur, teacher_id, found, today)
        cur.execute("UPDATE teachers SET lulia_checked_at = NOW() WHERE teacher_id = %s::uuid", (teacher_id,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        log.exception(f"[lulia] watchers failed for {teacher_id}")
        return False
    finally:
        cur.close()


# ---------------------------------------------------------------------------
# What the teacher sees
# ---------------------------------------------------------------------------
def _draft(row: dict) -> Optional[dict]:
    if not row.get("draft_assignment_id"):
        return None
    return {"assignment_id": str(row["draft_assignment_id"]), "status": row.get("draft_status"),
            "title": row.get("draft_title"), "stage": row.get("draft_stage"), "by": row.get("draft_by"),
            "thread_id": str(row["draft_thread_id"]) if row.get("draft_thread_id") else None}


def item_view(row: dict) -> dict:
    facts = row.get("facts") or {}
    body = row["body"]
    if facts.get("mistake_label"):
        body = f"{body} {facts['mistake_label']}"
    return {"item_id": str(row["item_id"]), "kind": row["kind"],
            "class_id": str(row["class_id"]) if row.get("class_id") else None,
            "title": row["title"], "body": body, "note_line": row.get("note_line"),
            "action": row.get("action") or {}, "draft": _draft(row),
            "snooze_until": row["snooze_until"].isoformat() if row.get("snooze_until") else None}


def teacher_settings(cur, teacher_id: str) -> dict:
    cur.execute("SELECT timezone, lulia_checked_at, lulia_prepare_drafts FROM teachers WHERE teacher_id = %s::uuid",
                (teacher_id,))
    return dict(cur.fetchone() or {})


def today_view(conn, teacher_id: str, tz: Optional[str] = None, now: Optional[datetime] = None,
               class_id: Optional[str] = None) -> dict:
    """The morning note and the list. Never raises for a watcher's sake.

    With `class_id` both are that class's (Phase 129): an environment shows its own class, and what waits in the others is
    only how many (`elsewhere`), for their tabs. `mistakes` is every class's, for the drafts Lulia may prepare."""
    from src.lms_agents.config.feature_flags import browser_assistant_enabled, browser_report_providers

    teacher_id = str(teacher_id)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        info = teacher_settings(cur, teacher_id)
        name = info.get("timezone")
        if tz and tz != name and valid_zone(tz):
            cur.execute("UPDATE teachers SET timezone = %s WHERE teacher_id = %s::uuid", (tz, teacher_id))
            conn.commit()
            name = tz
        moment = (now or datetime.now(timezone.utc)).astimezone(zone(name))
        today = moment.date()
        checked = info.get("lulia_checked_at")
        stale = checked is None or moment - checked > STALE_AFTER or checked.astimezone(zone(name)).date() != today
        if stale:
            refresh(conn, teacher_id, today)
        cur.execute(
            "UPDATE lulia_items SET status = 'open', snooze_until = NULL, updated_at = NOW() "
            "WHERE teacher_id = %s::uuid AND status = 'snoozed' AND snooze_until <= %s", (teacher_id, today))
        conn.commit()
        cur.execute(
            """SELECT i.*, a.status AS draft_status, a.title AS draft_title, a.stage AS draft_stage
               FROM lulia_items i LEFT JOIN assignments a ON a.assignment_id = i.draft_assignment_id
               WHERE i.teacher_id = %s::uuid AND i.status IN ('open', 'snoozed')
                 AND (i.kind <> 'browser_coaching' OR (%s AND i.facts->>'source' = ANY(%s) AND EXISTS
                    (SELECT 1 FROM classes c WHERE c.class_id=i.class_id AND c.teacher_id=i.teacher_id
                       AND c.archived_at IS NULL)))
               ORDER BY i.rank, i.created_at""",
            (teacher_id, browser_assistant_enabled(teacher_id, cur=cur), browser_report_providers()),
        )
        rows = [dict(r) for r in cur.fetchall()]
        items = [item_view(r) for r in rows if r["status"] == "open"]
        later = [item_view(r) for r in rows if r["status"] == "snoozed"]
        classes = _classes(cur, teacher_id)
        mistakes = [i for i in items if i["kind"] == "mistake"]
        elsewhere, class_name = [], None
        if class_id:
            waiting = Counter(i["class_id"] for i in items)
            elsewhere = [{"class_id": c["class_id"], "count": waiting[c["class_id"]]} for c in classes
                         if c["class_id"] != class_id and waiting[c["class_id"]]]
            items = [i for i in items if i["class_id"] in (class_id, None)]
            later = [i for i in later if i["class_id"] in (class_id, None)]
            classes = [c for c in classes if c["class_id"] == class_id]
            class_name = classes[0]["name"] if classes else None
        school_today = bool(get_school_days(teacher_id, today, today)[0]["is_school_day"])
        lessons = lessons_on(cur, teacher_id, classes, today) if school_today else []
        return {"today": today.isoformat(), "note": build_note(moment, school_today, lessons, items, class_name),
                "items": items, "later": later, "elsewhere": elsewhere, "mistakes": mistakes}
    finally:
        cur.close()
