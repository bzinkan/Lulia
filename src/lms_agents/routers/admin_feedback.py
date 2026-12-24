"""Feedback from teachers, the admin console's side (Phase 209): read every teacher's messages,
answer one, mark it done or open it again.

These routes sit apart from the teacher's (``routers/product_feedback.py``) because a router is
reviewed as a whole for who may call it (``scripts/check_security_coverage.py``): everything here
needs a Super Admin. An answer is emailed after the response, so a slow mail server never holds
the page.
"""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field

from src.lms_agents.routers.product_feedback import in_one_transaction
from src.lms_agents.tools import product_feedback as pf
from src.lms_agents.tools.admin_auth import log_admin_action, require_admin
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.email_sender import send_email

router = APIRouter(prefix="/admin/product-feedback", tags=["Admin"])


def _once(work):
    """Run ``work`` in one transaction on a connection of its own."""
    conn = get_connection()
    try:
        return in_one_transaction(conn, work)
    finally:
        conn.close()


class Answer(BaseModel):
    message: str = Field(max_length=20000)        # the tool says the real limit in a sentence


class NewStatus(BaseModel):
    status: str = Field(max_length=20)


@router.get("")
def feedback_inbox(status: Optional[str] = Query(None, max_length=20), kind: Optional[str] = Query(None, max_length=20),
                   area: Optional[str] = Query(None, max_length=40), session=Depends(require_admin)):
    """Every teacher's messages, new ones first, with the counts the page's filters and strip show."""
    return _once(lambda cur: pf.inbox(cur, status=status, kind=kind, area=area))


@router.get("/waiting")
def feedback_waiting(session=Depends(require_admin)):
    """How many messages nobody has answered or closed: the number on the console's Feedback tab."""
    return {"waiting": _once(pf.waiting)}


@router.post("/{ticket_id}/reply")
def answer_feedback(ticket_id: UUID, body: Answer, background: BackgroundTasks, session=Depends(require_admin)):
    told = _once(lambda cur: pf.answer(cur, str(ticket_id), session["email"], body.message))
    log_admin_action(session["email"], "feedback_reply", "feedback", str(ticket_id))
    if told["to"]:
        background.add_task(send_email, pf.reply_for_teacher(told["to"], told["theirs"], told["reply"]))
    return {"status": "in_progress", "emailed": bool(told["to"])}


@router.put("/{ticket_id}/status")
def close_feedback(ticket_id: UUID, body: NewStatus, session=Depends(require_admin)):
    status = _once(lambda cur: pf.set_status(cur, str(ticket_id), body.status))
    log_admin_action(session["email"], "feedback_status", "feedback", str(ticket_id), {"status": status})
    return {"status": status}
