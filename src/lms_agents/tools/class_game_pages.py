"""A paper game on paper (Phase 152): bingo cards and the sheet the teacher calls from. No model.

One HTML document, printed by the shared PDF path. The calling sheet comes first (the questions in a mixed order,
each with its answer and a box to tick when it is called), then the cards, two to a Letter page with a line to cut
on. Every card is a different arrangement of the game's answers, and the same card every time it is printed
(`class_games.bingo_card`). Black on white, so it survives a copier; nothing here names a student.

Everything printed is plain text put through ``escape``: a question's stored words are never trusted as markup.
"""
from __future__ import annotations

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
