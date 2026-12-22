"""Read public Indiana grade lists and check the distinct 2026 social studies course files offline.

IDOE's course links still carry Draft PDF titles. The May 15 adoption announcement
and implementation schedule (page 2) are recorded separately in the registry.
A course reference never assigns a high school course to a grade.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from src.lms_agents.tools.standards_sources import wording_digest


# Counts follow the printed subject domains. A banded science identifier is
# assigned only to the specific grade PDF in which it appears.
_ELA = {
    "K": (9, 7, 8, 5), "1": (8, 10, 8, 7), "2": (4, 12, 8, 7),
    "3": (5, 13, 8, 8), "4": (3, 13, 7, 7), "5": (2, 14, 7, 7),
    "6": (0, 13, 7, 8), "7": (0, 13, 7, 8), "8": (0, 11, 7, 8),
    "9-10": (0, 13, 7, 8), "11-12": (0, 14, 5, 8),
}
_DOMAINS = {"Reading Foundations": "RF", "Reading Comprehension": "RC",
            "Writing": "W", "Communication and Collaboration": "CC"}
_SUBHEADS = {"Print Concepts", "Phonological Awareness", "Phonemic Awareness", "Decoding"}
_SCIENCE = dict(zip("K12345678", (11, 10, 9, 16, 15, 11, 15, 24, 22), strict=True))


def _grade_pages(body, first, title):
    import pymupdf

    header = re.compile(r"2023 Indiana Academic Standards: (Kindergarten|Grade [1-8]|Grades 9-10|Grades 11-12) " + title)
    previous = None
    with pymupdf.open(stream=body, filetype="pdf") as doc:
        for i in range(first - 1, len(doc)):
            lines = [" ".join(t.split()) for t in doc[i].get_text().splitlines() if t.strip()]
            # IDOE's 2023 column links two files whose page headers omit the year.
            # Only accept those exact headers. The registry also pins both PDFs.
            heading = lines[0] if lines else ""
            if re.fullmatch(r"Indiana Academic Standards: Grade [16] Science", heading):
                heading = "2023 " + heading
            elif heading == "2023 Indiana Academic Standards - Grade 4 Science":
                heading = heading.replace(" - ", ": ")
            head = header.fullmatch(heading)
            if not head or lines[-1] != str(i + 1) or (previous and lines[0] != previous):
                raise ValueError(f"Check Indiana grade, subject and page {i + 1}")
            previous = lines[0]
            yield ("K" if head[1] == "Kindergarten" else head[1].split()[-1]), lines[1:-1]


def _ela(body):
    statements, domains = {}, []
    current = domain = grade = None
    for grade, lines in _grade_pages(body, 4, "English/Language Arts"):
        for line in lines:
            if line in _DOMAINS:
                domain = _DOMAINS[line]
                domains.append(domain)
                current = None
            elif line in _SUBHEADS and domain == "RF":
                current = None
            elif match := re.fullmatch(r"([K\d-]+)\.([A-Z]+)\.\d+", line):
                if match[1] != grade or match[2] != domain or line in statements:
                    raise ValueError(f"Unexpected Indiana ELA identifier {line}")
                current = line
                statements[line] = []
            elif re.match(r"[K\d-]+\.[A-Z]+\.", line) or (current and line.startswith("Learning Outcome:")):
                raise ValueError("Unexpected Indiana ELA boundary")
            elif current:
                statements[current].append(line)

    if grade not in _ELA:
        raise ValueError("Missing Indiana ELA grade")
    counts = dict(zip(_DOMAINS.values(), _ELA[grade], strict=True))
    expected = [f"{grade}.{key}.{n}" for key, total in counts.items() for n in range(1, total + 1)]
    if list(statements) != expected or domains != [k for k, v in counts.items() if v]:
        raise ValueError("Check Indiana ELA domain order or identifiers")
    for code, parts in statements.items():
        text = " ".join(parts)
        if not text.endswith((".", "(E)")):
            raise ValueError(f"Check incomplete Indiana ELA statement {code}")
        yield tuple(grade.split("-")), code, text


def _science(body):
    seen, grade = set(), None
    for grade, lines in _grade_pages(body, 6, "Science"):
        if grade not in _SCIENCE or len(lines) < 4 or lines[1] != "Students who demonstrate understanding can:":
            raise ValueError("Missing Indiana science performance expectation")
        code = lines[0].split()[0]
        prefix = "MS" if grade in "678" else grade
        engineering = "K-2" if grade in "K12" else "3-5" if grade in "345" else "MS"
        if code in seen or not re.fullmatch(fr"(?:{prefix}-(?:PS|LS|ESS)\d|{engineering}-ETS1)-\d+", code):
            raise ValueError(f"Check Indiana science identifier {code}")
        seen.add(code)
        # Two Grade 6 printing quirks. Preserve all bracketed clarifications,
        # but never include the separate practice and concept columns.
        title = "Science and Engineering Practices"
        if grade == "6" and code == "MS-LS2-1":
            title = "\\ " + title
        printed = "MS-PS4-1." if grade == "6" and code == "MS-PS4-1" else code
        entry = " ".join(lines[2:lines.index(title)])
        if not entry.startswith(printed + " ") or not entry.endswith((".", "]", "(E)")):
            raise ValueError(f"Check Indiana science statement {code}")
        yield (grade,), code, entry[len(printed) + 1:]
    if len(seen) != _SCIENCE.get(grade):
        raise ValueError("Missing Indiana science page")


HOOSIER_READERS = {("IN", "ELA"): _ela, ("IN", "Science"): _science}


COURSE_FILE = Path(__file__).resolve().parents[1] / "src/lms_agents/config/indiana_social_courses.json"
_COURSES = {
    "Economics": 42, "Geography and History of the World": 32, "U.S. Government": 38,
    "U.S. History": 37, "World History and Civilization": 43, "Global Economics": 43,
    "Psychology": 49, "Sociology": 76, "Indiana Studies": 76, "World Geography": 38,
}
_COURSE_CODE = re.compile(r"[A-Z]+\.\d+\.\d+")
_COLLISIONS = {f"GE.{n}.{i}" for n, total in ((6, 5), (7, 4)) for i in range(1, total + 1)}


def _word_hash(description):
    """Secondary leads only. This deliberately loses punctuation and the essential marker."""
    text = re.sub(r"\s+\(E\)$", "", " ".join(description.split()))
    return wording_digest(" ".join(re.findall(r"\w+", text.casefold())))


def _course_rows(course, pages):
    """Compare two-column cells with the page text, ignoring merged headings only."""
    seen = set()
    for number, text, cells in pages:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or lines[0] != f"2026 Indiana Academic Standards: {course}" or lines[-1] != str(number):
            raise ValueError(f"Check Indiana course title or page number for {course}, page {number}")
        printed = [line for line in lines if _COURSE_CODE.fullmatch(line)]
        found = []
        page_text = " ".join(text.split())
        for left, right in cells:
            if left and right is None and not _COURSE_CODE.fullmatch(left):
                continue
            if not left or not right or not _COURSE_CODE.fullmatch(left) or left in seen:
                raise ValueError(f"Invalid or repeated code in {course}, page {number}")
            body = " ".join(right.split())
            if not body or f"{left} {body}" not in page_text:
                raise ValueError(f"Check table text in {course}, page {number}")
            found.append(left)
            seen.add(left)
            yield left, number, body
        if not found or found != printed:
            raise ValueError(f"Table identifiers do not match {course}, page {number}")


def _course_pages(doc):
    for i in range(4, len(doc)):
        page = doc[i]
        tables = page.find_tables().tables
        if len(tables) != 1 or tables[0].col_count != 2:
            raise ValueError(f"Check Indiana course table on page {i + 1}")
        yield i + 1, page.get_text(), tables[0].extract()


def _check_collisions(courses):
    printed = defaultdict(dict)
    for name, data in courses.items():
        for code, digest in data["wording"].items():
            printed[code][name] = digest
    repeated = {code: by_course for code, by_course in printed.items() if len(by_course) > 1}
    if set(repeated) != _COLLISIONS or any(
        set(variants) != {"Economics", "Global Economics"} or len(set(variants.values())) != 2
        for variants in repeated.values()
    ):
        raise ValueError("Check Indiana Economics and Global Economics course collisions")


def checked_courses(directory, registry):
    """Check each pinned PDF before using course evidence, including alternate-code leads."""
    import pymupdf

    courses = registry["courses"]
    if (registry["state"], registry["subject"], registry["edition"], registry["implementation"]) != (
        "IN", "Social Studies", "2026", "2026-27"
    ) or courses.keys() != _COURSES.keys():
        raise ValueError("Check Indiana social studies edition or course list")
    for name, data in courses.items():
        body = (directory / data["file"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != data["sha256"]:
            raise ValueError(f"{name}: course document changed")
        with pymupdf.open(stream=body, filetype="pdf") as doc:
            rows = list(_course_rows(name, _course_pages(doc)))
        if (len(rows) != _COURSES[name] or {k: page for k, page, _ in rows} != data["pages"]
                or {k: wording_digest(text) for k, _, text in rows} != data["wording"]
                or {k: _word_hash(text) for k, _, text in rows} != data["normalized_words"]):
            raise ValueError(f"{name}: check course identifiers, page numbers or wording")
    _check_collisions(courses)
    return courses


def _guide_fingerprints(pages, name):
    """Read only the 2026 side of the five pinned 2026/2023 correlation guides."""
    statements = {}
    continued = False
    for number, page in enumerate(pages, 1):
        # Read the first column's horizontal rules. A blank cell on one
        # side is common when the board removed or added a standard.
        lines = [shape["rect"] for shape in page.get_drawings()]
        left = {round(line.y0, 1): line.x1 for line in lines
                if line.width > 47 and line.height < 4 and 45 < line.x0 < 80}
        words = page.get_text("words")
        edges = sorted(left) + [546]
        for start, end in zip(edges, edges[1:]):
            row = [(x, word) for x, y, _, bottom, word, *_ in words if start <= (y + bottom) / 2 < end]
            codes = [word for x, word in row if 54 < x < 100 and _COURSE_CODE.fullmatch(word)]
            body = " ".join(word for x, word in row if left[start] < x < 394)
            # USG.2.4 crosses a page break. Page 3 has no repeated code.
            if name == "U.S. Government" and number == 3 and start == edges[0]:
                if codes or not body or "USG.2.4" not in statements:
                    raise ValueError("Check USG.2.4 continuation")
                statements["USG.2.4"] += " " + body
                continued = True
            elif codes:
                if len(codes) != 1 or not body or codes[0] in statements:
                    raise ValueError(f"{name}: check guide row on page {number}")
                statements[codes[0]] = body
    if name == "U.S. Government" and not continued:
        raise ValueError("Missing USG.2.4 continuation")
    return {code: wording_digest(text) for code, text in statements.items()}


def checked_guides(directory, courses):
    """Fail on changes to either the files or the exact set of exceptions."""
    import pymupdf

    expected = {"Economics": 42, "Geography and History of the World": 32,
                "U.S. Government": 37, "U.S. History": 37, "World History and Civilization": 43}
    if {name for name, course in courses.items() if "guide" in course} != expected.keys():
        raise ValueError("Check Indiana guide inventory")
    matches = 0
    for name, count in expected.items():
        course = courses[name]
        guide = course["guide"]
        body = (directory / guide["file"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != guide["sha256"]:
            raise ValueError(f"{name}: correlation guide changed")
        with pymupdf.open(stream=body, filetype="pdf") as doc:
            printed = _guide_fingerprints(doc, name)
        different = {code for code, digest in course["wording"].items() if printed.get(code) != digest}
        if (len(printed) != count or different != set(guide["held_codes"])
                or printed.keys() - course["wording"].keys() != set(guide["guide_only"])):
            raise ValueError(f"{name}: review correlation guide exceptions")
        matches += len(course["wording"]) - len(different)
    return matches


def course_review(courses, catalog):
    """Report evidence per disputed key and grade without selecting a course or a winner."""
    from scripts.audit_standards import _catalog_grades
    from src.lms_agents.tools.standards_coverage import state_selection
    from src.lms_agents.tools.standards_match import code_key
    from src.lms_agents.tools.standards_scope import prepare_state_rows

    if not catalog or any(
        row.get("tier") != "state" or row.get("state_code") != "IN" or row.get("subject") != "Social Studies"
        or row.get("uploaded_by") is not None or row.get("is_active", True) is not True for row in catalog
    ):
        raise ValueError("Expected an active public Indiana social studies partition")
    by_code, by_words = defaultdict(set), defaultdict(set)
    for course, source in courses.items():
        for code, digest in source["normalized_words"].items():
            by_code[code].add((course, code))
            by_words[digest].add((course, code))

    for grade in ("9", "10", "11", "12"):
        rows = [row for row in catalog if grade in _catalog_grades(row["grade_level"])]
        _, conflicts, _ = state_selection("IN", grade, "Social Studies", rows)
        variants = defaultdict(list)
        for row in prepare_state_rows("IN", grade, "Social Studies", rows):
            variants[code_key(row["code"])].append(row)
        for key in conflicts:
            group = variants[key]
            direct = by_code.get(key, set())
            leads = {item for row in group for item in by_words.get(_word_hash(row["description"]), ())}
            other = leads - direct
            exact = {(course, code) for course, code in direct for row in group
                     if row["code"].strip() == code and wording_digest(row["description"]) == courses[course]["wording"][code]}
            held = any(code in courses[course].get("guide", {}).get("held_codes", ()) for course, code in exact)
            first = bool(exact and not other and len(direct) == 1 and not held)
            yield {
                "grade": grade, "key": key, "exact_without_other_code": first,
                "candidates": [
                    {"course": name, "code": code, "page": courses[name]["pages"][code],
                     "exact": (name, code) in exact, "same_words": (name, code) in leads}
                    for name, code in sorted(direct | leads)
                ],
            }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--catalog", type=Path, help="JSON array of public IN Social Studies records")
    parser.add_argument("--guides", type=Path, help="Directory with the five IDOE correlation guide PDFs")
    args = parser.parse_args(argv)
    registry = json.loads(COURSE_FILE.read_text(encoding="utf-8"))
    courses = checked_courses(args.directory, registry)
    result = {"courses": len(courses), "statements": sum(_COURSES.values()),
              "repeated_codes": sorted(_COLLISIONS), "review_only": True}
    if args.guides:
        result["matching_guide_statements"] = checked_guides(args.guides, courses)
    if args.catalog:
        cases = list(course_review(courses, json.loads(args.catalog.read_text(encoding="utf-8"))))
        first = [row for row in cases if row["exact_without_other_code"]]
        result.update(cases=cases, keys=len({r["key"] for r in cases}), occurrences=len(cases),
                      exact_keys=len({r["key"] for r in first}), exact_occurrences=len(first))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
