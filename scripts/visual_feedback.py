"""Offline teacher comparisons. Only use fictional, shareable pages for both versions.

Build with render(cases), then keep its key private and share just the HTML.
python -m scripts.visual_feedback key.json returned-a.json returned-b.json
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import secrets


RUBRIC = [["Professional appearance", 20], ["Instructional usefulness", 20],
          ["Readability and hierarchy", 15], ["Illustrations and accuracy", 15],
          ["Grade fit", 10], ["Brand consistency", 10], ["Accessibility, print and export", 10]]
VERSIONS = ("original", "revised")


def _require(condition):
    if not condition:
        raise ValueError("Invalid, incomplete or outdated review format. Check the facilitator key and pages.")


def render(cases):
    """Build an offline page and a separate version key. Never include names or file paths."""
    pairs, key, titles = [], {}, set()
    for case in cases:
        title, prompt = case["title"], case["prompt"]
        _require(isinstance(title, str) and title.strip() and title not in titles and isinstance(prompt, str))
        titles.add(title)
        variants = []
        for version in VERSIONS:
            frames = case[version]
            _require(isinstance(frames, list) and 1 <= len(frames) <= 100)
            for uri in frames:
                _require(isinstance(uri, str) and uri.startswith("data:image/png;base64,"))
                _require(base64.b64decode(uri[22:], validate=True).startswith(b"\x89PNG\r\n\x1a\n"))
            digest = hashlib.sha256(json.dumps([title, prompt, frames], ensure_ascii=False).encode()).hexdigest()[:24]
            _require(digest not in key)
            key[digest] = dict(version=version, task=title, pages=len(frames))
            variants.append(dict(id=digest, frames=frames))
        # Randomize the embedded order too, so source order carries no version information.
        secrets.SystemRandom().shuffle(variants)
        pairs.append(dict(title=title, prompt=prompt, variants=variants))
    _require(bool(pairs))
    markup = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    data = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return markup.replace("__RUBRIC__", json.dumps(RUBRIC)).replace("__PAIRS__", data), key


def _choice(choice, expected):
    scores, critical = choice.get("scores"), choice.get("critical")
    pages, viewed = choice.get("pages"), choice.get("viewed")
    _require(type(pages) is int and 1 <= pages == expected <= 100 and isinstance(viewed, list))
    _require(all(type(i) is int and 0 <= i < pages for i in viewed) and len(set(viewed)) == len(viewed))
    _require(isinstance(scores, list) and len(scores) == len(RUBRIC))
    _require(all(n is None or (type(n) is int and 0 <= n <= bound)
                 for n, (_, bound) in zip(scores, RUBRIC)))
    _require(critical in ("yes", "no", "unsure", ""))
    done = len(viewed) == pages and critical in ("yes", "no") and None not in scores
    return done, critical == "yes", sum(scores) if done else None


def summarize(key, documents):
    """Recompute every score. Never use client verdicts, output free text or certify reviewers."""
    _require(isinstance(key, dict) and key)
    tasks = {}
    for item in key.values():
        _require(isinstance(item, dict) and isinstance(item.get("task"), str))
        task = tasks.setdefault(item["task"], dict(preferences=Counter(), versions={}))
        tag = item.get("version")
        _require(tag in VERSIONS and tag not in task["versions"])
        task["versions"][tag] = dict(scores=[], critical_flags=0)
    _require(all(len(t["versions"]) == 2 for t in tasks.values()))
    seen = set()
    for report in documents:
        _require(isinstance(report, dict) and report.get("schema") == "lulia-print-feedback-v1"
                 and report.get("rubric") == RUBRIC and isinstance(report.get("comparisons"), list))
        used, ballot = set(), []
        for comparison in report["comparisons"]:
            _require(isinstance(comparison, dict))
            choices, preference = comparison.get("choices"), comparison.get("preference")
            reason = comparison.get("reason")
            _require(isinstance(choices, list) and len(choices) == 2 and isinstance(reason, str) and len(reason) <= 1200)
            _require(preference in ("", "A", "B", "Either", "Neither"))
            complete, order = bool(preference and reason.strip()), []
            for choice in choices:
                _require(isinstance(choice, dict) and isinstance(choice.get("id"), str))
                token = choice["id"]
                _require(token in key and token not in used and key[token]["task"] == comparison.get("resource"))
                used.add(token)
                task = tasks[key[token]["task"]]
                tag = key[token]["version"]
                order.append(tag)
                done, blocked, score = _choice(choice, key[token].get("pages"))
                # Never discard an explicit critical finding, even on an unfinished ballot.
                result = task["versions"][tag]
                result["critical_flags"] += int(blocked)
                if done:
                    result["scores"].append(score)
                complete &= done
            vote = order["AB".index(preference)] if preference in ("A", "B") else preference
            if complete:
                task["preferences"][vote] += 1
            ballot.append([comparison["resource"], vote, reason, sorted(
                (c["id"], c["scores"], c["critical"], sorted(c["viewed"])) for c in choices)])
        _require(used == set(key))
        digest = hashlib.sha256(json.dumps(sorted(ballot)).encode()).digest()
        _require(digest not in seen)
        seen.add(digest)
    for task in tasks.values():
        for result in task["versions"].values():
            scores = result.pop("scores")
            mean = round(sum(scores) / len(scores), 2) if scores else None
            result.update(scored=len(scores), mean=mean, status=(
                "blocked" if result["critical_flags"] else
                "incomplete" if not scores or len(scores) != len(seen) else
                "featured score" if min(scores) >= 90 else
                "classroom score" if min(scores) >= 85 else "below target"))
    return {"returns": len(seen), "tasks": tasks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("returns", nargs="+", type=Path)
    args = parser.parse_args()

    def read(path):
        _require(path.stat().st_size <= 4_000_000)
        return json.loads(path.read_text(encoding="utf-8-sig"))

    try:
        print(json.dumps(summarize(read(args.key), map(read, args.returns)), indent=2))
    except (ValueError, OSError, TypeError, KeyError):
        parser.error("Check the key, file sizes, return format, duplicate submissions and page versions.")


if __name__ == "__main__":
    main()
