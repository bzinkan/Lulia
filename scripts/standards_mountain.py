"""West Virginia high school course tables in the final filings used for K–8."""
from functools import partial
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from scripts.standards_virginia import _statement, _text, _VAL, _west_virginia


_HIGH = ("9", "10", "11", "12")
_SECTIONS = {
    "SS": ("Social Studies Indicators Grades 9 - 12", "APPENDIX A"),
    "S": ("Science Indicators Grades 9 - 12", None),
    "M": ("High School Mathematics", "Appendix A: High School Mathematics I and Mathematics II Standards"),
}
_COURSES = {
    "SS": (
        ("World Studies", "W", 28),
        ("United States Studies", "US", 23),
        ("United States Studies - Comprehensive", "USC", 30),
        ("Contemporary Studies", "CS", 24),
        ("Civics", "C", 37),
        ("Economics", "E", 43),
        ("Geography", "G", 25),
        ("Sociology", "S", 35),
        ("Psychology", "P", 27),
    ),
    "S": (
        ("Earth and Space Science", "ESS", 23),
        ("Biology", "B", 26),
        ("Physical Science", "PS", 33),
        ("Chemistry", "C", 31),
        ("Physics", "P", 36),
        ("Environmental Science", "ENV", 31),
        ("Forensic Science", "FS", 23),
        ("Human Anatomy and Physiology", "HAP", 28),
    ),
    "M": (
        ("Mathematics – High School Algebra I", "A1HS", 37),
        ("Mathematics - High School Geometry", "GHS", 48),
        ("Mathematics - High School Algebra II – Mathematics III", "A2HS", 39),
        ("Mathematics – High School Trigonometry/Pre-calculus – Mathematics IV", "4HSTP", 39),
        ("Mathematics – Applied Statistics", "ASHS", 29),
        ("Mathematics – Transition Mathematics for Seniors", "TMS", 50),
        ("Mathematics – Advanced Mathematical Modeling", "AMM", 38),
        ("Mathematics - Calculus", "C", 23),
        ("Mathematics – Financial Algebra/Mathematics", "FAM", 37),
        ("Mathematics – Quantitative Reasoning", "QR", 42),
        ("Mathematics – Statistics", "PS", 57),
        ("Mathematics – Introduction to Mathematical Applications", "IMA", 43),
    ),
}
# Use the printed high school band unless the rule narrows it. Third and
# fourth credit options do not identify a grade. For example, IMA spans 9–12.
_BANDS = {("M", "A1HS"): ("9", "10"), ("M", "GHS"): ("9", "10"), ("M", "TMS"): ("12",),
          ("SS", "US"): ("10",)}
_EVIDENCE = {
    "SS": ("Tenth Grade United States Studies examines",),
    "M": ("mathematics progression in grades 9-10.", "Each pathway organizes the identical standards",
          "Transition Mathematics for Seniors (fourth course option only)"),
}
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
# M.C.3 uses two embedded Equation Editor objects. Read only the digest
# of each reviewed preview. Never execute or extract the embedded programs.
_LIMITS = (
    ("0676eeca375ba36bdc91f0cd92d83e8905a9b631f1ecbb75906d33f01d8e9c27", "lim_{x→0} (sin x)/x = 1"),
    ("3d1691e527378206c3766457b351a40f14c7143a1742cf905ce0933396879bfd", "lim_{x→0} (1−cos x)/x = 0."),
)
_STATS = (
    ("oMath r t f fPr ctrlPr num r t den r t", "z= x-μσ", "z = (x−μ)/σ"),
    ("oMath r t", "σ", "σ"),
    ("oMath r t rad radPr degHide ctrlPr deg e f fPr ctrlPr num acc accPr ctrlPr e r t r t "
     "acc accPr ctrlPr e r t r t den r t", "z*p(1-p)n", " z*√(p̂(1−p̂)/n)"),
    ("oMath r t", "n", "n"),
)


