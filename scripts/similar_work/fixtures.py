"""Made-up teacher sheets for measuring "make something like this" (the similar-work bench).

Each sheet is written here as a spec: its sections, its questions and what each one looks like. The builder
prints it the way a teacher's own sheet looks (plain fonts, boxes, clip art from Lulia's picture library and
drawings from its renderer), then turns it into the files a teacher really uploads: a PDF, a scanned PDF, a
phone photo, a screenshot or a Word file. Beside the files it writes ``truth.json``: what is on each sheet,
question by question, which the bench compares a reading and a made sheet with.

Nothing here is a real teacher's or a publisher's work: every word is written for this bench.

    PYTHONPATH=/app python scripts/similar_work/fixtures.py --out /scratch/fixtures      # inside the api container
"""
from __future__ import annotations

import argparse
import html
import io
import json
import math
import os
import random
from typing import Any

# The kinds a question can be, as a student meets it. A reading and a made sheet are both put in these terms.
KINDS = ("choice", "fill", "short", "open", "match", "draw", "label")
FEATURES = ("word_bank", "passage", "worked_example", "vocabulary_box", "score_box", "recording_sheet",
            "cer_frame", "graphic_organizer", "self_check")


def _q(q: str, k: str = "short", v: dict | None = None, *, opts: list | None = None, wp: bool = False,
       vt: str | None = None, lines: int = 1, art: str = "") -> dict:
    return {"q": q, "k": k, "v": v, "opts": opts or [], "wp": wp, "vt": vt, "lines": lines, "art": art}


def _clock(t: str, **extra) -> dict:
    return {"type": "clock", "time": t, **extra}


