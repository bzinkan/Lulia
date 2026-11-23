"""Super Admin: who has joined Lulia, and anyone waiting to."""
from __future__ import annotations

import re
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools.admin_auth import log_admin_action, require_admin
from src.lms_agents.tools.admin_metrics import teachers_only
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.signup_access import normalize_email, set_signups_open, signups_are_open

router = APIRouter(prefix="/admin/signups", tags=["Admin"])

STATUSES = ("pending", "approved", "declined")
EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)


class Decision(BaseModel):
    note: Optional[str] = Field(None, max_length=500)


class InviteRequest(BaseModel):
    email: str = Field(max_length=254)
    name: Optional[str] = Field(None, max_length=120)
    note: Optional[str] = Field(None, max_length=500)


class SwitchRequest(BaseModel):
    open: bool


@router.get("")
async def list_signups(
    status: str = Query("pending"),
    limit: int = Query(100, ge=1, le=500),
    session=Depends(require_admin),
):
    if status not in STATUSES and status != "all":
        raise HTTPException(status_code=400, detail="Unknown status")
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        where = "" if status == "all" else "WHERE s.status = %s"
        params = ([] if status == "all" else [status]) + [limit]
        cur.execute(
            f"""SELECT s.request_id, s.email, s.name, s.status, s.source, s.note, s.attempts,
                       s.requested_at, s.last_attempt_at, s.decided_at, s.decided_by, s.teacher_id
                  FROM signup_requests s {where}
                 ORDER BY s.requested_at DESC LIMIT %s""",
            params,
        )
        requests = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT status, COUNT(*) AS n FROM signup_requests GROUP BY status")
        counts = {name: 0 for name in STATUSES}
        counts.update({r["status"]: r["n"] for r in cur.fetchall()})
        only_teachers, teacher_params = teachers_only()
        cur.execute(
            f"""SELECT t.teacher_id, t.name, t.email, t.state_code, t.school_name, t.auth_provider,
                       t.account_status, t.created_at, t.last_active_at,
                       (SELECT COUNT(*) FROM assignments a
                         WHERE a.teacher_id = t.teacher_id AND a.status = 'complete') AS sheets
                  FROM teachers t WHERE {only_teachers}
                 ORDER BY t.created_at DESC NULLS LAST LIMIT 25""",
            teacher_params,
        )
        joined = [dict(r) for r in cur.fetchall()]
        cur.execute(f"SELECT COUNT(*) AS n FROM teachers t WHERE {only_teachers}", teacher_params)
        counts["joined"] = cur.fetchone()["n"]
        return {"requests": requests, "joined": joined, "counts": counts, "signups_open": signups_are_open(cur)}
    finally:
        cur.close()
        conn.close()


def _decide(request_id: UUID, status: str, note: Optional[str], admin_email: str) -> dict:
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT email, status, teacher_id FROM signup_requests WHERE request_id = %s FOR UPDATE", (str(request_id),))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Request not found")
        if row["teacher_id"]:
            raise HTTPException(status_code=409, detail="This person already has an account. Use Suspend on their teacher page.")
        reopened = status == "pending"
        cur.execute(
            """UPDATE signup_requests
                  SET status = %s, note = COALESCE(%s, note),
                      decided_at = CASE WHEN %s THEN NULL ELSE NOW() END,
                      decided_by = CASE WHEN %s THEN NULL ELSE %s END
                WHERE request_id = %s""",
            (status, note, reopened, reopened, admin_email, str(request_id)),
        )
        conn.commit()
        return {"email": row["email"], "previous": row["status"]}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


@router.post("/{request_id}/approve")
async def approve(request_id: UUID, req: Decision | None = None, session=Depends(require_admin)):
    done = _decide(request_id, "approved", req.note if req else None, session["email"])
    log_admin_action(session["email"], "signup_approved", "signup_request", str(request_id), done)
    return {"status": "approved"}


@router.post("/{request_id}/decline")
async def decline(request_id: UUID, req: Decision | None = None, session=Depends(require_admin)):
    done = _decide(request_id, "declined", req.note if req else None, session["email"])
    log_admin_action(session["email"], "signup_declined", "signup_request", str(request_id), done)
    return {"status": "declined"}


@router.post("/{request_id}/reopen")
async def reopen(request_id: UUID, session=Depends(require_admin)):
    done = _decide(request_id, "pending", None, session["email"])
    log_admin_action(session["email"], "signup_reopened", "signup_request", str(request_id), done)
    return {"status": "pending"}


@router.post("/invite")
async def invite(req: InviteRequest, session=Depends(require_admin)):
    """Let an address in ahead of time. Lulia does not email them; you tell them to sign in."""
    email = normalize_email(req.email)
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="That email address doesn't look right")
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("SELECT 1 FROM teachers WHERE lower(email) = %s", (email,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="This person already has an account")
        cur.execute(
            """INSERT INTO signup_requests (email, name, status, source, note, attempts, decided_at, decided_by)
               VALUES (%s, %s, 'approved', 'invite', %s, 0, NOW(), %s)
               ON CONFLICT (email) DO UPDATE
                  SET status = 'approved', note = COALESCE(EXCLUDED.note, signup_requests.note),
                      name = COALESCE(signup_requests.name, EXCLUDED.name),
                      decided_at = NOW(), decided_by = EXCLUDED.decided_by
               RETURNING request_id""",
            (email, (req.name or "").strip() or None, req.note, session["email"]),
        )
        request_id = str(cur.fetchone()["request_id"])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    log_admin_action(session["email"], "signup_invited", "signup_request", request_id, {"email": email})
    return {"status": "approved", "request_id": request_id}


@router.put("/settings")
async def update_settings(req: SwitchRequest, session=Depends(require_admin)):
    """Open or close sign-ups for everyone."""
    conn = get_connection()
    try:
        set_signups_open(conn, req.open, session["email"])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    log_admin_action(session["email"], "signups_opened" if req.open else "signups_closed", "platform", "signups_open")
    return {"signups_open": req.open}
