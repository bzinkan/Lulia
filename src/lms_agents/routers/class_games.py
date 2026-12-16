"""A class's games (Phase 152; the shelf of games, words and the top-up are Phase 157): the Games entry in the menu.
``tools/class_games.py`` holds the rules.

Every route is one class's or one game's of the signed-in teacher: a game of another class is never listed, and one
of another teacher reads as not found. No route here reads a student's name or writes a grade.
"""
from __future__ import annotations

import logging
from typing import Any, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from src.lms_agents.routers.class_folder import _class_or_404, get_db
from src.lms_agents.tools import class_game_pages, class_games, game_review
from src.lms_agents.tools import private_files
from src.lms_agents.tools.auth import require_teacher
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.lulia_drafts import local_today

log = logging.getLogger(__name__)
router = APIRouter(prefix="/class-games", tags=["Class games"])

NOT_NOW = "Lulia couldn't start writing the questions. Nothing was made. Try again."
NO_PDF = "Lulia couldn't make the cards to print. Try again."


class GameIn(BaseModel):
    game: Optional[str] = Field(None, max_length=20)        # one of class_games.GAMES
    way: Optional[str] = Field(None, max_length=20)         # a Phase 152 page names only the way
    source: str = Field(..., max_length=20)
    assignment_ids: list[UUID] = Field(default_factory=list, max_length=class_games.MOST_SHEETS)
    word_ids: list[str] = Field(default_factory=list, max_length=class_games.MOST_WORDS)
    reuse_id: Optional[UUID] = None
    topic: Optional[str] = Field(None, max_length=400)
    count: Optional[int] = Field(None, ge=1, le=60)
    topup: bool = False                                     # keep the class's own and let Lulia write the rest


class StateIn(BaseModel):
    state: dict[str, Any]


class PrintIn(BaseModel):
    cards: Optional[int] = Field(None, ge=1, le=class_games.MOST_CARDS)     # bingo cards, or recording strips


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
        options = class_games.options(conn, cur, teacher_id, str(class_id), local_today(cur, teacher_id))
        conn.commit()
    finally:
        cur.close()
    return {
        "class": {"class_id": cls["class_id"], "name": cls["name"], "grade_level": cls["grade_level"],
                  "subject": cls["subject"], "archived": bool(cls.get("archived_at"))},
        "games": games,
        **options,
    }


def _class_line(cur, class_id: str) -> dict:
    """The class's name and how many students it has, for the cards: a count, never a name."""
    cur.execute("SELECT name, (SELECT COUNT(*) FROM students s WHERE s.class_id = c.class_id AND s.active) AS roster "
                "FROM classes c WHERE c.class_id = %s::uuid", (class_id,))
    return dict(cur.fetchone() or {})


def _writer_class(cur, teacher_id: str, class_id: str) -> tuple[dict, Optional[str]]:
    """(the class as the writer is told it, the teacher's state)."""
    from src.lms_agents.tools.create_orchestrator import load_class, load_state_code
    cls = load_class(cur, teacher_id, class_id)
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found")
    cls["class_id"] = str(cls["class_id"])
    return cls, load_state_code(cur, teacher_id)


def _from_class(teacher_id: str, class_id: str, body: GameIn, game: str) -> dict:
    """A game from the class's own sheets or words. ``{"game": the stored game}`` when it is ready at once, or
    ``{"order", "title", "game_id", "source"}`` when the teacher asked for a top-up and there is one to write."""
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        _open_class(cur, class_id, teacher_id)
        roster = int(_class_line(cur, class_id).get("roster") or 0)
        game_id = str(uuid4())
        if body.source == "sheets":
            pool, sheets = class_games.pool_from(cur, teacher_id, class_id, [str(i) for i in body.assignment_ids])
            title, what = class_games.title_from(sheets), "sheets"
        elif body.source == "missed":
            pool = game_review.missed_from(cur, teacher_id, class_id)
            title, what, sheets = "Review what we missed", "questions", []
        elif body.source == "reuse":
            pool, title = game_review.reuse_from(cur, teacher_id, class_id, str(body.reuse_id or ""))
            what, sheets = "questions", []
        else:
            pool, sheets = class_games.words_from(cur, teacher_id, class_id, body.word_ids)
            title, what = f"Words: {class_games.title_from(sheets)}", "words"
        source = {"from": body.source, "assignment_ids": [s["assignment_id"] for s in sheets]}
        kept = class_games.usable(pool, game)
        if body.source in ("missed", "reuse"):
            if body.topup:
                raise class_games.GameProblem("Choose sheets or words to have Lulia write extra questions.")
            if len(kept) < (class_games.MIN_LAPTOP if class_games.GAME_WAY[game] == "laptop" else class_games.MIN_CARDS):
                raise class_games.GameProblem("Too few questions for this game. Choose another game or source.")
        more = class_games.topup_count(game, len(kept), body.count) if body.topup else 0
        if not more:
            questions = class_games.build(pool, game, body.count, game_id, roster=roster, what=what)
            source["spares"] = game_review.spares(kept, questions)
            row = class_games.insert(cur, game_id=game_id, teacher_id=teacher_id, class_id=class_id, title=title,
                                     game=game, status="ready", source=source, questions=questions)
            conn.commit()
            return {"game": class_games.view(row, full=True)}
        cls, state_code = _writer_class(cur, teacher_id, class_id)
        topic = class_games.topup_topic(cur, teacher_id, sheets)
        order, _ = class_games.fresh_order(
            cur, teacher_id, cls, state_code, game, topic, body.count, game_id, roster=roster, more=more,
            avoid=class_games.safe_answers(cur, teacher_id, kept), standards=[q.get("standard") for q in kept])
        conn.commit()
        source.update({"kept": kept, "topup": more, "topic": topic})
        return {"order": order, "title": title, "game_id": game_id, "source": source}
    finally:
        conn.close()


