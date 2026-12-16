"""A class's games (Phase 152; the shelf of games, words and the top-up are Phase 157). No model here.

Brian, 2026-12-03: "my 6th grade math class needs a break from lecture, worksheet, IXL's ... How can I play a game
today", then: "each class environment [must] remain isolated ... a feature on the side panel where I can create a game
of what I want for that specific grade and what I am teaching". He has no projector.

A game is one set of questions and one of the games on the shelf (`GAMES`):

- ``board``: a quiz board the teacher runs from their own laptop. They read each question out, teams answer on
  whiteboards or paper, and the teacher taps which teams got it.
- ``clock``: the class works together on the teacher's questions for five minutes.
- ``four``: partners solve questions to claim spaces on a printed board.
- ``bingo``: a different card for every student and a sheet for the teacher to call from.
- ``loop``: loop cards. Every card holds the answer to another card's question, so the questions go round the room
  and end where they began.
- ``room``: around the room. The same loop on the walls: a pair answers a card, then walks to the card with that
  answer at the top.

Only the teacher uses a screen. No game uses a student device or a student's name.

The questions come from the class's own finished sheets and their keys (`answer_rules.grading_key`, so a teacher's key
fix travels) or from the word lists on those sheets (`sheet_words`: hear the meaning, find the word), which cost
nothing and are ready at once; or Lulia writes a set on a topic the teacher types, as a sheet through the same checked
writer Create uses (`enqueue_generation`), and the game is built from that sheet when it is done. When the class's own
are too few, a top-up keeps them and has Lulia write only the rest (`topup_count`, `settle`). Only a question that
can be read aloud is used (`unfit`): no drawing, no passage, nothing to explain, a short answer. The teacher sees
every question before playing and can take any out.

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
from src.lms_agents.tools.math_notation import plain_math
from src.lms_agents.tools.answer_rules import grading_key, has_key, parse_number, second_ask

WAYS = ("laptop", "paper")
GAME_WAY = {"board": "laptop", "clock": "laptop", "bingo": "paper", "loop": "paper", "room": "paper", "four": "paper"}
GAMES = tuple(GAME_WAY)
GAME_OF_WAY = {"laptop": "board", "paper": "bingo"}     # a Phase 152 row or request names only its way
NEEDS = {"bingo": "Bingo needs", "loop": "Loop cards need", "room": "Around the room needs", "four": "Four in a Row needs"}
SAID = {"board": "a game needs", "clock": "Beat the Clock needs", **{k: v.lower() for k, v in NEEDS.items()}}
SOURCES = ("sheets", "words", "fresh", "missed", "reuse")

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
CLOCK_MS = 5 * 60 * 1000
MOST_CLOCK = 12
MOST_FOUR = 16
MOST_CALLS = 30             # questions on a bingo calling sheet
FRESH_BINGO = 16            # asked of the writer for bingo: a 4 by 4 card when every one fits
MOST_CARDS = 60

MIN_CARDS = 8               # the different short answers a paper game needs: bingo squares, loop cards, wall cards
MOST_LOOP = 30              # loop cards: never more than a big class holds
DEFAULT_LOOP = 16
FRESH_LOOP = (12, 20)       # asked of the writer for loop cards: a card a student, within these
MOST_ROOM = 12              # wall cards: a pair gets round them in one class
MOST_STRIPS = 60            # recording strips for around the room
BEST = {"bingo": FRESH_BINGO, "loop": DEFAULT_LOOP, "room": MOST_ROOM, "four": MOST_FOUR}
MIN_TOPUP = 4               # a top-up is a sheet of its own, so it is never one question
MOST_TOPUP = 20
TOPUP_SPARE = 2             # asked of the writer beyond that: a written question can repeat a kept one or need the page
MEANING_MIN = 8             # a meaning shorter than this says nothing to listen for
MOST_WORDS = 200            # of a class, that the page offers
AVOID_ANSWERS = 24          # answers a top-up tells the writer are taken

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
TOO_FEW_PAPER = ("Only {n} of the questions Lulia wrote have a short answer of their own, and {needs} at least "
                 "{need}. Try again, or play it on your laptop.")
# A top-up: the teacher's own questions were kept and Lulia was to write the rest.
TOPUP_KEPT = "Lulia couldn't write the extra questions, so this game has the {n} you chose."
TOPUP_SHORT = ("Lulia couldn't write enough extra questions: with yours there are {n}, and {needs} at least "
               "{need}. Try again, or choose more.")
NO_TOPIC = ("Lulia can't tell what these are about from their titles. Choose Lulia writes the questions and type the "
            "topic.")

# Why a sheet gives a game nothing, in words for the teacher (`unfit`'s reasons).
WHY_NOT = {
    "passage": "its questions are about a reading passage",
    "picture": "its questions need the drawing",
    "page": "its questions need the page in front of you",
    "explain": "its questions ask for an explanation",
    "long": "its questions are too long to read out",
    "long_answer": "its answers are too long to say",
    "no_answer": "it has no answers to check against",
    "letter": "its answers are choice letters",
    "empty": "it has no questions",
}


def writer_note(avoid: Any = ()) -> str:
    """The note to the writer. A top-up names the answers its kept questions already have, so none comes back.
    Still one pair of brackets with none inside: the page takes the note off a topic line by them."""
    taken = [a for a in (" ".join(str(x).split()) for x in avoid) if a and not re.search(r"[()\[\];]", a)]
    if not taken:
        return WRITER_NOTE
    return f"{WRITER_NOTE[:-1]}; none of these may be an answer again: {'; '.join(taken[:AVOID_ANSWERS])})"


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
    return " ".join(plain_math(unescape(text)).split())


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
    return sheet_read(row)[0]


def sheet_read(row: dict) -> tuple[list[dict], Optional[str]]:
    """(the questions a game can use, why most of the others cannot). The reason is a few words for the teacher,
    shown only when the sheet gives a game nothing."""
    content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
    passage = row.get("passage") if "passage" in row else content.get("passage")
    has_passage = isinstance(passage, dict) and bool(str(passage.get("text") or "").strip())
    questions = row.get("questions")
    if not isinstance(questions, list) or not questions:
        questions = row.get("content_questions") if "content_questions" in row else content.get("questions")
    items = grading_key({"questions": questions, "answer_key": row.get("answer_key"),
                         "key_corrections": row.get("key_corrections")})
    out, seen = [], set()
    reasons: dict[str, int] = {}
    sheet = str(row.get("assignment_id") or "")
    for item in items:
        question = item["question"]
        why = unfit(question, item["correct_answer"], passage=has_passage)
        if why:
            reasons[why] = reasons.get(why, 0) + 1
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
    most = max(reasons, key=reasons.get) if reasons else "empty"
    return out, WHY_NOT.get(most, WHY_NOT["page"])


def _says(meaning: str, word: str) -> bool:
    """The meaning says the word (or its plural), so reading it out would give the answer away."""
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(word.casefold()) + r"(?:e?s)?(?![a-z0-9])", meaning.casefold()))


def sheet_words(row: dict) -> list[dict]:
    """The words on one stored sheet's word list that a game can use, as questions: the meaning is read out and the
    word is the answer (``kind`` "word"). Left out: a word with no meaning, a meaning that says its word, one too
    short or too long to read out, and a word too long for a card.

    ``row``: an ``assignments`` row with ``assignment_id`` and either ``content_json`` or its ``vocabulary`` part
    (`scaffolds.vocabulary_box`, the list the writer fills for the sheet)."""
    if "vocabulary" in row:
        box = row.get("vocabulary")
    else:
        content = row.get("content_json") if isinstance(row.get("content_json"), dict) else {}
        scaffolds = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
        box = scaffolds.get("vocabulary_box")
    sheet = str(row.get("assignment_id") or "")
    out, seen = [], set()
    for index, entry in enumerate(box if isinstance(box, list) else [], start=1):
        if not isinstance(entry, dict):
            continue
        word, meaning = plain(entry.get("term")), plain(entry.get("definition"))
        if not word or len(word) > BINGO_ANSWER_CHARS or _LETTER.match(word):
            continue
        if not MEANING_MIN <= len(meaning) <= QUESTION_CHARS or _says(meaning, word):
            continue
        same = _answer_key(word)
        if same in seen:
            continue
        seen.add(same)
        out.append({"id": f"{sheet[:8]}-w{index}", "text": meaning, "answer": word, "kind": "word", "difficulty": None,
                    "standard": str(entry.get("standard_code") or "").strip() or None, "sheet": sheet})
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
        kept = {"id": question["id"], "text": question["text"], "answer": question["answer"], "points": points,
                "standard": question.get("standard"), "sheet": question.get("sheet")}
        if question.get("kind"):            # a word: its text is a meaning, not a question
            kept["kind"] = question["kind"]
        out.append(kept)
    out.sort(key=lambda q: q["points"])        # a stable sort: each row of the board keeps the game's own order
    return out


def game_of(row: dict) -> str:
    """Which game a stored row is. A Phase 152 row names only its way."""
    return row.get("game") or GAME_OF_WAY.get(row.get("way") or "", "board")


def loop_size(answers: int, roster: int = 0) -> int:
    """How many loop cards a game has: a card a student when the class has that many answers, never more than
    ``MOST_LOOP``. Fewer cards than students and pairs share one."""
    most = roster if MIN_CARDS <= roster <= MOST_LOOP else MOST_LOOP
    return min(answers, most)


def most_for(game: str, answers: int, roster: int = 0) -> int:
    """The most questions a paper game uses of the answers it could."""
    if game == "loop":
        return loop_size(answers, roster)
    if game == "four":
        return MOST_FOUR
    return MOST_ROOM if game == "room" else MOST_CALLS


def laptop_count(game: str, count: Optional[int]) -> int:
    """A clock round defaults to four questions. A requested short round stays short even after a top-up."""
    if game == "clock":
        return min(max(int(count or MIN_LAPTOP), MIN_LAPTOP), MOST_CLOCK)
    return min(max(int(count or DEFAULT_LAPTOP), MIN_LAPTOP), MOST_LAPTOP)


def usable(pool: list[dict], game: str) -> list[dict]:
    """Deduplicate before counting or choosing. A repeated prompt must never give a second answer."""
    paper = GAME_WAY[game] == "paper"
    prompts = {}
    for q in pool:
        if not paper or bingo_fit(q):
            prompts.setdefault(q["text"].casefold(), q)
    questions = list(prompts.values())
    return distinct_answers(questions) if paper else questions


def build(pool: list[dict], game: str, count: Optional[int], seed: str, *, roster: int = 0,
          what: str = "sheets") -> list[dict]:
    """A game's questions from a pool of fit ones. Raises GameProblem, in words about the sheets or the words the
    teacher ticked, when there are too few. ``game`` may be a Phase 152 way."""
    game = GAME_OF_WAY.get(game, game)
    more = "Tick another sheet" if what == "sheets" else "Tick more words"
    fit = usable(pool, game)
    if GAME_WAY[game] == "paper":
        if len(fit) < MIN_CARDS:
            raise GameProblem(
                f"{NEEDS[game]} at least {MIN_CARDS} questions with different short answers, and these {what} have "
                f"{len(fit)}. {more}, play it on your laptop, or let Lulia write the questions.")
        return with_points(choose(fit, most_for(game, len(fit), roster), seed))
    if len(fit) < MIN_LAPTOP:
        raise GameProblem(
            f"A game needs at least {MIN_LAPTOP} questions that can be read aloud, and these {what} have {len(fit)}. "
            f"{more}, or let Lulia write the questions.")
    return with_points(choose(fit, laptop_count(game, count), seed))


def topup_count(game: str, have: int, count: Optional[int] = None) -> int:
    """How many questions a top-up asks the writer for, or 0 when the game is as full as a top-up makes it.
    (`topUp` in lib/classGames.mjs says the same number on the page: change both or neither.)"""
    target = min(laptop_count(game, count), MOST_TOPUP) if GAME_WAY[game] == "laptop" else BEST[game]
    if have >= target:
        return 0
    return min(max(target - have, MIN_TOPUP), MOST_TOPUP)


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


LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def loop_cards(game_id: str, questions: list[dict]) -> list[dict]:
    """The loop cards in the order they are called, the same every time: [{number, have, asks, answer, word}].
    Each card holds the answer to the card before it, and the first holds the last one's, so the loop closes."""
    order = questions[:MOST_LOOP]
    random.Random(f"loop:{game_id}").shuffle(order)
    return [{"number": index + 1, "have": order[index - 1]["answer"], "asks": question["text"],
             "answer": question["answer"], "word": question.get("kind") == "word"}
            for index, question in enumerate(order)]


