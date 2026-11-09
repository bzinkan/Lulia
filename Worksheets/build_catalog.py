#!/usr/bin/env python3
"""Build the prebuilt-worksheet catalog the app seeds from.

Walks the canonical worksheet tree
    elementary/<Grade>/<Subject>/<CODE>__<lesson|review|quiz>.html
    elementary/<Grade>/<Subject>/_unit-tests/<slug>__test.html
joins each standard code to data/prebuilt_worksheets/standards_catalog.csv
(export it with _tools/export_catalog_csv.py), records which formats exist
(teacher HTML/PDF/DOCX, student HTML/PDF under derived/student/, source JSON),
and writes data/prebuilt_worksheets/catalog.json. Rows map 1:1 onto the
prebuilt_activities table (see docs/WORKSHEET_LIBRARY_PLAN.md).

Usage (from anywhere; run after split_student.py, make_pdfs.py --student and
wsgen.py --emit-json so the format flags are accurate):
    python Worksheets/build_catalog.py
    python Worksheets/build_catalog.py --out /tmp/catalog.json --csv path.csv
    python Worksheets/build_catalog.py --root C:/GitHub/lulia/Worksheets   # content lives elsewhere (worktrees)
"""
from __future__ import annotations

import argparse
import csv
import html as htmlmod
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # Worksheets/
REPO = ROOT.parent
DEFAULT_CSV = REPO / "data" / "prebuilt_worksheets" / "standards_catalog.csv"
DEFAULT_OUT = REPO / "data" / "prebuilt_worksheets" / "catalog.json"
SOURCE_DIR = ROOT / "elementary"
STUDENT_DIR = ROOT / "derived" / "student"

ACTIVITY_TYPES = {"lesson": "worksheet_lesson", "review": "worksheet_review",
                  "quiz": "worksheet_quiz", "test": "unit_test"}
MINUTES = {"lesson": 25, "review": 20, "quiz": 15, "test": 40}
GRADE_ORDER = ["K"] + [str(n) for n in range(1, 13)]
STOPWORDS = {"the", "and", "with", "from", "that", "this", "their", "about", "into", "using",
             "what", "when", "which", "where", "your", "they", "them", "than", "then", "have",
             "will", "each", "both", "some", "such", "most", "more", "over", "under", "between",
             "grade", "unit", "lesson", "review", "quiz", "test", "worksheet", "standard"}
SHEET_RE = re.compile(r"^(.+)__(lesson|review|quiz)\.html$")
TEST_RE = re.compile(r"^(.+)__test\.html$")
KEY_MARK = '<div class="sheet keypage">'


def grade_from_folder(name: str) -> str:
    return "K" if name.strip().upper() == "K" else name.replace("Grade", "").strip()


def grade_band(grade: str) -> str:
    if grade == "K":
        return "K-2"
    n = int(grade) if grade.isdigit() else 0
    if n <= 2:
        return "K-2"
    if n <= 5:
        return "3-5"
    if n <= 8:
        return "6-8"
    return "9-12"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def strip_tags(fragment: str) -> str:
    return htmlmod.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def split_codes(cell: str) -> list[str]:
    """'3.MD.C.5, 3.MD.C.6' -> ['3.MD.C.5', '3.MD.C.6'] (the catalog groups some standards in one row)."""
    return [c.strip() for c in re.split(r"[,;]", cell or "") if c.strip()]


def load_standards_csv(path: Path) -> dict[str, dict]:
    """Map Standard Code -> catalog row (first occurrence wins; multi-code cells index every code)."""
    if not path.exists():
        print(f"warning: {path} missing; run _tools/export_catalog_csv.py (descriptions will be empty)")
        return {}
    out: dict[str, dict] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            for code in split_codes(row.get("Standard Code") or ""):
                if code not in out:
                    out[code] = row
    return out


def code_variants(code: str) -> list[str]:
    """Spellings a worksheet filename may use for a catalog code, most exact first:
    3.MD.C.5-6 -> 3.MD.C.5 (range of codes), D2.Eco.1b.3-5 -> D2.Eco.1.3-5 (sub-item letter)."""
    out: list[str] = []

    def add(c: str) -> None:
        if c and c not in out:
            out.append(c)

    add(code)
    add(re.split(r"-(?=\d+$)", code)[0])
    for c in list(out):
        add(re.sub(r"(?<=\d)[a-z](?=\.|$)", "", c))
    return out


def lookup_standard(index: dict[str, dict], code: str) -> dict | None:
    variants = code_variants(code)
    for c in variants:
        if c in index:
            return index[c]
    # parent/child at a dot boundary only: RF.K.1 <-> RF.K.1.A, never L.K.1 -> L.K.10
    for c in variants:
        for key in index:
            if key.startswith(c + ".") or c.startswith(key + "."):
                return index[key]
    return None