def _formulas(code, cell, package):
    equations = cell.findall(".//" + _MATH + "oMath")
    objects = cell.findall(".//" + _WORD + "object")
    if len(equations) != (4 if code == "M.ASHS.20" else 0) or len(objects) != (2 if code == "M.C.3" else 0):
        raise ValueError(f"{code}: unexpected formula count")
    if equations:
        for eq, (shape, flat, value) in zip(equations, _STATS):
            tags = " ".join(n.tag[len(_MATH):] for n in eq.iter() if n.tag.startswith(_MATH))
            if shape != tags or _text(eq) != flat:
                raise ValueError("Check M.ASHS.20 statistics expression")
            eq.clear()
            eq.tag = _WORD + "r"
            ET.SubElement(eq, _WORD + "t").text = value
    if objects:
        rels = ET.fromstring(package.read("word/_rels/document.xml.rels"))
        images = {r.get("Id"): r.get("Target") for r in rels if r.get("Type") == _REL[1:-1] + "/image"}
        for obj, (digest, value) in zip(objects, _LIMITS):
            refs = obj.findall(".//{*}imagedata")
            target = images.get(refs[0].get(_REL + "id"), "") if len(refs) == 1 else ""
            if (not re.fullmatch(r"media/image\d+\.wmf", target)
                    or sha256(package.read("word/" + target)).hexdigest() != digest):
                raise ValueError("Check M.C.3 limit preview")
            obj.clear()
            obj.tag = _WORD + "t"
            obj.text = value + " "


def _math_text(code, cell, package):
    _formulas(code, cell, package)
    for run in cell.findall(".//" + _WORD + "r"):
        sup = run.find("{*}rPr/{*}vertAlign")
        if sup is not None and sup.get(_VAL) == "superscript" and _text(run) in {
                "x", "t", "1/12", "12t", "ct", "n", "rt"}:
            for node in run.findall("{*}t"):
                node.text = node.text.translate(str.maketrans("12/xtcnr", "¹²⁄ˣᵗᶜⁿʳ"))
            run.find("{*}rPr").remove(sup)
        font = run.find("{*}rPr/{*}rFonts")
        if font is not None and font.get(_WORD + "ascii") == "Symbol":
            for node in run.findall("{*}t"):
                node.text = node.text.replace("\uf070", "π").replace("\uf0b7", "·")
    return _statement(cell)


def _course_rows(root, prefix, package):
    begin, end = _SECTIONS[prefix]
    titles = {_text(b): i for i, b in enumerate(root) if b.tag.endswith("}p")}
    if begin not in titles or (end and end not in titles):
        raise ValueError("Missing West Virginia course boundary")
    section = root[titles[begin] + 1:titles[end] if end else len(root)]
    context = " ".join(_text(b) for b in section if b.tag.endswith("}p"))
    if any(part not in context for part in _EVIDENCE.get(prefix, ())):
        raise ValueError("Check West Virginia course grade scope")
    courses = _COURSES[prefix]
    headings = {title for title, _, _ in courses}
    n = 0
    expected = []
    for block in section:
        if block.tag.endswith("}p"):
            title = _text(block)
            if title in headings:
                if expected or n >= len(courses) or title != courses[n][0]:
                    raise ValueError(f"West Virginia course order or incomplete list before {title}")
                _, stem, count = courses[n]
                grades = _BANDS.get((prefix, stem), _HIGH)
                expected = [f"{prefix}.{stem}.{j}" for j in range(1, count + 1)]
                n += 1
            continue
        for row in block.findall("{*}tr"):
            cells = row.findall("{*}tc")
            if not cells or not _text(cells[0]).upper().startswith(prefix + "."):
                continue
            # The published SS.P.18 cell includes a struck-out "ss." prefix.
            code = _statement(cells[0])
            if not expected or code != expected.pop(0) or len(cells) != 2:
                raise ValueError(f"Check West Virginia course code or sequence for {code}")
            text = _math_text(code, cells[1], package) if prefix == "M" else _statement(cells[1])
            if not text or re.search("[\ufffd\ue000-\uf8ff]", text):
                raise ValueError(f"Check West Virginia course wording for {code}")
            yield grades, code, text
    if expected or n != len(courses):
        raise ValueError("Incomplete West Virginia high school course list")


def _wv(body, *, prefix):
    yield from _west_virginia(body, prefix=prefix)
    with ZipFile(BytesIO(body)) as package:
        root = ET.fromstring(package.read("word/document.xml")).find("{*}body")
        yield from _course_rows(root, prefix, package)


MOUNTAIN_READERS = {
    ("WV", subject): partial(_wv, prefix=prefix)
    for prefix, subject in (("M", "Math"), ("S", "Science"), ("SS", "Social Studies"))
}
