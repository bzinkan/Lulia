"""A paper game on paper (Phase 152; loop cards and around the room are Phase 157). No model.

Each game is one HTML document, printed by the shared PDF path, with the teacher's own page first. Black on white,
so it survives a copier; nothing here names a student or has a line for a name.

- Bingo (`bingo_html`): the calling sheet (the questions in a mixed order, each with its answer and a box to tick
  when it is called), then the cards, two to a Letter page with a line to cut on. Every card is a different
  arrangement of the game's answers, and the same card every time it is printed (`class_games.bingo_card`).
- Loop cards (`loop_html`): the loop in order for the teacher, then the cards eight to a page. A card says "I have"
  the answer to the card before it and asks its own question; the starred card starts and ends the loop. The cards
  print in a mixed order (the same every time), so the students along one row of a page do not hold cards that
  follow each other.
- Around the room (`room_html`): the order of letters for the teacher, then the wall cards two to a page in the
  order of the alphabet, then recording strips four to a page.
- Four in a Row (`four_html`): the teacher's answer key, then a numbered board and questions for each pair.

Everything printed is plain text put through ``escape``: a question's stored words are never trusted as markup.
"""
from __future__ import annotations

import random
from html import escape

from src.lms_agents.tools import class_games

LAYOUT = 1          # raise when the pages change, so stored PDFs are made again

_CSS = """
@page { size: letter; margin: 0.5in; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #111; font-size: 12px; line-height: 1.35; }
.page { break-after: page; }
.page:last-child { break-after: auto; }
h1 { font-size: 22px; margin: 0 0 2px; }
.kicker { font-size: 11px; letter-spacing: 0.08em; text-transform: uppercase; color: #444; font-weight: 700; }
.how { margin: 10px 0 12px; padding: 8px 12px; border: 1.5px solid #111; border-radius: 6px; }
.how ol { margin: 4px 0 0; padding-left: 18px; }
.how li { margin: 1px 0; }
table.calls { width: 100%; border-collapse: collapse; }
table.calls th { text-align: left; font-size: 10px; letter-spacing: 0.06em; text-transform: uppercase; color: #444;
  border-bottom: 1.5px solid #111; padding: 4px 6px; }
table.calls td { border-bottom: 1px solid #bbb; padding: 6px; vertical-align: top; }
table.calls tr { break-inside: avoid; }
/* A long list is set closer, so thirty calls still fit the one page. */
table.calls.close td { padding: 3px 6px; font-size: 11px; }
table.calls.close td.tick span { width: 13px; height: 13px; }
td.n { width: 28px; font-weight: 700; }
td.tick { width: 26px; }
td.tick span { display: inline-block; width: 15px; height: 15px; border: 1.5px solid #111; border-radius: 3px; }
td.a { width: 30%; font-weight: 700; }
/* A little under the 10in the margins leave, so a rounding never pushes a pair onto a page of its own. */
.pair { height: 9.8in; display: flex; flex-direction: column; break-inside: avoid; }
/* Half the page each, so the last card of an odd number is the same size as the rest. */
.card { flex: 0 0 50%; min-height: 0; display: flex; flex-direction: column; padding: 0.12in 0; }
.card + .card { border-top: 1.5px dashed #777; padding-top: 0.2in; }
.card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.card-head .title { font-size: 15px; font-weight: 800; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.card-head .num { font-size: 11px; color: #444; white-space: nowrap; }
.rule { font-size: 10.5px; color: #333; margin: 1px 0 6px; }
.grid { flex: 1 1 0; min-height: 0; display: grid; border: 2px solid #111; }
.grid.s3 { grid-template-columns: repeat(3, 1fr); grid-template-rows: repeat(3, 1fr); font-size: 26px; }
.grid.s4 { grid-template-columns: repeat(4, 1fr); grid-template-rows: repeat(4, 1fr); font-size: 22px; }
.grid.s5 { grid-template-columns: repeat(5, 1fr); grid-template-rows: repeat(5, 1fr); font-size: 18px; }
.cell { border: 1px solid #111; display: flex; align-items: center; justify-content: center; text-align: center;
  padding: 3px 5px; font-weight: 700; overflow: hidden; overflow-wrap: anywhere; line-height: 1.15; }
.cell.long { font-size: 0.68em; }
.cell.free { background: #e6e6e6; letter-spacing: 0.1em; font-size: 0.8em; }
"""


