"""Inspect or record human editorial review of a humanities source set.

Run from the repository root:
    python -m scripts.review_humanities_sources --list
    python -m scripts.review_humanities_sources --show suffrage-debate
    python -m scripts.review_humanities_sources --approve suffrage-debate --reviewer "Name" --digest <reviewed SHA256>

Read each linked edition, verify verbatim text and attribution, redistribution rights,
grade suitability, completeness and the question before recording an approval. An approved
manifest change is reviewed and deployed with the repository. Any subsequent change to
text, provenance, prompt or document order invalidates the receipt automatically.
"""
import argparse
import json
from datetime import date

from src.lms_agents.tools import humanities_sources as sources


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--show", metavar="SET")
    action.add_argument("--approve", metavar="SET")
    parser.add_argument("--reviewer")
    parser.add_argument("--digest")
    args = parser.parse_args()
    entries = sources.catalog_sets(include_drafts=True)
    if args.list:
        for entry in entries:
            print(entry["id"], entry["review_status"], entry["title"])
        return
    matches = [e for e in entries if e["id"] == (args.show or args.approve)]
    if not matches:
        parser.error("Unknown set.")
    entry = matches[0]
    if args.show:
        print(json.dumps(entry, ensure_ascii=False, indent=2))
        return
    if not args.reviewer or not args.reviewer.strip() or args.digest != entry["review_digest"]:
        parser.error("Specify your name and the exact digest shown for the edition you reviewed.")
    manifest = json.loads(sources.CATALOG.read_text(encoding="utf-8"))
    spec = next(s for s in manifest["sets"] if s["id"] == args.approve)
    material = {**spec, "sources": [manifest["sources"][key] for key in spec["sources"]]}
    if sources.collection_digest(material) != args.digest:
        parser.error("The manifest changed during review. Inspect the updated edition.")
    spec["review"] = {"reviewer": args.reviewer.strip(), "reviewed_at": date.today().isoformat(), "digest": args.digest}
    sources.CATALOG.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded review of {entry['id']}.")


if __name__ == "__main__":
    main()
