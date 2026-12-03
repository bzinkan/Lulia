"""A class's games (Phase 152): the Games entry in the menu. ``tools/class_games.py`` holds the rules.

Every route is one class's or one game's of the signed-in teacher: a game of another class is never listed, and one
of another teacher reads as not found. No route here reads a student's name or writes a grade.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from src.lms_agents.routers.class_folder import _class_or_404, get_db
from src.lms_agents.tools import class_game_pages, class_games
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)
router = APIRouter(prefix="/class-games", tags=["Class games"])

NOT_NOW = "Lulia couldn't start writing the questions. Nothing was made. Try again."
NO_PDF = "Lulia couldn't make the cards to print. Try again."


class GameIn(BaseModel):
    way: str = Field(..., max_length=20)
    source: str = Field(..., max_length=20)
    assignment_ids: list[UUID] = Field(default_factory=list, max_length=class_games.MOST_SHEETS)
    topic: Optional[str] = Field(None, max_length=400)
    count: Optional[int] = Field(None, ge=1, le=60)


class StateIn(BaseModel):
    state: dict[str, Any]


class PrintIn(BaseModel):
    cards: Optional[int] = Field(None, ge=1, le=class_games.MOST_CARDS)


def _open_class(cur, class_id: str, teacher_id: str) -> dict:
    """The teacher's own class, still in use. Another teacher's is refused; an archived one makes no new game."""
    cls = _class_or_404(cur, class_id, teacher_id)
    if cls.get("archived_at"):
        raise HTTPException(status_code=409, detail="This class is archived. Restore it in Settings to make a game for it.")
    return cls


@router.get("/classes/{class_id}")
def class_games_page(class_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Everything the Games page shows for one class: its games, and what a new one can be made from."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cls = _class_or_404(cur, str(class_id), teacher_id)
        # A game whose questions were being written may be done by now.
        cur.execute(
            f"SELECT {class_games.COLUMNS} FROM class_games WHERE teacher_id = %s::uuid AND class_id = %s::uuid "
            "AND status = 'writing'",
            (teacher_id, str(class_id)),
        )
        for row in cur.fetchall():
            class_games.settle(cur, dict(row))
        conn.commit()
        games = class_games.list_games(cur, teacher_id, str(class_id))
        options = class_games.options(conn, cur, teacher_id, str(class_id), date.today())
        conn.commit()
    finally:
        cur.close()
    return {
        "class": {"class_id": cls["class_id"], "name": cls["name"], "grade_level": cls["grade_level"],
                  "subject": cls["subject"], "archived": bool(cls.get("archived_at"))},
        "games": games,
        **options,
    }


def _from_sheets(teacher_id: str, class_id: str, body: GameIn) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        _open_class(cur, class_id, teacher_id)
        game_id = str(uuid4())
        ids = [str(i) for i in body.assignment_ids]
        pool, sheets = class_games.pool_from(cur, teacher_id, class_id, ids)
        questions = class_games.build(pool, body.way, body.count, game_id)
        row = class_games.insert(
            cur, game_id=game_id, teacher_id=teacher_id, class_id=class_id, title=class_games.title_from(sheets),
            way=body.way, status="ready", source={"from": "sheets", "assignment_ids": [s["assignment_id"] for s in sheets]},
            questions=questions)
        conn.commit()
        return class_games.view(row, full=True)
    finally:
        conn.close()


def _fresh_order(teacher_id: str, class_id: str, body: GameIn, game_id: str) -> tuple[dict, str]:
    from src.lms_agents.tools.create_orchestrator import load_class, load_state_code
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        _open_class(cur, class_id, teacher_id)
        cls = load_class(cur, teacher_id, class_id)
        if not cls:
            raise HTTPException(status_code=404, detail="Class not found")
        cls["class_id"] = str(cls["class_id"])
        order = class_games.fresh_order(cur, teacher_id, cls, load_state_code(cur, teacher_id), body.way,
                                        body.topic or "", body.count, game_id)
        conn.commit()
        return order
    finally:
        conn.close()


def _store_writing(teacher_id: str, class_id: str, body: GameIn, game_id: str, title: str, assignment_id: str) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        row = class_games.insert(
            cur, game_id=game_id, teacher_id=teacher_id, class_id=class_id, title=title, way=body.way,
            status="writing", source={"from": "fresh", "topic": title, "assignment_id": assignment_id}, questions=[])
        conn.commit()
        return class_games.view(row, full=True, stage="brief")
    finally:
        conn.close()


@router.post("/classes/{class_id}")
async def make_game(class_id: UUID, body: GameIn, teacher_id: str = Depends(require_teacher)):
    """Make a game for this class: from sheets the class has done (ready at once, no model), or with questions Lulia
    writes on a topic, which go through the same checked writer as a sheet on Create and take about a minute.

    The reading and matching run on a worker thread: on the event loop they would hold up every other request."""
    if body.way not in class_games.WAYS:
        raise HTTPException(status_code=422, detail="Choose how you will play: on your laptop or on paper.")
    if body.source not in class_games.SOURCES:
        raise HTTPException(status_code=422, detail="Choose where the questions come from.")
    try:
        if body.source == "sheets":
            if not body.assignment_ids:
                raise class_games.GameProblem("Tick at least one sheet.")
            return await run_in_threadpool(_from_sheets, teacher_id, str(class_id), body)
        game_id = str(uuid4())
        payload, title = await run_in_threadpool(_fresh_order, teacher_id, str(class_id), body, game_id)
    except class_games.GameProblem as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    from src.lms_agents.routers.assignments import enqueue_generation
    from src.lms_agents.tools.launch_limits import DailyCapReached
    try:
        assignment_id = await enqueue_generation(payload)
    except DailyCapReached as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - the teacher reads a sentence, the log keeps the cause
        log.error("[class-games] could not start a game's questions for class %s: %s", class_id, exc)
        raise HTTPException(status_code=503, detail=NOT_NOW)
    return await run_in_threadpool(_store_writing, teacher_id, str(class_id), body, game_id, title, assignment_id)


def _game(cur, teacher_id: str, game_id: str, *, lock: bool = False) -> dict:
    try:
        return class_games.load(cur, teacher_id, game_id, lock=lock)
    except LookupError:
        raise HTTPException(status_code=404, detail="Game not found")


def _class_line(cur, class_id: str) -> dict:
    """The class's name and how many students it has, for the cards: a count, never a name."""
    cur.execute("SELECT name, (SELECT COUNT(*) FROM students s WHERE s.class_id = c.class_id AND s.active) AS roster "
                "FROM classes c WHERE c.class_id = %s::uuid", (class_id,))
    return dict(cur.fetchone() or {})