def room_cards(game_id: str, questions: list[dict]) -> list[dict]:
    """The wall cards in the order of the loop, the same every time: [{letter, have, asks, answer, next, word}].
    The letters are mixed, so nobody walks the loop by the alphabet."""
    order = questions[:len(LETTERS)]
    random.Random(f"room:{game_id}").shuffle(order)
    letters = list(LETTERS[:len(order)])
    random.Random(f"letters:{game_id}").shuffle(letters)
    return [{"letter": letters[index], "have": order[index - 1]["answer"], "asks": question["text"],
             "answer": question["answer"], "next": letters[(index + 1) % len(order)],
             "word": question.get("kind") == "word"}
            for index, question in enumerate(order)]


# ---------------------------------------------------------------------------
# The score a laptop game keeps
# ---------------------------------------------------------------------------
def clean_clock(raw: dict, questions: list[dict]) -> dict:
    """A paused clock and a prefix of this round's questions. No student or team data can be saved."""
    remaining = raw.get("remaining_ms")
    if type(remaining) is not int:
        remaining = CLOCK_MS
    remaining = min(CLOCK_MS, max(0, remaining))
    log = []
    entries = raw.get("log")
    for entry in entries[:LOG_LIMIT] if isinstance(entries, list) else []:
        if len(log) == len(questions):
            break
        qid = questions[len(log)]["id"]
        if isinstance(entry, dict) and entry.get("q") == qid and isinstance(entry.get("correct"), bool):
            log.append({"q": qid, "correct": entry["correct"]})
    revealed = remaining > 0 and len(log) < len(questions) and raw.get("revealed") is True
    return {"remaining_ms": remaining, "log": log, "revealed": revealed}


