"""Classroom turn-ins and optionally Forms submission times since grading.

One snapshot per assignment, keyed by Classroom submission id or opaque response key. Opening the assignment
can seed it before grading. Only a successful grade starts the clock. A stopped watch
has a start but no end, so grading again respects the teacher's decision to stop.
"""
from __future__ import annotations

from datetime import datetime, timezone

from psycopg2.extras import Json

from src.lms_agents.tools import form_watch
from src.lms_agents.tools.google_integration_sync import SyncError, transaction


def _turns(submission):
    """Ignore grade history, file edits and updateTime. A resubmission can reuse the same id and state."""
    turns = set()
    for item in submission.get("submissionHistory") or []:
        event = item.get("stateHistory") if isinstance(item, dict) else None
        if isinstance(event, dict) and event.get("state") == "TURNED_IN":
            try:
                at = datetime.fromisoformat(event["stateTimestamp"].replace("Z", "+00:00"))
                if at.tzinfo:
                    turns.add(at.astimezone(timezone.utc))
            except (KeyError, AttributeError, ValueError):
                continue
    return sorted(turns)


def _observe(submission, previous, since, graded_at=None):
    """At most one outstanding alert for a student's latest turn-in, until graded or dismissed."""
    state = submission["state"]
    turns = _turns(submission)
    latest = turns[-1].isoformat() if turns else None
    if latest and previous.get("at") and latest < previous["at"]:
        return previous.copy()  # A slower request observed an earlier turn-in.
    current = {"state": state, "at": latest or previous.get("at")}
    if not since or state != "TURNED_IN":
        return current
    # Classroom can omit history. A real state transition since our last reading is
    # enough in that case. Never announce a whole class on the first reading.
    if latest:
        fresh = turns[-1] > max(since, graded_at or since) and latest != previous.get("at")
    else:
        fresh = bool(previous) and previous["state"] != "TURNED_IN"
    if fresh:
        again = len(turns) > 1 or previous.get("at") or previous.get("state") in (
            "RETURNED", "RECLAIMED_BY_STUDENT", "TURNED_IN")
        current["pending"] = "resubmitted" if again else "new"
    elif previous.get("pending"):
        current["pending"] = previous["pending"]
    if current.get("pending"):
        current["late"] = bool(submission.get("late"))
    return current


def _pending(snapshot):
    return {key: item for key, item in snapshot.items() if item.get("pending")}


def require_pending(teacher_id, class_id, course_id, coursework_id, assignment_id, submission,
                    form_id=None, attempt=None):
    """The ordinary Grade button can include unfinished work. The alert's button never can."""
    with transaction() as cur:
        cur.execute("""SELECT w.snapshot,w.form_id FROM classroom_watches w
                       JOIN classes c USING (teacher_id,class_id)
                       WHERE w.teacher_id=%s AND w.class_id=%s AND w.course_id=%s AND w.coursework_id=%s
                         AND w.assignment_id=%s AND w.until_at IS NOT NULL AND c.classroom_watch_enabled
                         AND (w.form_id IS NULL OR c.forms_watch_enabled) AND c.archived_at IS NULL""",
                    (teacher_id, class_id, course_id, coursework_id, assignment_id))
        row = cur.fetchone()
    key = str(submission["id"])
    if row and row["form_id"]:
        valid = row["form_id"] == form_id and attempt and form_watch.pending_attempt(teacher_id, row, key, attempt)
    else:
        item = row["snapshot"].get(key, {}) if row else {}
        turns = _turns(submission)
        valid = (item.get("pending") and submission.get("state") == "TURNED_IN"
                 and (turns[-1].isoformat() if turns else None) == item.get("at"))
    if not valid:
        raise SyncError("watch_changed", "This submission changed. Check again before grading it.", 409)


def _source(row):
    return {"source": "forms", "shared": bool(row.get("shared"))} if row.get("form_id") else {}


# A response id alone cannot identify the class for a quiz used in several sections.
_SHARED = """w.form_id IS NOT NULL AND (
    EXISTS (SELECT 1 FROM assignment_reuses r WHERE r.assignment_id=w.assignment_id)
    OR EXISTS (SELECT 1 FROM classroom_watches other WHERE other.teacher_id=w.teacher_id
               AND other.form_id=w.form_id AND other.watch_id<>w.watch_id)) AS shared"""


def _form_view(cur, row):
    cur.execute("SELECT " + _SHARED + " FROM classroom_watches w WHERE w.watch_id=%s", (row["watch_id"],))
    return _view({**row, **cur.fetchone()})


