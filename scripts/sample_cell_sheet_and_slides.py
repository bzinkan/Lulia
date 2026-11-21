"""
Print a grade 6 plant cell sheet (student copy, then key) and its slide deck
(student, then teacher) from hand-written content, to look at the detailed
plant cell from the diagram library on paper (black ink) and on slides
(colour). No model call.

    python scripts/sample_cell_sheet_and_slides.py --out /app/local_artifacts/diagram_library
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.lms_agents.crews.assignment_crew import render_python_view  # noqa: E402
from src.lms_agents.tools.assignment_pdf import html_to_pdf_bytes  # noqa: E402
from src.lms_agents.tools.slide_html_builder import deck_documents  # noqa: E402
from src.lms_agents.tools.slide_image_renderer import slides_html_to_pngs  # noqa: E402

LABELS = ["nucleus", "cell wall", "chloroplast", "mitochondrion", "vacuole", "cell membrane",
          "rough endoplasmic reticulum", "golgi apparatus"]
CELL = {"type": "labeled_diagram", "subject": "plant cell", "labels": LABELS}

CONTENT = {
    "title": "Inside a Plant Cell",
    "instructions": "Use the diagram and the word bank. Write your answers on the lines.",
    "questions": [
        {
            "question_number": 1, "difficulty": "medium", "points": 8,
            "question_text": "Label the parts of the plant cell. Write a word from the word bank on each numbered line.",
            "visual": CELL,
            "answer": "1 nucleus, 2 cell wall, 3 chloroplast, 4 mitochondrion, 5 vacuole, 6 cell membrane, "
                      "7 rough endoplasmic reticulum, 8 golgi apparatus",
            "explanation": "Each number points to one organelle.",
        },
        {
            "question_number": 2, "difficulty": "easy", "points": 1,
            "question_text": "Which numbered part makes food for the plant using sunlight?",
            "answer": "3, the chloroplast",
        },
        {
            "question_number": 3, "difficulty": "medium", "points": 2,
            "question_text": "Parts 2 and 6 both surround the cell. Which one does an animal cell NOT have, "
                             "and what does it do for the plant?",
            "answer": "Part 2, the cell wall. It is stiff and gives the plant cell its shape and support.",
        },
        {
            "question_number": 4, "difficulty": "hard", "points": 2,
            "question_text": "Part 7 is covered in tiny dots called ribosomes. What do ribosomes make, and where "
                             "does part 8 send it next?",
            "answer": "Ribosomes make proteins; the Golgi apparatus packs them and ships them out in vesicles.",
        },
    ],
    "scaffolds": {"self_check_prompt": "Did I use every word in the word bank once?"},
    "deck": {
        "title": "Inside a Plant Cell",
        "objective": "I can name the parts of a plant cell and say what each one does.",
        "teach": [
            {"title": "A plant cell up close", "bullets": ["Every part has a job", "Some parts are only in plants"],
             "notes": "Point to each part as you name it.",
             "visual": {"type": "labeled_diagram", "subject": "plant cell",
                        "labels": ["nucleus", "chloroplast", "cell wall", "vacuole"]}},
        ],
        "practice_notes": {"1": "Students mix up the cell wall and the cell membrane."},
        "closing": {"title": "Exit ticket", "prompt": "Name one part only plant cells have and its job."},
    },
}

WORK_ORDER = {"grade_level": "6", "subject": "Science", "topic": "plant cells", "output_template_id": "worksheet"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    import fitz  # PyMuPDF

    sheet = fitz.open()
    for view, key in (("student", False), ("key", True)):
        html = render_python_view("worksheet", CONTENT, None, "retro_earth", key, work_order=WORK_ORDER)
        doc = fitz.open(stream=html_to_pdf_bytes(html), filetype="pdf")
        for i, page in enumerate(doc, 1):
            page.get_pixmap(dpi=110).save(str(out / f"cell_sheet_{view}_p{i}.png"))
        print(f"sheet {view}: {doc.page_count} pages")
        sheet.insert_pdf(doc)
    sheet.save(str(out / "grade6_plant_cell_sheet.pdf"))

    slides = []
    for view, teacher in (("student", False), ("teacher", True)):
        docs = deck_documents(CONTENT, WORK_ORDER, "retro_earth", teacher=teacher)
        pngs = slides_html_to_pngs([d["html"] for d in docs], tempfile.mkdtemp(), prefix=view)
        for d, p in zip(docs, pngs):
            if d["kind"] in ("teach", "practice") and d["title"] in ("A plant cell up close", "Practice 1"):
                name = out / f"cell_slide_{view}_{d['kind']}.png"
                shutil.copyfile(p, name)
                slides.append(name)
        print(f"deck {view}: {len(docs)} slides")
    from PIL import Image
    ims = [Image.open(p).convert("RGB") for p in slides]
    ims[0].save(out / "grade6_plant_cell_slides.pdf", save_all=True, append_images=ims[1:], resolution=96)
    print(out / "grade6_plant_cell_sheet.pdf", out / "grade6_plant_cell_slides.pdf")


if __name__ == "__main__":
    main()