def _fresh_order(teacher_id: str, class_id: str, body: GameIn, game: str, game_id: str) -> tuple[dict, str]:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        _open_class(cur, class_id, teacher_id)
        cls, state_code = _writer_class(cur, teacher_id, class_id)
        roster = int(_class_line(cur, class_id).get("roster") or 0)
        order = class_games.fresh_order(cur, teacher_id, cls, state_code, game, body.topic or "", body.count, game_id,
                                        roster=roster)
        conn.commit()
        return order
    finally:
        conn.close()


def _store_writing(teacher_id: str, class_id: str, game: str, game_id: str, title: str, source: dict) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        row = class_games.insert(cur, game_id=game_id, teacher_id=teacher_id, class_id=class_id, title=title, game=game,
                                 status="writing", source=source, questions=[])
        conn.commit()
        return class_games.view(row, full=True, stage="brief")
    finally:
        conn.close()


@router.post("/classes/{class_id}")
async def make_game(class_id: UUID, body: GameIn, teacher_id: str = Depends(require_teacher)):
    """Make a game for this class: from sheets the class has done or the words on them (ready at once, no model),
    or with questions Lulia writes on a topic, which go through the same checked writer as a sheet on Create and
    take about a minute. With ``topup`` the class's own are kept and Lulia writes only the rest.

    The reading and matching run on a worker thread: on the event loop they would hold up every other request."""
    game = body.game or class_games.GAME_OF_WAY.get(body.way or "")
    if game not in class_games.GAMES:
        raise HTTPException(status_code=422, detail="Choose a game to play.")
    if body.source not in class_games.SOURCES:
        raise HTTPException(status_code=422, detail="Choose where the questions come from.")
    try:
        if body.source == "fresh":
            game_id = str(uuid4())
            payload, title = await run_in_threadpool(_fresh_order, teacher_id, str(class_id), body, game, game_id)
            source = {"from": "fresh", "topic": title}
        else:
            if body.source == "sheets" and not body.assignment_ids:
                raise class_games.GameProblem("Tick at least one sheet.")
            if body.source == "words" and not body.word_ids:
                raise class_games.GameProblem("Tick at least one word.")
            made = await run_in_threadpool(_from_class, teacher_id, str(class_id), body, game)
            if "game" in made:
                return made["game"]
            payload, title, game_id, source = made["order"], made["title"], made["game_id"], made["source"]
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
    source["assignment_id"] = assignment_id
    if class_games.GAME_WAY[game] == "laptop":
        source["count"] = class_games.laptop_count(game, body.count)
    return await run_in_threadpool(_store_writing, teacher_id, str(class_id), game, game_id, title, source)


def _game(cur, teacher_id: str, game_id: str, *, lock: bool = False) -> dict:
    try:
        return class_games.load(cur, teacher_id, game_id, lock=lock)
    except LookupError:
        raise HTTPException(status_code=404, detail="Game not found")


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


@router.post("/{game_id}/questions/{question_id}/swap")
def swap_question(game_id: UUID, question_id: str, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """Swap one unplayed question using only the material selected for this game."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row = game_review.swap(cur, _game(cur, teacher_id, str(game_id), lock=True), question_id)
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


@router.post("/{game_id}/print", dependencies=[Depends(private_files.file_session)])
def print_cards(game_id: UUID, body: PrintIn, teacher_id: str = Depends(require_teacher), conn=Depends(get_db)):
    """A paper game as one PDF, the teacher's page first: bingo's calling sheet and a card a student; the loop
    cards; or around the room's wall cards and a recording strip a student. Made once for the same game and number
    of cards. Plain ``def``: the PDF is drawn off the event loop."""
    from src.lms_agents.tools import assignment_pdf, storage

    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        row, _ = class_games.settle(cur, _game(cur, teacher_id, str(game_id)))
        conn.commit()
        cls = _class_line(cur, row["class_id"])
    finally:
        cur.close()
    kind = class_games.game_of(row)
    if row["way"] != "paper" or row["status"] != "ready":
        raise HTTPException(status_code=409, detail="This game has no cards to print.")
    game = class_games.view(row, full=True)
    name = cls.get("name") or ""
    layout = class_game_pages.LAYOUT
    if kind == "loop":
        cards = len(game["questions"])
        key = f"games/{row['game_id']}/loop-{class_games.fingerprint(game, cards, layout)}.pdf"
    else:
        most = class_games.MOST_STRIPS if kind == "room" else class_games.MOST_CARDS
        students = int(cls.get("roster") or 30)
        default = (students + 1) // 2 if kind == "four" else students
        cards = min(max(int(body.cards or default), 1), most)
        key = f"games/{row['game_id']}/{kind}-{cards}-{class_games.fingerprint(game, cards, layout)}.pdf"
    bucket = assignment_pdf.bucket_name()
    try:
        if not storage.exists(bucket, key):
            if kind == "loop":
                html = class_game_pages.loop_html(game, class_name=name)
            elif kind == "room":
                html = class_game_pages.room_html(game, cards, class_name=name)
            elif kind == "four":
                html = class_game_pages.four_html(game, cards, class_name=name)
            else:
                html = class_game_pages.bingo_html(game, cards, class_name=name)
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