def clean_state(raw: Any, questions: list[dict], game: str = "board") -> dict:
    """A paused clock or the teams and log of taps, held to this game's own questions."""
    raw = raw if isinstance(raw, dict) else {}
    if game == "clock":
        return clean_clock(raw, questions)
    names = raw.get("teams") if isinstance(raw.get("teams"), list) else []
    teams = [" ".join(t.split())[:TEAM_NAME] for t in names if isinstance(t, str)][:MAX_TEAMS]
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
def class_sheets(cur, teacher_id: str, class_id: str, *, today: Optional[date] = None,
                 include_terms: bool = False) -> tuple[list[dict], int]:
    """(the class's finished sheets, newest first; how many students it has). A sheet is this class's when it is
    filed in it or was printed for it. One filed nowhere is in no class, so it is not offered here."""
    from src.lms_agents.tools.lulia_drafts import local_today

    day = (today or local_today(cur, teacher_id)).isoformat()
    shelf = print_shelf.for_class(cur, str(teacher_id), str(class_id), include_key_terms=include_terms)
    out, terms = [], []
    for lesson in shelf["lessons"]:
        # A creation timestamp can already be tomorrow in UTC. Only a scheduled date makes work upcoming.
        made = lesson["made"]
        if not lesson["day"] and made and made > day:
            made = day
        for sheet in lesson["sheets"]:
            key_terms = include_terms and sheet["kind"] == "key_terms"
            if sheet["kind"] not in SHEET_KINDS and not key_terms:
                continue
            if sheet.get("class_id") != str(class_id) and not sheet.get("printed_at"):
                continue
            target = terms if key_terms else out
            target.append({"assignment_id": sheet["assignment_id"], "title": sheet["title"], "label": sheet["label"],
                           "topic": lesson["title"], "day": lesson["day"], "made": made,
                           "upcoming": (lesson["day"] or "") > day, "key_terms": key_terms})
    # Preserve the same question pool whether or not terms were requested. Put scheduled work behind prior
    # work before deduplicating vocabulary, so tomorrow's list cannot steal a word from today's lesson.
    def order(s):
        return (not s["upcoming"], s["day"] or s["made"] or "", s["made"] or "")

    def recent(items):
        items.sort(key=order, reverse=True)
        # Keep the closest upcoming sheets available for an explicit choice even in a long-running class.
        upcoming = [s for s in reversed(items) if s["upcoming"]]
        prior = [s for s in items if not s["upcoming"]]
        take = min(len(prior), MOST_SHEETS - min(8, len(upcoming)))
        return prior[:take] + upcoming[:MOST_SHEETS - take]

    sheets = recent(out) + recent(terms)
    sheets.sort(key=order, reverse=True)
    return sheets, int(shelf["roster"])


