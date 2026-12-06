"""Inline equation images for Word and Google Docs. The surrounding runs stay editable."""
from copy import deepcopy
from io import BytesIO

from docx.shared import Inches
from docx.text.run import Run

from src.lms_agents.tools.math_notation import math_runs
from src.lms_agents.tools.visual_images import draw


def add_word_equations(doc, *, pictures=True):
    jobs = []
    markup = {}
    for element in doc.element.body.xpath(".//w:r[w:t]"):
        run = Run(element, doc)
        if r"\(" not in run.text:
            continue
        fragments = math_runs(run.text)
        if any(math for _, math in fragments):
            jobs.append((run, fragments))
            markup.update((math, None) for _, math in fragments if math)
    if pictures and markup:
        # Capture every distinct expression once at 12pt, the normal Word text size.
        outputs = draw([f'<span style="font-size:12pt">{m}</span>' for m in markup],
                       css="<style>.vx-row .vx{padding:0;background:transparent}</style>")
        markup.update(zip(markup, outputs))
    for original, fragments in jobs:
        font_size = original.font.size
        scale = font_size.pt / 12 if font_size is not None else 1
        original.text = ""
        current = original
        for index, (plain, math) in enumerate(fragments):
            if index:
                clone = deepcopy(original._r)
                clone.clear_content()
                current._r.addnext(clone)
                current = Run(clone, doc)
            image = markup.get(math)
            if image:
                shape = current.add_picture(BytesIO(image.png), width=Inches(min(6.0, image.width_in * scale)))
                shape._inline.docPr.set("descr", plain)
            else:
                current.text = plain
