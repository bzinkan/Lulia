"""Read agency files as grade-specific statements in memory. No network, database or writes.

The source checker verifies the bytes before parsing. A candidate snapshot is evidence
for comparison only. It cannot certify the right to republish or activate a catalog.
"""
from __future__ import annotations

import csv
from io import BytesIO, StringIO
import json
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from scripts.standards_alabama import alabama_ela, alabama_social
from scripts.standards_atlantic import READERS as ATLANTIC_READERS
from scripts.standards_washington import math_2026 as washington_math
from scripts.standards_carolina import nc_ela_2017
from scripts.standards_dakota import DAKOTA_READERS
from scripts.standards_nd_secondary import north_dakota_social
from scripts.standards_new_england import READERS as NEW_ENGLAND_READERS
from scripts.standards_ohio import OHIO_READERS
from scripts.standards_oklahoma import ok_ela_2021
from scripts.standards_south import SOUTH_READERS
from scripts.standards_southern import SOUTHERN_READERS
from scripts.standards_wyoming import wyoming_ela
from scripts.standards_vermont_social import VERMONT_READERS
from scripts.standards_delaware import DELAWARE_READERS
from scripts.standards_illinois_core import illinois_math, illinois_ela
from scripts.standards_wisconsin_social import WISCONSIN_SOCIAL_READERS
from scripts.standards_pennsylvania import PENNSYLVANIA_READERS
from scripts.standards_wyoming_social import wyoming_social
from scripts.standards_massachusetts import MASSACHUSETTS_READERS
from scripts.standards_nc_core import NC_READERS
from scripts.standards_pa_social import pennsylvania_social
from scripts.standards_ct_ela import connecticut_ela
from scripts.standards_nc_social import north_carolina_social
from scripts.standards_minnesota_science import minnesota_science
from scripts.standards_ct_math import connecticut_math
from scripts.standards_ny_high_social import new_york_social
from scripts.standards_florida_high_math import florida_high_math
from scripts.standards_mt_social import montana_social
from scripts.standards_nh_social import new_hampshire_social
from scripts.standards_new_mexico_social import new_mexico_social
from scripts.standards_mt_science import montana_science
from scripts.standards_hawaii_ela import hawaii_ela
from scripts.standards_hawaii_social import hawaii_social
from scripts.standards_ks_social import kansas_social
from scripts.standards_ar_social import arkansas_social
from scripts.standards_oregon_courses import high_school_math, oregon_ela
from scripts.standards_wa_ela import washington_ela
from scripts.standards_wyoming_math import wyoming_math
from scripts.standards_mt_ela import montana_ela
from scripts.standards_maine_social import maine_social
from scripts.standards_nv_math import nevada_math
from scripts.standards_nv_ela import nevada_ela
from scripts.standards_ar_science import arkansas_science
from scripts.standards_ut_math import utah_math
from scripts.standards_al_math import alabama_math
from scripts.standards_la_math import louisiana_math
from scripts.standards_ok_social import oklahoma_social
from scripts.standards_illinois import ILLINOIS_READERS
from scripts.standards_minnesota import MINNESOTA_READERS
from scripts.standards_gulf import GULF_READERS
from scripts.standards_indiana import INDIANA_READERS
from scripts.standards_hoosier import HOOSIER_READERS
from scripts.standards_appalachia import APPALACHIA_READERS
from scripts.standards_north import NORTH_READERS
from scripts.standards_eastern import EASTERN_READERS
from scripts.standards_coastal import COASTAL_READERS
from scripts.standards_northeast import NORTHEAST_READERS
from scripts.standards_plains import PLAINS_READERS
from scripts.standards_west import WEST_READERS
from scripts.standards_ngss import new_mexico, ngss
from scripts.standards_midwest import MIDWEST_READERS
from scripts.standards_new_jersey_math import NEW_JERSEY_MATH_READERS
from scripts.standards_wisconsin_science import wisconsin_science
from scripts.standards_wisconsin_math import wisconsin_math
from scripts.standards_minnesota_math import MINNESOTA_MATH_READERS
from scripts.standards_sc_social import south_carolina_social
from scripts.standards_virginia import VIRGINIA_READERS
from scripts.standards_mountain import MOUNTAIN_READERS
from scripts.standards_peach import georgia_high_school
from scripts.standards_western import WESTERN_READERS


GRADES = ("K", *(str(g) for g in range(1, 13)))
# Explicit course lists avoid accelerated courses, electives and duplicate copies.
_GA_COURSES = {
    "Math": "27.01100 27.01200 27.01300 27.01400 27.01500 27.01600 27.02100 27.02200 27.02300",
    "Science": "41.01100 41.01200 41.01300 41.01400 41.01500 41.01600 40.06100 26.01100 40.01700",
    "Social Studies": "45.00100 45.00200 45.00300 45.00400 45.00500 45.00600 45.00700 45.00800 45.00900",
    "ELA": ("23.00100 23.00200 23.00300 23.00400 23.00500 23.00600 23.01100 23.01200 23.01300 "
            "fe29649e-79e6-47d4-8614-7b69498d8f19 6861dd17-f6aa-4549-beae-de2197642023 "
            "3cd01abb-8cce-41ec-b755-25ab37894fdb c262136f-b526-4ab1-80d6-31de1ba26962"),
}


def _california(body, subject):
    for row in csv.DictReader(StringIO(body.decode("cp1252"), newline="")):
        code = row["Standard Identifier"].strip()
        lo, hi = int(row["Min Grade"]), int(row["Max Grade"])
        if not 0 <= lo <= hi <= 12 or row["Grade Range"].strip() != (
                GRADES[lo] if lo == hi else f"{GRADES[lo]}-{hi}"):
            raise ValueError(f"{code}: conflicting grade fields")
        if subject == "Math" and hi > 8:
            continue  # High school pathways are courses, not grade-level expectations.
        raw = row["Description"].replace("\r\n", "\n")
        if subject == "Science":
            statement = raw.split("Performance Expectation:", 1)[1].split("\n\n", 1)[0]
        else:
            statement = raw.split("Standard:\n", 1)[1]
        if subject == "ELA" and (code.startswith(("WHST.", "RH.", "RST."))
                                 or re.match(r"\((Begins in grade|Not applicable)", statement, re.I)):
            continue
        yield GRADES[lo:hi+1], code, statement


