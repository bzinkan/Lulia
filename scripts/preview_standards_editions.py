"""Preview pinned agency statements through Lulia's catalog audit without storing or activating them."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
from io import BytesIO
import json
from pathlib import Path

from scripts.audit_standards import inventory
from scripts.check_standards_sources import checked_statements
from scripts.standards_editions import GRADES, NE_PARENT
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest


_NE_WORKBOOK_SHA256 = "8b9ac19efcb1e1c112e3e95465edb97e3c4f1a74b8b93afa10ec3029616f771f"


def nebraska_workbook(path, rows):
    """Compare the import companion independently. Never replace the pinned PDF text."""
    if not path.exists():
        return {"status": "not_checked"}
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != _NE_WORKBOOK_SHA256:
        raise ValueError("Nebraska science workbook changed. Review the new file first.")
    from openpyxl import load_workbook

    book = load_workbook(BytesIO(body), read_only=True)
    companion = {}
    try:
        for key, value in book["Sheet1"].values:
            code = key.strip()
            if NE_PARENT.fullmatch(code):
                if code in companion or not value:
                    raise ValueError(f"{code}: duplicate or empty Nebraska workbook standard")
                companion[code] = value.strip()
    finally:
        book.close()
    pdf = {code: text for grade in rows.values() for code, text in grade.items()}
    if pdf.keys() != companion.keys():
        raise ValueError("Nebraska K–8 science identifiers differ between publications")
    changed = [key for key in pdf if wording_digest(pdf[key]) != wording_digest(companion[key])]
    # Workbook row 81 lacks the terminal period printed on PDF page 20.
    if changed != ["SC.4.4.2"] or wording_digest(companion["SC.4.4.2"] + ".") != wording_digest(pdf["SC.4.4.2"]):
        raise ValueError("Unexpected Nebraska K–8 science wording differences")
    return {"status": "needs_review", "sha256": _NE_WORKBOOK_SHA256, "matching_wording": len(pdf) - 1,
            "different_wording": changed, "note": "Workbook row 81 omits the period on PDF page 20."}


def catalog_rows(name, rows):
    """Represent a shared grade band once. Reject gaps or a code reused for different text."""
    publication = PUBLICATIONS[name]
    grades = defaultdict(list)
    descriptions = {}
    for grade in GRADES:
        for code, text in rows.get(grade, {}).items():
            if descriptions.setdefault(code, text) != text:
                raise ValueError(f"{name} {code}: different statements need separate course review")
            grades[code].append(grade)
    for code, labels in sorted(grades.items()):
        first, last = labels[0], labels[-1]
        if len(labels) != GRADES.index(last) - GRADES.index(first) + 1:
            raise ValueError(f"{name} {code}: noncontiguous grades")
        yield {"standard_id": f"{name}/{code}", "framework_id": name, "framework_name": publication.edition,
               "code": code, "description": descriptions[code], "state_code": publication.state,
               "tier": "state", "subject": publication.subject, "embedded": False,
               "grade_level": first if first == last else f"{first}-{last}"}


def preview(name, rows):
    publication = PUBLICATIONS[name]
    report = inventory(rows, receipts={})
    if report["other_subjects_or_course_labels"]:
        raise ValueError(f"{name}: unsupported course or grade")
    grades = {}
    for cell in report["cells"]:
        if (cell["state"], cell["subject"]) != (publication.state, publication.subject):
            continue
        grade = cell["grade"]
        if grade not in publication.codes and not cell.get("raw"):
            continue
        source = cell.get("publication", {})
        if (source.get("id") != name or source.get("matching_wording") != source.get("expected")
                or source.get("unexpected") or cell["status"] != "unverified"
                or cell["count"] != cell.get("raw") or cell["count"] != source.get("expected")):
            raise ValueError(f"{name} {grade}: candidate does not match after catalog cleaning")
        grades[grade] = cell["count"]
    if set(grades) != set(publication.codes):
        raise ValueError(f"{name}: incomplete grade coverage")
    return {"id": name, "state": publication.state, "subject": publication.subject, "edition": publication.edition,
            "sha256": publication.sha256, "source_url": publication.url, "grades": grades,
            "status": "unverified", "distinct_codes": len(set().union(*publication.codes.values()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory of local agency files named by ID")
    names = sorted(name for name in set(REFERENCE.values()) if PUBLICATIONS[name].wording)
    parser.add_argument("--only", choices=names)
    args = parser.parse_args(argv)
    result = []
    for name in [args.only] if args.only else names:
        try:
            source = PUBLICATIONS[name]
            rows = checked_statements(name, args.directory / f"{name}.{source.suffix}")
            record = preview(name, catalog_rows(name, rows))
            if name == "ne-science-2024":
                record["workbook"] = nebraska_workbook(args.directory / f"{name}.xlsx", rows)
            result.append(record)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    print(json.dumps({"total_grade_subjects": sum(len(r["grades"]) for r in result),
                      "distinct_publication_codes": sum(r["distinct_codes"] for r in result),
                      "previews": result}, sort_keys=True))


if __name__ == "__main__":
    main()
