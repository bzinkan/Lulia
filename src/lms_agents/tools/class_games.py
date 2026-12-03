"""A class's games (Phase 152). No model here.

Brian, 2026-12-03: "my 6th grade math class needs a break from lecture, worksheet, IXL's ... How can I play a game
today", then: "each class environment [must] remain isolated ... a feature on the side panel where I can create a game
of what I want for that specific grade and what I am teaching". He has no projector.

A game is one set of questions, played one of two ways:

- ``laptop``: a quiz board the teacher runs from their own laptop. They read each question out, teams answer on
  whiteboards or paper, and the teacher taps which teams got it. No student device, no student name.
- ``paper``: bingo. A different card for every student and a sheet for the teacher to call from.

The questions come from the class's own finished sheets and their keys (`answer_rules.grading_key`, so a teacher's key
fix travels), which costs nothing and is ready at once; or Lulia writes a set on a topic the teacher types, as a
sheet through the same checked writer Create uses (`enqueue_generation`), and the game is built from that sheet when it
is done. Only a question that can be read aloud is used (`unfit`): no drawing, no passage, nothing to explain, a short
answer. The teacher sees every question before playing and can take any out.

A game belongs to one class of one teacher and is never shown in another (decision 64). Its score is a team's, is
kept only so a page opened again shows the same game, and is never a grade (decision 52). It changes nothing on the
Calendar. The shelved live games (`routers/games.py`, the `game_*` tables) are a different thing and are untouched.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from datetime import date, datetime, timedelta
from html import unescape
from typing import Any, Optional

from src.lms_agents.tools import print_shelf
from src.lms_agents.tools.answer_rules import grading_key, has_key, parse_number, second_ask

WAYS = ("laptop", "paper")
SOURCES = ("sheets", "fresh")

# A teacher's own uploaded worksheet is never drawn as something of Lulia's (decision 37), so it is not a source.
SHEET_KINDS = tuple(kind for kind in print_shelf.PRINTABLE if kind != "own_sheet")
MOST_SHEETS = 40            # of a class, newest first, that the page offers
RECENT_DAYS = 14            # a sheet this new is "what we are doing now"

QUESTION_CHARS = 260        # more than this is not read out in one breath
ANSWER_CHARS = 60
BINGO_ANSWER_CHARS = 26     # what a bingo square holds

MIN_LAPTOP = 4
DEFAULT_LAPTOP = 12
MOST_LAPTOP = 30
MOST_CALLS = 30             # questions on a bingo calling sheet
FRESH_BINGO = 16            # asked of the writer for bingo: a 4 by 4 card when every one fits
MOST_CARDS = 60

MAX_TEAMS = 6
MIN_TEAMS = 2
TEAM_NAME = 24
LOG_LIMIT = 400

POINTS = {"easy": 100, "medium": 200, "hard": 300}

# Told to the writer after the Topic when Lulia writes a game's questions, as student slides do (Phase 85). Never
# shown to a teacher (dashboard/src/lib/materialView.mjs takes it off the topic line).
WRITER_NOTE = ("(a quick class game: the teacher reads each question aloud and teams answer in under a minute, so every "
               "question has one short answer, a number, a word or a short phrase, and no two questions share an answer; "
               "no drawing, table, passage or explain-your-thinking question)")

FAILED = "Lulia couldn't write the questions for this game. Nothing else was changed. Try again."
TOO_FEW_LAPTOP = ("Only {n} of the questions Lulia wrote can be read aloud, and a game needs at least {need}. "
                  "Try again, or use questions from your sheets.")
TOO_FEW_BINGO = ("Only {n} of the questions Lulia wrote have a short answer of their own, and bingo needs at least "
                 "{need}. Try again, or play it on your laptop.")


class GameProblem(ValueError):
    """What the teacher asked for cannot be made, in a sentence for the page."""


# ---------------------------------------------------------------------------
# Words to read out
# ---------------------------------------------------------------------------
_BREAK = re.compile(r"<\s*br\s*/?\s*>", re.I)
_SUP = re.compile(r"<\s*sup\s*>(.*?)<\s*/\s*sup\s*>", re.I | re.S)
_MARKUP = re.compile(r"</?(?:b|i|u|em|strong|sub|sup|br|span|p|div)\b[^>]*>", re.I)


def plain(value: Any) -> str:
    """Stored words as words to say or print: the little markup a sheet may carry is taken off."""
    text = str(value if value is not None else "")
    text = _BREAK.sub(" ", text)
    text = _SUP.sub(lambda m: "^" + m.group(1), text)
    text = _MARKUP.sub("", text)
    return " ".join(unescape(text).split())


# Words that point at the page ("the table below"), and tasks done with a pencil on it.
_ON_THE_PAGE = re.compile(
    r"\b(?:above|below|shown|pictured)\b"
    r"|\b(?:the|this|each|these|every)\s+(?:diagram|graph|chart|table|number\s+line|model|figure|picture|drawing|image|map|"
    r"passage|paragraph|story|text|clock|grid|array|tape\s+diagram|bar\s+model|fraction\s+bar|ten[\s-]frame|word\s+bank)s?\b",
    re.I)
_PENCIL_TASK = re.compile(
    r"(?:^|[.?!:]\s+)(?:circle|underline|shade|draw|sketch|label|match|colou?r|plot|graph|cross\s+out|"
    r"complete\s+the\s+(?:table|chart|diagram|model)|fill\s+in\s+the\s+(?:table|chart|blanks))\b", re.I)
_EXPLAIN = re.compile(
    r"\b(?:explain|justify|describe|defend|prove|in\s+your\s+own\s+words)\b|\bshow\s+(?:your|two|2|how|why)\b"
    r"|\bwrite\s+(?:a|an|two|three|your\s+own)\s+(?:sentence|paragraph|story|word\s+problem|equation\s+and)s?\b", re.I)
_LETTER = re.compile(r"^\(?[A-Ha-h]\)?[.)]?$")
_LETTERED = re.compile(r"(?:^|\s|\()A[.)]\s+\S.*(?:\s|\()B[.)]\s+\S", re.S)


def unfit(question: dict, answer: str, *, passage: bool = False) -> Optional[str]:
    """Why a stored question cannot be read aloud in a game, or None when it can.

    ``passage``: the sheet has a reading passage, so its questions are about a text the class is not looking at.
    The reasons are for tests and for counting; a teacher is only told how many questions are ready."""
    if passage:
        return "passage"
    visual = question.get("visual")
    if isinstance(visual, dict) and visual.get("type"):
        return "picture"
    if question.get("uses_picture"):
        return "picture"
    text = plain(question.get("question_text"))
    if len(text) < 3:
        return "empty"
    if len(text) > QUESTION_CHARS:
        return "long"
    said = plain(answer)
    if not has_key(said):
        return "no_answer"
    if len(said) > ANSWER_CHARS:
        return "long_answer"
    if _ON_THE_PAGE.search(text) or _PENCIL_TASK.search(text):
        return "page"
    if _EXPLAIN.search(text) or second_ask(text, said):
        return "explain"
    if _LETTER.match(said) and not _LETTERED.search(text):
        return "letter"         # "B", with the choices somewhere a listener cannot see
    return None


# A number and then what it counts ("8 pages per day"). Words with a second number in them ("3 and 4") are not one.
_NUMBER_THEN_WORDS = re.compile(r"^(\$?\s*[-+]?\d[\d\s,./]*%?)\s+[^\d]+$")


def _answer_key(text: str) -> str:
    """What makes two answers the same square: the same number however it is written and whatever it counts, else
    the same words. "$0.25" and "0.25", or "8" and "8 pages per day", are one square: a student who hears either
    question would cover either answer, and nobody could say who was right."""
    number = parse_number(text)
    if number is None:
        lead = _NUMBER_THEN_WORDS.match(text.strip())
        number = parse_number(lead.group(1).strip()) if lead else None
    if number is not None:
        return f"n:{number.value}"
    return "w:" + re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def bingo_fit(question: dict) -> bool:
    """A game question whose answer can be a bingo square: short, and not a choice letter."""
    answer = question.get("answer") or ""
    return bool(answer) and len(answer) <= BINGO_ANSWER_CHARS and not _LETTER.match(answer)


def sheet_questions(row: dict) -> list[dict]:
    """The questions of one stored sheet that a game can use, in the sheet's order.

    ``row``: an ``assignments`` row with ``assignment_id``, ``questions``, ``answer_key``, ``key_corrections`` and
    either ``content_json`` or its ``content_questions`` / ``passage`` parts."""
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    passage = row.get("passage") if "passage" in row else content.get("passage")
    has_passage = isinstance(passage, dict) and bool(str(passage.get("text") or "").strip())
    questions = row.get("questions")
    if not isinstance(questions, list) or not questions:
        questions = row.get("content_questions") if "content_questions" in row else content.get("questions")
    items = grading_key({"questions": questions, "answer_key": row.get("answer_key"),
                         "key_corrections": row.get("key_corrections")})
    out, seen = [], set()
    sheet = str(row.get("assignment_id") or "")
    for item in items:
        question = item["question"]
        if unfit(question, item["correct_answer"], passage=has_passage):
            continue
        text = plain(question.get("question_text"))
        same = re.sub(r"\s+", " ", text.casefold())
        if same in seen:
            continue
        seen.add(same)
        out.append({
            "id": f"{sheet[:8]}-{item['question_number']}",
            "text": text,
            "answer": plain(item["correct_answer"]),
            "difficulty": str(question.get("difficulty") or "").lower() or None,
            "standard": str(question.get("standard_code") or "").strip() or None,
            "sheet": sheet,
        })
    return out


# ---------------------------------------------------------------------------
# Choosing the questions
# ---------------------------------------------------------------------------
def distinct_answers(questions: list[dict]) -> list[dict]:
    """The questions with a bingo square of their own: the first of any that share an answer."""
    out, seen = [], set()
    for question in questions:
        if not bingo_fit(question):
            continue
        key = _answer_key(question["answer"])
        if key in seen:
            continue
        seen.add(key)
        out.append(question)
    return out


def choose(pool: list[dict], count: int, seed: str) -> list[dict]:
    """``count`` questions of the pool, the same for the same seed: a share from each sheet in turn, so a game from
    three sheets is not all the first one, and never the same words twice."""
    rng = random.Random(f"choose:{seed}")
    by_sheet: dict[str, list[dict]] = {}
    for question in pool:
        by_sheet.setdefault(question.get("sheet") or "", []).append(question)
    stacks = []
    for sheet in sorted(by_sheet):
        stack = by_sheet[sheet][:]
        rng.shuffle(stack)
        stacks.append(stack)
    rng.shuffle(stacks)
    out, seen = [], set()
    while len(out) < count and any(stacks):
        for stack in stacks:
            if stack and len(out) < count:
                question = stack.pop()
                same = question["text"].casefold()
                if same not in seen:
                    seen.add(same)
                    out.append(question)
    return out


def with_points(questions: list[dict]) -> list[dict]:
    """The questions as the game keeps them, each with its points: 100, 200 or 300 by how hard the sheet said it is.
    A set that mostly does not say is split in thirds in its own order, which on a sheet runs easier to harder."""
    known = [q for q in questions if q.get("difficulty") in POINTS]
    by_order = len(known) * 2 < len(questions)
    out = []
    for index, question in enumerate(questions):
        if by_order:
            points = (100, 200, 300)[min(2, index * 3 // max(1, len(questions)))]
        else:
            points = POINTS.get(question.get("difficulty"), 200)
        out.append({"id": question["id"], "text": question["text"], "answer": question["answer"], "points": points,
                    "standard": question.get("standard"), "sheet": question.get("sheet")})
    out.sort(key=lambda q: q["points"])        # a stable sort: each row of the board keeps the game's own order
    return out


def build(pool: list[dict], way: str, count: Optional[int], seed: str) -> list[dict]:
    """A game's questions from a pool of fit ones. Raises GameProblem, in words about sheets, when there are too few."""
    if way == "paper":
        squares = distinct_answers(pool)
        if not bingo_size(len(squares)):
            raise GameProblem(
                f"Bingo needs at least 8 questions with different short answers, and these sheets have {len(squares)}. "
                "Tick another sheet, play it on your laptop, or let Lulia write the questions.")
        return with_points(choose(squares, MOST_CALLS, seed))
    if len(pool) < MIN_LAPTOP:
        raise GameProblem(
            f"A game needs at least {MIN_LAPTOP} questions that can be read aloud, and these sheets have {len(pool)}. "
            "Tick another sheet, or let Lulia write the questions.")
    wanted = min(max(int(count or DEFAULT_LAPTOP), MIN_LAPTOP), MOST_LAPTOP)
    return with_points(choose(pool, wanted, seed))


