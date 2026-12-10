"""Source text, page breaks and rubric wording shared by the document exporters."""
from __future__ import annotations

import re
from textwrap import wrap

from src.lms_agents.tools.humanities_sources import read_sources


def _citations(question, sources):
    anchors = []
    for ref in question.get("evidence_refs") or []:
        if not isinstance(ref, dict):
            continue
        source = sources.get(ref.get("source_id")) if isinstance(ref.get("source_id"), str) else None
        start = ref.get("start")
        end = ref.get("end", start)
        if not source or type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(source["units"]):
            continue
        label, unit = source["label"], source["unit"]
        if start == end:
            anchor = f"{label}, {unit} {start}"
            span = rf"{start}(?!\d|\s*[-–—]\s*\d)"
        else:
            anchor = f"{label}, {unit}s {start}–{end}"
            span = rf"{start}\s*[-–—]\s*{end}(?!\d)"
        pattern = rf"(?<!\w){re.escape(label)}\s*,?\s+{unit}s?\s+{span}"
        if (anchor, pattern) not in anchors:
            anchors.append((anchor, pattern))
    return anchors


def _with_citations(text, anchors, *, prompt=False):
    if not isinstance(text, str) or not text.strip():
        return text
    missing = [label for label, pattern in anchors if not re.search(pattern, text, re.IGNORECASE)]
    if not missing:
        return text
    references = " · ".join(missing)
    # Keep inline answer choices at the end of student questions so Forms can separate them.
    return f"({references}) {text}" if prompt else f"{text.rstrip()} ({references})"


def cited_content(content: dict, *, teacher: bool = False, answers: dict | None = None) -> dict:
    """Display prompts and keyed answers with their stored anchors, leaving the source data intact."""
    if not content.get("sources") and not answers:
        return content
    sources = {s["id"]: s for s in read_sources(content)} if content.get("sources") else {}
    questions = []
    for question in content.get("questions") or []:
        if not isinstance(question, dict):
            questions.append(question)
            continue
        shown = dict(question)
        anchors = _citations(question, sources)
        field = "question_text" if question.get("question_text") else "text"
        if anchors and question.get(field):
            shown[field] = _with_citations(question[field], anchors, prompt=True)
        if teacher:
            answer = (answers or {}).get(str(question.get("question_number"))) or question.get("answer")
            if answer is not None:
                shown["answer"] = _with_citations(answer, anchors)
        questions.append(shown)
    return {**content, "questions": questions}


def source_heading(source: dict) -> str:
    if source.get("origin") == "legacy":
        return source.get("title") or "Reading"
    return " — ".join(dict.fromkeys(value for value in (source.get("label"), source.get("title")) if value)) or "Reading"


def source_credit(source: dict) -> str:
    provenance = source.get("provenance") or {}
    fields = (source.get("attribution"), provenance.get("edition"), provenance.get("context"), provenance.get("url"))
    return " · ".join(dict.fromkeys(str(value) for value in fields if value))


def reading_pages(sources: list[dict], *, max_chars: int = 600, max_units: int = 6) -> list[dict]:
    """Keep the original unit number when a long paragraph spans multiple pages."""
    pages = []
    for source in sources:
        chunks, chunk, length = [], [], 0
        for number, unit in enumerate(source["units"], 1):
            # Keep the edition's whitespace on a line that already fits.
            pieces = [unit] if len(unit) <= max_chars else wrap(
                unit, width=max_chars, expand_tabs=False, replace_whitespace=False, drop_whitespace=False, break_on_hyphens=False)
            for piece in pieces:
                if chunk and (length + len(piece) + 1 > max_chars or len(chunk) >= max_units):
                    chunks.append(chunk)
                    chunk, length = [], 0
                chunk.append((number, piece))
                length += len(piece) + 1
        if chunk:
            chunks.append(chunk)
        for index, paragraphs in enumerate(chunks, 1):
            pages.append({"heading": source_heading(source), "credit": source_credit(source),
                          "unit": source["unit"], "paragraphs": paragraphs,
                          "breaks_before": source.get("breaks_before", []),
                          "page": index, "pages": len(chunks)})
    return pages


# What one reading slide holds at a type size: characters a row, rows under a one-line heading, and the
# characters of a heading that still takes one line. The deck's sizes are its grade band's (.passage-text in
# slide_html_builder: 46, 38, 32 and 28 px on a 1920 px slide), measured in Chromium with each band's look,
# whose fonts are wider than the fallbacks, and kept about 15% under what fit so a wider text and the
# paragraph numbers still fit. Student slides set every grade's reading at 17 pt (student_slides._reading_text).
SLIDE_TEXT = {"k2": (58, 8, 36), "g35": (72, 12, 44), "g68": (86, 14, 52), "g912": (98, 15, 60),
              "student": (88, 13, 64)}


def _slide_chunks(units, breaks, *, prose, line_limit, width):
    """Count authored line breaks, wrapping, stanza gaps and paragraph spacing within a slide."""
    rows = 0
    page, page_breaks = [], []
    for number, unit in enumerate(units, 1):
        new_unit = True
        for line in unit.splitlines(keepends=True) or [""]:
            raw = line.rstrip("\r\n")
            # A character of Chinese, Japanese or Korean is about twice as wide as a letter.
            row = width // 2 if any(ord(char) > 0x2FFF for char in raw) else width
            pieces = wrap(raw, width=row, expand_tabs=False, replace_whitespace=False,
                          drop_whitespace=False, break_on_hyphens=False) or [""]
            pieces[-1] += line[len(raw):]
            for piece in pieces:
                gap = int(bool(new_unit and page and (prose or number in breaks)))
                if rows + gap + 1 > line_limit:
                    yield page, page_breaks
                    page, page_breaks, rows, gap = [], [], 0, 0
                if new_unit and number in breaks:
                    page_breaks.append(number)
                if page and page[-1][0] == number:
                    page[-1] = (number, page[-1][1] + piece)
                else:
                    page.append((number, piece))
                rows += gap + 1
                new_unit = False
    if page:
        yield page, page_breaks


