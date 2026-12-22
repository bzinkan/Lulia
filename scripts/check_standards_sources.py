"""Check agency files, grade-specific codes and available wording fingerprints offline. Never imports or activates a framework."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re

from src.lms_agents.tools.standards_sources import PUBLICATIONS, canonical_code, ohio_placeholders, wording_digest


def _read_pinned(name, path):
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != PUBLICATIONS[name].sha256:
        raise ValueError(f"{name}: document changed. Review the publication before updating its digest.")
    return body


def checked_statements(name, path):
    """Verify every code, grade placement and statement before previewing an edition."""
    from scripts.standards_editions import statements

    publication = PUBLICATIONS[name]
    if publication.wording is None:
        raise ValueError(f"{name}: no structured reference for wording comparison")
    body = _read_pinned(name, path)
    extra = {}
    if name == "ut-social-7-12":
        extra["grade_guides"] = {g: path.with_name(f"ut-parent-{g}.pdf").read_bytes() for g in ("7", "8")}
    if name in {"mt-ela-k-2011", "mt-ela-9-10-2011"}:
        extra["publisher"] = path.with_name("mt-ela-2011-combined.pdf").read_bytes()
        if hashlib.sha256(extra["publisher"]).hexdigest() != publication.companion_sha256:
            raise ValueError("Montana ELA: verify the companion edition before comparing grade books")
    if name == "nm-ela-2010":
        extra["publisher"] = path.with_name("nm-ela-2010-ccss.pdf").read_bytes()
    if name == "nm-science-2018":
        extra["topics"] = path.with_name("nm-science-2018-ngss.pdf").read_bytes()
    if name == "or-social-2024":
        extra["kindergarten_file"] = path.with_name("or-kindergarten.pdf").read_bytes()
    if name == "nj-social-2020":
        extra["grade_band"] = path.with_name("nj-social-2020-by-band.pdf").read_bytes()
    if name == "sc-social-2019":
        extra["corrections"] = path.with_name("sc-social-2019-corrections.pdf").read_bytes()
    rows = statements(publication.state, publication.subject, publication.url, body, **extra)
    if name == "wa-math-2026":
        from scripts.standards_washington import check_companion
        from src.lms_agents.tools.standards_sources import SOURCE_REVIEW

        companion = path.with_suffix(".pdf").read_bytes()
        if hashlib.sha256(companion).hexdigest() != publication.companion_sha256:
            raise ValueError("Washington math PDF changed. Check both state publications.")
        check_companion(rows, companion, SOURCE_REVIEW[name])
    if name == "wa-ela-2026":
        from scripts.standards_wa_ela import check_ela_companion
        from src.lms_agents.tools.standards_sources import SOURCE_REVIEW

        check_ela_companion(rows, path.with_suffix(".pdf").read_bytes(), SOURCE_REVIEW[name])
    if name == "nv-ela-v1-3":
        from scripts.standards_nv_ela import check_nevada_ela
        from src.lms_agents.tools.standards_sources import SOURCE_REVIEW

        companion = path.with_name("nv-ela-v1-3-individual.pdf").read_bytes()
        if hashlib.sha256(companion).hexdigest() != publication.companion_sha256:
            raise ValueError("Nevada ELA individual PDF changed. Check both publications.")
        check_nevada_ela(rows, companion, SOURCE_REVIEW[name])
    observed = {grade: {canonical_code(code): wording_digest(text) for code, text in group.items()}
                for grade, group in rows.items()}
    if observed != publication.wording:
        raise ValueError(f"{name}: grade placement, identifiers or wording differ from the index")
    return rows


def check(name: str, path: Path) -> tuple[int, int]:
    publication = PUBLICATIONS[name]
    if publication.wording is not None:
        rows = checked_statements(name, path)
        return len(rows), len(set().union(*rows.values()))

    body = _read_pinned(name, path)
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
    parser.add_argument("directory", type=Path, help="folder of local agency files named by publication ID")
    parser.add_argument("--only", choices=sorted(PUBLICATIONS))
    args = parser.parse_args(argv)
    for name in ([args.only] if args.only else PUBLICATIONS):
        try:
            cells, codes = check(name, args.directory / f"{name}.{PUBLICATIONS[name].suffix}")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        scope = "file, grade assignments, identifiers and wording" if PUBLICATIONS[name].wording else "PDF and identifiers"
        print(f"{name}: {cells} grades, {codes} distinct codes. Checked {scope}.")
    print("No catalog wording, completeness beyond this scope or activation certified.")


if __name__ == "__main__":
    main()