# ---------------------------------------------------------------------------
# Bingo
# ---------------------------------------------------------------------------
def bingo_size(answers: int) -> int:
    """How many squares a side the cards have for this many different answers: 5 (free centre) from 24, 4 from 16,
    3 (free centre) from 8. 0 when there are too few for a game."""
    return 5 if answers >= 24 else 4 if answers >= 16 else 3 if answers >= 8 else 0


def bingo_card(game_id: str, number: int, answers: list[str], size: int) -> list[Optional[str]]:
    """One card's squares, row by row; None is the free centre. The same card every time it is printed."""
    free = size % 2 == 1
    cells = size * size - (1 if free else 0)
    rng = random.Random(f"card:{game_id}:{number}")
    squares: list[Optional[str]] = rng.sample(answers, cells)
    if free:
        squares.insert(cells // 2, None)
    return squares


def call_order(game_id: str, questions: list[dict]) -> list[dict]:
    """The questions in the order the calling sheet lists them: mixed, and the same every time."""
    order = questions[:]
    random.Random(f"calls:{game_id}").shuffle(order)
    return order


def bingo_plan(game: dict) -> dict:
    """{size, answers, calls} of a paper game."""
    squares = distinct_answers(game.get("questions") or [])
    return {"size": bingo_size(len(squares)), "answers": len(squares), "calls": len(game.get("questions") or [])}


# ---------------------------------------------------------------------------
# The score a laptop game keeps
# ---------------------------------------------------------------------------
def clean_state(raw: Any, questions: list[dict]) -> dict:
    """The teams and the log of taps, held to this game's own questions (`cleanState` in lib/classGames.mjs)."""
    raw = raw if isinstance(raw, dict) else {}
    teams = [" ".join(str(t).split())[:TEAM_NAME] for t in raw.get("teams") or [] if isinstance(t, str)][:MAX_TEAMS]
    while len(teams) < MIN_TEAMS:
        teams.append(f"Team {len(teams) + 1}")
    points = {q["id"]: q["points"] for q in questions}
    log, done = [], set()
    for entry in (raw.get("log") if isinstance(raw.get("log"), list) else [])[-LOG_LIMIT:]:
        if not isinstance(entry, dict):
            continue
        if entry.get("q") is not None:
            qid = str(entry["q"])
            if qid not in points or qid in done or not isinstance(entry.get("teams"), list):
                continue
            who = sorted({t for t in entry["teams"] if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < len(teams)})
            done.add(qid)
            log.append({"q": qid, "teams": who, "points": points[qid]})
        else:
            team, by = entry.get("team"), entry.get("by")
            if isinstance(team, int) and not isinstance(team, bool) and 0 <= team < len(teams) \
                    and isinstance(by, (int, float)) and not isinstance(by, bool) and by and abs(by) <= 10_000:
                log.append({"team": team, "by": int(by)})
    return {"teams": teams, "log": log}


# ---------------------------------------------------------------------------
# What a class has to play from
# ---------------------------------------------------------------------------
def class_sheets(cur, teacher_id: str, class_id: str) -> tuple[list[dict], int]:
    """(the class's finished sheets, newest first; how many students it has). A sheet is this class's when it is
    filed in it or was printed for it. One filed nowhere is in no class, so it is not offered here."""
    shelf = print_shelf.for_class(cur, str(teacher_id), str(class_id))
    out = []
    for lesson in shelf["lessons"]:
        for sheet in lesson["sheets"]:
            if sheet["kind"] not in SHEET_KINDS:
                continue
            if sheet.get("class_id") != str(class_id) and not sheet.get("printed_at"):
                continue
            out.append({"assignment_id": sheet["assignment_id"], "title": sheet["title"], "label": sheet["label"],
                        "topic": lesson["title"], "day": lesson["day"], "made": lesson["made"]})
    out.sort(key=lambda s: (s["day"] or s["made"] or "", s["made"] or ""), reverse=True)
    return out[:MOST_SHEETS], int(shelf["roster"])


def _sheet_rows(cur, teacher_id: str, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    cur.execute(
        """SELECT assignment_id::text AS assignment_id, title, questions, answer_key, key_corrections,
                  content_json->'questions' AS content_questions, content_json->'passage' AS passage
             FROM assignments WHERE teacher_id = %s::uuid AND assignment_id = ANY(%s::uuid[])""",
        (str(teacher_id), ids),
    )
    return {row["assignment_id"]: dict(row) for row in cur.fetchall()}


def suggested(sheets: list[dict], today: date) -> list[str]:
    """The sheets ticked when the page opens: what the class has been doing. Those dated or made in the last two
    weeks (or dated up to a week ahead, the week already built) that have a question to play; else the three newest
    that do."""
    first, last = (today - timedelta(days=RECENT_DAYS)).isoformat(), (today + timedelta(days=7)).isoformat()
    ready = [s for s in sheets if s["ready"]]
    recent = [s for s in ready if first <= (s["day"] or s["made"] or "") <= last]
    return [s["assignment_id"] for s in (recent or ready[:3])][:8]


def teaching(conn, cur, teacher_id: str, class_id: str, today: date) -> Optional[dict]:
    """What the class is on, for the topic box: its next lesson, else its current unit. {title, topic, date, from}.

    ``title`` is shown to the teacher. ``topic`` is what the box starts with, and it is "" unless the words may be
    given to a writer: a Drive lesson's words need a class list to hide names, and words a student's name was found
    in are never suggested (decisions 10 and 71, `today_lesson.for_create`). A reader that fails gives nothing: the
    page still opens."""
    try:
        from src.lms_agents.tools import today_lesson
        lesson = today_lesson.next_lesson(cur, str(teacher_id), str(class_id), today)
        if lesson and lesson.get("title") and lesson["title"] != "Lesson":
            sent = today_lesson.for_create(cur, str(teacher_id), str(class_id), date.fromisoformat(str(lesson["date"])[:10]))
            return {"title": lesson["title"], "topic": str((sent or {}).get("topic") or "")[:200],
                    "date": str(lesson["date"])[:10], "from": "lesson"}
    except Exception:  # noqa: BLE001 - a bonus, never a blocker
        conn.rollback()
    try:
        from src.lms_agents.tools import week_focus
        from src.lms_agents.tools.roster_privacy import load_roster
        unit = week_focus.current_unit_focus(str(class_id))
        if unit and unit.get("unit_name"):
            name = " ".join(str(unit["unit_name"]).split())[:200]
            safe = load_roster(cur, str(teacher_id)).hide(name) == name
            return {"title": name, "topic": name if safe else "", "date": None, "from": "unit"}
    except Exception:  # noqa: BLE001
        conn.rollback()
    return None


def options(conn, cur, teacher_id: str, class_id: str, today: date) -> dict:
    """What the Games page offers for a class: its sheets with how many of their questions a game can use, which are
    ticked to begin with, what the class is on, and how many students it has (for the bingo cards)."""
    sheets, roster = class_sheets(cur, teacher_id, class_id)
    rows = _sheet_rows(cur, teacher_id, [s["assignment_id"] for s in sheets])
    for sheet in sheets:
        fit = sheet_questions(rows[sheet["assignment_id"]]) if sheet["assignment_id"] in rows else []
        sheet["ready"] = len(fit)
        sheet["squares"] = len(distinct_answers(fit))
    ticked = suggested(sheets, today)
    for sheet in sheets:
        sheet["suggested"] = sheet["assignment_id"] in ticked
    return {"sheets": sheets, "roster": roster, "teaching": teaching(conn, cur, teacher_id, class_id, today)}


def pool_from(cur, teacher_id: str, class_id: str, assignment_ids: list[str]) -> tuple[list[dict], list[dict]]:
    """(fit questions of the chosen sheets, those sheets). Every id must be a sheet of this class."""
    sheets, _ = class_sheets(cur, teacher_id, class_id)
    by_id = {s["assignment_id"]: s for s in sheets}
    chosen = [by_id[i] for i in dict.fromkeys(str(i) for i in assignment_ids) if i in by_id]
    if not chosen or len(chosen) != len(set(str(i) for i in assignment_ids)):
        raise GameProblem("Choose sheets from this class.")
    rows = _sheet_rows(cur, teacher_id, [s["assignment_id"] for s in chosen])
    pool: list[dict] = []
    for sheet in chosen:
        if sheet["assignment_id"] in rows:
            pool.extend(sheet_questions(rows[sheet["assignment_id"]]))
    return pool, chosen


def title_from(sheets: list[dict]) -> str:
    """A game's name from the sheets it draws on: their lessons, the first two named."""
    topics = list(dict.fromkeys(s["topic"] for s in sheets if s.get("topic")))
    if not topics:
        return "Class game"
    if len(topics) == 1:
        return topics[0][:160]
    more = f" and {len(topics) - 2} more" if len(topics) > 2 else ""
    return f"{topics[0]}, {topics[1]}{more}"[:160]


# ---------------------------------------------------------------------------
# Stored games
# ---------------------------------------------------------------------------
COLUMNS = ("game_id::text AS game_id, teacher_id::text AS teacher_id, class_id::text AS class_id, title, way, status, "
           "source, questions, state, error, created_at, updated_at")


def _json(value: Any, default: Any) -> Any:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return default
    return value if isinstance(value, type(default)) else default


def view(row: dict, *, full: bool = False, stage: Optional[str] = None) -> dict:
    """A stored game as the page reads it. ``full`` adds its questions, its score and its bingo plan."""
    questions = _json(row.get("questions"), [])
    source = _json(row.get("source"), {})
    made = row.get("created_at")
    out = {
        "game_id": row["game_id"], "class_id": row["class_id"], "title": row.get("title") or "Class game",
        "way": row["way"], "status": row["status"], "error": row.get("error"),
        "count": len(questions),
        "from": source.get("from"), "topic": source.get("topic"), "sheets": len(source.get("assignment_ids") or []),
        "sheet_id": source.get("assignment_id"),
        "created_at": made.isoformat() if isinstance(made, datetime) else made,
    }
    if row["way"] == "paper" and row["status"] == "ready":
        out["bingo"] = bingo_plan({"questions": questions})
    if full:
        out["questions"] = questions
        out["state"] = clean_state(_json(row.get("state"), {}), questions) if row["way"] == "laptop" else None
        out["stage"] = stage
    return out


def list_games(cur, teacher_id: str, class_id: str) -> list[dict]:
    cur.execute(
        f"SELECT {COLUMNS} FROM class_games WHERE teacher_id = %s::uuid AND class_id = %s::uuid "
        "ORDER BY created_at DESC LIMIT 60",
        (str(teacher_id), str(class_id)),
    )
    return [view(dict(row)) for row in cur.fetchall()]


def load(cur, teacher_id: str, game_id: str, *, lock: bool = False) -> dict:
    """The game's row. LookupError when it is not there or is another teacher's: both read as not found."""
    cur.execute(
        f"SELECT {COLUMNS} FROM class_games WHERE game_id = %s::uuid AND teacher_id = %s::uuid"
        + (" FOR UPDATE" if lock else ""),
        (str(game_id), str(teacher_id)),
    )
    row = cur.fetchone()
    if not row:
        raise LookupError("Game not found")
    return dict(row)


def insert(cur, *, game_id: str, teacher_id: str, class_id: str, title: str, way: str, status: str, source: dict,
           questions: list[dict]) -> dict:
    cur.execute(
        f"""INSERT INTO class_games (game_id, teacher_id, class_id, title, way, status, source, questions)
            VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s::jsonb, %s::jsonb)
            RETURNING {COLUMNS}""",
        (game_id, str(teacher_id), str(class_id), title[:160], way, status, json.dumps(source), json.dumps(questions)),
    )
    return dict(cur.fetchone())


def settle(cur, row: dict) -> tuple[dict, Optional[str]]:
    """(the row, the stage its sheet is at). A game whose questions Lulia is writing becomes ready when its sheet is
    finished, and failed, with a sentence, when the sheet failed or too few of its questions can be played."""
    if row["status"] != "writing":
        return row, None
    source = _json(row.get("source"), {})
    cur.execute(
        """SELECT assignment_id::text AS assignment_id, status, stage, title, questions, answer_key, key_corrections,
                  content_json->'questions' AS content_questions, content_json->'passage' AS passage
             FROM assignments WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid""",
        (str(source.get("assignment_id") or "00000000-0000-0000-0000-000000000000"), row["teacher_id"]),
    )
    sheet = cur.fetchone()
    if sheet and sheet["status"] not in ("complete", "ready", "failed", "discarded"):
        return row, sheet.get("stage") or "brief"
    status, error, questions = "failed", FAILED, []
    if sheet and sheet["status"] in ("complete", "ready"):
        pool = sheet_questions(dict(sheet))
        if row["way"] == "paper":
            squares = distinct_answers(pool)
            if bingo_size(len(squares)):
                status, error, questions = "ready", None, with_points(choose(squares, MOST_CALLS, row["game_id"]))
            else:
                error = TOO_FEW_BINGO.format(n=len(squares), need=8)
        elif len(pool) >= MIN_LAPTOP:
            status, error, questions = "ready", None, with_points(pool[:MOST_LAPTOP])
        else:
            error = TOO_FEW_LAPTOP.format(n=len(pool), need=MIN_LAPTOP)
    cur.execute(
        f"""UPDATE class_games SET status = %s, error = %s, questions = %s::jsonb, updated_at = NOW()
            WHERE game_id = %s::uuid AND status = 'writing' RETURNING {COLUMNS}""",
        (status, error, json.dumps(questions), row["game_id"]),
    )
    return dict(cur.fetchone() or row), None


def save_state(cur, row: dict, raw: Any) -> dict:
    if row["way"] != "laptop" or row["status"] != "ready":
        raise GameProblem("This game keeps no score.")
    state = clean_state(raw, _json(row.get("questions"), []))
    cur.execute(
        f"UPDATE class_games SET state = %s::jsonb, updated_at = NOW() WHERE game_id = %s::uuid RETURNING {COLUMNS}",
        (json.dumps(state), row["game_id"]),
    )
    return dict(cur.fetchone())


def remove_question(cur, row: dict, question_id: str) -> dict:
    """The game without one question. Refused, in a sentence, when the game would be too small to play."""
    if row["status"] != "ready":
        raise GameProblem("This game is not ready yet.")
    questions = _json(row.get("questions"), [])
    kept = [q for q in questions if q["id"] != question_id]
    if len(kept) == len(questions):
        raise LookupError("Question not found")
    if row["way"] == "paper":
        if not bingo_size(len(distinct_answers(kept))):
            raise GameProblem("Bingo needs at least 8 questions, so this one stays. Make a new game to change more.")
    elif len(kept) < MIN_LAPTOP:
        raise GameProblem(f"A game needs at least {MIN_LAPTOP} questions, so this one stays.")
    state = _json(row.get("state"), {})
    if isinstance(state.get("log"), list):
        state["log"] = [e for e in state["log"] if not (isinstance(e, dict) and e.get("q") == question_id)]
    cur.execute(
        f"""UPDATE class_games SET questions = %s::jsonb, state = %s::jsonb, updated_at = NOW()
            WHERE game_id = %s::uuid RETURNING {COLUMNS}""",
        (json.dumps(kept), json.dumps(state), row["game_id"]),
    )
    return dict(cur.fetchone())


def delete(cur, teacher_id: str, game_id: str) -> bool:
    cur.execute("DELETE FROM class_games WHERE game_id = %s::uuid AND teacher_id = %s::uuid", (str(game_id), str(teacher_id)))
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Questions Lulia writes
# ---------------------------------------------------------------------------
def fresh_order(cur, teacher_id: str, cls: dict, state_code: Optional[str], way: str, said: str,
                count: Optional[int], game_id: str) -> tuple[dict, str]:
    """(the work order for a sheet of game questions, the game's name) from what the teacher typed.

    A code the teacher types is the match and "no standards" / "just for fun" means none, as on Create (decision 66).
    A topic with a student's name in it is refused: it would reach a model (decision 10)."""
    from src.lms_agents.tools import sheet_level, topic_standards
    from src.lms_agents.tools.create_orchestrator import match_codes, typed_standards
    from src.lms_agents.tools.roster_privacy import load_roster

    said = " ".join(str(said or "").split())[:300]
    if len(said) < 3:
        raise GameProblem("Type what the game is about, such as a topic or a standard.")
    if load_roster(cur, str(teacher_id)).hide(said) != said:
        raise GameProblem("Leave student names out of the topic, then try again.")
    plain_game = topic_standards.wants_none(said)
    topic = topic_standards.without_none(said) if plain_game else said
    ctx = {"subject": cls.get("subject"), "grade": cls.get("grade_level"), "state_code": state_code}
    codes: list[dict] = []
    if not plain_game:
        typed, _, as_typed = typed_standards(cur, topic, ctx, str(teacher_id))
        if typed:
            codes = typed
            topic = topic_standards.topic_without(topic, as_typed) or str(typed[0].get("description") or "")[:200] or topic
        else:
            codes = match_codes(cur, topic, ctx, str(teacher_id))
    if len(topic) < 3:
        raise GameProblem("Type what the game is about, such as a topic or a standard.")
    wanted = FRESH_BINGO if way == "paper" else min(max(int(count or DEFAULT_LAPTOP), MIN_LAPTOP), 20)
    payload = {
        "work_order_id": f"GAME-{game_id[:8]}",
        "class_id": str(cls["class_id"]),
        "teacher_id": str(teacher_id),
        "output_template_id": "task_cards",
        "output_format": "html",
        "design_theme": "retro_earth",
        "standards_ids": [c["code"] for c in codes],
        "standards_origin": "matched",          # they serve the topic, never bind it (decision 29)
        "standards_note": ctx.get("codes_note"),
        "subject": "General" if plain_game else cls.get("subject") or "General",
        "grade_level": str(cls.get("grade_level") or "4"),
        "question_count": wanted,
        "difficulty_distribution": {"easy": 3, "medium": 4, "hard": 3},
        "has_kb_coverage": False,
        "accommodation_versions": [],
        "topic": f"{topic} {WRITER_NOTE}",
        "original_prompt": topic,
        "class_game_id": game_id,
    }
    if plain_game:      # only the topic and the grade (Phase 130)
        payload["no_standards"] = True
    sheet_level.apply(payload, cls.get("level"))
    return payload, topic[:160]


def fingerprint(game: dict, cards: int, layout: int) -> str:
    """What a printed set of cards depends on: a changed game is printed again, an unchanged one is not."""
    words = json.dumps([layout, cards, game.get("title"), [(q["text"], q["answer"]) for q in game.get("questions") or []]],
                       sort_keys=True)
    return hashlib.sha256(words.encode("utf-8")).hexdigest()[:16]