FIXTURES: list[dict] = [
    {
        "id": "k_ela_beginning_sounds", "grade": "K", "subject": "English Language Arts", "template": "worksheet",
        "topic": "beginning sounds", "formats": ["photo"], "style": "kids",
        "title": "Beginning Sounds", "features": [],
        "sections": [{"dir": "Say the name of each picture. Circle the letter it starts with.", "layout": "grid2", "items": [
            _q("", "choice", {"type": "pictures", "items": [w]}, opts=opts, vt="pictures")
            for w, opts in (("cat", ["c", "m", "s"]), ("sun", ["t", "s", "b"]), ("pig", ["p", "d", "f"]),
                            ("dog", ["g", "d", "h"]), ("fish", ["f", "l", "r"]), ("hat", ["n", "w", "h"]),
                            ("bed", ["b", "k", "m"]), ("moon", ["s", "m", "p"]))]}],
    },
    {
        "id": "g1_math_ten_frames", "grade": "1", "subject": "Mathematics", "template": "worksheet",
        "topic": "counting to 10 and making 10", "formats": ["scan"], "style": "kids",
        "title": "Ten Frames", "features": [],
        "sections": [
            {"title": "Part 1", "dir": "How many dots? Write the number.", "layout": "grid2", "items": [
                _q("", "short", {"type": "ten_frame", "value": n}) for n in (7, 4, 9, 6, 3, 8)]},
            {"title": "Part 2", "dir": "How many more make 10? Fill in the number bond.", "layout": "grid2", "items": [
                _q("", "fill", {"type": "number_bond", "whole": 10, "part1": n, "part2": "?"}) for n in (6, 2, 5, 8)]},
        ],
    },
    {
        "id": "g2_math_clocks", "grade": "2", "subject": "Mathematics", "template": "worksheet",
        "topic": "telling time to five minutes", "formats": ["screenshot"], "style": "plain",
        "title": "What Time Is It?", "features": [],
        "sections": [
            {"dir": "Write the time shown on each clock.", "layout": "grid3", "items": [
                _q("", "short", _clock(t, minute_labels=True, answer_box=True)) for t in ("3:15", "7:40", "11:05", "6:50", "1:25", "9:35")]},
            {"dir": "Draw the hands to show the time.", "layout": "grid2", "items": [
                _q(f"Show {t}.", "draw", _clock(t, hands="none")) for t in ("4:20", "10:55")]},
        ],
    },
    {
        "id": "g3_math_arrays", "grade": "3", "subject": "Mathematics", "template": "worksheet",
        "topic": "multiplication with arrays", "formats": ["pdf"], "style": "plain",
        "title": "Multiplication with Arrays", "features": [],
        "sections": [
            {"title": "A. Arrays", "dir": "Write a multiplication sentence for each array.", "layout": "grid2", "items": [
                _q("", "short", {"type": "array", "rows": r, "cols": c}) for r, c in ((3, 4), (2, 6), (5, 3), (4, 4))]},
            {"title": "B. Facts", "dir": "Solve.", "layout": "grid4", "items": [
                _q(s, "short") for s in ("6 × 3 = ____", "4 × 7 = ____", "8 × 2 = ____", "9 × 5 = ____")]},
            {"title": "C. Word Problems", "dir": "Draw an array to help you. Show your work.", "items": [
                _q("Ms. Rivera puts 4 rows of desks in her room. Each row has 6 desks. How many desks are there?", "short", wp=True, lines=3),
                _q("A garden has 3 rows of tomato plants with 8 plants in each row. How many tomato plants are in the garden?", "short", wp=True, lines=3)]},
        ],
    },
    {
        "id": "g4_math_place_value", "grade": "4", "subject": "Mathematics", "template": "worksheet",
        "topic": "comparing and rounding multi-digit whole numbers", "formats": ["docx"], "style": "plain",
        "title": "Place Value Practice", "features": [],
        "sections": [
            {"title": "Compare", "dir": "Write <, >, or = in the circle.", "layout": "grid2", "items": [
                _q(s, "fill") for s in ("4,582 ◯ 4,528", "70,301 ◯ 70,310", "9,999 ◯ 10,000", "36,450 ◯ 36,405", "812,000 ◯ 812,000", "55,019 ◯ 55,091")]},
            {"title": "Round", "dir": "Round each number. Fill in the table.",
             "table": {"headers": ["Number", "Nearest ten", "Nearest hundred", "Nearest thousand"],
                       "rows": [["3,476", "", "", ""], ["12,851", "", "", ""], ["7,095", "", "", ""], ["48,632", "", "", ""]]},
             "items": [_q(f"Round {n} to the nearest ten, hundred and thousand.", "fill", vt="data_table")
                       for n in ("3,476", "12,851", "7,095", "48,632")]},
            {"title": "Think", "dir": "", "items": [
                _q("Jada says 6,950 rounded to the nearest thousand is 6,000. Is she right? Explain.", "open", lines=3)]},
        ],
    },
    {
        "id": "g5_math_fractions_quiz", "grade": "5", "subject": "Mathematics", "template": "quiz_test",
        "topic": "adding and subtracting fractions with unlike denominators", "formats": ["pdf"], "style": "quiz",
        "title": "Quiz: Adding and Subtracting Fractions", "features": ["score_box"],
        "sections": [
            {"dir": "Circle the best answer.", "items": [
                _q("1/2 + 1/3 = ?", "choice", opts=["2/5", "5/6", "2/6", "1/6"]),
                _q("Which fraction is equal to 3/4?", "choice", {"type": "fraction_bar", "bars": [
                    {"numerator": 3, "denominator": 4, "label": "3/4"}, {"numerator": 6, "denominator": 8, "label": "?"}]},
                   opts=["6/8", "3/8", "4/6", "9/16"]),
                _q("5/6 − 1/4 = ?", "choice", opts=["4/2", "7/12", "1/2", "4/24"]),
                _q("2/3 + 1/6 = ?", "choice", opts=["3/9", "5/6", "1/2", "3/6"]),
                _q("What common denominator could you use to add 3/5 and 1/2?", "choice", opts=["7", "5", "10", "2"]),
                _q("7/8 − 1/2 = ?", "choice", opts=["6/6", "3/8", "1/4", "5/8"])]},
            {"dir": "Show your work.", "items": [
                _q("3/4 + 2/3 = ____", "short", lines=2), _q("1 1/2 − 3/4 = ____", "short", lines=2),
                _q("Lena ran 3/4 of a mile on Monday and 1/3 of a mile on Tuesday. How far did she run in all?", "short",
                   {"type": "bar_model", "parts": [{"label": "3/4", "size": 9}, {"label": "1/3", "size": 4}], "total": "?"}, wp=True, lines=2),
                _q("Explain how you found a common denominator for question 7.", "open", lines=3)]},
        ],
    },
    {
        "id": "g6_math_ratios_exit", "grade": "6", "subject": "Mathematics", "template": "exit_ticket",
        "topic": "ratio tables and unit rate", "formats": ["photo"], "style": "plain",
        "title": "Exit Ticket: Ratios", "features": [],
        "sections": [{"dir": "", "items": [
            _q("Complete the ratio table.", "fill", {"type": "data_table", "headers": ["Cups of flour", "Cookies"],
                                                     "rows": [["2", "24"], ["4", ""], ["", "72"], ["10", ""]]}),
            _q("A 12-pack of juice costs $9. What is the price for one juice box?", "short", wp=True, lines=2),
            _q("Is 3:4 the same ratio as 6:8? How do you know?", "open", lines=2)]}],
    },
    {
        "id": "g7_math_equations_cards", "grade": "7", "subject": "Mathematics", "template": "task_cards",
        "topic": "solving two-step equations", "formats": ["pdf"], "style": "cards",
        "title": "Two-Step Equations Task Cards", "features": ["recording_sheet"],
        "sections": [{"dir": "Solve each equation. Record your answer on your recording sheet.", "layout": "cards", "items": [
            _q(s, "short") for s in ("2x + 5 = 17", "3y − 4 = 11", "x/4 + 2 = 9", "5n + 3 = −12",
                                     "−2a + 7 = 1", "(m/3) − 5 = 1")] + [
            _q("Tickets to a fair cost $8 each plus a $5 parking fee. Ana spent $37. How many tickets did she buy?", "short", wp=True),
            _q("A plumber charges $45 plus $30 an hour. The bill was $165. How many hours did the plumber work?", "short", wp=True)]}],
    },
    {
        "id": "g3_ela_reading", "grade": "3", "subject": "English Language Arts", "template": "worksheet",
        "topic": "reading comprehension: character and sequence", "formats": ["docx"], "style": "plain",
        "title": "The Lost Kite", "features": ["passage", "word_bank"],
        "passage": {"title": "The Lost Kite", "text": (
            "Mateo got a red kite for his birthday. It had a long tail made of ribbons. On Saturday he took it to the hill behind his school.\n\n"
            "The wind was strong. Mateo ran down the hill, and the kite jumped into the sky. It climbed higher and higher until it looked as small as a leaf.\n\n"
            "Then the string slipped out of his hand. The kite floated over the fence and landed in Mrs. Park's apple tree. Mateo's eyes filled with tears.\n\n"
            "Mrs. Park came outside with a tall ladder. \"Hold this steady,\" she said. Together they climbed and untangled the ribbons from the branches.\n\n"
            "Mateo thanked her and gave her the first apple he could reach. Next time, he decided, he would tie the string around his wrist.")},
        "sections": [
            {"title": "Word Bank", "bank": ["untangled", "steady", "floated", "climbed"], "dir": "Use the word bank to finish each sentence.", "items": [
                _q("The kite ________ over the fence.", "fill"), _q("Mrs. Park asked Mateo to hold the ladder ________.", "fill"),
                _q("They ________ the ribbons from the branches.", "fill")]},
            {"title": "Questions", "dir": "Answer the questions about the story.", "items": [
                _q("What happened right after the string slipped out of Mateo's hand?", "choice",
                   opts=["He ran down the hill.", "The kite landed in a tree.", "He got a new kite.", "Mrs. Park brought apples."]),
                _q("How did Mateo feel when the kite was stuck? Which words tell you?", "open", lines=3),
                _q("Why did Mateo give Mrs. Park an apple?", "short", lines=2),
                _q("What will Mateo do differently next time?", "short", lines=2)]},
        ],
    },
    {
        "id": "g5_sci_food_web", "grade": "5", "subject": "Science", "template": "worksheet",
        "topic": "food chains and food webs", "formats": ["pdf"], "style": "plain",
        "title": "Food Chains and Food Webs", "features": [],
        "sections": [
            {"title": "Part A", "dir": "Use the food web to answer the questions.", "items": [
                _q("Which living thing is a producer?", "choice",
                   {"type": "flow_chart", "nodes": ["Grass", "Rabbit", "Mouse", "Snake", "Hawk"],
                    "edges": [[0, 1], [0, 2], [2, 3], [1, 4], [3, 4]]}, opts=["Hawk", "Grass", "Mouse", "Snake"]),
                _q("Name one animal that eats the mouse.", "short"),
                _q("What would happen to the hawks if all the rabbits disappeared?", "open", lines=3),
                _q("Write one food chain from the web that has four living things.", "short", lines=2)]},
            {"title": "Part B", "dir": "Match each word to its meaning.",
             "match": {"left": ["producer", "consumer", "decomposer", "herbivore", "predator"],
                       "right": ["breaks down dead plants and animals", "an animal that hunts other animals",
                                 "makes its own food from sunlight", "eats only plants", "gets energy by eating other living things"]}},
        ],
    },
    {
        "id": "g8_sci_density_lab", "grade": "8", "subject": "Science", "template": "worksheet",
        "topic": "calculating density", "formats": ["scan"], "style": "plain",
        "title": "Density Lab", "features": ["cer_frame"],
        "sections": [
            {"title": "Data", "dir": "Find the density of each object. Density = mass ÷ volume. Round to the nearest tenth.",
             "table": {"headers": ["Object", "Mass (g)", "Volume (cm³)", "Density (g/cm³)"],
                       "rows": [["Wood block", "45", "60", ""], ["Steel bolt", "79", "10", ""], ["Rubber ball", "30", "25", ""], ["Clay", "52", "30", ""]]},
             "items": [_q(f"Density of the {o}", "short", vt="data_table") for o in ("wood block", "steel bolt", "rubber ball", "clay")]},
            {"title": "Graph", "dir": "", "items": [
                _q("Plot mass against volume for the four objects on the grid.", "draw",
                   {"type": "coordinate_grid", "x_min": 0, "x_max": 70, "y_min": 0, "y_max": 80}),
                _q("Which objects will float in water (density 1.0 g/cm³)?", "short", lines=2)]},
            {"title": "Conclusion", "dir": "", "items": [
                _q("Claim: Does a bigger object always have a greater density? Use evidence from your table and explain your reasoning.", "open", lines=5)]},
        ],
    },
    {
        "id": "g4_ss_timeline", "grade": "4", "subject": "Social Studies", "template": "worksheet",
        "topic": "events of the American Revolution in order", "formats": ["docx"], "style": "plain",
        "title": "Road to Independence Timeline", "features": [],
        "sections": [
            {"title": "Timeline", "dir": "Fill in the missing events on the timeline.", "items": [
                _q("Fill in the two empty boxes.", "fill", {"type": "timeline", "events": [
                    {"date": "1765", "label": "Stamp Act"}, {"date": "1770", "label": "Boston Massacre"},
                    {"date": "1773", "label": "Boston Tea Party"}, {"date": "1775", "label": "Lexington and Concord"},
                    {"date": "1776", "label": "Declaration of Independence"}], "blanks": [2, 4]})]},
            {"title": "Questions", "dir": "Use the timeline to answer.", "items": [
                _q("Which event happened first?", "choice", opts=["Boston Tea Party", "Stamp Act", "Boston Massacre"]),
                _q("How many years after the Stamp Act was the Declaration of Independence signed?", "short"),
                _q("Why were the colonists angry about the Stamp Act?", "open", lines=3),
                _q("True or false: The Boston Massacre happened after the Boston Tea Party.", "choice", opts=["True", "False"])]},
        ],
    },
    {
        "id": "g10_ela_roots_matching", "grade": "10", "subject": "English Language Arts", "template": "worksheet",
        "topic": "Greek and Latin roots", "formats": ["pdf"], "style": "academic",
        "title": "Greek and Latin Roots: bene, mal, chron", "features": ["vocabulary_box"],
        "vocab": [("bene", "good, well"), ("mal", "bad, badly"), ("chron", "time")],
        "sections": [
            {"title": "I. Matching", "dir": "Write the letter of the correct definition next to each word.",
             "match": {"left": ["benevolent", "malfunction", "chronological", "benefactor", "malicious", "chronic"],
                       "right": ["arranged in order of time", "intending to harm", "a person who gives help or money",
                                 "kind and generous", "to fail to work properly", "lasting a long time"]}},
            {"title": "II. Sentences", "dir": "Use each word in a sentence that shows its meaning.", "items": [
                _q(w, "open", lines=2) for w in ("benign", "malnourished", "synchronize")]},
        ],
    },
]