def _calls(game: dict, class_name: str) -> str:
    plan = class_games.bingo_plan(game)
    line = "a row, a column or a corner-to-corner line"
    rows = []
    for number, question in enumerate(class_games.call_order(game["game_id"], game["questions"]), start=1):
        rows.append(
            f'<tr><td class="n">{number}</td><td class="tick"><span></span></td>'
            f'<td class="q">{escape(question["text"])}</td><td class="a">{escape(question["answer"])}</td></tr>')
    free = " The middle square is free." if plan["size"] % 2 else ""
    return (
        '<section class="page">'
        f'<div class="kicker">Bingo · calling sheet{" · " + escape(class_name) if class_name else ""}</div>'
        f'<h1>{escape(game.get("title") or "Class game")}</h1>'
        '<div class="how"><strong>How to play</strong><ol>'
        '<li>Give every student a card. Each card is different.</li>'
        '<li>Read a question out, in any order, and tick it. Students work it out and cover or cross out the answer '
        'if it is on their card.</li>'
        f'<li>The first student to cover {line} calls “Bingo”.{free}</li>'
        '<li>To check a winner, every answer in their line must be one you have ticked.</li>'
        '</ol></div>'
        f'<table class="calls{" close" if len(rows) > 22 else ""}"><thead><tr><th>#</th><th></th><th>Read this out</th><th>Answer</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
        '</section>')


def _card(game: dict, number: int, answers: list[str], size: int) -> str:
    cells = []
    for square in class_games.bingo_card(game["game_id"], number, answers, size):
        if square is None:
            cells.append('<div class="cell free">FREE</div>')
        else:
            cells.append(f'<div class="cell{" long" if len(square) > 12 else ""}">{escape(square)}</div>')
    return (
        '<div class="card">'
        f'<div class="card-head"><span class="title">{escape(game.get("title") or "Bingo")}</span>'
        f'<span class="num">Card {number}</span></div>'
        '<div class="rule">Cover the answer when you hear its question. A full line wins.</div>'
        f'<div class="grid s{size}">{"".join(cells)}</div>'
        '</div>')


def bingo_html(game: dict, cards: int, class_name: str = "") -> str:
    """The calling sheet and ``cards`` cards of a paper game. ``game``: `class_games.view(row, full=True)`.
    Raises GameProblem when the game has too few answers for a card."""
    squares = class_games.distinct_answers(game.get("questions") or [])
    size = class_games.bingo_size(len(squares))
    if not size:
        raise class_games.GameProblem("This game has too few questions for bingo cards.")
    answers = [q["answer"] for q in squares]
    cards = min(max(int(cards or 1), 1), class_games.MOST_CARDS)
    pages = []
    for first in range(1, cards + 1, 2):
        pair = "".join(_card(game, number, answers, size) for number in range(first, min(first + 2, cards + 1)))
        pages.append(f'<section class="page"><div class="pair">{pair}</div></section>')
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<title>{escape(game.get("title") or "Bingo")}</title><style>{_CSS}</style></head><body>'
        f'{_calls(game, class_name)}{"".join(pages)}</body></html>')