@router.get("/{game_id}")
def one_game(game_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """One game with its questions, answers and score. While Lulia is writing it, the stage it is at."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row, stage = class_games.settle(cur, _game(cur, teacher_id, str(game_id)))
        conn.commit()
        cls = _class_line(cur, row["class_id"])
    finally:
        cur.close()
    return {**class_games.view(row, full=True, stage=stage), "class_name": cls.get("name"),
            "roster": int(cls.get("roster") or 0)}


@router.put("/{game_id}/state")
def save_state(game_id: UUID, body: StateIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Keep a laptop game's teams and score, so the page opened again shows the same game. Never a grade."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row = class_games.save_state(cur, _game(cur, teacher_id, str(game_id), lock=True), body.state)
        conn.commit()
    except class_games.GameProblem as exc:
        conn.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    finally:
        cur.close()
    return {"game_id": row["game_id"], "state": class_games.view(row, full=True)["state"]}


@router.delete("/{game_id}/questions/{question_id}")
def take_out(game_id: UUID, question_id: str, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Take one question out of a game. The sheet it came from is not changed."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row = class_games.remove_question(cur, _game(cur, teacher_id, str(game_id), lock=True), question_id[:80])
        conn.commit()
    except class_games.GameProblem as exc:
        conn.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    except LookupError:
        conn.rollback()
        raise HTTPException(status_code=404, detail="Question not found")
    finally:
        cur.close()
    return class_games.view(row, full=True)


@router.post("/{game_id}/print")
def print_cards(game_id: UUID, body: PrintIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """The bingo cards and calling sheet of a paper game as one PDF: a card a student, two to a page. Made once for
    the same game and number of cards. Plain ``def``: the PDF is drawn off the event loop."""
    from src.lms_agents.tools import assignment_pdf, storage

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row, _ = class_games.settle(cur, _game(cur, teacher_id, str(game_id)))
        conn.commit()
        cls = _class_line(cur, row["class_id"])
    finally:
        cur.close()
    if row["way"] != "paper" or row["status"] != "ready":
        raise HTTPException(status_code=409, detail="This game has no cards to print.")
    game = class_games.view(row, full=True)
    cards = min(max(int(body.cards or cls.get("roster") or 30), 1), class_games.MOST_CARDS)
    bucket = assignment_pdf.bucket_name()
    key = f"games/{row['game_id']}/bingo-{cards}-{class_games.fingerprint(game, cards, class_game_pages.LAYOUT)}.pdf"
    try:
        if not storage.exists(bucket, key):
            html = class_game_pages.bingo_html(game, cards, class_name=cls.get("name") or "")
            storage.put_bytes(bucket, key, assignment_pdf.html_to_pdf_bytes(html), content_type="application/pdf")
        url = storage.presigned_get(bucket, key)        # opens in a tab to print, as a sheet does
    except class_games.GameProblem as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        log.error("[class-games] cards not printed for game %s: %s", game_id, exc)
        raise HTTPException(status_code=503, detail=NO_PDF)
    return {"pdf_url": url, "cards": cards, "bingo": game.get("bingo")}


@router.delete("/{game_id}")
def delete_game(game_id: UUID, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Remove a game. A sheet Lulia wrote for it stays in the class's Materials."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        gone = class_games.delete(cur, teacher_id, str(game_id))
        conn.commit()
    finally:
        cur.close()
    if not gone:
        raise HTTPException(status_code=404, detail="Game not found")
    return {"deleted": True}