def _georgia(body, subject, url):
    package = json.loads(body)
    document = package["CFDocument"]
    if (document["creator"] != "Georgia Department of Education" or document["adoptionStatus"] != "Adopted"
            or url.rsplit("/", 1)[-1] != document["identifier"]):
        raise ValueError("Unexpected CASE publisher, document identity or adoption status")
    items = {c["identifier"]: c for c in package["CFItems"]}
    if len(items) != len(package["CFItems"]):
        raise ValueError("Duplicate CASE item")
    parents = {}
    for a in package["CFAssociations"]:
        if a["associationType"] == "isChildOf":
            node = a["originNodeURI"]["identifier"]
            if node in parents:
                raise ValueError("Ambiguous CASE parent")
            parents[node] = a["destinationNodeURI"]["identifier"]
    courses = dict(zip(_GA_COURSES[subject].split(), GRADES))
    for row in items.values():
        if row.get("CFItemType") != ("Standard" if subject == "ELA" else "Content Standard"):
            continue
        ancestor, seen = row, set()
        while ancestor and ancestor.get("CFItemType") != "Course":
            key = ancestor["identifier"]
            if key in seen:
                raise ValueError("Cycle in CASE hierarchy")
            seen.add(key)
            ancestor = items.get(parents.get(key))
        if not ancestor:
            continue
        grade = courses.get(ancestor.get("humanCodingScheme") or ancestor["identifier"])
        if not grade:
            continue
        code = row.get("humanCodingScheme", "")
        if (subject == "Social Studies" and not code.startswith("SS" + grade)) or (
                subject == "Math" and code.endswith(".MP")):
            continue  # Exclude shared skills, literacy strands and practice headings.
        expected = ["KG" if grade == "K" else grade.zfill(2)]
        if row.get("educationLevel") != expected or ancestor.get("educationLevel") != expected:
            raise ValueError(f"{code}: conflicting CASE course and standard grades")
        yield (grade,), code, row["fullStatement"]
    yield from georgia_high_school(subject, document, items, parents)


_NJ_ELA = re.compile(r"^((?:RL|RI|W|SL|L)\.\s*[A-Z]+\.\s*(K|[1-8]|9-10|11-12)\.\d+)\.?\s*(.*)$")
_NJ_SCIENCE = re.compile(r"^((K-2|3-5|K|[1-5]|MS|HS)-[A-Z]{2,3}\d-\d+)\s*(.+)$")
_BANDS = {"MS": GRADES[6:9], "HS": GRADES[9:], "K-2": GRADES[:3],
          "3-5": GRADES[3:6], "9-10": GRADES[9:11], "11-12": GRADES[11:]}


def _new_jersey(body, subject):
    with ZipFile(BytesIO(body)) as doc:
        root = ElementTree.fromstring(doc.read("word/document.xml"))
    started = subject == "ELA"  # Science has a sample expectation before kindergarten.
    pattern = _NJ_ELA if subject == "ELA" else _NJ_SCIENCE
    for p in root.findall(".//{*}p"):
        line = "".join(t.text or "" for t in p.findall(".//{*}t")).strip()
        if line.startswith("K-PS2-1"):
            started = True
        if started and (m := pattern.match(line.replace("–", "-"))):
            yield _BANDS.get(m[2], (m[2],)), re.sub(r"\s+", "", m[1]), line[m.start(3):]


def _oregon(body):
    import pymupdf

    code = re.compile(r"^([K1-8])\.[A-Z]+\.[A-Z]\.\d+$")
    heading = re.compile(r"^(?:[K1-8]\.[A-Z]+\.[A-Z]\b|.*\([K1-8]\.[A-Z]+\))")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for page in doc:
            lines = [line.strip() for line in page.get_text().splitlines()]
            for index, line in enumerate(lines):
                if not (match := code.fullmatch(line)):
                    continue
                words = []
                for text in lines[index+1:]:
                    if heading.match(text):
                        break
                    if text:
                        words.append(text)
                yield (match[1],), line, " ".join(words)



_CO_CONTENT = {
    "ELA": ("Reading, Writing, and Communicating", "RW"),
    "Math": ("Mathematics", "MA"),
    "Science": ("Science", "SC"),
    "Social Studies": ("Social Studies", "SS"),
}
_CO_GRADE = dict(zip(
    ("Kindergarten", "First Grade", "Second Grade", "Third Grade", "Fourth Grade", "Fifth Grade",
     "Sixth Grade", "Seventh Grade", "Eighth Grade", "Middle School", "High School",
     "Ninth / Tenth Grade Band", "Eleventh / Twelfth Grade Band"),
    (*GRADES[:9], "MS", "HS", "H1", "H2"), strict=True,
))
_CO_BANDS = {**_BANDS, "H1": GRADES[9:11], "H2": GRADES[11:]}


