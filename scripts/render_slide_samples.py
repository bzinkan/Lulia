"""Local design-iteration harness: render representative question slides through
slide_html_builder + visual_renderer + Playwright to PNGs, so we can eyeball the
design without the container or any LLM spend.

    python scripts/render_slide_samples.py --out C:/Users/zinka/slidev
"""
import argparse
import os
import shutil

from src.lms_agents.tools.slide_html_builder import build_slide_htmls
from src.lms_agents.tools.slide_image_renderer import slides_html_to_pngs

SAMPLES = {
    "k2_count": dict(
        wo={"grade_level": "1", "subject": "Math", "course": "1", "standards_ids": ["1.OA.A.1"]},
        brief={"layout_directives": {"body_font_size_pt": 30, "mascot_required": True}},
        content={"title": "Adding Within 20", "questions": [{
            "question_text": "Maya has 3 red apples. Her mom gives her 2 more apples. How many apples does Maya have now?",
            "visual": {"type": "counting_objects", "count": 5, "icon": "circle"}}]},
    ),
    "g4_frac": dict(
        wo={"grade_level": "4", "subject": "Math", "course": "Grade 4", "standards_ids": ["4.NF.A.1"]},
        brief={"layout_directives": {"body_font_size_pt": 24}},
        content={"title": "Equivalent Fractions", "questions": [{
            "question_text": "The fraction bar below is shaded. What fraction does it show, and what is an equivalent fraction?",
            "visual": {"type": "fraction_bar", "numerator": 2, "denominator": 4}}]},
    ),
    "hs_graph": dict(
        wo={"grade_level": "9", "subject": "Mathematics", "course": "Algebra 1", "standards_ids": ["A-REI.10"]},
        brief={"layout_directives": {"body_font_size_pt": 16}},
        content={"title": "Graphing Linear Equations", "questions": [{
            "question_text": "Graph the linear equation y = x + 2. Identify two points that lie on this line.",
            "visual": {"type": "coordinate_grid", "x_min": -5, "x_max": 5, "y_min": -5, "y_max": 5,
                       "lines": [{"from": [-5, -3], "to": [3, 5]}],
                       "points": [{"x": 0, "y": 2, "label": "(0, 2)"}, {"x": 1, "y": 3, "label": "(1, 3)"}]}}]},
    ),
    "k2_choice": dict(
        wo={"grade_level": "1", "subject": "ELA", "course": "1", "standards_ids": ["L.1.1.B"]},
        brief={"layout_directives": {"body_font_size_pt": 30, "mascot_required": True}},
        content={"title": "Common Nouns", "questions": [{
            "question_text": "Which word is a common noun?",
            "visual": {"type": "picture_choice", "options": ["dog", "Maya", "school"]}}]},
    ),
    "k2_write": dict(
        wo={"grade_level": "1", "subject": "ELA", "course": "1", "standards_ids": ["L.1.1.B"]},
        brief={"layout_directives": {"body_font_size_pt": 30, "mascot_required": True}},
        content={"title": "Proper Nouns", "questions": [{
            "question_text": "Write a proper noun for the name of your school.",
            "visual": {"type": "handwriting_lines", "lines": 3}}]},
    ),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="C:/Users/zinka/slidev")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    htmls, names = [], []
    for key, s in SAMPLES.items():
        slides = build_slide_htmls(s["content"], s["brief"], s["wo"])
        htmls.append(slides[1])  # the question slide (index 0 = title)
        names.append(key)

    paths = slides_html_to_pngs(htmls, a.out, prefix="tmp")
    for p, n in zip(paths, names):
        dest = os.path.join(a.out, n + ".png")
        shutil.move(p, dest)
        print("rendered", dest)


if __name__ == "__main__":
    main()