# ---------------------------------------------------------------------------
# What is on each sheet, question by question
# ---------------------------------------------------------------------------
def truth_of(spec: dict) -> dict:
    items: list[dict] = []
    for section in spec["sections"]:
        for item in section.get("items") or []:
            visual = item["vt"] or ((item["v"] or {}).get("type")) or "none"
            items.append({"kind": item["k"], "visual": visual, "word_problem": bool(item["wp"]), "text": item["q"]})
        if section.get("match"):
            for word in section["match"]["left"]:
                items.append({"kind": "match", "visual": "none", "word_problem": False, "text": word})
    features = list(spec.get("features") or [])
    return {"id": spec["id"], "grade": spec["grade"], "subject": spec["subject"], "template": spec["template"],
            "topic": spec["topic"], "title": spec["title"], "count": len(items), "items": items,
            "features": features, "sections": len(spec["sections"]), "formats": spec["formats"],
            "passage_words": len(spec["passage"]["text"].split()) if spec.get("passage") else 0}


# ---------------------------------------------------------------------------
# Printing a sheet as a teacher's own
# ---------------------------------------------------------------------------
_STYLES = {
    "plain": "font-family: Arial, 'DejaVu Sans', sans-serif; font-size: 14px;",
    "kids": "font-family: 'Comic Sans MS', 'Comic Neue', 'DejaVu Sans', sans-serif; font-size: 17px;",
    "quiz": "font-family: 'Times New Roman', 'DejaVu Serif', serif; font-size: 14px;",
    "cards": "font-family: Verdana, 'DejaVu Sans', sans-serif; font-size: 14px;",
    "academic": "font-family: Georgia, 'DejaVu Serif', serif; font-size: 13.5px;",
}

