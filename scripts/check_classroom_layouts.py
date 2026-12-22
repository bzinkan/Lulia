"""Offline print checks on original K–12 teaching fixtures. Never sends or saves student data."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.lms_agents.config.teaching_cases import CASES
from src.lms_agents.tools.template_renderer import render_template

GRADES = {"k2": "K", "g35": "4", "g68": "7", "g912": "11"}
SUBJECTS = {"computing": "Computer science", "social": "Social studies", "pe": "Physical education",
            "languages": "Spanish", "ela": "ELA", "arts": "Visual arts"}
VIEWS = {"retro_earth": None, "illustrated": "cut_paper", "workbook": "workbook",
         "academic": "academic", "ink_saver": None}


def pages():
    for (family, band), case in sorted(CASES.items()):
        meta = {"grade": GRADES[band], "subject": SUBJECTS.get(family, family.title())}
        content = {"title": case.topics[0].capitalize(), "questions": [{
            "question_number": 1, "question_text": case.task, "answer": "PrivateMarker " + case.criteria,
        }]}
        for theme, look in VIEWS.items():
            for teacher in (False, True):
                doc = render_template("worksheet", content, theme=theme, answer_key=teacher, meta=meta)
                expected = look or {"k2": "cut_paper", "g35": "workbook", "g68": "field_notes", "g912": "academic"}[band]
                name = f"{band}-{family}-{theme}-" + ("teacher" if teacher else "student")
                if (f'class="sheet-body look-{expected}"' not in doc or ("PrivateMarker" in doc) != teacher
                        or ('id="ink-saver"' in doc) != (theme == "ink_saver")):
                    raise ValueError(f"{name} has a layout or answer visibility error")
                yield name, doc


def inspect(page, name, doc):
    page.set_content(doc, wait_until="load")
    problems = page.evaluate("""() => {
      const visible = [...document.querySelectorAll('.question-text,.lk-head,.answer-key-answer,.page')];
      const overlaps = visible.filter(e => e.clientWidth && e.scrollWidth > e.clientWidth + 2)
          .map(e => e.className);
      if ([...document.images].some(i => !i.complete || !i.naturalWidth)) overlaps.push("missing picture");
      return overlaps;
    }""")
    if problems:
        raise ValueError(f"{name} needs inspection: {problems}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chromium", type=Path, help="Optional installed browser path")
    cli.add_argument("--render", action="store_true", help="Also open each page in network-isolated print emulation")
    args = cli.parse_args()
    if not args.render:
        print(sum(1 for _ in pages()), "HTML checks passed")
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.chromium) if args.chromium else None)
        try:
            page = browser.new_page(viewport={"width": 816, "height": 1056})
            page.route("**/*", lambda route: route.abort())
            page.emulate_media(media="print")
            seen = 0
            for name, doc in pages():
                inspect(page, name, doc)
                seen += 1
            print(seen, "Chromium print checks passed")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
