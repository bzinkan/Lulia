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


def statements(state, subject, url, body):
    """Return the explicitly covered grades, preserving band membership and source wording."""
    if state == "OR" and subject == "Math":
        rows = _oregon(body)
    elif state == "GA":
        rows = _georgia(body, subject, url)
    else:
        rows = {"CA": _california, "NJ": _new_jersey}[state](body, subject)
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