def _colorado(body, subject):
    """One GLE, often repeated on many evidence, inquiry and skills rows."""
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    title, prefix = _CO_CONTENT[subject]
    known = {}
    try:
        rows = book.active.values
        if next(rows)[8:10] != ("Grade Level Expectation", "GLE Code"):
            raise ValueError("Expected Colorado grade-level expectations")
        for row in rows:
            if row[0] != title:
                raise ValueError("Unexpected Colorado subject")
            if row[1] == "Preschool" or (subject == "Math" and row[1] == "High School"):
                continue  # The agency lists a separate high school math revision.
            grade, text, code = _CO_GRADE.get(row[1]), row[8], row[9]
            if not grade or not code.startswith(f"{prefix}.{grade}."):
                raise ValueError(f"{code}: conflicting Colorado grade or subject")
            number = code[3:] if subject == "Math" else code.rsplit(".", 1)[1]
            if not text.startswith(number + ". ") or known.setdefault(code, text) != text:
                raise ValueError(f"{code}: inconsistent Colorado expectation")
    finally:
        book.close()
    for code, text in known.items():
        grade = code.split(".")[1]
        yield _CO_BANDS.get(grade, (grade,)), code, text.split(". ", 1)[1]


def _oregon_science(body):
    """Use the grade tabs. The combined sheet mislabels grade 1 engineering as kindergarten."""
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    tabs = {f"Grade {g}": g for g in GRADES[:6]}
    tabs.update({"Middle School": "MS", "High School": "HS"})
    try:
        for name, grade in tabs.items():
            for row in book[name].values:
                if not row[2] or row[2] == "Standard Code":
                    continue
                code = row[2].strip()
                if str(row[1]).strip() != grade or not re.fullmatch(rf"{grade}\.[A-Z]+\d\.\d+", code):
                    raise ValueError(f"{code}: conflicting Oregon grade")
                # The legend identifies trailing marks for engineering, climate and changed wording.
                yield _BANDS.get(grade, (grade,)), code, row[5].strip().rstrip("*^†")
    finally:
        book.close()


def _blocks(body, first, last):
    """Read the publisher's text blocks, dropping layout-only line breaks."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in range(first, last+1):
            yield number, [" ".join(b[4].split()) for b in doc[number-1].get_text("blocks") if b[4].strip()]


def _north_dakota_science(body):
    """The official PDF has distinct high school identifiers missing from the CASE package."""
    engineering = {}
    for page, blocks in _blocks(body, 17, 247):
        text = " ".join(blocks)
        _, section, after = text.partition("Performance Standard ")
        if not section:
            continue
        if page == 39:
            # This page stores its statement before the label, after the appendix link, in reading order.
            if after != "1-ESS1-2" or not blocks[-2].endswith("Performance Standard"):
                raise ValueError("Unexpected layout for 1-ESS1-2")
            after += " " + blocks[-2].removesuffix("Performance Standard").strip()
        entry = re.split(r"Clarification Statement|Assessment Boundary|Disciplinary Core Idea", after, 1)[0].strip()
        match = re.fullmatch(r"((K-2|K|[1-5]|MS|HS)-[A-Z]+\d-\d+) (.+\.)", entry)
        if not match:
            raise ValueError(f"Unexpected North Dakota performance standard on page {page}")
        code, grade, statement = match.groups()
        if grade == "K-2":
            # Each of the three engineering pages is printed in all three grades.
            repeated = engineering.setdefault(code, [])
            repeated.append(statement)
            if len(repeated) > 1:
                continue
        yield _BANDS.get(grade, (grade,)), code, statement
    if len(engineering) != 3 or any(len(v) != 3 or len(set(v)) != 1 for v in engineering.values()):
        raise ValueError("Inconsistent North Dakota engineering expectations")


def _oklahoma_science(body):
    """The K–8 expectation is a complete block above its clarification and assessment bounds."""
    for page, blocks in _blocks(body, 11, 118):
        for i, block in enumerate(blocks):
            if match := re.fullmatch(r"(([K1-8])\.[A-Z]+\d\.\d+) (.+)", block):
                code, grade, text = match.groups()
                # The asterisk is the publication's engineering marker. 8.LS1.4 lacks a final period.
                text = text.removesuffix("*")
                if (not blocks[i+1].startswith("Clarification Statement")
                        or (not text.endswith(".") and code != "8.LS1.4")):
                    raise ValueError(f"Unexpected Oklahoma science layout on page {page}")
                yield (grade,), code, text


def _lines(body, first, last):
    """Preserve column placement to separate source identifiers from prose and cross-references."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in range(first, last+1):
            for block in doc[number-1].get_text("dict", flags=0)["blocks"]:
                for line in block["lines"]:
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    if text:
                        yield number, line["bbox"][0], text


_SCIENCE_CODE = re.compile(r"^((K-2|3-5|K|[1-5]|MS|HS)-[A-Z]+\d-\d+)\b\s*(.*)")


def _wyoming_science(body):
    # An engineering identifier can contain a band but occurs under a single grade heading.
    heading = re.compile(r"^(Kindergarten|Grade [1-5]|Middle School|High School) Science Content")
    source_grade = {"Kindergarten": "K", "Middle School": "MS", "High School": "HS"}
    grade = None
    lines = iter(_lines(body, 2, 14))
    for page, _, line in lines:
        if match := heading.match(line):
            grade = source_grade.get(match[1], match[1][-1])
        if match := _SCIENCE_CODE.match(line):
            code, band, text = match.groups()
            if grade != band and grade not in _BANDS.get(band, ()):
                raise ValueError(f"{code}: conflicting Wyoming grade")
            while not text.endswith("."):
                n, _, tail = next(lines, (None, None, ""))
                if n != page or tail.startswith("•") or _SCIENCE_CODE.match(tail):
                    raise ValueError(f"{code}: incomplete Wyoming statement")
                text += " " + tail
            yield _BANDS.get(grade, (grade,)), code, text