# ---------------------------------------------------------------------------
# Loop cards and around the room (Phase 157)
# ---------------------------------------------------------------------------
_MORE_CSS = """
.times { display: flex; gap: 0.6in; margin: 0 0 10px; font-size: 13px; font-weight: 700; }
.path { margin: 0 0 10px; font-size: 15px; font-weight: 700; line-height: 1.5; }
.path span { font-weight: 400; color: #444; font-size: 12px; }
td.l { width: 44px; font-weight: 800; font-size: 14px; }
/* Loop cards: eight to a page, a little under the 10in the margins leave (as the bingo pair is). */
.loop { height: 9.8in; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: repeat(4, 1fr); break-inside: avoid; }
.lc { border: 1px dashed #777; padding: 0.13in 0.18in; display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.label { font-size: 9.5px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #444; }
.lc .top { display: flex; justify-content: space-between; align-items: baseline; }
.lc .star { font-size: 15px; color: #111; letter-spacing: 0; }
.lc .have { font-size: 30px; font-weight: 800; line-height: 1.1; margin: 2px 0 9px; padding-bottom: 9px;
  border-bottom: 1.5px solid #111; overflow-wrap: anywhere; }
.lc .have.long { font-size: 21px; }
.lc .asks { font-size: 17px; font-weight: 600; line-height: 1.25; margin-top: 3px; }
.lc .asks.mid { font-size: 14.5px; }
.lc .asks.long { font-size: 12px; line-height: 1.2; }
/* Wall cards: half a page each, read from across a room. */
.wc { flex: 0 0 50%; min-height: 0; display: flex; flex-direction: column; padding: 0.12in 0; }
.wc + .wc { border-top: 1.5px dashed #777; padding-top: 0.2in; }
.wc .box { flex: 1 1 0; min-height: 0; border: 2.5px solid #111; border-radius: 10px; display: flex; flex-direction: column; overflow: hidden; }
.wc .top { display: flex; justify-content: space-between; align-items: center; gap: 0.2in; padding: 0.13in 0.22in;
  border-bottom: 2.5px solid #111; background: #e6e6e6; }
.wc .have { font-size: 38px; font-weight: 800; line-height: 1.05; overflow-wrap: anywhere; }
.wc .have.long { font-size: 26px; }
.wc .letter { flex: none; width: 0.95in; height: 0.95in; border: 3px solid #111; border-radius: 50%; background: #fff;
  display: flex; align-items: center; justify-content: center; font-size: 46px; font-weight: 800; }
.wc .q { flex: 1 1 0; min-height: 0; padding: 0.12in 0.22in; display: flex; flex-direction: column; justify-content: center; }
.wc .asks { font-size: 29px; font-weight: 700; line-height: 1.2; margin-top: 4px; }
.wc .asks.mid { font-size: 22px; }
.wc .asks.long { font-size: 16.5px; }
.wc .foot { padding: 0 0.22in 0.1in; font-size: 11px; color: #333; }
/* Recording strips: four to a page. */
.strips { height: 9.8in; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; break-inside: avoid; }
.st { border: 1px dashed #777; padding: 0.16in 0.2in; min-height: 0; overflow: hidden; }
.st .title { font-size: 13px; font-weight: 800; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.st .rule { font-size: 10px; color: #333; margin: 2px 0 6px; line-height: 1.3; }
.st table { width: 100%; border-collapse: collapse; }
.st th { font-size: 9px; text-transform: uppercase; letter-spacing: 0.06em; text-align: left; border: 1px solid #111;
  padding: 2px 5px; background: #e6e6e6; }
.st td { border: 1px solid #111; padding: 0 5px; }
.st td.c { width: 0.6in; }
"""


def _size(text: str, mid: int, long: int) -> str:
    """A class for words that need smaller type to fit their card."""
    return " long" if len(text) > long else " mid" if len(text) > mid else ""


def _document(title: str, body: str, extra_css: str = "") -> str:
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{escape(title)}</title><style>{_CSS}{_MORE_CSS}{extra_css}</style></head><body>{body}</body></html>')


def _answers_or_problem(game: dict) -> None:
    if len(class_games.distinct_answers(game.get("questions") or [])) < class_games.MIN_CARDS:
        raise class_games.GameProblem("This game has too few questions for cards.")


