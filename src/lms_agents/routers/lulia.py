"""Lulia alongside the teacher (Phase 57): the morning note, the list, the ask box.

Lulia reads and suggests. A route here that changes anything runs on the teacher's tap.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from src.lms_agents.tools import lulia_ask, lulia_drafts, lulia_watchers
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection as _pool_get_connection

router = APIRouter(prefix="/lulia", tags=["Lulia"])


def get_db():
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _settings(cur, teacher_id: str) -> dict:
    cur.execute("SELECT lulia_prepare_drafts FROM teachers WHERE teacher_id = %s::uuid", (teacher_id,))
    row = cur.fetchone() or {}
    week = lulia_drafts.week_start(lulia_drafts.local_today(cur, teacher_id))
    return {"prepare_drafts": bool(row.get("lulia_prepare_drafts")), "weekly_cap": lulia_drafts.weekly_cap(),
            "used_this_week": lulia_drafts.used(cur, teacher_id, "prepared", week)}


@router.get("/today")
def today(
    background: BackgroundTasks,
    tz: Optional[str] = Query(None, max_length=64),
    class_id: Optional[UUID] = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """The note and the list, of the class that is open. A plain route, so the watchers never block other requests."""
    teacher_id = str(teacher_id)
    view = lulia_watchers.today_view(conn, teacher_id, tz, class_id=str(class_id) if class_id else None)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        view["settings"] = _settings(cur, teacher_id)
        conn.rollback()
    finally:
        cur.close()
    mistakes = view.pop("mistakes")
    if mistakes:
        background.add_task(lulia_drafts.name_open_mistakes, teacher_id)
        if view["settings"]["prepare_drafts"] and any(not i["draft"] for i in mistakes):
            background.add_task(lulia_drafts.prepare_drafts, teacher_id)
    return view


def _set_status(conn, teacher_id: str, item_id: UUID, status: str, snooze=None) -> dict:
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("UPDATE lulia_items SET status = %s, snooze_until = %s, updated_at = NOW() "
                    "WHERE item_id = %s AND teacher_id = %s::uuid RETURNING item_id",
                    (status, snooze, str(item_id), teacher_id))
        found = cur.fetchone()
        conn.commit()
    finally:
        cur.close()
    if not found:
        raise HTTPException(status_code=404, detail="That item is gone.")
    return {"item_id": str(item_id), "status": status}


@router.post("/items/{item_id}/later")
def later(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Not now: it comes back tomorrow, in the teacher's own timezone."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        tomorrow = lulia_drafts.local_today(cur, str(teacher_id)) + timedelta(days=1)
        conn.rollback()
    finally:
        cur.close()
    return _set_status(conn, str(teacher_id), item_id, "snoozed", tomorrow)


@router.post("/items/{item_id}/back")
def bring_back(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    return _set_status(conn, str(teacher_id), item_id, "open")


@router.post("/items/{item_id}/dismiss")
def dismiss(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Do not bring this one up again."""
    return _set_status(conn, str(teacher_id), item_id, "dismissed")


@router.post("/items/{item_id}/done")
def done(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    return _set_status(conn, str(teacher_id), item_id, "done")


@router.post("/items/{item_id}/do")
async def do_item(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The teacher tapped the button on this item."""
    try:
        return await lulia_drafts.do_item(conn, str(teacher_id), str(item_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except lulia_drafts.DraftProblem as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/items/{item_id}/discard")
def discard(item_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    try:
        return lulia_drafts.discard(conn, str(teacher_id), str(item_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except lulia_drafts.DraftProblem as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/drafts/{assignment_id}/keep")
def keep(assignment_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Keep a prepared draft. Only now does it count as made."""
    if not lulia_drafts.keep(conn, str(teacher_id), str(assignment_id)):
        raise HTTPException(status_code=404, detail="There is no prepared draft to keep.")
    return {"assignment_id": str(assignment_id), "kept": True}


class SettingsIn(BaseModel):
    prepare_drafts: bool


@router.put("/settings")
def save_settings(body: SettingsIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("UPDATE teachers SET lulia_prepare_drafts = %s WHERE teacher_id = %s::uuid",
                    (body.prepare_drafts, str(teacher_id)))
        conn.commit()
        out = _settings(cur, str(teacher_id))
        conn.rollback()
    finally:
        cur.close()
    return out


class AskIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    page: Optional[str] = Field(None, max_length=120)


@router.post("/ask")
async def ask(body: AskIn, teacher_id: str = Depends(require_teacher)):
    """On a worker thread, so a slow model never holds up anyone else's request."""
    return await asyncio.to_thread(lulia_ask.ask, str(teacher_id), body.message, body.page)


@router.get("/ask/history")
def ask_history(teacher_id: str = Depends(require_teacher)):
    _, messages = lulia_ask.load_history(str(teacher_id))
    return {"messages": messages[-lulia_ask.HISTORY_KEPT:]}


@router.delete("/ask/history")
def clear_ask_history(teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    lulia_ask.clear_history(conn, str(teacher_id))
    return {"cleared": True}