def _view(row):
    if not row or not row["since_at"]:
        return None
    return {**_source(row), "until": row["until_at"], "last_checked": row["last_checked"], "failed": row["failed"],
            "pending": len(_pending(row["snapshot"])), "version": str(row["version"])}


def _lock_class(cur, teacher_id, class_id):
    cur.execute("""SELECT classroom_watch_enabled,forms_watch_enabled FROM classes WHERE teacher_id=%s AND class_id=%s
                   AND archived_at IS NULL FOR UPDATE""", (teacher_id, class_id))
    row = cur.fetchone()
    if not row:
        raise SyncError("class_not_found", "Class not found.", 404)
    return row


def set_enabled(teacher_id: str, class_id: str, enabled: bool, forms_enabled: bool | None = None) -> dict:
    from src.lms_agents.tools.google_connections import provider_enabled

    with transaction() as cur:
        before = _lock_class(cur, teacher_id, class_id)
        if forms_enabled is None:
            forms_enabled = before["forms_watch_enabled"]
        forms_enabled = enabled and forms_enabled
        if enabled:
            cur.execute("""SELECT 1 FROM google_integration_sources s JOIN google_integration_connections g
                           USING (teacher_id,provider) WHERE s.teacher_id=%s AND s.class_id=%s
                           AND s.provider='classroom' AND g.status='connected'""", (teacher_id, class_id))
            if not provider_enabled("classroom") or not cur.fetchone():
                raise SyncError("unlinked_course", "Connect and link Google Classroom to this class first.", 409)
        cur.execute("UPDATE classes SET classroom_watch_enabled=%s,forms_watch_enabled=%s "
                    "WHERE teacher_id=%s AND class_id=%s", (enabled, forms_enabled, teacher_id, class_id))
        if not enabled:
            cur.execute("DELETE FROM classroom_watches WHERE teacher_id=%s AND class_id=%s", (teacher_id, class_id))
        elif not before["classroom_watch_enabled"]:
            # Opting in after the teacher already graded a stack also covers the rest
            # of its 30 days. Individual students' later grades are checked separately.
            cur.execute("""
                INSERT INTO classroom_watches
                    (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,until_at)
                SELECT DISTINCT ON (p.course_id,p.coursework_id)
                       p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,
                       coalesce(a.title,'Classroom assignment'),min(p.graded_at),max(p.graded_at)+interval '30 days'
                  FROM classroom_papers p JOIN assignments a USING (teacher_id,assignment_id)
                  JOIN google_integration_sources s ON s.teacher_id=p.teacher_id AND s.class_id=p.class_id
                      AND s.provider='classroom' AND s.external_id=p.course_id
                 WHERE p.teacher_id=%s AND p.class_id=%s AND p.submission_id IS NOT NULL
                   AND p.graded_at>now()-interval '30 days'
                 GROUP BY p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,a.title
                 ORDER BY p.course_id,p.coursework_id,max(p.graded_at) DESC
                ON CONFLICT DO NOTHING""", (teacher_id, class_id))
        if forms_enabled and not before["forms_watch_enabled"]:
            form_watch.use_graded_forms(cur, teacher_id, class_id)
        elif enabled and not forms_enabled and before["forms_watch_enabled"]:
            cur.execute("""UPDATE classroom_watches SET form_id=NULL,snapshot='{}',version=gen_random_uuid(),
                           attempted_at=NULL,last_checked=NULL,failed=false
                           WHERE teacher_id=%s AND class_id=%s AND form_id IS NOT NULL""", (teacher_id, class_id))
    return {"watch_enabled": enabled, "forms_watch_enabled": forms_enabled}