def loop_html(game: dict, class_name: str = "") -> str:
    """The teacher's page and the cards of a loop cards game. ``game``: `class_games.view(row, full=True)`.
    Raises GameProblem when the game has too few answers for a loop."""
    _answers_or_problem(game)
    cards = class_games.loop_cards(game["game_id"], game["questions"])
    title = game.get("title") or "Loop cards"
    rows = "".join(
        f'<tr><td class="n">{"★" if card["number"] == 1 else card["number"]}</td>'
        f'<td class="q">{escape(card["asks"])}</td><td class="a">{escape(card["answer"])}</td></tr>'
        for card in cards)
    sheet = (
        '<section class="page">'
        f'<div class="kicker">Loop cards · your page{" · " + escape(class_name) if class_name else ""}</div>'
        f'<h1>{escape(title)}</h1>'
        '<div class="how"><strong>How to play</strong><ol>'
        '<li>Cut the cards apart and hand out every one. With more students than cards, pairs share a card. With '
        'more cards than students, some students hold two.</li>'
        '<li>The student with the ★ card reads its question out.</li>'
        '<li>Whoever holds the answer says “I have …”, then reads their own question out.</li>'
        '<li>The loop is done when the answer is on the ★ card. Time it, then play again to beat the class’s time.</li>'
        '</ol></div>'
        '<div class="times"><span>Our time: ____________</span><span>Time to beat: ____________</span></div>'
        f'<table class="calls{" close" if len(cards) > 20 else ""}"><thead><tr><th>#</th><th>The question read out</th>'
        f'<th>The answer on the next card</th></tr></thead><tbody>{rows}</tbody></table>'
        '</section>')
    # The star first, then the rest mixed: a row of students cut from one page should not hold a run of the loop.
    printed = cards[1:]
    random.Random(f"print:{game['game_id']}").shuffle(printed)
    printed = cards[:1] + printed
    pages = []
    for first in range(0, len(printed), 8):
        cells = "".join(
            '<div class="lc">'
            f'<div class="top"><span class="label">I have</span>{"<span class=star>★</span>" if card["number"] == 1 else ""}</div>'
            f'<div class="have{" long" if len(card["have"]) > 16 else ""}">{escape(card["have"])}</div>'
            f'<div class="label">{"Who has the word that means" if card["word"] else "Who has the answer to"}</div>'
            f'<div class="asks{_size(card["asks"], 110, 190)}">{escape(card["asks"])}</div>'
            '</div>'
            for card in printed[first:first + 8])
        pages.append(f'<section class="page"><div class="loop">{cells}</div></section>')
    return _document(title, sheet + "".join(pages))