def _sheet_rows(cur, teacher_id: str, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    cur.execute(
        """SELECT assignment_id::text AS assignment_id, title, questions, answer_key, key_corrections,
                  content_json->'questions' AS content_questions, content_json->'passage' AS passage,
                  content_json->'scaffolds'->'vocabulary_box' AS vocabulary
             FROM assignments WHERE teacher_id = %s::uuid AND assignment_id = ANY(%s::uuid[])""",
        (str(teacher_id), ids),
    )
    return {row["assignment_id"]: dict(row) for row in cur.fetchall()}


def suggested(sheets: list[dict], today: date, has: str = "ready", lesson: Optional[dict] = None) -> list[str]:
    """Choose one recent topic, preferring material for today's lesson. Never preselect future material."""
    first, last = (today - timedelta(days=RECENT_DAYS)).isoformat(), today.isoformat()
    def when(s):
        return s.get("day") or s.get("made") or ""

    ready = [s for s in sheets if s.get(has) and not s.get("upcoming") and when(s) <= last]
    if not ready:
        return []
    ready.sort(key=when, reverse=True)
    recent = [s for s in ready if first <= when(s)]
    pool = recent or [s for s in ready if when(s) == when(ready[0])]
    names = set()
    if lesson and lesson.get("date") == last:
        names = {lesson[k].casefold() for k in ("topic", "title") if lesson.get(k)}
    def topic(s):
        return (s.get("topic") or s.get("title") or s["assignment_id"]).casefold()

    chosen = next((topic(s) for s in pool if topic(s) in names), topic(pool[0]))
    return [s["assignment_id"] for s in pool if topic(s) == chosen][:8]


def class_words(sheets: list[dict], rows: dict[str, dict]) -> list[tuple[dict, list[dict]]]:
    """[(sheet, its words as questions)] for the sheets that have any, newest first. A word is listed once, under
    the newest sheet that has it, and never more than ``MOST_WORDS`` in all."""
    out, seen, meanings, total = [], set(), set(), 0
    for sheet in sheets:
        row = rows.get(sheet["assignment_id"])
        words = []
        for word in sheet_words(row) if row else []:
            same = _answer_key(word["answer"])
            meaning = word["text"].casefold()
            if same in seen or meaning in meanings or total >= MOST_WORDS:
                continue
            seen.add(same)
            meanings.add(meaning)
            total += 1
            words.append(word)
        if words:
            out.append((sheet, words))
    return out


def teaching(conn, cur, teacher_id: str, class_id: str, today: date) -> Optional[dict]:
    """What the class is on, for the topic box: today's lesson, else its current unit. {title, topic, date, from}.

    ``title`` is shown to the teacher. ``topic`` is what the box starts with, and it is "" unless the words may be
    given to a writer: a Drive lesson's words need a class list to hide names, and words a student's name was found
    in are never suggested (decisions 10 and 71, `today_lesson.for_create`). A reader that fails gives nothing: the
    page still opens."""
    try:
        from src.lms_agents.tools import today_lesson
        sent = today_lesson.for_create(cur, str(teacher_id), str(class_id), today)
        lesson = (sent or {}).get("shown")
        if lesson and lesson.get("title") and lesson["title"] != "Lesson":
            return {"title": lesson["title"], "topic": str(sent.get("topic") or "")[:200],
                    "date": today.isoformat(), "from": "lesson"}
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
    from src.lms_agents.tools import game_review

    materials, roster = class_sheets(cur, teacher_id, class_id, today=today, include_terms=True)
    sheets = [s for s in materials if not s["key_terms"]]
    rows = _sheet_rows(cur, teacher_id, [s["assignment_id"] for s in materials])
    # Opaque tokens, scoped to this response. The picker can count the union across any subset of sheets,
    # using exactly the same number equivalences and prompt order as usable(), without receiving answer keys.
    prompts, answers = {}, {}
    for sheet in sheets:
        fit, why = sheet_read(rows[sheet["assignment_id"]]) if sheet["assignment_id"] in rows else ([], WHY_NOT["empty"])
        prompt_ids = [prompts.setdefault(q["text"].casefold(), len(prompts)) for q in fit]
        pairs = [(token, answers.setdefault(_answer_key(q["answer"]), len(answers)))
                 for token, q in zip(prompt_ids, fit) if bingo_fit(q)]
        sheet["question_keys"] = prompt_ids
        sheet["paper_keys"] = pairs
        sheet["ready"] = len(fit)
        sheet["squares"] = len({answer for _, answer in pairs})
        sheet["why"] = None if fit else why
    lists = class_words(materials, rows)
    counts = {sheet["assignment_id"]: len(words) for sheet, words in lists}
    for sheet in materials:
        sheet["words"] = counts.get(sheet["assignment_id"], 0)
    current = teaching(conn, cur, teacher_id, class_id, today)
    ticked = suggested(sheets, today, lesson=current)
    with_words = suggested(materials, today, "words", current)
    for sheet in sheets:
        sheet["suggested"] = sheet["assignment_id"] in ticked
    word_lists = [{"assignment_id": sheet["assignment_id"], "title": sheet["title"], "day": sheet["day"] or sheet["made"],
                   "key_terms": sheet["key_terms"], "upcoming": sheet["upcoming"], "topic": sheet["topic"],
                   "suggested": sheet["assignment_id"] in with_words,
                   "words": [{"id": w["id"], "word": w["answer"], "meaning": w["text"]} for w in words]}
                  for sheet, words in lists]
    return {"sheets": sheets, "word_lists": word_lists, "roster": roster, "teaching": current,
            "missed": game_review.missed_summary(cur, teacher_id, class_id, sheets, rows)}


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


def words_from(cur, teacher_id: str, class_id: str, word_ids: list[str]) -> tuple[list[dict], list[dict]]:
    """(the chosen words as questions, the sheets they are on). Every id must be a word of this class's sheets."""
    sheets, _ = class_sheets(cur, teacher_id, class_id, include_terms=True)
    rows = _sheet_rows(cur, teacher_id, [s["assignment_id"] for s in sheets])
    by_id = {word["id"]: (word, sheet) for sheet, words in class_words(sheets, rows) for word in words}
    wanted = list(dict.fromkeys(str(i) for i in word_ids))
    if not wanted or any(i not in by_id for i in wanted):
        raise GameProblem("Choose words from this class.")
    pool = [by_id[i][0] for i in wanted]
    chosen = list({by_id[i][1]["assignment_id"]: by_id[i][1] for i in wanted}.values())
    return pool, chosen


def topup_topic(cur, teacher_id: str, sheets: list[dict]) -> str:
    """What a top-up's extra questions are about: the lessons of the sheets the kept ones came from, the first
    three. A title with a student's name in it is left out, because the topic reaches a model (decision 10)."""
    from src.lms_agents.tools.roster_privacy import load_roster

    roster = load_roster(cur, str(teacher_id))
    topics = [t for t in dict.fromkeys(" ".join(str(s.get("topic") or "").split()) for s in sheets)
              if len(t) >= 3 and roster.hide(t) == t][:3]
    if not topics:
        raise GameProblem(NO_TOPIC)
    return "; ".join(topics)[:280]


def safe_answers(cur, teacher_id: str, questions: list[dict]) -> list[str]:
    """The kept questions' answers that may be named to the writer: none that holds a student's name. A teacher's
    key fix is typed by hand, so it is checked like any other words (decision 10)."""
    from src.lms_agents.tools.roster_privacy import load_roster

    roster = load_roster(cur, str(teacher_id))
    return [q["answer"] for q in questions if q.get("answer") and roster.hide(q["answer"]) == q["answer"]]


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
COLUMNS = ("game_id::text AS game_id, teacher_id::text AS teacher_id, class_id::text AS class_id, title, way, game, "
           "status, source, questions, state, error, created_at, updated_at")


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
    updated = row.get("updated_at")
    kept = source.get("kept")
    out = {
        "game_id": row["game_id"], "class_id": row["class_id"], "title": row.get("title") or "Class game",
        "way": row["way"], "game": game_of(row), "status": row["status"], "error": row.get("error"),
        "count": len(questions),
        "from": source.get("from"), "topic": source.get("topic"), "sheets": len(source.get("assignment_ids") or []),
        "sheet_id": source.get("assignment_id"),
        # A top-up: how many of the teacher's own were kept, how many Lulia was asked for, and what came of it.
        "kept": len(kept) if isinstance(kept, list) else int(kept or 0), "topup": int(source.get("topup") or 0),
        "note": source.get("note"),
        "created_at": made.isoformat() if isinstance(made, datetime) else made,
        "updated_at": updated.isoformat() if isinstance(updated, datetime) else updated,
    }
    state = clean_state(_json(row.get("state"), {}), questions, out["game"]) if row["way"] == "laptop" else None
    if row["status"] == "ready":
        out["squares"] = len(usable(questions, "bingo"))
        if out["game"] == "bingo":
            out["bingo"] = bingo_plan({"questions": questions})
        if state is not None:
            out["remaining"] = len(questions) - sum("q" in entry for entry in state["log"])
            out["started"] = bool(state["log"])
            out["finished"] = out["remaining"] == 0
            if out["game"] == "clock":
                out["remaining_ms"] = state["remaining_ms"]
                out["started"] |= state["remaining_ms"] < CLOCK_MS or state["revealed"]
                out["finished"] |= state["remaining_ms"] == 0
            else:
                out["teams"] = len(state["teams"])
    if full:
        out["questions"] = questions
        out["state"] = state
        out["can_swap"] = bool(source.get("spares"))
        out["stage"] = stage
    return out


def list_games(cur, teacher_id: str, class_id: str) -> list[dict]:
    cur.execute(
        f"SELECT {COLUMNS} FROM class_games WHERE teacher_id = %s::uuid AND class_id = %s::uuid "
        "ORDER BY updated_at DESC, created_at DESC LIMIT 60",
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


def insert(cur, *, game_id: str, teacher_id: str, class_id: str, title: str, game: str, status: str, source: dict,
           questions: list[dict]) -> dict:
    cur.execute(
        f"""INSERT INTO class_games (game_id, teacher_id, class_id, title, way, game, status, source, questions)
            VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
            RETURNING {COLUMNS}""",
        (game_id, str(teacher_id), str(class_id), title[:160], GAME_WAY[game], game, status, json.dumps(source),
         json.dumps(questions)),
    )
    return dict(cur.fetchone())


def finished(game: str, kept: list[dict], written: Optional[list[dict]], *, roster: int = 0,
             count: Optional[int] = None) -> tuple:
    """(status, error, questions, note) for a game whose sheet is done. ``written``: the sheet's fit questions, or
    None when the sheet failed. ``kept``: the teacher's own questions a top-up keeps; they come first and are never
    dropped for a written one."""
    merged = usable(kept + (written or []), game)
    if GAME_WAY[game] == "laptop":
        fit, need = merged[:laptop_count(game, count)], MIN_LAPTOP
    else:
        fit, need = merged[:most_for(game, len(merged), roster)], MIN_CARDS
    if written is None and not kept:
        return "failed", FAILED, [], None
    if len(fit) >= need:
        return "ready", None, with_points(fit), TOPUP_KEPT.format(n=len(fit)) if written is None else None
    if kept:
        return "failed", TOPUP_SHORT.format(n=len(fit), needs=SAID[game], need=need), [], None
    if GAME_WAY[game] == "laptop":
        return "failed", TOO_FEW_LAPTOP.format(n=len(fit), need=need), [], None
    return "failed", TOO_FEW_PAPER.format(n=len(fit), needs=SAID[game], need=need), [], None


def settle(cur, row: dict) -> tuple[dict, Optional[str]]:
    """(the row, the stage its sheet is at). A game whose questions Lulia is writing becomes ready when its sheet is
    finished, and failed, with a sentence, when the sheet failed or too few of its questions can be played. A
    top-up's kept questions go in first; when its sheet failed and they are enough alone, the game is ready with
    them and a note says so."""
    if row["status"] != "writing":
        return row, None
    source = _json(row.get("source"), {})
    game = game_of(row)
    cur.execute(
        """SELECT assignment_id::text AS assignment_id, status, stage, title, questions, answer_key, key_corrections,
                  content_json->'questions' AS content_questions, content_json->'passage' AS passage
             FROM assignments WHERE assignment_id = %s::uuid AND teacher_id = %s::uuid""",
        (str(source.get("assignment_id") or "00000000-0000-0000-0000-000000000000"), row["teacher_id"]),
    )
    sheet = cur.fetchone()
    if sheet and sheet["status"] not in ("complete", "ready", "failed", "discarded"):
        return row, sheet.get("stage") or "brief"
    kept = [q for q in source.get("kept") or [] if isinstance(q, dict) and q.get("id") and q.get("text")] \
        if isinstance(source.get("kept"), list) else []
    written = sheet_questions(dict(sheet)) if sheet and sheet["status"] in ("complete", "ready") else None
    roster = 0
    if game == "loop":
        cur.execute("SELECT COUNT(*) AS n FROM students WHERE class_id = %s::uuid AND active", (row["class_id"],))
        roster = int((cur.fetchone() or {}).get("n") or 0)
    status, error, questions, note = finished(game, kept, written, roster=roster, count=source.get("count"))
    if status == "ready" and written:
        from src.lms_agents.tools import game_review
        source["spares"] = game_review.spares(usable(kept + written, game), questions)
    if "kept" in source:                # the questions are the game's now: the source keeps only how many were kept
        source["kept"] = len(kept)
    if note:
        source["note"] = note
    cur.execute(
        f"""UPDATE class_games SET status = %s, error = %s, questions = %s::jsonb, source = %s::jsonb, updated_at = NOW()
            WHERE game_id = %s::uuid AND status = 'writing' RETURNING {COLUMNS}""",
        (status, error, json.dumps(questions), json.dumps(source), row["game_id"]),
    )
    return dict(cur.fetchone() or row), None


def save_state(cur, row: dict, raw: Any) -> dict:
    if row["way"] != "laptop" or row["status"] != "ready":
        raise GameProblem("This game keeps no score.")
    state = clean_state(raw, _json(row.get("questions"), []), game_of(row))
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
    game = game_of(row)
    if game == "clock" and view(row)["started"]:
        raise GameProblem("Start a new round before changing the questions.")
    if GAME_WAY[game] == "paper":
        if len(distinct_answers(kept)) < MIN_CARDS:
            raise GameProblem(f"{NEEDS[game]} at least {MIN_CARDS} questions, so this one stays. Make a new game to change more.")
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
def fresh_count(game: str, count: Optional[int] = None, roster: int = 0) -> int:
    """How many questions the writer is asked for when Lulia writes a whole game."""
    if game == "bingo":
        return FRESH_BINGO
    if game == "four":
        return MOST_FOUR
    if game == "loop":
        return min(max(roster or DEFAULT_LOOP, FRESH_LOOP[0]), FRESH_LOOP[1])
    if game == "room":
        return MOST_ROOM
    return min(laptop_count(game, count), MOST_TOPUP)


def fresh_order(cur, teacher_id: str, cls: dict, state_code: Optional[str], game: str, said: str,
                count: Optional[int], game_id: str, *, roster: int = 0, more: Optional[int] = None,
                avoid: Any = (), standards: Any = ()) -> tuple[dict, str]:
    """(the work order for a sheet of game questions, the game's name) from what the teacher typed.

    A code the teacher types is the match and "no standards" / "just for fun" means none, as on Create (decision 66).
    A topic with a student's name in it is refused: it would reach a model (decision 10).

    A top-up passes ``more`` (how many the teacher was told; ``TOPUP_SPARE`` more are asked for, because some
    of what is written may not be usable), ``avoid`` (answers the kept questions already have) and ``standards``
    (the codes on the kept questions, which are the match). ``game`` may be a Phase 152 way."""
    game = GAME_OF_WAY.get(game, game)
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
    kept_codes = [str(c) for c in dict.fromkeys(standards) if c][:4]
    if kept_codes and not plain_game:
        codes = [{"code": c} for c in kept_codes]
    elif not plain_game:
        typed, _, as_typed = typed_standards(cur, topic, ctx, str(teacher_id))
        if typed:
            codes = typed
            topic = topic_standards.topic_without(topic, as_typed) or str(typed[0].get("description") or "")[:200] or topic
        else:
            codes = match_codes(cur, topic, ctx, str(teacher_id))
    if len(topic) < 3:
        raise GameProblem("Type what the game is about, such as a topic or a standard.")
    wanted = min(max(int(more), MIN_TOPUP) + TOPUP_SPARE, MOST_TOPUP) if more else fresh_count(game, count, roster)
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
        "topic": f"{topic} {writer_note(avoid)}",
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
