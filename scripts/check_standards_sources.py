"""Check publisher PDF identity and code sets offline. Never imports or activates a framework."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re

from src.lms_agents.tools.standards_sources import PUBLICATIONS, ohio_placeholders


def check(name: str, path: Path) -> tuple[int, int]:
    publication = PUBLICATIONS[name]
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != publication.sha256:
        raise ValueError(f"{name}: document changed. Review the publication before updating its digest.")
    import pymupdf

    pattern = {
        ("OH", "Math"): r"[K1-8]\.[A-Z]+\.\d+",
        ("OH", "ELA"): r"(?:RL|RI|RF|WF|W|SL|L)\. *(?:[K1-8]|9-10|11-12)\. *\d+",
        ("FL", "Math"): r"MA\.[K1-8]\.[A-Z]+\.\d+\.\d+",
        ("FL", "ELA"): r"ELA\.(?:[K1-9]|1[012])\.[A-Z]+\.\d+\.\d+",
    }[publication.state, publication.subject]
    code = re.compile(pattern + r"\b")
    first, last = publication.pages
    observed = set()
    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        for page in range(first - 1, last):
            for line in pdf[page].get_text().splitlines():
                # Ohio's 2017 edition prints RI.8.10 as RI.8 10 on PDF page 26.
                if name == "oh-ela-2017" and page == 25:
                    line = line.replace("RI.8 10 ", "RI.8.10 ")
                if m := code.match(line.strip()):
                    value = m[0].replace(" ", "")
                    if name == "oh-ela-2026" and ("9-10" in value or "11-12" in value):
                        continue  # High school remains on the 2017 standards.
                    if value in observed:
                        raise ValueError(f"{name}: repeated code {value}")
                    observed.add(value)
    if name.startswith("oh-ela-"):
        excluded = ohio_placeholders(name.endswith("2026"))
        if name.endswith("2026"):
            excluded -= {"RL.9-10.8", "RL.11-12.8"}
        if not excluded <= observed:
            raise ValueError(f"{name}: numbered exclusions differ. Check source layout.")
        observed -= excluded
    expected = set().union(*publication.codes.values())
    if expected != observed:
        raise ValueError(f"{name}: code lists differ: {sorted(expected ^ observed)}")
    return len(publication.codes), len(expected)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="folder of agency PDFs named by publication ID")
    parser.add_argument("--only", choices=sorted(PUBLICATIONS))
    args = parser.parse_args(argv)
    for name in ([args.only] if args.only else PUBLICATIONS):
        try:
            cells, codes = check(name, args.directory / f"{name}.pdf")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"{name}: {cells} grades, {codes} distinct codes. PDF and code list match.")
    print("No catalog wording, completeness beyond this scope or activation certified.")


if __name__ == "__main__":
    main()