def room_html(game: dict, strips: int, class_name: str = "") -> str:
    """The teacher's key, the wall cards and ``strips`` recording strips of an around the room game.
    ``game``: `class_games.view(row, full=True)`. Raises GameProblem when the game has too few answers."""
    _answers_or_problem(game)
    loop = class_games.room_cards(game["game_id"], game["questions"])
    title = game.get("title") or "Around the room"
    strips = min(max(int(strips or 1), 1), class_games.MOST_STRIPS)
    path = " → ".join(card["letter"] for card in loop)
    rows = "".join(
        f'<tr><td class="l">{card["letter"]}</td><td class="q">{escape(card["asks"])}</td>'
        f'<td class="a">{escape(card["answer"])}</td><td class="l">{card["next"]}</td></tr>'
        for card in loop)
    key = (
        '<section class="page">'
        f'<div class="kicker">Around the room · your key{" · " + escape(class_name) if class_name else ""}</div>'
        f'<h1>{escape(title)}</h1>'
        '<div class="how"><strong>How to play</strong><ol>'
        '<li>Tape the cards around the room in any order. Give every student, or every pair, a recording strip.</li>'
        '<li>Start pairs at different cards. They write the card’s letter, answer its question, then find the card '
        'with that answer at the top.</li>'
        '<li>That card has their next question. They are done when they are back at the card they started on.</li>'
        '<li>An answer that is on no card is wrong, so they try again.</li>'
        '</ol></div>'
        f'<div class="path">The loop: {path} → {loop[0]["letter"]} '
        '<span>(a strip is right when its letters follow this order from wherever it starts)</span></div>'
        f'<table class="calls{" close" if len(loop) > 20 else ""}"><thead><tr><th>Card</th><th>Its question</th>'
        f'<th>Answer</th><th>Next</th></tr></thead><tbody>{rows}</tbody></table>'
        '</section>')
    walls = sorted(loop, key=lambda card: card["letter"])
    wall_pages = []
    for first in range(0, len(walls), 2):
        pair = "".join(
            '<div class="wc"><div class="box">'
            '<div class="top"><div><div class="label">The answer to another card</div>'
            f'<div class="have{" long" if len(card["have"]) > 14 else ""}">{escape(card["have"])}</div></div>'
            f'<div class="letter">{card["letter"]}</div></div>'
            f'<div class="q"><div class="label">{"Your next question · which word means this?" if card["word"] else "Your next question"}</div>'
            f'<div class="asks{_size(card["asks"], 90, 170)}">{escape(card["asks"])}</div></div>'
            '<div class="foot">Write this card’s letter and your answer on your strip. Then find the card with your '
            'answer at the top.</div>'
            '</div></div>'
            for card in walls[first:first + 2])
        wall_pages.append(f'<section class="page"><div class="pair">{pair}</div></section>')
    height = round(min(0.42, 3.75 / len(loop)), 3)
    lines = "".join(f'<tr><td class="c" style="height:{height}in"></td><td></td></tr>' for _ in loop)
    strip = (
        '<div class="st">'
        f'<div class="title">{escape(title)}</div>'
        '<div class="rule">Start at any card. Write its letter and your answer, then find the card with your answer '
        'at the top. Stop when you are back at your first card.</div>'
        f'<table><thead><tr><th>Card</th><th>My answer</th></tr></thead><tbody>{lines}</tbody></table>'
        '</div>')
    strip_pages = []
    for first in range(0, strips, 4):
        strip_pages.append(f'<section class="page"><div class="strips">{strip * min(4, strips - first)}</div></section>')
    return _document(title, key + "".join(wall_pages) + "".join(strip_pages))


# ---------------------------------------------------------------------------
# Four in a Row
# ---------------------------------------------------------------------------
_FOUR_CSS = """
.page { overflow-wrap: anywhere; }
.kicker { display: flex; justify-content: space-between; gap: 18px; }
.kicker strong { flex: none; }
h1 { margin: 4px 0 12px; }
.play { display: flex; align-items: center; gap: 28px; break-inside: avoid; margin: 0 0 13px; }
.board { flex: none; display: grid; grid-template-columns: repeat(4, 1fr); grid-template-rows: repeat(4, 1fr);
  width: 3.25in; height: 3.25in; border: 2px solid; }
.board span { border: 1px solid; padding: 3px 6px; font-size: 15px; font-weight: 700; }
.rules { font-size: 15px; }
.rules h2 { margin: 0 0 6px; font-size: 19px; }
.rules ol { padding-left: 20px; margin: 0; }
.rules li { margin-bottom: 9px; padding-left: 3px; }
.rules li::marker { font-weight: 700; }
.win { display: flex; align-items: center; gap: 12px; border-top: 1px solid; padding-top: 9px; }
.example { display: grid; grid-template-columns: repeat(4, 1fr); border: 1px solid; }
.example span { width: 15px; height: 15px; border: 0.5px solid; text-align: center; font: bold 11px/14px Arial; }
.how { font-size: 14px; }
/* The question headers repeat if unusually long prompts need another sheet. */
table.calls { table-layout: fixed; font-size: 14px; }
table.calls th { font-size: 11px; }
table.calls th:first-child { width: 36px; }
table.calls th.answer { width: 26%; text-align: right; }
table.calls td { padding: 5px 6px; }
table.calls td.a { text-align: right; }
table.calls.spaced { font-size: 16px; }
table.calls.spaced td { padding: 8px 6px; }
table.calls tbody tr:nth-last-child(-n+3) { break-before: avoid; }
"""


