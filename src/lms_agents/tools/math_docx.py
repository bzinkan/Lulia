"""Inline equation images for Word and Google Docs. The surrounding runs stay editable."""
from copy import deepcopy
from io import BytesIO

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from docx.text.run import Run

from src.lms_agents.tools.math_notation import math_runs
from src.lms_agents.tools.visual_images import draw


_AFTER_KERN = ("w:position", "w:sz", "w:szCs", "w:highlight", "w:u", "w:effect", "w:bdr", "w:shd", "w:fitText",
               "w:vertAlign", "w:rtl", "w:cs", "w:em", "w:lang", "w:eastAsianLayout", "w:specVanish", "w:oMath")


def kern_text(doc):
    """Turn kerning on for every run, as a file Word makes itself has it. Without it Word's own
    Save as PDF draws each line's words wider than Word laid them out, while an inline picture
    stays where it was laid out: the words before an equation ran under it ("ion," by 4.4pt)
    and a gap opened after it. With kerning on, the words and the picture agree."""
    styles = doc.styles.element
    defaults = styles.find(qn("w:docDefaults"))
    if defaults is None:
        defaults = OxmlElement("w:docDefaults")
        styles.insert(0, defaults)
    run_default = defaults.find(qn("w:rPrDefault"))
    if run_default is None:
        run_default = OxmlElement("w:rPrDefault")
        defaults.insert(0, run_default)
    properties = run_default.find(qn("w:rPr"))
    if properties is None:
        properties = OxmlElement("w:rPr")
        run_default.append(properties)
    kern = properties.find(qn("w:kern"))
    if kern is None:
        kern = OxmlElement("w:kern")
        properties.insert_element_before(kern, *_AFTER_KERN)
    kern.set(qn("w:val"), "2")      # half-points: kern text of every size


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
                       css="<style>.vx-row .vx{padding:0}</style>", measure_baseline=True, transparent=True)
        markup.update(zip(markup, outputs))
        if any(markup.values()):
            kern_text(doc)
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