def change(teacher_id, class_id, course_id, coursework_id, action, version):
    keys = (teacher_id, class_id, course_id, coursework_id)
    with transaction() as cur:
        settings = _lock_class(cur, teacher_id, class_id)
        if not settings["classroom_watch_enabled"]:
            raise SyncError("watch_disabled", "Turn on submission checks for this class first.", 409)
        if action == "start":
            # An older assignment may have been graded before this class opted in.
            cur.execute("""
                INSERT INTO classroom_watches
                    (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at)
                SELECT p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,
                       coalesce(a.title,'Classroom assignment'),p.graded_at
                  FROM classroom_papers p JOIN assignments a USING (teacher_id,assignment_id)
                  JOIN google_integration_sources s ON s.teacher_id=p.teacher_id AND s.class_id=p.class_id
                      AND s.provider='classroom' AND s.external_id=p.course_id
                 WHERE p.teacher_id=%s AND p.class_id=%s AND p.course_id=%s AND p.coursework_id=%s
                   AND p.submission_id IS NOT NULL AND p.graded_at IS NOT NULL
                 ORDER BY p.graded_at DESC LIMIT 1
                ON CONFLICT (teacher_id,class_id,course_id,coursework_id) DO UPDATE
                SET since_at=excluded.since_at WHERE classroom_watches.since_at IS NULL""", keys)
            if settings["forms_watch_enabled"]:
                form_watch.use_graded_forms(cur, teacher_id, class_id)
        cur.execute("""SELECT * FROM classroom_watches WHERE teacher_id=%s AND class_id=%s AND course_id=%s
                       AND coursework_id=%s AND since_at IS NOT NULL FOR UPDATE""", keys)
        row = cur.fetchone()
        if not row:
            raise SyncError("watch_not_found", "Grade this assignment first.", 404)
        if action == "dismiss":
            if str(row["version"]) != str(version):
                raise SyncError("watch_changed", "Submissions changed. Check again before marking them reviewed.", 409)
            snapshot = row["snapshot"]
            for item in snapshot.values():
                item.pop("pending", None)
                item.pop("late", None)
            cur.execute("""UPDATE classroom_watches SET snapshot=%s, version=gen_random_uuid()
                           WHERE watch_id=%s RETURNING *""", (Json(snapshot), row["watch_id"]))
        elif action == "stop":
            cur.execute("""UPDATE classroom_watches SET until_at=NULL, snapshot='{}', failed=false,
                           version=gen_random_uuid() WHERE watch_id=%s RETURNING *""", (row["watch_id"],))
        elif action == "start":
            cur.execute("""UPDATE classroom_watches SET since_at=now(), until_at=now()+interval '30 days',
                           attempted_at=NULL, last_checked=NULL, failed=false, version=gen_random_uuid()
                           WHERE watch_id=%s AND (until_at IS NULL OR until_at<=now()) RETURNING *""", (row["watch_id"],))
        elif action == "extend":
            cur.execute("""UPDATE classroom_watches SET until_at=until_at+interval '30 days',version=gen_random_uuid()
                           WHERE watch_id=%s AND until_at>now() RETURNING *""", (row["watch_id"],))
        else:
            raise SyncError("watch_action", "Unknown submission check action.", 422)
        updated = cur.fetchone()
        if not updated:
            raise SyncError("watch_changed", "Check again to see the current dates.", 409)
        return {"watch_enabled": True, "watch": _form_view(cur, updated) if updated["form_id"] else _view(updated)}


def graded(cur, teacher_id, class_id, paper_id, submission, title):
    """Part of saving the draft, for both a changed paper and an unchanged recheck.
    Clear only the submission just graded. An explicit stop survives later grades.
    """
    # Serialize the choice of source with class opt-out and backfill.
    if not _lock_class(cur, teacher_id, class_id)["classroom_watch_enabled"]:
        return
    cur.execute("""
        INSERT INTO classroom_watches AS w
            (teacher_id,class_id,course_id,coursework_id,assignment_id,title,since_at,until_at,form_id)
        SELECT p.teacher_id,p.class_id,p.course_id,p.coursework_id,p.assignment_id,%s,now(),now()+interval '30 days',
               CASE WHEN c.forms_watch_enabled THEN %s::text END
          FROM classroom_papers p JOIN classes c USING (teacher_id,class_id)
          JOIN google_integration_sources s ON s.teacher_id=p.teacher_id AND s.class_id=p.class_id
              AND s.provider='classroom' AND s.external_id=p.course_id
         WHERE p.teacher_id=%s AND p.class_id=%s AND p.paper_id=%s AND c.classroom_watch_enabled
           AND c.archived_at IS NULL AND p.submission_id IS NOT NULL
        ON CONFLICT (teacher_id,class_id,course_id,coursework_id) DO UPDATE SET
            since_at=CASE WHEN w.until_at>now() THEN w.since_at ELSE now() END,
            until_at=greatest(w.until_at,excluded.until_at), title=excluded.title,
            form_id=excluded.form_id,
            snapshot=CASE WHEN w.form_id IS DISTINCT FROM excluded.form_id THEN '{}' ELSE w.snapshot END,
            last_checked=CASE WHEN w.form_id IS NOT DISTINCT FROM excluded.form_id THEN w.last_checked END,
            attempted_at=CASE WHEN w.form_id IS NOT DISTINCT FROM excluded.form_id THEN w.attempted_at END,
            failed=w.failed AND w.form_id IS NOT DISTINCT FROM excluded.form_id,
            version=gen_random_uuid()
        WHERE w.since_at IS NULL OR w.until_at IS NOT NULL
        RETURNING watch_id, snapshot, form_id""", (title, submission.get("form_id"), teacher_id, class_id, paper_id))
    row = cur.fetchone()
    if row and row["form_id"]:
        updated = form_watch.reviewed(teacher_id, row, submission)
        cur.execute("UPDATE classroom_watches SET snapshot=%s WHERE watch_id=%s", (Json(updated), row["watch_id"]))
    elif row:
        key = str(submission["id"])
        before = row["snapshot"].get(key, {})
        item = _observe(submission, before, None)
        cur.execute("UPDATE classroom_watches SET snapshot=snapshot || %s WHERE watch_id=%s",
                    (Json({key: item}), row["watch_id"]))