_CSS = """
@page { size: letter; margin: 0.6in; }
body { margin: 0; color: #111; }
.head { display: flex; justify-content: space-between; border-bottom: 2px solid #111; padding-bottom: 4px; margin-bottom: 10px; font-size: 13px; }
h1 { text-align: center; font-size: 22px; margin: 6px 0 10px; }
h2 { font-size: 15px; margin: 14px 0 4px; border-bottom: 1px solid #999; }
.dir { font-weight: bold; margin: 4px 0 8px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 22px; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px 16px; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px 16px; }
.cards { display: grid; grid-template-columns: 1fr 1fr; gap: 0; }
.card { border: 2px dashed #555; padding: 14px; min-height: 1.6in; position: relative; }
.card .num { position: absolute; top: 6px; right: 10px; font-weight: bold; border: 1px solid #111; border-radius: 50%; width: 24px; height: 24px; text-align: center; line-height: 24px; }
.item { break-inside: avoid; margin-bottom: 10px; }
.item .n { font-weight: bold; margin-right: 6px; }
.opts { margin: 4px 0 0 22px; }
.opts span { display: inline-block; margin-right: 22px; }
.line { border-bottom: 1px solid #333; height: 22px; }
.bank { border: 2px solid #111; padding: 6px 10px; margin: 6px 0 10px; text-align: center; letter-spacing: .5px; }
.bank span { margin: 0 14px; font-weight: bold; }
.passage { border: 1px solid #777; padding: 8px 14px; margin-bottom: 12px; line-height: 1.5; }
.passage p { margin: 6px 0; text-indent: 18px; }
table.t { border-collapse: collapse; margin: 6px 0 10px; }
table.t td, table.t th { border: 1px solid #111; padding: 6px 14px; min-width: 70px; height: 22px; text-align: center; }
.match { display: grid; grid-template-columns: 1fr 1.6fr; gap: 4px 30px; }
.score { float: right; border: 2px solid #111; padding: 6px 12px; font-weight: bold; }
.vocab { border: 1px solid #111; padding: 6px 12px; margin-bottom: 10px; }
.rec { break-before: page; }
.rec table { width: 100%; border-collapse: collapse; }
.rec td { border: 1px solid #111; height: 70px; vertical-align: top; padding: 4px; width: 50%; }
.visual { margin: 4px 0; }
.choices-letters { margin-left: 22px; font-size: 22px; letter-spacing: 18px; }
"""


