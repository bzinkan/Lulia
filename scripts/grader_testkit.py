"""Make the handwriting test for the grader (Phase 53).

    python scripts/grader_testkit.py --out /tmp/grader_kit [--simulate]

Writes:
    1_print_these_sheets.pdf   ten one-page 5th and 6th grade sheets with scan codes
    2_what_to_write.pdf        what to write on each: right answers, common wrong
                               answers, equal forms and blanks, on purpose
    truth.json                 the answers, read by scripts/grader_bakeoff.py
    filled_simulated.pdf       with --simulate: the sheets filled in with a handwriting
                               font, to check the test itself. It proves nothing about
                               real handwriting.

A person fills in the sheets from the list, scans them to one PDF in any order and
runs the bake-off on it. No student data is involved. Nothing is written to the
database: the codes on these sheets exist only in truth.json.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes  # noqa: E402
from src.lms_agents.tools.sheet_codes import new_code, stamp_pdf  # noqa: E402

# (question, key, what the "student" writes, credit it should get)
SHEETS = [
    ("Simplifying fractions", "5", "Math", [
        ("Write 6/8 in simplest form.", "3/4", "3/4", 1),
        ("Write 4/10 in simplest form.", "2/5", "4/10", 0),
        ("Write 9/12 in simplest form.", "3/4", "3/4", 1),
        ("Write 10/15 in simplest form.", "2/3", "5/7", 0),
        ("Write 12/16 in simplest form.", "3/4", "6/8", 0),
        ("Write 5/20 in simplest form.", "1/4", "1/4", 1),
        ("Write 14/21 in simplest form.", "2/3", "", 0),
        ("Write 18/24 in simplest form.", "3/4", "3/4", 1),
    ]),
    ("Adding and subtracting fractions", "5", "Math", [
        ("1/4 + 2/4 =", "3/4", "3/4", 1),
        ("3/8 + 1/8 =", "1/2", "4/8", 1),
        ("2/3 + 1/6 =", "5/6", "3/9", 0),
        ("3/4 - 1/2 =", "1/4", "1/4", 1),
        ("5/6 - 1/3 =", "1/2", "4/3", 0),
        ("1 1/2 + 2 1/4 =", "3 3/4", "3 3/4", 1),
        ("2 1/2 - 1 3/4 =", "3/4", "1 1/4", 0),
        ("1/2 + 1/3 =", "5/6", "2/5", 0),
    ]),
    ("Mixed numbers and improper fractions", "5", "Math", [
        ("Write 7/2 as a mixed number.", "3 1/2", "3 1/2", 1),
        ("Write 11/4 as a mixed number.", "2 3/4", "11/4", 0),
        ("Write 2 1/3 as an improper fraction.", "7/3", "7/3", 1),
        ("Write 1 3/5 as an improper fraction.", "8/5", "1 3/5", 0),
        ("Write 9/4 as a mixed number.", "2 1/4", "2 1/4", 1),
        ("Write 3 2/3 as an improper fraction.", "11/3", "11/3", 1),
        ("Write 13/5 as a mixed number.", "2 3/5", "3 2/5", 0),
        ("Write 17/6 as a mixed number.", "2 5/6", "2 5/6", 1),
    ]),
    ("Decimals and percents", "6", "Math", [
        ("Write 3/4 as a decimal.", "0.75", "0.75", 1),
        ("Write 2/5 as a decimal.", "0.4", "0.25", 0),
        ("Write 0.6 as a fraction in simplest form.", "3/5", "6/10", 0),
        ("Write 1/2 as a percent.", "50%", "50%", 1),
        ("Write 3/10 as a percent.", "30%", "30", 1),
        ("Write 0.125 as a fraction in simplest form.", "1/8", "1/8", 1),
        ("What is 0.3 + 0.04?", "0.34", "0.7", 0),
        ("What is 2.5 x 4?", "10", "10", 1),
    ]),
    ("Volume, area and measurement", "5", "Math", [
        ("A box is 3 cm long, 2 cm wide and 4 cm tall. What is its volume?", "24 cubic cm", "24 cm³", 1),
        ("A cube has sides of 5 in. What is its volume? Include units.", "125 cubic in", "125", 0),
        ("A rectangle is 6 ft by 4 ft. What is its area?", "24 square ft", "24", 1),
        ("How many inches are in 3 feet?", "36 inches", "36 in", 1),
        ("A tank is 10 m by 2 m by 3 m. What is its volume?", "60 cubic m", "15 cubic m", 0),
        ("What is the perimeter of a square with sides of 7 cm?", "28 cm", "28 cm", 1),
        ("How many minutes are in 2 hours?", "120 minutes", "120", 1),
        ("A rectangle is 8 in by 3 in. What is its area?", "24 square in", "11 square in", 0),
    ]),
    ("Factors, ratios and expressions", "6", "Math", [
        ("What is the GCF of 12 and 18?", "6", "6", 1),
        ("What is the LCM of 4 and 6?", "12", "24", 0),
        ("What is the GCF of 20 and 30?", "10", "5", 0),
        ("What is the LCM of 3 and 5?", "15", "15", 1),
        ("Write the ratio 6 to 8 in simplest form.", "3:4", "3 to 4", 1),
        ("A recipe uses 2 cups of flour for 3 cups of milk. How many cups of milk for 8 cups of flour?",
         "12 cups", "12 cups", 1),
        ("Evaluate 3x + 2 when x = 4.", "14", "14", 1),
        ("Solve: y + 7 = 15", "8", "22", 0),
    ]),
    ("The water cycle", "5", "Science", [
        ("What is it called when liquid water turns into water vapor?", "evaporation", "evaporation", 1),
        ("What is it called when water vapor cools and forms droplets?", "condensation", "condensashun", 1),
        ("Rain, snow and hail are all forms of what?", "precipitation", "precipitation", 1),
        ("What gives the water cycle its energy?", "the Sun", "sun", 1),
        ("Where does most evaporation on Earth happen?", "the ocean", "clouds", 0),
        ("True or False: Water on Earth is used once and then is gone.", "False", "T", 0),
        ("What is water that flows over land into rivers called?", "runoff", "snow", 0),
        ("Explain why puddles dry up on a sunny day.", "The Sun's heat makes the water evaporate into the air.",
         "the sun heats the water so it goes into the air", 1),
    ]),
    ("Food webs", "5", "Science", [
        ("What do we call an organism that makes its own food?", "producer", "producer", 1),
        ("What do we call an animal that eats only plants?", "herbivore", "carnivore", 0),
        ("What is an organism that breaks down dead things?", "decomposer", "decomposer", 1),
        ("In the chain grass, rabbit, fox, which is the producer?", "grass", "rabbit", 0),
        ("In a food chain, what does an arrow show?", "The direction energy moves", "where the energy goes", 1),
        ("Which is a consumer? A) oak tree B) deer C) moss D) algae", "B", "B", 1),
        ("Which is a decomposer? A) hawk B) frog C) mushroom D) corn", "C", "A", 0),
        ("What would likely happen to foxes if all the rabbits died?",
         "The foxes would lose food, so their number would go down.",
         "they would have less food and some would die", 1),
    ]),
    ("Cells", "6", "Science", [
        ("What part of the cell controls its activities?", "nucleus", "nucleus", 1),
        ("Which part makes energy for the cell?", "mitochondria", "mitochondria", 1),
        ("Where does photosynthesis happen in a plant cell?", "chloroplast", "cell wall", 0),
        ("What part controls what enters and leaves the cell?", "cell membrane", "membrane", 1),
        ("Which is in plant cells but not animal cells? A) nucleus B) cell wall C) mitochondria D) cytoplasm",
         "B", "cell wall", 1),
        ("True or False: All living things are made of cells.", "True", "True", 1),
        ("What is the smallest unit of life?", "cell", "atom", 0),
        ("Explain why a plant cell needs chloroplasts.",
         "Chloroplasts capture sunlight so the plant can make its own food.", "to hold water", 0),
    ]),
    ("Mixed review", "6", "Math", [
        ("4 1/2 x 2 =", "9", "9", 1),
        ("3/5 + 1/5 =", "4/5", "4/5", 1),
        ("What is 15% of 40?", "6", "6", 1),
        ("Round 3.678 to the nearest tenth.", "3.7", "3.7", 1),
        ("-3 + 7 =", "4", "-4", 0),
        ("Which is greater, 3/4 or 2/3? Write the greater number.", "3/4", "2/3", 0),
        ("Write 5/8 as a decimal.", "0.625", "0.625", 1),
        ("What is 1 1/2 + 1 1/2?", "3", "3", 1),
    ]),
]

_FONT = '<link href="https://fonts.googleapis.com/css2?family=Caveat:wght@600&display=swap" rel="stylesheet">'
_CSS = """
@page { size: letter; margin: 0.45in 0.6in; }
* { box-sizing: border-box; }
body { font-family: Arial, Helvetica, sans-serif; color: #111; margin: 0; }
h1 { font-size: 19pt; margin: 0 0 3pt; }
.sub { font-size: 10pt; color: #444; margin-bottom: 9pt; }
.who { display: flex; gap: 18pt; font-size: 11.5pt; margin-bottom: 8pt; }
.who span { flex: 1; border-bottom: 1px solid #111; padding-bottom: 12pt; }
.who span.date { flex: 0 0 130pt; }
.q { margin-top: 7pt; font-size: 12pt; page-break-inside: avoid; }
.q b { display: inline-block; width: 21pt; }
.line { position: relative; height: 46pt; border-bottom: 1.2px solid #111; margin-left: 21pt; }
.written { position: absolute; left: 10pt; bottom: 3pt; font: 600 25pt 'Caveat', cursive; color: #1a1a4a;
           white-space: nowrap; transform-origin: left bottom; }
"""


def sheet_html(index: int, sheet: tuple, *, filled: bool) -> str:
    title, grade, subject, rows = sheet
    parts = [f"<!doctype html><html><head><meta charset='utf-8'>{_FONT if filled else ''}<style>{_CSS}</style></head><body>",
             f"<h1>{html.escape(title)}</h1><div class='sub'>Grade {grade} {subject} &middot; Test sheet {index}</div>",
             "<div class='who'><span>Name</span><span class='date'>Date</span></div>"]
    for number, (question, _key, written, _credit) in enumerate(rows, start=1):
        mark = ""
        if filled and written:
            tilt = ((index * 7 + number * 3) % 5 - 2) * 0.6
            mark = f"<div class='written' style='transform: rotate({tilt}deg)'>{html.escape(written)}</div>"
        parts.append(f"<div class='q'><b>{number}.</b>{html.escape(question)}<div class='line'>{mark}</div></div>")
    parts.append("</body></html>")
    return "".join(parts)


def script_html(sheets: list[dict]) -> str:
    css = """
    @page { size: letter; margin: 0.5in; }
    body { font-family: Arial, Helvetica, sans-serif; font-size: 10.5pt; color: #111; }
    h1 { font-size: 18pt; margin: 0 0 4pt; }
    p { margin: 0 0 10pt; }
    .grid { columns: 2; column-gap: 22pt; }
    .sheet { break-inside: avoid; margin-bottom: 11pt; border: 1px solid #999; border-radius: 5pt; padding: 7pt 9pt; }
    h2 { font-size: 11pt; margin: 0 0 4pt; }
    table { border-collapse: collapse; width: 100%; }
    td { padding: 1.5pt 3pt; vertical-align: top; }
    td.n { width: 18pt; color: #666; }
    em { color: #777; }
    """
    out = [f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>",
           "<h1>What to write on each test sheet</h1>",
           "<p>Write in pencil, at normal speed, the way a student would. Copy each answer exactly, even the wrong "
           "ones. Leave the blank ones empty and write any made-up name on the Name line. Then scan all ten pages "
           "to one PDF, in any order.</p><div class='grid'>"]
    for sheet in sheets:
        rows = "".join(
            f"<tr><td class='n'>{a['n']}.</td><td>{html.escape(a['write']) if a['write'] else '<em>leave blank</em>'}</td></tr>"
            for a in sheet["answers"])
        out.append(f"<div class='sheet'><h2>Sheet {sheet['sheet']}: {html.escape(sheet['title'])}</h2><table>{rows}</table></div>")
    out.append("</div></body></html>")
    return "".join(out)


def main() -> None:
    import fitz

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--simulate", action="store_true", help="also write the sheets filled in with a handwriting font")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    blank_doc, filled_doc = fitz.open(), fitz.open()
    truth: list[dict] = []
    for index, sheet in enumerate(SHEETS, start=1):
        title, grade, subject, rows = sheet
        code = new_code()
        copy = [{"code": code, "label": f"Test sheet {index}"}]
        stamped, meta = stamp_pdf(html_to_pdf_bytes(sheet_html(index, sheet, filled=False)), copy, title)
        if meta["pages"] != 1:
            raise SystemExit(f"Sheet {index} runs to {meta['pages']} pages; it must fit on one.")
        with fitz.open(stream=stamped, filetype="pdf") as doc:
            blank_doc.insert_pdf(doc)
        if args.simulate:
            filled, _ = stamp_pdf(html_to_pdf_bytes(sheet_html(index, sheet, filled=True)), copy, title)
            with fitz.open(stream=filled, filetype="pdf") as doc:
                filled_doc.insert_pdf(doc)
        truth.append({
            "sheet": index, "title": title, "grade": grade, "subject": subject, "code": code,
            "name_rect": meta["name_rect"],
            "questions": [{"question_number": n, "question_text": q, "answer": key}
                          for n, (q, key, _w, _c) in enumerate(rows, start=1)],
            "answers": [{"n": n, "write": written, "credit": credit}
                        for n, (_q, _k, written, credit) in enumerate(rows, start=1)],
        })

    blank_doc.save(os.path.join(args.out, "1_print_these_sheets.pdf"))
    with open(os.path.join(args.out, "2_what_to_write.pdf"), "wb") as handle:
        handle.write(html_to_pdf_bytes(script_html(truth)))
    with open(os.path.join(args.out, "truth.json"), "w", encoding="utf-8") as handle:
        json.dump({"kit": 1, "sheets": truth}, handle, ensure_ascii=False, indent=1)
    if args.simulate:
        filled_doc.save(os.path.join(args.out, "filled_simulated.pdf"))
    answers = sum(len(s["answers"]) for s in truth)
    print(f"Wrote {len(truth)} sheets, {answers} answers, to {args.out}")


if __name__ == "__main__":
    main()
