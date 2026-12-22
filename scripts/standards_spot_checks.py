"""Build Brian’s offline state samples or validate a saved record. No model calls or activation."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
from html import escape
from io import BytesIO, StringIO
import json
from pathlib import Path
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from src.lms_agents.tools.standards_batches import valid_sample
from src.lms_agents.tools.standards_match import STATE_NAMES
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, wording_digest, canonical_code

HERE = Path(__file__).resolve().parent
CONFIG = HERE.parent / "src/lms_agents/config/standards_reviews.json"


def segments(path, content, tag=""):
    """Locate the original source rows, independent of the wording being reviewed."""
    suffix = Path(path).suffix.lower()
    if suffix == ".docx":
        with ZipFile(BytesIO(content)) as z:
            root = ET.fromstring(z.read("word/document.xml"))
            for pos, para in enumerate(root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"), 1):
                text = "".join(x.text or "" for x in para.iter() if x.tag.endswith("}t"))
                yield tag or "Paragraph", pos, text
    elif suffix == ".xlsx":
        import openpyxl
        book = openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=True)
        try:
            for sheet in book:
                sheet.reset_dimensions()
                for pos, row in enumerate(sheet.values, 1):
                    yield sheet.title, pos, " · ".join(str(x) for x in row if x is not None and str(x).strip())
        finally:
            book.close()
    elif suffix == ".csv":
        for pos, row in enumerate(csv.reader(StringIO(content.decode("cp1252"))), 1):
            yield "Record", pos, " · ".join(row)
    elif suffix == ".txt":
        for pos, row in enumerate(content.decode("utf-8-sig").splitlines(), 1):
            yield "Line", pos, row
    elif suffix == ".json":
        for pos, item in enumerate(json.loads(content)["CFItems"], 1):
            yield "CFItems", pos, " · ".join(str(item.get(k, "")) for k in (
                "humanCodingScheme", "fullStatement", "identifier"))
    elif suffix == ".html":
        source = content.decode("utf-8-sig").split("const mathDataset =", 1)[1].lstrip()
        for item in json.JSONDecoder().raw_decode(source)[0]:
            yield "Connecticut core", item["StandardCode"], item["StandardCode"] + " · " + item["Standard"]
    else:
        raise ValueError(f"Unsupported source {path}")


def load_rows(folder):
    pending = json.loads((folder / "pending-reviews.json").read_text("utf8"))["state_batches"]
    wanted = {}
    for state, record in pending.items():
        if state not in STATE_NAMES or not valid_sample(state, record, pending=True):
            raise ValueError(f"Stale or invalid sample for {state}")
        for key, sample in record["samples"].items():
            for code in sample["codes"]:
                wanted[key, code] = (record, sample)
    entries = defaultdict(list)
    with (folder / "sampled-codes.csv").open(encoding="utf-8-sig", newline="") as file:
        for item in csv.DictReader(file):
            state, grade, subject = (item[k] for k in ("state", "grade", "subject"))
            code = item["code"]
            key = f"{state}/{grade}/{subject}"
            if (key, code) not in wanted:
                raise ValueError(f"Unexpected or repeated sample {key} {code}")
            record, sample = wanted.pop((key, code))
            ref = REFERENCE[state, grade, subject]
            pub = PUBLICATIONS[ref]
            if (str(UUID(item["row_id"])) != item["row_id"] or item["framework_id"] != record["framework_id"]
                    or item["batch_digest"] != record["digest"] or item["list_digest"] != sample["digest"]
                    or item["edition"] != pub.edition or item["source"] != pub.url
                    or canonical_code(item["printed_code"]) != code
                    or wording_digest(item["statement"]) != pub.wording[grade][code]):
                raise ValueError(f"Wrong publication or row for {key} {code}")
            entries[ref].append(dict(item, key=key))
    if wanted or not entries:
        raise ValueError("Incomplete state sample")
    return pending, entries


def _source_link(out, item, body, member, positions, link):
    """Open the exact PDF page, or an anchored view of the native record if unpaginated."""
    start = positions[0]
    identifier = hashlib.sha256(body).hexdigest()
    if not link.startswith("https://"):
        raise ValueError("Expected an agency HTTPS URL")
    if body.startswith(b"%PDF-"):
        import pymupdf
        with pymupdf.open(stream=body, filetype="pdf") as doc:
            if type(start) is not int or not 1 <= start <= len(doc):
                raise ValueError("Invalid PDF page")
        filename = identifier + ".pdf"
        if not (out / filename).exists():
            (out / filename).write_bytes(body)
        label = f"PDF page {start}"
        if ".pdf" in link.lower():
            link = link.split("#")[0] + f"#page={start}"
        return "sources/" + filename + f"#page={start}", label, link
    tag = member
    lookup = item["printed_code"] if tag == "Connecticut core" else start
    label = f"{tag} · {lookup}"
    anchor = hashlib.sha256((item["key"] + "/" + item["code"]).encode()).hexdigest()[:24]
    return "sources/" + identifier + ".html#" + anchor, label, link


def _passages(out, filename, body, requests):
    grouped = defaultdict(dict)
    for tag, n, value in segments(filename, body, filename if "/" in filename or filename.startswith("DE-") else ""):
        if value.strip():
            grouped[tag][n] = value.strip()
    blocks = []
    for tag, positions, anchor, item in requests:
        first = item["printed_code"] if tag == "Connecticut core" else positions[0]
        last = positions[-1] if len(positions) > 1 else first
        if first not in grouped[tag]:
            raise ValueError(f"Missing {filename} {tag} {first}")
        pieces = "".join(f"<p><b>{escape(str(n))}</b> {escape(t)}</p>"
                         for n, t in grouped[tag].items() if first <= n <= last)
        blocks.append(f'<article id="{anchor}"><h2>{escape(tag)} · {escape(item["printed_code"])}</h2>{pieces}</article>')
    (out / (hashlib.sha256(body).hexdigest() + ".html")).write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>Publication excerpts</title><style>body{font:18px/1.6 system-ui;color:#133e34;'
        'background:#faf6ef;margin:4% auto;width:min(94%,860px);overflow-wrap:anywhere}article{padding:20px;'
        'margin:18px 0;background:white}article:target{outline:4px solid #a74c25}b{color:#864021}</style>'
        '<h1>Source excerpts</h1><p>Original file · ' + escape(filename) +
        '</p><p>Numbers locate rows, lines or paragraphs. Use the agency link for the original formatting.</p>'
        + "".join(blocks), encoding="utf8")


def build(folder, publications, destination):
    pending, entries = load_rows(folder)
    index = json.loads((HERE / "standards_sample_pages.json").read_text("utf8"))
    out = destination / "sources"
    out.mkdir(parents=True, exist_ok=False)
    samples = defaultdict(list)
    for name, rows in entries.items():
        pub, loc = PUBLICATIONS[name], index[name]
        data = (publications / loc["file"]).read_bytes()
        expected = pub.companion_sha256 if "companion" in loc else pub.sha256
        if pub.sha256 != loc["sha256"] or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Wrong edition of {name}")
        members = defaultdict(list)
        for item in rows:
            tag, *positions = loc["codes"][item["grade"] + "/" + item["code"]]
            doc = data
            filename = loc["file"]
            if filename.endswith(".zip"):
                with ZipFile(BytesIO(data)) as archive:
                    doc = archive.read(tag)
                filename = tag
            link = loc.get("links", {}).get(tag, loc.get("link", pub.url))
            href, label, source = _source_link(out, item, doc, tag, positions, link)
            if ".html#" in href:
                members[filename].append((tag, positions, href.split("#")[1], item))
            samples[item["state"]].append(dict(
                key=item["key"], grade=item["grade"], subject=item["subject"], code=item["code"],
                printed=item["printed_code"], statement=item["statement"], edition=pub.edition,
                href=href, label=label, source=source))
        for filename, requests in members.items():
            body = data
            if filename != loc["file"]:
                with ZipFile(BytesIO(data)) as archive:
                    body = archive.read(filename)
            _passages(out, filename, body, requests)
    page = (HERE / "standards_spot_checks.html").read_text("utf8")
    payload = json.dumps([STATE_NAMES, sorted({x[0] for x in REFERENCE}), samples, pending],
                         ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    (destination / "Start.html").write_text(page.replace("<!--DATA-->", payload), encoding="utf8")


def import_record(path, config=CONFIG, *, apply=False):
    """Validate locally before writing a reviewed source change. Never touch a database."""
    data = json.loads(path.read_text("utf-8-sig"))
    if set(data) != {"state_batches"} or len(data["state_batches"]) != 1:
        raise ValueError("Choose one saved state review")
    state, record = next(iter(data["state_batches"].items()))
    if not valid_sample(state, record, pending=False) or record["reviewer"] != "Brian":
        raise ValueError("Mismatched sample, date, reviewer or decision")
    failures = sum(v is False for item in record["samples"].values() for v in item["codes"].values())
    if not failures and any(v is None for item in record["samples"].values() for v in item["codes"].values()):
        raise ValueError("Finish the 15 checks before importing a passing record")
    current = json.loads(config.read_text("utf8"))
    if apply:
        current["state_batches"][state] = record
        tmp = config.with_suffix(".json.tmp")
        with tmp.open("x", encoding="utf8") as output:
            json.dump(current, output, indent=2, sort_keys=True)
            output.write("\n")
        tmp.replace(config)
    return state, "blocked" if failures else "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task", required=True)
    create = sub.add_parser("build")
    for label in ("folder", "publications", "destination"):
        create.add_argument(label, type=Path)
    ingest = sub.add_parser("record")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.task == "build":
        build(args.folder, args.publications, args.destination)
    else:
        print(*import_record(args.path, apply=args.apply))


if __name__ == "__main__":
    main()