def _visual_html(visual: dict | None) -> str:
    if not visual:
        return ""
    from src.lms_agents.tools.visual_renderer import render_visual
    return f'<div class="visual">{render_visual(dict(visual))}</div>'


def _item_html(number: int, item: dict, letters: bool = False) -> str:
    out = [f'<div class="item"><span class="n">{number}.</span>{html.escape(item["q"])}']
    out.append(_visual_html(item["v"]))
    if item["opts"]:
        if letters and all(len(o) <= 2 for o in item["opts"]):
            out.append('<div class="choices-letters">' + "  ".join(html.escape(o) for o in item["opts"]) + "</div>")
        else:
            out.append('<div class="opts">' + "".join(f"<span>{chr(97 + i)}) {html.escape(o)}</span>"
                                                       for i, o in enumerate(item["opts"])) + "</div>")
    elif item["k"] in ("short", "open") and not (item["v"] or {}).get("answer_box"):
        out.append("".join('<div class="line"></div>' for _ in range(max(1, item["lines"]))))
    out.append("</div>")
    return "".join(out)


def sheet_html(spec: dict) -> str:
    style = _STYLES.get(spec.get("style") or "plain", _STYLES["plain"])
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><style>{_CSS} body {{ {style} }}</style></head><body>"]
    parts.append('<div class="head"><span>Name: ______________________</span><span>Date: __________</span></div>')
    if "score_box" in (spec.get("features") or []):
        count = truth_of(spec)["count"]
        parts.append(f'<div class="score">Score: ____ / {count}</div>')
    parts.append(f"<h1>{html.escape(spec['title'])}</h1>")
    if spec.get("vocab"):
        parts.append('<div class="vocab"><b>Roots:</b> ' + "; ".join(f"<b>{html.escape(r)}</b> = {html.escape(m)}"
                                                                     for r, m in spec["vocab"]) + "</div>")
    if spec.get("passage"):
        paragraphs = "".join(f"<p>{html.escape(p)}</p>" for p in spec["passage"]["text"].split("\n\n"))
        parts.append(f'<div class="passage"><b>{html.escape(spec["passage"]["title"])}</b>{paragraphs}</div>')
    number = 0
    cards: list[str] = []
    for section in spec["sections"]:
        if section.get("title"):
            parts.append(f"<h2>{html.escape(section['title'])}</h2>")
        if section.get("bank"):
            parts.append('<div class="bank">' + "".join(f"<span>{html.escape(w)}</span>" for w in section["bank"]) + "</div>")
        if section.get("dir"):
            parts.append(f'<div class="dir">{html.escape(section["dir"])}</div>')
        if section.get("table"):
            t = section["table"]
            parts.append('<table class="t"><tr>' + "".join(f"<th>{html.escape(h)}</th>" for h in t["headers"]) + "</tr>"
                         + "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>" for row in t["rows"])
                         + "</table>")
            number += len(section.get("items") or [])
            continue
        if section.get("match"):
            m = section["match"]
            rows = []
            for i in range(max(len(m["left"]), len(m["right"]))):
                left = f"____ {number + i + 1}. {html.escape(m['left'][i])}" if i < len(m["left"]) else ""
                right = f"{chr(65 + i)}. {html.escape(m['right'][i])}" if i < len(m["right"]) else ""
                rows.append(f"<div>{left}</div><div>{right}</div>")
            parts.append('<div class="match">' + "".join(rows) + "</div>")
            number += len(m["left"])
            continue
        layout = section.get("layout") or "list"
        if layout == "cards":
            for item in section["items"]:
                number += 1
                cards.append(f'<div class="card"><span class="num">{number}</span>{_item_html(number, item)[:-6]}</div></div>')
            parts.append('<div class="cards">' + "".join(cards) + "</div>")
            continue
        parts.append(f'<div class="{layout if layout != "list" else ""}">')
        for item in section["items"]:
            number += 1
            parts.append(_item_html(number, item, letters=spec["grade"] in ("K", "1")))
        parts.append("</div>")
    if cards:
        parts.append('<div class="rec"><h1>Recording Sheet</h1><table>' + "".join(
            "<tr>" + "".join(f"<td><b>{i + j + 1}.</b></td>" for j in range(2)) + "</tr>"
            for i in range(0, len(cards), 2)) + "</table></div>")
    parts.append("</body></html>")
    return "".join(parts)