def slide_reading_pages(sources: list[dict], band: str = "k2") -> list[dict]:
    """Paginate both the document and its identifying information for the slide text boxes of one type size
    (a key of SLIDE_TEXT: the deck's grade band, or "student")."""
    width, rows, heading_width = SLIDE_TEXT.get(band, SLIDE_TEXT["k2"])
    pages = []
    for index, source in enumerate(sources, 1):
        heading, credit = source_heading(source), source_credit(source)
        source_pages = []
        oversized = len(heading) > 60 or len(credit) > 120 or len((heading + credit).splitlines()) > 2
        if oversized:
            details = "\n".join(part for part in (heading, credit) if part)
            label = source.get("label") or f"Reading {index}"
            heading = label if len(label) <= 36 and len(label.splitlines()) == 1 else f"Reading {index}"
            for parts, _ in _slide_chunks([details], (), prose=False, line_limit=7, width=width):
                source_pages.append({"heading": heading, "credit": parts[0][1].rstrip("\r\n"),
                                     "paragraphs": [], "breaks_before": []})
            credit = ""
        unit = source["unit"]
        # The credit (small type, one or two lines) and a heading long enough for two lines take rows from the text.
        line_limit = rows - (0 if not credit else 1 if len(credit) <= width else 2) - (len(heading) > heading_width)
        for parts, breaks in _slide_chunks(source["units"], source.get("breaks_before", []),
                                           prose=unit != "line", line_limit=line_limit, width=width):
            source_pages.append({"heading": heading, "credit": credit,
                                 "paragraphs": [(n, s.rstrip("\r\n")) for n, s in parts], "breaks_before": breaks})
        for number, page in enumerate(source_pages, 1):
            pages.append({**page, "page": number, "pages": len(source_pages), "unit": unit})
    return pages


def model_readings(content: dict) -> list[dict]:
    return [{"id": source["id"], "label": source["label"], "title": source["title"], "attribution": source_credit(source),
             "unit": source["unit"], "units": source["units"], "breaks_before": source.get("breaks_before", [])}
            for source in read_sources(content)]


def revised_export(row: dict) -> bool:
    from src.lms_agents.tools.slide_artwork import artwork_caption
    content = row.get("content_json") or {}
    if content.get("passage") or content.get("sources") or content.get("analytic_rubric"):
        return True
    order = row.get("work_order") or (content.get("deck") or {}).get("meta") or {}
    has_art = any(content.get(key) for key in ("slide_artwork", "question_artwork", "worksheet_artwork",
                                               "tutorial_artwork", "teaching_artwork"))
    return bool(has_art and artwork_caption(order))


def deck_intro_pages(deck: dict, band: str) -> list[dict]:
    """Pages belonging to the optional, editable background reading before the original documents."""
    reading = deck.get("reading")
    if not reading:
        return []
    source = {"title": reading["title"], "unit": "paragraph", "units": reading["paragraphs"]}
    return slide_reading_pages([source], band)


def deck_readings(content: dict, band: str) -> list[dict]:
    """The reading slides of a deck whose sizes are `band`'s (slide_html_builder.band_for of its grade)."""
    return deck_intro_pages(content.get("deck") or {}, band) + slide_reading_pages(read_sources(content), band)


def reading_label(page: dict) -> str:
    return f"Read {page['page']} of {page['pages']}" if page["pages"] > 1 else "Read"


def rubric_criteria(content: dict) -> list[dict]:
    rubric = content.get("analytic_rubric")
    if not isinstance(rubric, dict):
        return []
    return [item for item in rubric.get("criteria") or [] if isinstance(item, dict)
            and item.get("label") and isinstance(item.get("levels"), list) and item["levels"]]


def rubric_lines(criterion: dict) -> list[str]:
    return [f"{score} — {description}" for score, description in enumerate(criterion["levels"])]


def rubric_title(content: dict) -> str:
    rubric = content.get("analytic_rubric") or {}
    title = str(rubric.get("title") or "Writing rubric")
    total = rubric.get("total_points")
    return f"{title} ({total} points)" if isinstance(total, int) else title


def rubric_pages(content: dict) -> list[dict]:
    """Long teacher-edited descriptors still fit on an editable or projected slide."""
    pages = []
    for criterion in rubric_criteria(content):
        lines = rubric_lines(criterion)
        for page in reading_pages([{"title": criterion["label"], "unit": "line", "units": lines}], max_chars=540):
            pages.append({"label": criterion["label"], "lines": [text for _, text in page["paragraphs"]]})
    return pages


def planner_prompts(content: dict, template: str = "") -> tuple[str, ...]:
    if template == "writing_prompts" or content.get("humanities_activity") in (
        "essay_planner", "classroom_dbq", "ap_us_history_dbq"
    ):
        return ("Thesis or claim", "Evidence and source reference", "Reasoning connecting the evidence to the claim")
    return ()
