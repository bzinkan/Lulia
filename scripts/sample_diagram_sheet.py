"""
Print a grade 5 science sheet that uses two library diagrams (the water cycle
and the parts of a flowering plant), student copy then answer key, as one PDF
plus a PNG per page. No model call: the content is assembled by hand from the
stored grade 5 sheet "Water Cycle Investigation: The Jar on the Windowsill"
(its table, puddle and CER questions), with two labelling questions added.

    python scripts/sample_diagram_sheet.py --out /app/local_artifacts/diagram_library
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.lms_agents.crews.assignment_crew import render_python_view  # noqa: E402
from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes  # noqa: E402

TABLE = {"type": "data_table", "label": "Droplets on the lid", "headers": ["Time (minutes)", "Droplets on lid"],
         "rows": [[0, 0], [15, 5], [30, 12], [45, 20], [60, 27]]}

CONTENT = {
    "title": "Water on the Move: The Water Cycle",
    "instructions": "Read each question. Use the diagrams, the table and the word banks. Write your answers on the lines.",
    "questions": [
        {
            "question_number": 1, "difficulty": "easy", "points": 5,
            "question_text": "Label the water cycle. Write a word from the word bank on each numbered line.",
            "visual": {"type": "labeled_diagram", "subject": "the water cycle",
                       "labels": ["evaporation", "condensation", "precipitation", "runoff", "collection"]},
            "answer": "1 evaporation, 2 condensation, 3 precipitation, 4 runoff, 5 collection",
            "explanation": "The sun warms the ocean (evaporation), vapor cools into clouds (condensation), rain falls "
                           "(precipitation), water runs downhill in the river (runoff) and gathers in the ocean (collection).",
        },
        {
            "question_number": 2, "difficulty": "easy", "points": 1,
            "question_text": "Look at diagram 1. Which numbered step happens when water vapor cools and forms a cloud?",
            "answer": "Step 2, condensation",
            "explanation": "Condensation is water vapor cooling into tiny drops that make clouds.",
        },
        {
            "question_number": 3, "difficulty": "medium", "points": 4,
            "question_text": "Rain soaks into the soil. Label the parts of the plant that water moves through, "
                             "from the soil up to the leaves.",
            "visual": {"type": "labeled_diagram", "subject": "parts of a flowering plant",
                       "labels": ["soil", "root", "stem", "leaf"]},
            "answer": "1 soil, 2 root, 3 stem, 4 leaf",
            "explanation": "Roots take in water from the soil; the stem carries it up to the leaves.",
        },
        {
            "question_number": 4, "difficulty": "easy", "points": 1,
            "question_text": "Mr. Okafor's class covered a jar of warm water with a lid. Look at the table. "
                             "How many droplets did Amara count after 30 minutes?",
            "visual": TABLE,
            "answer": "12 droplets",
            "explanation": "The table shows 12 droplets at 30 minutes.",
        },
        {
            "question_number": 5, "difficulty": "medium", "points": 2,
            "question_text": "Use the table. How many more droplets were on the lid at 60 minutes than at 15 minutes?",
            "visual": TABLE,
            "answer": "22 more droplets (27 - 5 = 22)",
            "explanation": "27 - 5 = 22.",
        },
        {
            "question_number": 6, "difficulty": "hard", "points": 2,
            "question_text": "A puddle on the sidewalk gets smaller on a sunny day. Which step of the water cycle "
                             "does this show? Where does the water go?",
            "answer": "Evaporation. The liquid water becomes water vapor and goes into the air.",
            "explanation": "Heat from the sun makes the puddle's water evaporate.",
        },
    ],
    "scaffolds": {
        "vocabulary_box": [
            {"term": "evaporation", "definition": "When liquid water warms and changes into a gas you cannot see, called water vapor."},
            {"term": "condensation", "definition": "When water vapor cools and changes back into tiny drops of liquid water."},
            {"term": "precipitation", "definition": "Water that falls from clouds to the ground, such as rain or snow."},
            {"term": "runoff", "definition": "Rain water that flows over the land into streams, rivers and the ocean."},
        ],
        "self_check_prompt": "Did I use every word in each word bank once? Did I use numbers from the table?",
    },
}

WORK_ORDER = {"grade_level": "5", "subject": "Science", "topic": "the water cycle", "output_template_id": "worksheet"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    import fitz  # PyMuPDF

    merged = fitz.open()
    for view, key in (("student", False), ("key", True)):
        html = render_python_view("worksheet", CONTENT, None, "retro_earth", key, work_order=WORK_ORDER)
        (out / f"sample_{view}.html").write_text(html, encoding="utf-8")
        pdf = html_to_pdf_bytes(html)
        doc = fitz.open(stream=pdf, filetype="pdf")
        for i, page in enumerate(doc, 1):
            page.get_pixmap(dpi=110).save(str(out / f"sample_{view}_p{i}.png"))
        print(f"{view}: {doc.page_count} pages")
        merged.insert_pdf(doc)
    merged.save(str(out / "grade5_water_cycle_diagrams.pdf"))
    print(out / "grade5_water_cycle_diagrams.pdf")


if __name__ == "__main__":
    main()