def html_to_pdf(doc: str) -> bytes:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            page = browser.new_page()
            page.set_content(doc, wait_until="load")
            return page.pdf(format="Letter", print_background=True,
                            margin={"top": "0.6in", "bottom": "0.6in", "left": "0.6in", "right": "0.6in"})
        finally:
            browser.close()


def pdf_pages(pdf: bytes, dpi: int = 150) -> list:
    """Each page as a PIL image."""
    import fitz
    from PIL import Image
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        return [Image.open(io.BytesIO(page.get_pixmap(dpi=dpi).tobytes("png"))).convert("RGB") for page in doc]
    finally:
        doc.close()


def scanned(pdf: bytes, seed: int) -> bytes:
    """The PDF as a copier gives it back: grey pictures of the pages, a little crooked and speckled, no text layer."""
    from PIL import Image, ImageFilter
    rng = random.Random(seed)
    pages = []
    for page in pdf_pages(pdf, dpi=150):
        grey = page.convert("L").rotate(rng.uniform(-1.6, 1.6), expand=False, fillcolor=255, resample=Image.BICUBIC)
        noise = Image.effect_noise(grey.size, 14).convert("L")
        grey = Image.blend(grey, noise, 0.06).filter(ImageFilter.GaussianBlur(0.5))
        pages.append(grey.point(lambda v: 0 if v < 110 else 255 if v > 200 else v).convert("RGB"))
    out = io.BytesIO()
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=150)
    return out.getvalue()


