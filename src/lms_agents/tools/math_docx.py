"""Inline equation images for Word and Google Docs. The surrounding runs stay editable."""
from copy import deepcopy
from io import BytesIO

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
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
                       css="<style>.vx-row .vx{padding:0;background:transparent}</style>", measure_baseline=True)
        markup.update(zip(markup, outputs))
    for original, fragments in jobs:
        font_size = original.font.size
        scale = font_size.pt / 12 if font_size is not None else 1
        original.text = ""
        template = deepcopy(original._r)
        current = original
        for index, (plain, math) in enumerate(fragments):
            if index:
                clone = deepcopy(template)
                current._r.addnext(clone)
                current = Run(clone, doc)
            image = markup.get(math)
            if image:
                width = min(6.0, image.width_in * scale)
                shape = current.add_picture(BytesIO(image.png), width=Inches(width))
                shape._inline.docPr.set("descr", plain)
                if image.baseline_from_bottom_in:
                    # Word aligns an inline picture's bottom edge to the text baseline. Lower the
                    # picture by the captured descent at its actual display size, in half-points.
                    descent = round(image.baseline_from_bottom_in * width / image.width_in * 144)
                    position = OxmlElement("w:position")
                    position.set(qn("w:val"), str(-descent))
                    current._r.get_or_add_rPr().insert_element_before(position, "w:sz", "w:szCs", "w:u", "w:vertAlign")
            else:
                current.text = plain
