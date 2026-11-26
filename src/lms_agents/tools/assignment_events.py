"""What happened to a sheet after it existed (chat-first Phase 4).

One row per product event on an artifact: a shelf copy taken (`use`), a PDF or
PowerPoint built (`pdf`, `pptx`), a sheet filed under a class (`send`), a problem
reported (`report`), an answer key checked (`key_check`). The Create metrics
(`GET /admin/create-metrics`) read these together with `assignments`,
`create_threads` and `llm_usage` to answer the plan's questions: time to first
print, shelf-hit rate, refine turns per artifact, cost per artifact, 7-day
return. Writing an event never raises: a metrics row is not worth a failed
request.
"""
from __future__ import annotations

import logging

from psycopg2.extras import Json

log = logging.getLogger(__name__)

KINDS = ("use", "pdf", "pptx", "docx", "send", "report", "key_check", "drive_save", "google_form", "student_slides")


def record(kind: str, *, assignment_id=None, teacher_id=None, conn=None, **meta) -> bool:
    """Insert one event. Uses ``conn`` when given (and commits on it), else a
    pooled connection of its own. Returns False instead of raising."""
    try:
        from src.lms_agents.tools.db import get_connection

        own = conn is None
        if own:
            conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO assignment_events (assignment_id, teacher_id, kind, meta) "
                "VALUES (%s::uuid, %s::uuid, %s, %s)",
                (str(assignment_id) if assignment_id else None, str(teacher_id) if teacher_id else None,
                 str(kind), Json({k: v for k, v in (meta or {}).items() if v is not None})),
            )
            conn.commit()
        finally:
            cur.close()
            if own:
                conn.close()
        return True
    except Exception as exc:  # noqa: BLE001 - never fail a request over a metrics row
        log.warning(f"[events] could not record {kind} for {assignment_id}: {exc}")
        return False