def _refresh(cur, row, submissions, *, page_shared=None):
    """The teacher's assignment page has already matched shared courses to the local roster.
    In a scheduled check of shared work, never add an unknown submission to this class.
    """
    cur.execute("""SELECT google_submission_id, graded_at FROM classroom_papers
                   WHERE teacher_id=%s AND class_id=%s AND course_id=%s AND coursework_id=%s
                     AND assignment_id=%s AND submission_id IS NOT NULL""",
                (row["teacher_id"], row["class_id"], row["course_id"], row["coursework_id"], row["assignment_id"]))
    graded_at = {s["google_submission_id"]: s["graded_at"] for s in cur.fetchall()}
    restricted = page_shared
    if page_shared is None:
        cur.execute("""SELECT count(*)>1 AND bool_or(r.class_id IS NOT NULL) AS restricted
                       FROM google_integration_sources s LEFT JOIN assignment_reuses r
                         ON r.class_id=s.class_id AND r.assignment_id=%s
                       WHERE s.teacher_id=%s AND s.provider='classroom' AND s.external_id=%s""",
                    (row["assignment_id"], row["teacher_id"], row["course_id"]))
        restricted = cur.fetchone()["restricted"]
    old = row["snapshot"]
    new = {}
    for sub in submissions:
        key = str(sub["id"])
        if restricted and page_shared is None and not old.get(key, {}).get("matched") and key not in graded_at:
            continue
        new[key] = _observe(sub, old.get(key, {}), row["since_at"], graded_at.get(key))
        if restricted:
            new[key]["matched"] = True
    return _save(cur, row, new)


def _save(cur, row, new):
    cur.execute("""UPDATE classroom_watches SET snapshot=%s, failed=false, attempted_at=now(), last_checked=now(),
                   version=CASE WHEN %s THEN gen_random_uuid() ELSE version END WHERE watch_id=%s RETURNING *""",
                (Json(new), row["snapshot"] != new, row["watch_id"]))
    return cur.fetchone()


def detail(teacher_id, class_id, course_id, coursework_id, assignment_id, title, submissions, *,
           shared, form_id=None, responses=None):
    """Use the teacher's status read immediately. Viewing a notification does not dismiss it."""
    keys = (teacher_id, class_id, course_id, coursework_id)
    with transaction() as cur:
        settings = _lock_class(cur, teacher_id, class_id)
        if not settings["classroom_watch_enabled"]:
            return None, {}
        cur.execute("""INSERT INTO classroom_watches (teacher_id,class_id,course_id,coursework_id,assignment_id,title)
                       SELECT teacher_id,class_id,external_id,%s,%s,%s FROM google_integration_sources
                        WHERE teacher_id=%s AND class_id=%s AND provider='classroom' AND external_id=%s
                       ON CONFLICT (teacher_id,class_id,course_id,coursework_id) DO UPDATE SET title=excluded.title
                       RETURNING *,until_at>now() AS active""",
                    (coursework_id, assignment_id, title, *keys[:3]))
        row = cur.fetchone()
        if not row or str(row["assignment_id"]) != assignment_id:
            return None, {}
        if row["form_id"]:
            if not settings["forms_watch_enabled"] or form_id != row["form_id"]:
                return None, {}
            if row["active"] and responses is not None:
                row = _save(cur, row, form_watch.observe(cur, row, responses))
            pending = {item["submission"]: item for item in _pending(row["snapshot"]).values()
                       if item.get("submission")}
            return _form_view(cur, row), pending
        if not row["since_at"] or row["active"]:
            row = _refresh(cur, row, submissions, page_shared=shared)
        return _view(row), _pending(row["snapshot"])