def _coeffs(src: list, dst: list) -> list:
    import numpy as np
    rows = []
    for (x, y), (u, v) in zip(dst, src):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    a = np.array(rows, dtype=float)
    b = np.array(src, dtype=float).reshape(8)
    return list(np.linalg.solve(a, b))


def photo(pdf: bytes, seed: int) -> bytes:
    """The first page as a phone photo: on a desk, at a slant, with a shadow across it."""
    from PIL import Image, ImageDraw, ImageFilter
    rng = random.Random(seed)
    page = pdf_pages(pdf, dpi=130)[0]
    w, h = page.size
    canvas_w, canvas_h = int(w * 1.18), int(h * 1.12)
    desk = Image.new("RGB", (canvas_w, canvas_h), (118, 96, 74))
    jitter = lambda a: rng.uniform(-a, a)  # noqa: E731
    corners = [(80 + jitter(30), 60 + jitter(20)), (canvas_w - 70 + jitter(30), 90 + jitter(20)),
               (canvas_w - 110 + jitter(30), canvas_h - 50 + jitter(20)), (60 + jitter(30), canvas_h - 80 + jitter(20))]
    coeffs = _coeffs([(0, 0), (w, 0), (w, h), (0, h)], corners)
    warped = page.transform((canvas_w, canvas_h), Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=(0, 0, 0))
    mask = Image.new("L", (canvas_w, canvas_h), 0)
    ImageDraw.Draw(mask).polygon(corners, fill=255)
    desk.paste(warped, (0, 0), mask)
    shade = Image.new("L", (canvas_w, canvas_h), 0)
    draw = ImageDraw.Draw(shade)
    for i in range(canvas_w):
        draw.line([(i, 0), (i, canvas_h)], fill=int(70 * max(0.0, 1 - i / (canvas_w * 0.55))))
    desk = Image.composite(Image.new("RGB", desk.size, (20, 20, 30)), desk, shade.point(lambda v: int(v * 0.8)))
    desk = desk.filter(ImageFilter.GaussianBlur(0.8)).rotate(rng.uniform(-3, 3), expand=True, fillcolor=(118, 96, 74))
    out = io.BytesIO()
    desk.save(out, "JPEG", quality=72)
    return out.getvalue()


def screenshot(pdf: bytes) -> bytes:
    """The top of the first page as a teacher's screenshot of it."""
    page = pdf_pages(pdf, dpi=110)[0]
    w, h = page.size
    out = io.BytesIO()
    page.crop((int(w * 0.04), int(h * 0.03), int(w * 0.96), int(h * 0.80))).save(out, "PNG")
    return out.getvalue()


