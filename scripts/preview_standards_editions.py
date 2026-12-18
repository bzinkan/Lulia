"""Preview pinned agency statements through Lulia's catalog audit without storing or activating them."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

from scripts.audit_standards import inventory
from scripts.check_standards_sources import checked_statements
from scripts.standards_editions import GRADES
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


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
            result.append(preview(name, catalog_rows(name, rows)))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    print(json.dumps({"total_grade_subjects": sum(len(r["grades"]) for r in result),
                      "distinct_publication_codes": sum(r["distinct_codes"] for r in result),
                      "previews": result}, sort_keys=True))


if __name__ == "__main__":
    main()