def codes_from_header(html: str) -> list[str]:
    """Standard codes printed in the header chips (one chip may hold 'A, B'); grade,
    subject and type chips carry no digit+letter mix and fall out."""
    head = re.sub(r"<style>.*?</style>", "", html, flags=re.S).split('<div class="namebar">')[0]
    found: list[str] = []
    for chip in re.findall(r'<span class="chip">(.*?)</span>', head, re.S):
        for token in re.split(r"[·,;]|&middot;|\s{2,}", strip_tags(chip)):
            token = token.strip()
            if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]{2,}", token) and re.search(r"\d", token)
                    and re.search(r"[A-Za-z]", token) and token not in found):
                found.append(token)
    return found


def inspect_html(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    idx = text.find(KEY_MARK)
    student = text[:idx] if idx >= 0 else text
    m = re.search(r"<h1[^>]*>(.*?)</h1>", student, re.S)
    title = strip_tags(m.group(1)) if m else path.stem.split("__")[0]
    # Total points live in the footer ("Standard: X · 30 pts"); per-item labels also say "pts".
    foot = re.search(r'class="foot">(.*?)</div>', student, re.S)
    pts = re.search(r"(\d+)\s*pts", foot.group(1) if foot else "")
    points = int(pts.group(1)) if pts else None
    if points is None:
        # Sheets from the ELA/Math generators label each item but print no total.
        per_item = [int(n) for n in re.findall(r'class="pts">\s*(\d+)\s*pts?', student)]
        points = sum(per_item) if per_item else None
    svg = student.count("<svg")
    img = student.count("data:image/")
    visual_types = []
    if svg:
        visual_types.append("inline_svg")
    if img:
        visual_types.append("illustration")
    if 'class="matchwrap"' in student:
        visual_types.append("matching")
    if 'class="drawbox"' in student:
        visual_types.append("drawing")
    return {
        "title": title,
        "question_count": student.count('class="qnum"'),
        "points": points,
        "visual_types": visual_types,
        "art": "ai_scenes" if img else ("svg" if svg else "none"),
        "has_key": idx >= 0,
        "size_bytes": path.stat().st_size,
    }


def format_keys(rel_html: str) -> dict:
    """Return S3 keys (relative paths) for every format that exists on disk."""
    base = rel_html[: -len(".html")]
    candidates = {
        "teacher_html": rel_html,
        "teacher_pdf": base + ".pdf",
        "docx": base + ".docx",
        "source_json": base + ".json",
        "student_html": f"derived/student/{rel_html}",
        "student_pdf": f"derived/student/{base}.pdf",
    }
    return {name: key for name, key in candidates.items() if (ROOT / key).exists()}


def tags_for(*texts: str) -> list[str]:
    words: list[str] = []
    for text in texts:
        for w in re.findall(r"[a-z]{4,}", (text or "").lower()):
            if w not in STOPWORDS and w not in words:
                words.append(w)
    return words[:8]


def unit_title_from_slug(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-"))


def build_items(csv_index: dict[str, dict]) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    warnings: list[str] = []
    for dirpath, dirnames, filenames in os.walk(SOURCE_DIR):
        rel_dir = Path(dirpath).relative_to(ROOT)
        parts = rel_dir.parts
        if len(parts) == 3:
            stage, grade_folder, subject = parts
            for name in sorted(filenames):
                m = SHEET_RE.match(name)
                if not m:
                    continue
                code, wtype = m.group(1), m.group(2)
                items.append(_sheet_item(csv_index, Path(dirpath) / name, grade_folder, subject, code, wtype, warnings))
        elif len(parts) == 4 and parts[3] == "_unit-tests":
            stage, grade_folder, subject = parts[0], parts[1], parts[2]
            for name in sorted(filenames):
                m = TEST_RE.match(name)
                if not m:
                    continue
                items.append(_test_item(csv_index, Path(dirpath) / name, grade_folder, subject, m.group(1), warnings))
    items.sort(key=lambda it: (GRADE_ORDER.index(it["grade_level"]) if it["grade_level"] in GRADE_ORDER else 99,
                               it["subject"], it["content"].get("standard_code") or it["unit_title"] or "",
                               list(ACTIVITY_TYPES.values()).index(it["activity_type"])))
    return items, warnings


def _sheet_item(csv_index, path: Path, grade_folder: str, subject: str, code: str, wtype: str, warnings: list[str]) -> dict:
    grade = grade_from_folder(grade_folder)
    rel = path.relative_to(ROOT).as_posix()
    info = inspect_html(path)
    std = lookup_standard(csv_index, code)
    if std is None:
        warnings.append(f"no catalog row for {code} ({rel})")
    description = (std or {}).get("Standard Description") or None
    unit_title = (std or {}).get("Domain / Strand") or None
    topic = (std or {}).get("Unit / Topic") or None
    keys = format_keys(rel)
    if "student_html" not in keys:
        warnings.append(f"no student copy for {rel}")
    status = "published" if grade == "K" or (grade.isdigit() and int(grade) <= 5) else "review"
    return {
        "activity_id": f"ws-{grade.lower()}-{slugify(subject)}-{slugify(code)}-{wtype}",
        "grade_level": grade,
        "grade_band": grade_band(grade),
        "subject": subject,
        "course": None,
        "unit_number": None,
        "unit_title": unit_title,
        "lesson_number": None,
        "lesson_title": info["title"],
        "activity_type": ACTIVITY_TYPES[wtype],
        "standards": [code],
        "standard_description": description,
        "content": {
            "title": info["title"],
            "type": wtype,
            "standard_code": code,
            "topic": topic,
            "description": description,
            "s3": keys,
            "question_count": info["question_count"],
            "points": info["points"],
            "visual_types": info["visual_types"],
            "art": info["art"],
            "size_bytes": info["size_bytes"],
        },
        "tags": tags_for(info["title"], topic or "", unit_title or ""),
        "difficulty": "core",
        "estimated_minutes": MINUTES[wtype],
        "status": status,
        "source": "lulia_worksheet_library",
        "version": 1,
    }


def _test_item(csv_index, path: Path, grade_folder: str, subject: str, slug: str, warnings: list[str]) -> dict:
    grade = grade_from_folder(grade_folder)
    rel = path.relative_to(ROOT).as_posix()
    info = inspect_html(path)
    keys = format_keys(rel)
    codes: list[str] = []
    source_json = ROOT / keys["source_json"] if "source_json" in keys else None
    if source_json and source_json.exists():
        try:
            codes = list(json.loads(source_json.read_text(encoding="utf-8")).get("codes") or [])
        except (OSError, ValueError):
            pass
    if not codes:
        codes = codes_from_header(path.read_text(encoding="utf-8"))
    if not codes:
        warnings.append(f"no standard codes for unit test {rel}")
    std = next((lookup_standard(csv_index, c) for c in codes if lookup_standard(csv_index, c)), None)
    unit_title = (std or {}).get("Domain / Strand") or unit_title_from_slug(slug)
    if "student_html" not in keys:
        warnings.append(f"no student copy for {rel}")
    status = "published" if grade == "K" or (grade.isdigit() and int(grade) <= 5) else "review"
    return {
        "activity_id": f"ws-{grade.lower()}-{slugify(subject)}-unit-{slugify(slug)}-test",
        "grade_level": grade,
        "grade_band": grade_band(grade),
        "subject": subject,
        "course": None,
        "unit_number": None,
        "unit_title": unit_title,
        "lesson_number": None,
        "lesson_title": info["title"],
        "activity_type": ACTIVITY_TYPES["test"],
        "standards": codes,
        "standard_description": None,
        "content": {
            "title": info["title"],
            "type": "test",
            "standard_code": None,
            "unit_slug": slug,
            "s3": keys,
            "question_count": info["question_count"],
            "points": info["points"],
            "visual_types": info["visual_types"],
            "art": info["art"],
            "size_bytes": info["size_bytes"],
        },
        "tags": tags_for(info["title"], unit_title),
        "difficulty": "core",
        "estimated_minutes": MINUTES["test"],
        "status": status,
        "source": "lulia_worksheet_library",
        "version": 1,
    }


def summarize(items: list[dict]) -> None:
    by_grade: dict[str, int] = {}
    by_type: dict[str, int] = {}
    missing = {"teacher_pdf": 0, "docx": 0, "student_html": 0, "student_pdf": 0, "source_json": 0}
    for it in items:
        by_grade[it["grade_level"]] = by_grade.get(it["grade_level"], 0) + 1
        by_type[it["activity_type"]] = by_type.get(it["activity_type"], 0) + 1
        for key in missing:
            if key not in it["content"]["s3"]:
                missing[key] += 1
    standards = {c for it in items for c in it["standards"]}
    print(f"items: {len(items)}  standards: {len(standards)}")
    print("by grade:", ", ".join(f"{g}={n}" for g, n in sorted(by_grade.items(), key=lambda kv: GRADE_ORDER.index(kv[0]) if kv[0] in GRADE_ORDER else 99)))
    print("by type:", ", ".join(f"{t}={n}" for t, n in by_type.items()))
    print("missing formats:", ", ".join(f"{k}={n}" for k, n in missing.items()))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--quiet", action="store_true", help="suppress per-file warnings")
    ap.add_argument("--root", type=Path, default=None,
                    help="Worksheets/ content tree to walk (default: this script's folder)")
    args = ap.parse_args(argv)

    if args.root:
        global ROOT, SOURCE_DIR, STUDENT_DIR
        ROOT = args.root.resolve()
        SOURCE_DIR = ROOT / "elementary"
        STUDENT_DIR = ROOT / "derived" / "student"
    if not SOURCE_DIR.exists():
        print(f"error: {SOURCE_DIR} not found; pass --root to the Worksheets/ tree that holds the content")
        return 2

    csv_index = load_standards_csv(args.csv)
    items, warnings = build_items(csv_index)
    doc = {
        "source": "lulia_worksheet_library",
        "bucket": "lulia-worksheets",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "items": items,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    summarize(items)
    if warnings and not args.quiet:
        print(f"warnings: {len(warnings)}")
        for w in warnings[:25]:
            print("  " + w)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