def listed(teacher_id, class_id, scoped=None):
    with transaction() as cur:
        cur.execute("""SELECT w.*,until_at>now() AS active, """ + _SHARED + """ FROM classroom_watches w
                       WHERE teacher_id=%s AND class_id=%s AND since_at IS NOT NULL ORDER BY watch_id"""
                    + (" FOR UPDATE" if scoped else ""), (teacher_id, class_id))
        result = {}
        for row in cur.fetchall():
            key = (row["course_id"], row["coursework_id"])
            if row["active"] and not row["form_id"] and scoped and key in scoped:
                assignment_id, submissions = scoped[key]
                if str(row["assignment_id"]) == assignment_id:
                    row = _refresh(cur, row, submissions, page_shared=True)
            result[key] = _view(row)
        return result


def alerts(cur, teacher_id, class_id):
    from src.lms_agents.tools.google_connections import provider_enabled

    if not provider_enabled("classroom"):
        return False, []
    cur.execute("""SELECT c.classroom_watch_enabled FROM classes c JOIN google_integration_connections g
                     ON g.teacher_id=c.teacher_id AND g.provider='classroom' AND g.status='connected'
                   WHERE c.class_id=%s AND c.teacher_id=%s AND c.archived_at IS NULL""", (class_id, teacher_id))
    if not (cur.fetchone() or {}).get("classroom_watch_enabled"):
        return False, []
    cur.execute("""SELECT title,course_id,coursework_id,snapshot,form_id, """ + _SHARED + """
                   FROM classroom_watches w WHERE teacher_id=%s AND class_id=%s
                     AND until_at IS NOT NULL ORDER BY title,coursework_id""",
                (teacher_id, class_id))
    notices = []
    for row in cur.fetchall():
        items = _pending(row.pop("snapshot")).values()
        if items:
            notices.append({**_source(row), "title": row["title"], "course_id": row["course_id"],
                            "coursework_id": row["coursework_id"], "pending": len(items),
                            "late": sum(bool(item.get("late")) for item in items),
                            "resubmitted": sum(item["pending"] == "resubmitted" for item in items)})
    return True, notices


_ACTIVE = """FROM classroom_watches w JOIN classes c USING (teacher_id,class_id)
             JOIN google_integration_connections g ON g.teacher_id=w.teacher_id AND g.provider=w.provider
             LEFT JOIN google_integration_connections d ON w.form_id IS NOT NULL AND d.teacher_id=g.teacher_id
               AND d.provider='drive' AND d.status='connected' AND d.google_subject=g.google_subject
             JOIN teachers t ON t.teacher_id=w.teacher_id
             WHERE w.teacher_id=%s AND c.classroom_watch_enabled AND c.archived_at IS NULL
               AND (w.form_id IS NULL OR c.forms_watch_enabled)
               AND t.account_status='active' AND g.status='connected' AND w.until_at>now()"""


def due(teacher_id):
    with transaction() as cur:
        cur.execute("""SELECT w.watch_id::text, w.version::text, w.course_id,w.coursework_id,g.revision::text,
                              w.form_id,d.revision::text AS drive_revision """
                    + _ACTIVE + """ AND (w.attempted_at IS NULL OR w.attempted_at<=now()-interval '1 hour')
                    ORDER BY w.attempted_at NULLS FIRST, w.watch_id""", (teacher_id,))
        return [dict(row) for row in cur.fetchall()]


def record_poll(teacher_id, watch, submissions):
    """Recheck after the network call. A stale poll cannot revive dismissed or graded work."""
    with transaction() as cur:
        cur.execute("SELECT w.*,d.revision::text AS drive_revision " + _ACTIVE + """
                    AND w.watch_id=%s AND w.version=%s AND g.revision=%s FOR UPDATE OF w""",
                    (teacher_id, watch["watch_id"], watch["version"], watch["revision"]))
        row = cur.fetchone()
        if (not row or row["form_id"] != watch.get("form_id")
                or row["drive_revision"] != watch.get("drive_revision")):
            return False
        if submissions is None or (row["form_id"] and not row["drive_revision"]):
            cur.execute("UPDATE classroom_watches SET attempted_at=now(), failed=true WHERE watch_id=%s",
                        (row["watch_id"],))
        elif row["form_id"]:
            _save(cur, row, form_watch.observe(cur, row, submissions))
        else:
            _refresh(cur, row, submissions)
        return True