def docx(spec: dict) -> bytes:
    """The sheet as a teacher's own Word file: headings, a table where the sheet has one, drawings as pictures."""
    from docx import Document
    from docx.shared import Inches, Pt
    from src.lms_agents.tools import visual_images

    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(12)
    document.add_paragraph("Name: ______________________    Date: __________")
    document.add_heading(spec["title"], level=1)
    if spec.get("passage"):
        document.add_heading(spec["passage"]["title"], level=2)
        for paragraph in spec["passage"]["text"].split("\n\n"):
            document.add_paragraph(paragraph)
    visuals = [item["v"] for section in spec["sections"] for item in section.get("items") or [] if item["v"]]
    pictures = visual_images.draw([_visual_html(v) for v in visuals]) if visuals else []
    drawn = {id(v): p for v, p in zip(visuals, pictures)}
    number = 0
    for section in spec["sections"]:
        if section.get("title"):
            document.add_heading(section["title"], level=2)
        if section.get("bank"):
            document.add_paragraph("Word Bank:   " + "     ".join(section["bank"])).runs[0].bold = True
        if section.get("dir"):
            document.add_paragraph(section["dir"]).runs[0].bold = True
        if section.get("table"):
            t = section["table"]
            table = document.add_table(rows=1 + len(t["rows"]), cols=len(t["headers"]))
            table.style = "Table Grid"
            for c, head in enumerate(t["headers"]):
                table.cell(0, c).text = head
            for r, row in enumerate(t["rows"], start=1):
                for c, cell in enumerate(row):
                    table.cell(r, c).text = cell
            number += len(section.get("items") or [])
            continue
        if section.get("match"):
            m = section["match"]
            table = document.add_table(rows=max(len(m["left"]), len(m["right"])), cols=2)
            for i in range(len(table.rows)):
                if i < len(m["left"]):
                    table.cell(i, 0).text = f"____ {number + i + 1}. {m['left'][i]}"
                if i < len(m["right"]):
                    table.cell(i, 1).text = f"{chr(65 + i)}. {m['right'][i]}"
            number += len(m["left"])
            continue
        for item in section["items"]:
            number += 1
            document.add_paragraph(f"{number}. {item['q']}")
            picture = drawn.get(id(item["v"])) if item["v"] else None
            if picture is not None:
                document.add_picture(io.BytesIO(picture.png), width=Inches(min(5.5, max(1.2, picture.width_in))))
            for i, option in enumerate(item["opts"]):
                document.add_paragraph(f"     {chr(97 + i)}) {option}")
            if item["k"] in ("short", "open") and not item["opts"]:
                for _ in range(max(1, item["lines"])):
                    document.add_paragraph("_" * 70)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def build(out_dir: str, only: list[str] | None = None) -> list[dict]:
    """Writes each sheet's files and ``truth.json`` into ``out_dir``."""
    os.makedirs(out_dir, exist_ok=True)
    truths = []
    for number, spec in enumerate(FIXTURES):
        if only and spec["id"] not in only:
            continue
        truth = truth_of(spec)
        doc = sheet_html(spec)
        pdf = html_to_pdf(doc)
        files = []
        for fmt in spec["formats"]:
            if fmt == "pdf":
                name, data = f"{spec['id']}.pdf", pdf
            elif fmt == "scan":
                name, data = f"{spec['id']}_scan.pdf", scanned(pdf, number)
            elif fmt == "photo":
                name, data = f"{spec['id']}_photo.jpg", photo(pdf, number)
            elif fmt == "screenshot":
                name, data = f"{spec['id']}_screenshot.png", screenshot(pdf)
            elif fmt == "docx":
                name, data = f"{spec['id']}.docx", docx(spec)
            else:
                continue
            with open(os.path.join(out_dir, name), "wb") as fh:
                fh.write(data)
            files.append(name)
        with open(os.path.join(out_dir, f"{spec['id']}__as_printed.pdf"), "wb") as fh:
            fh.write(pdf)               # the clean page, for a person to look at
        truth["files"] = files
        truths.append(truth)
        print(f"{spec['id']}: {truth['count']} questions -> {', '.join(files)}")
    with open(os.path.join(out_dir, "truth.json"), "w", encoding="utf-8") as fh:
        json.dump(truths, fh, indent=1, ensure_ascii=False)
    return truths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    build(args.out, args.only)
