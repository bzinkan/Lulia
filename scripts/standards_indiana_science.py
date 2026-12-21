"""Check Indiana's 2023 science performance expectations without assigning courses to grades."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from src.lms_agents.tools.standards_sources import wording_digest

REGISTRY = Path(__file__).resolve().parents[1] / "src/lms_agents/config/indiana_science_courses.json"
COUNTS = {"Biology": 24, "Chemistry": 11, "Earth and Space Science": 19,
          "Integrated Chemistry and Physics": 12, "Physics I": 11}
_PROMPT = "Students who demonstrate understanding can: "
_EXPECTATION = re.compile(re.escape(_PROMPT) + r"(HS-[A-Z]+\d+-\d+) (Essential )?(.+?) Science and Engineering Practices")
_FRAMEWORK = " The performance expectation above was developed using the following elements from A Framework for K-12 Science Education ."


def read_pages(name, pages):
    """Preserve clarification statements. Ignore the separately printed NGSS reference."""
    statements = {}
    for number, page in enumerate(pages, 6):
        text = " ".join(page.split())
        if not text.startswith(f"2023 Indiana Academic Standards: {name} ") or not text.endswith(f" {number}"):
            raise ValueError(f"Check {name} course header or page {number}")
        items = list(_EXPECTATION.finditer(text))
        # Earth and Space Science page 8 continues the practices table on page 7.
        if not items and (name, number) != ("Earth and Space Science", 8):
            raise ValueError(f"Missing expectation in {name}, page {number}")
        if len(items) != text.count(_PROMPT):
            raise ValueError(f"Unparsed expectation in {name}, page {number}")
        position = 0
        for item in items:
            code, essential, body = item.groups()
            if code in statements or f" {code} " not in text[position:item.start()]:
                raise ValueError(f"Check printed identifier {code} in {name}")
            position = item.end()
            body = body.removesuffix(_FRAMEWORK).removesuffix(_FRAMEWORK[:-1] + ":")
            if name == "Integrated Chemistry and Physics":
                body = re.sub(r" Reference: NGSS HS-[A-Z]+\d+-\d+$", "", body)
            if not body.strip() or body.count("[") != body.count("]") or _PROMPT in body:
                raise ValueError(f"Check wording of {code}")
            statements[code] = {"page": number, "essential": bool(essential), "digest": wording_digest(body)}
    return statements


def verify(directory, registry):
    import pymupdf

    courses = registry["courses"]
    if ((registry["state"], registry["subject"], registry["edition"]) != ("IN", "Science", "2023")
            or courses.keys() != COUNTS.keys()):
        raise ValueError("Check Indiana science edition and courses")
    seen = Counter()
    for name, source in courses.items():
        blob = (directory / source["file"]).read_bytes()
        if hashlib.sha256(blob).hexdigest() != source["sha256"]:
            raise ValueError(f"Changed publication for {name}")
        with pymupdf.open(stream=blob, filetype="pdf") as doc:
            statements = read_pages(name, (doc[i].get_text() for i in range(5, len(doc))))
        if len(statements) != COUNTS[name] or statements != source["statements"]:
            raise ValueError(f"Check codes, page numbers, Essential labels and wording in {name}")
        seen.update(statements.keys())
    shared = sorted(code for code, n in seen.items() if n > 1)
    if shared != ["HS-PS3-1", "HS-PS3-2"]:
        raise ValueError("Check course overlaps")
    return {"courses": len(courses), "expectations": sum(seen.values()), "shared": shared, "review_only": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, json.loads(REGISTRY.read_text(encoding="utf8")))))