def _south_dakota_science(body):
    # A reference to another expectation inside an alignment note is in the right column.
    copies = {}
    rows = list(_lines(body, 11, 40))
    for i, (_, x, line) in enumerate(rows):
        if x > 80 or not (match := _SCIENCE_CODE.match(line)):
            continue
        code, band, text = match.groups()
        for _, left, tail in rows[i+1:]:
            if left < 80 or "(SEP" in text or "Alignment may" in text:
                break
            text += " " + tail
        text = re.split(r"\(SEP|Alignment may", text, 1)[0].strip()
        if not text.endswith("."):
            raise ValueError(f"{code}: incomplete South Dakota performance expectation")
        if band in ("K-2", "3-5"):
            repeated = copies.setdefault(code, [])
            repeated.append(text)
            if len(repeated) > 1:
                continue
        yield _BANDS.get(band, (band,)), code, text
    if len(copies) != 6 or any(len(v) != 3 or len(set(v)) != 1 for v in copies.values()):
        raise ValueError("Inconsistent South Dakota engineering expectations")


def _south_dakota_ela(body):
    # Page 62 finishes 11-12.SL.6. Cross-disciplinary literacy starts on page 63.
    code = re.compile(r"(K|[1-8]|9-10|11-12)\.(?:RL|RI|RF|W|SL|L)\.\d+")
    rows = []
    for page, left, line in _lines(body, 7, 62):
        if 36 <= page <= 40:
            # Grade 6 prints 5.RI.5 again on page 37. Never guess its intended identifier.
            continue
        if line.startswith("Adopted April") or "South Dakota English Language Arts Standards |" in line:
            continue
        if left < 81:
            if match := code.fullmatch(line):
                rows.append((match[1], line, []))
            elif not (line.endswith(("Standards", "Grade")) or line == "Kindergarten"):
                raise ValueError("Unexpected South Dakota ELA identifier")
        else:
            rows[-1][2].append(line)
    for grade, name, words in rows:
        text = " ".join(words)
        if not text.startswith(("Not applicable to literature", "Begins in grade")):
            yield _BANDS.get(grade, (grade,)), name, text


def _kansas_science(body):
    """Only numbered performance expectations, before the brackets with assessment guidance."""
    import pymupdf

    code = re.compile(r"^((K-2|3-5|K|[1-5]|MS|HS)-[A-Z]+\d-\d+)\.\s*(.*)")
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in range(4, len(doc)):
            lines = [s.strip() for s in doc[number].get_text().splitlines() if s.strip()]
            for i, line in enumerate(lines):
                if match := code.match(line):
                    name, band, text = match.groups()
                    for tail in lines[i+1:]:
                        if ("[" in text or code.match(tail) or "The performance expectations" in tail
                                or "Science and Engineering Practices" in tail):
                            break
                        text += " " + tail
                    text = text.split("[", 1)[0].strip().removesuffix("*")
                    if not text.endswith("."):
                        raise ValueError(f"{name}: incomplete Kansas performance expectation")
                    yield _BANDS.get(band, (band,)), name, text


# Inclusive PDF pages, counting the cover. Skip the progressions, grade-level reading
# examples and high school math courses. Check each printed code against its grade's section.
_FL_PAGES = {
    "ELA": ((27, 33), (36, 41), (44, 49), (52, 57), (61, 66), (70, 75), (79, 83),
            (87, 91), (96, 100), (105, 110), (115, 119), (126, 131), (137, 142)),
    "Math": ((18, 23), (24, 30), (31, 38), (39, 48), (49, 59), (60, 70), (72, 82), (83, 91), (92, 100)),
}


def _florida_pages(body, subject):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for grade, (first, last) in zip(GRADES, _FL_PAGES[subject]):
            for number in range(first, last + 1):
                rows = []
                flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
                for block in doc[number - 1].get_text("dict", flags=flags)["blocks"]:
                    for line in block.get("lines", []):
                        spans = line["spans"]
                        text = "".join(s["text"] for s in spans).strip()
                        if text and line["bbox"][1] < 720:
                            first_span = next(s for s in spans if s["text"].strip())
                            rows.append((round(line["bbox"][0]), round(first_span["size"]), first_span["flags"], text))
                yield grade, number, rows


def _florida(body, subject):
    """B.E.S.T. benchmark wording, including lettered clauses. Never append examples or clarifications."""
    prefix = "ELA" if subject == "ELA" else "MA"
    pattern = re.compile(rf"^({prefix}\.(K|[1-9]|1[012])\.[A-Z]+\.\d+\.\d+)\b:?\s*(.*)")
    for grade, number, lines in _florida_pages(body, subject):
        for i, (_, size, flags, line) in enumerate(lines):
            if not (match := pattern.match(line)):
                continue
            code, printed_grade, text = match.groups()
            if printed_grade != grade or (size, flags) != (12, 4):
                raise ValueError(f"{code}: unexpected Florida grade or benchmark style on page {number}")
            numerator = None
            for x, size, flags, tail in lines[i + 1:]:
                if tail.startswith(prefix + "."):
                    break
                # The last line of this ELA benchmark is set in the smaller guidance font.
                if number == 127 and code == "ELA.11.R.2.3" and (size, flags) == (11, 4):
                    text += " " + tail
                    break
                if subject == "Math":
                    # A centered section heading follows the last benchmark on page 30.
                    if x > 180 and size == 12:
                        break
                    # Four stacked fractions on pages 41 and 78. The extractor places the
                    # numerator on a line of its own, followed by the denominator and prose.
                    if size == 9 and flags == 4:
                        if numerator is None:
                            if tail not in ("1", "𝑚", "𝑎"):
                                raise ValueError(f"{code}: unexpected numerator")
                            numerator = tail
                        else:
                            if tail[0] != ("𝑏" if numerator == "𝑎" else "𝑛"):
                                raise ValueError(f"{code}: unexpected denominator")
                            text += " " + numerator + "/" + tail
                            numerator = None
                        continue
                if (size, flags) != (12, 4):
                    break
                text += ("" if text.endswith("-") else " ") + tail
            text = " ".join(text.split())
            # Page 99 omits a terminal period. Do not supply one.
            if numerator or (not text.endswith((".", ".”")) and code != "ELA.8.C.5.2"):
                raise ValueError(f"{code}: incomplete Florida benchmark on page {number}")
            yield (grade,), code, text