def _four_grid(rng: random.Random, count: int) -> tuple[int, ...]:
    """Give each prompt a square before repeating any. Pair each top square with one two rows down and
    one column over, so a repeated number never occurs twice on a winning line."""
    numbers = rng.sample(range(1, count + 1), count)
    cells = [0] * 16
    for i, top in enumerate(rng.sample(range(8), 8)):
        bottom = 8 + (top ^ 1)  # adjacent columns 0/1 or 2/3
        cells[top] = numbers[i]
        cells[bottom] = numbers[i + 8] if i + 8 < count else numbers[i]
    return tuple(cells)


def four_html(game: dict, cards: int, class_name: str = "") -> str:
    """One key for the teacher and one board per pair. Question numbers stay the same on every board."""
    questions = class_games.distinct_answers(game.get("questions") or [])
    if not class_games.MIN_CARDS <= len(questions) <= class_games.MOST_FOUR:
        raise class_games.GameProblem("Four in a Row needs 8 to 16 questions with different short answers.")
    title = game.get("title") or "Class game"
    cards = min(max(int(cards or 1), 1), class_games.MOST_CARDS)
    heading = f'<h1>{escape(title)}</h1>'
    key_rows, rows = [], []
    for i, question in enumerate(questions, start=1):
        lead = "<strong>Which word means this?</strong> " if question.get("kind") == "word" else ""
        row = f'<tr><td class="n">{i}</td><td>{lead}{escape(question["text"])}</td>'
        key_rows.append(f'{row}<td class="a">{escape(question["answer"])}</td></tr>')
        rows.append(f"{row}</tr>")
    spacious = len(rows) <= 11 and sum(len(q["text"]) for q in questions) < 900
    table = f'<table class="calls{" spaced" if spacious else ""}"><thead><tr><th>#</th>'
    key = (
        '<section class="page"><div class="kicker"><strong>Four in a Row · Teacher key</strong>'
        f'<span>{escape(class_name)}</span></div>{heading}'
        '<div class="how"><strong>How to play</strong><ol>'
        '<li>Give each pair a board and scratch paper. One partner plays X and the other plays O.</li>'
        '<li>Players take turns choosing one empty square. Both solve its numbered question independently. '
        'Use the key to settle disagreements. Question numbers match on every board.</li>'
        '<li>Only the player taking the turn may mark that square, and only for a correct answer. '
        'Four marks in a straight line win. A full board with no winner is a tie.</li>'
        '</ol></div>'
        f'{table}<th>Question</th><th class="answer">Answer</th></tr></thead>'
        f'<tbody>{"".join(key_rows)}</tbody></table></section>')
    pages = [key]
    example = "".join(f"<span>{mark}</span>" for mark in ("X..O" ".X.." "O.X." "..OX").replace(".", " "))
    rng = random.Random(f"four:{game['game_id']}")
    seen = set()
    for number in range(1, cards + 1):
        grid = _four_grid(rng, len(questions))
        while grid in seen:  # At least 8! arrangements for a maximum of 60 boards.
            grid = _four_grid(rng, len(questions))
        seen.add(grid)
        cells = "".join(f"<span>{n}</span>" for n in grid)
        pages.append(
            '<section class="page"><div class="kicker"><strong>Four in a Row</strong>'
            f'<span>Board {number}</span></div>{heading}'
            f'<div class="play"><div class="board">{cells}</div>'
            '<div class="rules"><h2>Choose X or O. Take turns.</h2><ol>'
            '<li>Pick one empty square. Find its question by number.</li>'
            '<li>Work it out separately, then compare answers. Ask your teacher if you disagree.</li>'
            '<li>If you got it right on your turn, mark just the square you chose. '
            'If you missed it, leave the square empty.</li></ol>'
            f'<div class="win"><div class="example">{example}</div>'
            '<div><strong>Win with four</strong> across, down or diagonally. '
            'A full board with no line is a tie.</div></div></div></div>'
            f'{table}<th>Board {number} · Questions</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></section>')
    return _document(title, "".join(pages), _FOUR_CSS)
