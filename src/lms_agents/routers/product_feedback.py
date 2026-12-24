"""Feedback from teachers (Phase 209): the routes behind the Feedback card in Settings.

A teacher reads and writes only their own messages. The console's side (read every teacher's,
answer, close) is ``routers/admin_feedback.py``. The notice to the Super Admins goes out after
the response, so a slow mail server never holds a page.
"""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import product_feedback as pf
from src.lms_agents.tools.admin_auth import get_super_admin_emails
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from src.lms_agents.tools.email_sender import send_email

router = APIRouter(tags=["Feedback"])


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def in_one_transaction(conn, work):
    """One transaction: commit what ``work`` did, or undo it and say why in the teacher's words."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        result = work(cur)
        conn.commit()
        return result
    except pf.Problem as problem:
        conn.rollback()
        raise HTTPException(status_code=problem.status, detail=str(problem)) from problem
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def _send_all(messages) -> None:
    for message in messages:
        send_email(message)


def _teacher_line(cur, teacher_id: str, item: dict) -> dict:
    cur.execute("SELECT name, email, state_code FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))
    row = cur.fetchone() or {}
    cur.execute("SELECT details FROM support_tickets WHERE ticket_id = %s::uuid", (item["id"],))
    details = (cur.fetchone() or {}).get("details") or {}
    return {"name": row.get("name"), "email": row.get("email"), "state": row.get("state_code"),
            "grade": details.get("grade"), "subject": details.get("subject")}


class NewMessage(BaseModel):
    kind: str = Field(max_length=20)
    message: str = Field(max_length=20000)        # the tool says the real limit in a sentence
    area: Optional[str] = Field(None, max_length=40)
    class_id: Optional[UUID] = None


class MoreWords(BaseModel):
    message: str = Field(max_length=20000)


@router.get("/product-feedback")
def my_feedback(teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """What this teacher has sent, with Lulia's answers, and the choices the form offers."""
    return in_one_transaction(conn, lambda cur: pf.mine(cur, teacher_id))


@router.post("/product-feedback")
def send_feedback(body: NewMessage, request: Request, background: BackgroundTasks,
                  teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    def work(cur):
        sent = pf.send(cur, teacher_id, kind=body.kind, message=body.message, area=body.area,
                       class_id=str(body.class_id) if body.class_id else None,
                       agent=request.headers.get("user-agent"))
        return sent, _teacher_line(cur, teacher_id, sent["item"])

    sent, teacher = in_one_transaction(conn, work)
    background.add_task(_send_all, pf.notice_for_admins(sent["item"], teacher, get_super_admin_emails()))
    return sent


@router.post("/product-feedback/{ticket_id}/reply")
def write_back(ticket_id: UUID, body: MoreWords, background: BackgroundTasks,
               teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    def work(cur):
        sent = pf.write_back(cur, teacher_id, str(ticket_id), body.message)
        return sent, _teacher_line(cur, teacher_id, sent["item"])

    sent, teacher = in_one_transaction(conn, work)
    newest = {**sent["item"], "message": sent["item"]["replies"][-1]["message"]}
    background.add_task(_send_all, pf.notice_for_admins(newest, teacher, get_super_admin_emails()))
    return sent