# Ohio's 2017 PDFs use different layouts. Read only the grade sections, including
# lettered clauses, inline examples and printed equations. Skip running heads.
_OH_MATH_PAGES = ((10, 11), (14, 15), (18, 20), (23, 26), (29, 32), (35, 38), (41, 44), (47, 50), (53, 55))
_OH_ELA_CODE = re.compile(r"^((?:RL|RI|RF|W|SL|L)\. *(K|[1-8]|9-10|11-12)\. *\d+)\b\s*(.*)")
_OH_MATH_CODE = re.compile(r"^(([K1-8])\.[A-Z]+\.\d+)\b\s*(.*)")


def _ohio_lines(body, pages):
    import pymupdf

    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in pages:
            for block in doc[number - 1].get_text("dict", flags=flags)["blocks"]:
                for line in block.get("lines", []):
                    spans = line["spans"]
                    first = next((s for s in spans if s["text"].strip()), None)
                    if first:
                        yield number, round(line["bbox"][0]), round(first["size"], 1), first["flags"], spans


def _ohio_statement(code, lines):
    text = " ".join(" ".join(lines).split())
    # Hyphenated line breaks, unlike suspended compounds ("two- or three-").
    text = re.sub(r"(?<=\w)- (?!and |or )(?=\w)", "-", text)
    if not text or "\x00" in text or (code != "SL.6.2" and not text.endswith((".", "?", ")", "”", '"'))):
        raise ValueError(f"{code}: incomplete Ohio statement")
    return text


def _ohio_ela(body):
    """A table cell follows its code in PDF reading order, including indented subparts."""
    columns = {41: ("K", "3", "6", "9-10"), 284: ("1", "4", "7"), 532: ("2", "5", "8"), 401: ("11-12",)}
    groups = []
    for page, x, size, _, spans in _ohio_lines(body, range(15, 63)):
        if size != 10 or x == 36:
            continue  # Section headings, introductions, page numbers and notes.
        line = "".join(s["text"] for s in spans).strip()
        if page == 26:
            line = line.replace("RI.8 10 ", "RI.8.10 ")
        if match := _OH_ELA_CODE.match(line):
            code, grade, start = match.groups()
            # The foundational skills table on p. 29 has only K and grade 1.
            expected = ("1",) if page == 29 and x == 401 else columns.get(x, ())
            if grade not in expected:
                raise ValueError(f"{code}: unexpected Ohio grade column on page {page}")
            groups.append((page, x, grade, code.replace(" ", ""), [start]))
        else:
            if not groups or page != groups[-1][0] or x - groups[-1][1] not in (0, 10, 18, 23, 36):
                raise ValueError(f"Unexpected Ohio ELA continuation on page {page}")
            groups[-1][4].append(line)
    for _, _, grade, code, parts in groups:
        text = _ohio_statement(code, parts)
        if not text.startswith(("(Begins in grade ", "(Not applicable to literature")):
            yield _BANDS.get(grade, (grade,)), code, text


def _ohio_math_line(page, spans):
    parts = []
    for span in spans:
        text = span["text"]
        if round(span["size"]) == 7 and text.strip() == "G":
            continue  # Glossary marker, not a variable. Beside fractions its flag can be missing.
        if page == 53 and span["flags"] & 1 and text.strip() in {"-5", "-3", "8", "9"}:
            # Exponents in 8.EE.1 and 8.EE.3. Keep fraction numerators on the baseline.
            text = text.translate(str.maketrans("-3589", "⁻³⁵⁸⁹"))
        parts.append(text)
    return "".join(parts).strip()


def _ohio_math(body):
    pages = {n: g for g, (first, last) in zip(GRADES, _OH_MATH_PAGES) for n in range(first, last + 1)}
    groups = []
    active = None
    for page, _, size, flags, spans in _ohio_lines(body, pages):
        line = _ohio_math_line(page, spans)
        if match := _OH_MATH_CODE.match(line):
            code, grade, start = match.groups()
            if grade != pages[page]:
                raise ValueError(f"{code}: wrong Ohio grade on page {page}")
            active = [start]
            groups.append((grade, code, active))
        elif size == 9 or (flags & 16 and not re.match(r"^[a-z]\.\s", line)):
            active = None  # A bold heading ends the standard. Bold subpart labels continue it.
        elif active is not None:
            active.append(line)
    for grade, code, parts in groups:
        if code == "7.SP.4" and parts == ["[Deleted standard]"]:
            continue
        # Empty answer boxes are vector paths on p. 14 and unmapped glyphs on p. 23.
        if code == "1.OA.8":
            parts = [" ".join(parts).replace("8 + = 11; 5 = − 3; 6 + 6 = .", "8 + □ = 11; 5 = □ − 3; 6 + 6 = □.")]
        if code == "3.OA.4":
            parts = [part.replace("\x00=", "□ =").replace("\x00", "□").replace("□ .", "□.") for part in parts]
        text = _ohio_statement(code, parts)
        if code in ("1.OA.8", "3.OA.4") and text.count("□") != 3:
            raise ValueError(f"{code}: missing Ohio answer boxes")
        yield (grade,), code, text


# Nebraska prints topics, standards and lettered indicators together. Compare
# only the numbered parent standards from the K–8 grade sections of the PDF.
_NE_GRADES = {page: grade for grade, (first, last) in zip(
    GRADES[:9], ((10, 11), (12, 13), (14, 15), (16, 18), (19, 21), (22, 23), (24, 26), (27, 29), (30, 32)),
    strict=True) for page in range(first, last + 1)}
NE_PARENT = re.compile(r"SC\.([K1-8])\.\d+\.\d+")


def _nebraska_pages(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for number in _NE_GRADES:
            # Page 12 stores introductory text after the standards in file order.
            flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
            blocks = doc[number - 1].get_text("dict", flags=flags)["blocks"]
            lines = [line for block in blocks for line in block.get("lines", ())]
            rows = []
            for line in sorted(lines, key=lambda row: (row["bbox"][1], row["bbox"][0])):
                text = "".join(s["text"] for s in line["spans"] if round(s["size"]) == 11 and s["color"] == 0)
                if text.strip():
                    rows.append(" ".join(text.split()))
            yield number, rows


def _nebraska_science(body):
    for page, lines in _nebraska_pages(body):
        for i, line in enumerate(lines):
            code, _, text = line.partition(" ")
            if not (match := NE_PARENT.fullmatch(code)):
                continue
            if match[1] != _NE_GRADES[page]:
                raise ValueError(f"{code}: conflicting Nebraska grade on page {page}")
            for tail in lines[i+1:]:
                if tail.startswith("SC."):
                    break
                text += ("" if text.endswith("-") else " ") + tail
            if not text.endswith("."):
                raise ValueError(f"{code}: incomplete Nebraska science standard")
            yield (match[1],), code, text


# Kentucky gives each performance expectation its own page. Page 224 continues
# the supporting material for HS-ESS2-4. The other gaps are section overviews.
_KY_SECTIONS = (
    ("K", 16, 25), ("1", 27, 35), ("2", 37, 47), ("K-2", 49, 51),
    ("3", 53, 66), ("4", 68, 82), ("5", 84, 96), ("3-5", 98, 100),
    ("6", 102, 118), ("7", 120, 138), ("8", 140, 158), ("MS", 160, 163),
    ("HS", 166, 223), ("HS", 225, 237),
)


def _kentucky_expectation(page, raw, band):
    heading, marker, _ = raw.partition("Clarification Statement:")
    # Preserve the hyphen in the line-wrapped compound on PDF page 229.
    heading = " ".join(re.sub(r"-[ \t]*\r?\n\s*", "-", heading).split())
    match = re.fullmatch(r"(\d+) ([\w-]+-(?:PS|LS|ESS|ETS)\d-\d+)\. (.+\.)\s*\*?", heading)
    if not marker or not match or int(match[1]) != page - 1 or match[2].rsplit("-", 2)[0] != band:
        raise ValueError(f"Kentucky science page {page}: incomplete expectation or conflicting grade")
    return _BANDS.get(band, (band,)), match[2], match[3]


def _kentucky_science(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for band, first, last in _KY_SECTIONS:
            for page in range(first, last + 1):
                yield _kentucky_expectation(page, doc[page - 1].get_text(), band)


def _iowa_science(body):
    """The agency's individual grade tabs and four high school strands."""
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    try:
        for tab in book:
            if tab.title == "Standards":
                continue
            rows = tab.values
            if next(rows)[:2] != ("Standard Code", "Iowa Academic Standard in Science"):
                raise ValueError("Unexpected Iowa science headings")
            band = "K" if tab.title == "Kindergarten" else tab.title[:2] if tab.title.startswith("HS ") else tab.title[0]
            for code, text, *_ in rows:
                if not code.startswith(band + "-") or (band == "HS" and not code.startswith("HS-" + tab.title[3:])):
                    raise ValueError(f"{code}: conflicting Iowa science grade or strand")
                yield _BANDS.get(band, (band,)), code, text
    finally:
        book.close()


_IA_SOCIAL_PAGES = ((15, 20), (21, 28), (30, 38), (40, 44), (45, 51),
                    (52, 61), (62, 85), (87, 104), (105, 122))


def _iowa_social(body):
    """The numbered statement column only. The companion sheet repeats SS.7.33."""
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for grade, (first, last) in zip(GRADES[:9], _IA_SOCIAL_PAGES, strict=True):
            for page in range(first, last + 1):
                for block in doc[page - 1].get_text("blocks"):
                    if not (110 <= block[0] < 160 and block[4].startswith("SS.")):
                        continue
                    code, _, text = " ".join(re.sub(r"-[ \t]*\n", "-", block[4]).split()).partition(" ")
                    if not code.startswith(f"SS.{grade}."):
                        raise ValueError(f"{code}: conflicting Iowa social studies grade")
                    yield (grade,), code.removesuffix("."), text


def _michigan_science(body):
    """Agency-specific supplements retain the printed MI suffix, including a wrapped one."""
    import pymupdf

    rows = []
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for page in range(7, 26):
            for block in doc[page - 1].get_text("dict")["blocks"]:
                for line in block.get("lines", ()):
                    text = "".join(s["text"] for s in line["spans"]
                                   if (s["font"] in ("Verdana", "Verdana-Bold") and round(s["size"], 1) == 10.5)
                                   or (s["font"] == "Verdana" and round(s["size"]) == 11)).strip()
                    if not text or text == "Engineering, Technology, and Applications of Science (ETS)":
                        continue
                    if m := _SCIENCE_CODE.match(re.sub(r"(\d)MI\b", r"\1 MI", text)):
                        rows.append([m[1], m[2], m[3]])
                    elif rows:
                        rows[-1][2] += " " + text
    yield from _michigan_rows(rows)


def _michigan_rows(rows):
    seen = {}
    for code, band, raw in rows:
        text = " ".join(raw.split()).rstrip(" *")
        if text.startswith("MI "):
            code, text = code + "MI", text[3:]
        if not text.endswith(".") and code != "4-ESS2-1":  # PDF page 12 omits the period.
            raise ValueError(f"{code}: incomplete Michigan expectation")
        if code in seen:
            if band not in ("K-2", "3-5") or seen[code] != text:
                raise ValueError(f"{code}: unexpected Michigan repetition")
            continue
        seen[code] = text
        yield _BANDS.get(band, (band,)), code, text


# PDF page numbers, including the title pages. DC assigns secondary courses
# separately, so the high school section beginning on page 100 is excluded.
_DC_GRADES = ((22, 26, 27), (28, 32, 35), (33, 38, 32), (41, 45, 42), (48, 54, 54),
              (56, 64, 56), (67, 76, 68), (78, 88, 80), (91, 99, 67))
_DC_CODE = re.compile(r"^([K0-9]+\.\d+)(?=\s|$)", re.MULTILINE)
_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi"})


def _dc_grade(blocks, grade, last_number):
    # Grade 3 includes several numbered expectations in the same text block,
    # sometimes preceded by the introduction. Page 59 jumps from 5.21 to 5.23.
    expected = [f"{grade}.{n}" for n in range(1, last_number + 1)
                if not (grade == "5" and n == 22)]
    rows = []
    for block in blocks:
        parts = _DC_CODE.split(block.translate(_LIGATURES))
        for code, raw in zip(parts[1::2], parts[2::2], strict=True):
            # Keep the space in "short- and" on p. 87. Join only the wrapped
            # compound on p. 36 and omit the marker for the note on p. 35.
            if code == "2.17":
                raw = raw.replace("text-\nbased", "text-based")
            text = " ".join(raw.split())
            if code == "2.9":
                text = text.removesuffix(" *")
            if not text:
                raise ValueError(f"{code}: DC statement is empty")
            rows.append(((grade,), code, text))
    if [code for _, code, _ in rows] != expected:
        raise ValueError(f"DC grade {grade}: review numbering and page boundaries")
    yield from rows


def _dc_social(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for grade, (first, last, count) in zip(GRADES[:9], _DC_GRADES, strict=True):
            blocks = (b[4] for p in range(first - 1, last) for b in pdf[p].get_text("blocks") if b[6] == 0)
            yield from _dc_grade(blocks, grade, count)


_MN_STRANDS = {
    "Reading": ("1", "R"),
    "Writing": ("2", "W"),
    "Listening, Speaking, Viewing and Exchanging Ideas": ("3", "LSVEI "),
}


def _minnesota_ela(body):
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    try:
        # A formatted but empty column near the far edge of this sheet otherwise
        # expands each five-field record to more than 16,000 cells.
        rows = book["K-12 ELA Benchmarks"].iter_rows(max_col=5, values_only=True)
        if next(rows, None) != ("Grade", "Strand", "Anchor Standard", "Code", "Benchmark"):
            raise ValueError("Unexpected Minnesota ELA headings")
        for grade, strand, anchor, code, benchmark in rows:
            if grade == "end of worksheet":
                if benchmark != "February 2024 (Corrected)" or any(any(line) for line in rows):
                    raise ValueError("Check Minnesota ELA edition and worksheet extent")
                return
            match = re.fullmatch(r"(\d+)\.(\d)\.(\d+)\.\d+", str(code))
            if (not match or grade not in ("K", *range(1, 11), "11–12") or strand not in _MN_STRANDS
                    or not isinstance(anchor, str) or not isinstance(benchmark, str) or not benchmark.strip()):
                raise ValueError(f"{code}: incomplete Minnesota ELA benchmark")
            number, prefix = _MN_STRANDS[strand]
            grades = ("11", "12") if grade == "11–12" else (str(grade),)
            index = GRADES.index(grades[0])
            if (match[1] != str(index) or match[2] != number or not anchor.startswith(prefix + match[3] + " ")):
                raise ValueError(f"{code}: inconsistent Minnesota grade, strand or anchor")
            note = " ".join(benchmark.split())
            if note == "No benchmark at this grade level.":
                continue
            if note.startswith("Benchmark"):
                # The source includes both “begin” and “begins”.
                marker = re.fullmatch(r"Benchmarks (begins?|end) in grade ([123])\.", note)
                if marker and (index > int(marker[2]) if marker[1] == "end" else index < int(marker[2])):
                    continue
                raise ValueError(f"{code}: unexpected benchmark availability note")
            yield grades, code, benchmark
        raise ValueError("Missing Minnesota ELA worksheet footer")
    finally:
        book.close()


_SUBJECT_READERS = {
    ("OK", "Social Studies"): oklahoma_social,
    ("UT", "Math"): utah_math,
    ("AL", "Math"): alabama_math,
    ("LA", "Math"): louisiana_math,
    ("AR", "Science"): arkansas_science,
    ("NV", "ELA"): nevada_ela,
    ("NV", "Math"): nevada_math,
    ("ME", "Social Studies"): maine_social,
    ("WY", "Math"): wyoming_math,
    ("WA", "ELA"): washington_ela,
    ("OR", "ELA"): oregon_ela,
    ("AR", "Social Studies"): arkansas_social,
    ("KS", "Social Studies"): kansas_social,
    ("HI", "Social Studies"): hawaii_social,
    ("HI", "ELA"): hawaii_ela,
    ("MT", "Science"): montana_science,
    ("NM", "Social Studies"): new_mexico_social,
    ("NH", "Social Studies"): new_hampshire_social,
    ("MT", "Social Studies"): montana_social,
    ("CT", "Math"): connecticut_math,
    ("MN", "Science"): minnesota_science,
    ("NC", "Social Studies"): north_carolina_social,
    ("CT", "ELA"): connecticut_ela,
    ("PA", "Social Studies"): pennsylvania_social,
    **NC_READERS,
    **MASSACHUSETTS_READERS,
    ("WY", "Social Studies"): wyoming_social,
    **PENNSYLVANIA_READERS,
    **WISCONSIN_SOCIAL_READERS,
    ("IL", "Math"): illinois_math,
    ("IL", "ELA"): illinois_ela,
    **DELAWARE_READERS,
    **VERMONT_READERS,
    ("WY", "ELA"): wyoming_ela,
    **ILLINOIS_READERS,
    **MINNESOTA_MATH_READERS,
    ("WI", "Math"): wisconsin_math,
    ("WI", "Science"): wisconsin_science,
    **NEW_JERSEY_MATH_READERS,
    **MIDWEST_READERS,
    **VIRGINIA_READERS,
    **MOUNTAIN_READERS,
    **WESTERN_READERS,
    **ATLANTIC_READERS,
    **DAKOTA_READERS,
    ("ND", "Social Studies"): north_dakota_social,
    **NEW_ENGLAND_READERS,
    **OHIO_READERS,
    **SOUTH_READERS,
    **SOUTHERN_READERS,
    **MINNESOTA_READERS,
    **GULF_READERS,
    **INDIANA_READERS,
    **HOOSIER_READERS,
    **APPALACHIA_READERS,
    **NORTH_READERS,
    **EASTERN_READERS,
    ("NY", "Social Studies"): new_york_social,
    **COASTAL_READERS,
    **NORTHEAST_READERS,
    **PLAINS_READERS,
    **WEST_READERS,
    ("AL", "ELA"): alabama_ela,
    ("AL", "Social Studies"): alabama_social,
    ("WA", "Math"): washington_math,
    ("DC", "Social Studies"): _dc_social,
    ("MN", "ELA"): _minnesota_ela,
    ("IA", "Science"): _iowa_science,
    ("IA", "Social Studies"): _iowa_social,
    ("MI", "Science"): _michigan_science,
    ("KY", "Science"): _kentucky_science,
    ("NE", "Science"): _nebraska_science,
    ("OH", "Math"): _ohio_math,
    ("OH", "ELA"): _ohio_ela,
    ("OR", "Math"): _oregon,
    ("OR", "Science"): _oregon_science,
    ("ND", "Science"): _north_dakota_science,
    ("NC", "ELA"): nc_ela_2017,
    ("WY", "Science"): _wyoming_science,
    ("OK", "Science"): _oklahoma_science,
    ("OK", "ELA"): ok_ela_2021,
    ("SD", "Science"): _south_dakota_science,
    ("SD", "ELA"): _south_dakota_ela,
    ("KS", "Science"): _kansas_science,
}


def statements(state, subject, url, body, *, topics=None, corrections=None, grade_band=None, kindergarten_file=None, publisher=None,
               grade_guides=None):
    """Return the explicitly covered grades, preserving band membership and source wording."""
    if (state, subject) == ("NM", "Science"):
        rows = new_mexico(body, topics)
    elif (state, subject) == ("MT", "ELA"):
        rows = montana_ela(body, publisher)
    elif (state, subject) == ("NM", "ELA"):
        from scripts.standards_nm_ela import new_mexico_ela

        rows = new_mexico_ela(body, publisher)
    elif (state, subject) == ("OR", "ELA") and url.endswith("/ODE_2019_ELA_Standards%20-%20Grade%20%28K12%29.pdf"):
        from scripts.standards_oregon_courses import high_school_ela

        rows = high_school_ela(body)
    elif (state, subject) == ("OR", "Social Studies"):
        from itertools import chain
        from scripts.standards_or_kindergarten import kindergarten

        rows = chain(_SUBJECT_READERS[state, subject](body), kindergarten(body, kindergarten_file))
    elif (state, subject) == ("UT", "Social Studies") and url == (
        "https://schools.utah.gov/curr/socialstudies/utah_core_standards/UtahCoreStandardsforSocialStudiesGrades712.pdf"
    ):
        from scripts.standards_ut_secondary import utah_secondary

        rows = utah_secondary(body, grade_guides)
    elif (state, subject) == ("NJ", "Social Studies"):
        from itertools import chain
        from scripts.standards_nj_high_social import high_school

        rows = chain(_SUBJECT_READERS[state, subject](body), high_school(body, grade_band))
    elif (state, subject) == ("SC", "Social Studies"):
        rows = south_carolina_social(body, corrections)
    elif url.startswith("https://www.thecorestandards.org/"):
        from scripts.standards_ccss import COMMON_CORE_READERS
        from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

        name = f"{state.lower()}-ccss-{subject.lower()}-2010"
        if REFERENCE.get((state, "K", subject)) != name or PUBLICATIONS[name].url != url:
            raise ValueError(f"{state}: missing state adoption reference")
        rows = COMMON_CORE_READERS[subject](body)
    elif subject == "Science" and url == "https://www.nextgenscience.org/sites/default/files/AllTopic.pdf":
        from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

        name = REFERENCE.get((state, "K", subject))
        if not name or PUBLICATIONS[name].url != url:
            raise ValueError(f"{state}: missing state adoption reference")
        rows = ngss(body)
    elif (state, subject) == ("OR", "Math") and url.endswith("/2021%20High%20School%20Mathematics.pdf"):
        rows = high_school_math(body)
    elif (state, subject) == ("FL", "Math") and url.endswith("#page=124"):
        rows = florida_high_math(body)
    elif reader := _SUBJECT_READERS.get((state, subject)):
        rows = reader(body)
    elif state == "FL":
        rows = _florida(body, subject)
    elif state == "GA":
        rows = _georgia(body, subject, url)
    else:
        rows = {"CA": _california, "NJ": _new_jersey, "CO": _colorado}[state](body, subject)
    out, seen = {}, set()
    for grades, code, statement in rows:
        code = code.strip().replace("–", "-")
        for grade in grades:
            current = out.setdefault(grade, {})
            identity = grade, code.upper()
            if grade not in GRADES or not code or not statement.strip() or identity in seen:
                raise ValueError(f"{state} {subject} {grade} {code}: missing or duplicate standard")
            seen.add(identity)
            current[code] = statement.strip()
    if not out:
        raise ValueError(f"{state} {subject}: no statements found")
    return out
