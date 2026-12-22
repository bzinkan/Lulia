"""A teacher-approved one-page alternative for short, text-only homework packets."""

import hashlib
import json
import math
import re
from html import escape
from uuid import uuid4

from .answer_rules import grading_key, has_key
from .trust import review_issues
from .sheet_looks import apply_ink_saver, theme_of_row
from .template_renderer import packet_days, standards_glossary

_CSS = """

@page{size:letter;margin:0}*{box-sizing:border-box}body{margin:0;background:white;color:#192f29;font-family:Arial,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}
main{padding:39px 44px 34px;width:816px;height:1056px;display:flex;flex-direction:column}
header,.row,.example,footer,.stamp{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-top:4px solid #16493d;padding-top:10px;color:#1a4c40;font-size:12.5px}
.stamp{font-size:11px;font-weight:bold;letter-spacing:1.45px}.logo{font:700 22px Georgia;letter-spacing:-.8px}
h1{font:700 34px/1.12 Georgia;margin:14px 0 5px;letter-spacing:-.8px}p{margin:0;line-height:1.4}
.name{display:flex;gap:16px}.name span{width:178px;border-bottom:1px solid #47665c}.name span:last-child{width:116px}
.intro{font-size:15px;margin-bottom:13px}.example{justify-content:flex-start;background:#eff4eb;border-left:4px solid #245448;padding:8px 17px;margin-bottom:9px;gap:22px}.example b{font-size:13px;display:block;text-transform:uppercase;letter-spacing:.8px;color:#16493d;margin-bottom:4px}.example p{font-size:14px}
.example div{width:487px}.row{height:24px;flex:none;gap:8px}.row h2{font-size:13px;letter-spacing:1.6px;text-transform:uppercase;color:#18483e;margin:0}.row div{flex:1;height:1px;background:#78988c}
section{display:flex;align-items:stretch;gap:22px;margin:3px 0 9px;flex:1 0 auto}
article{min-width:0;flex:1;display:flex;align-items:start;gap:9px}
.q{width:22px;flex:0 0 22px;background:#fff9ec;color:#203c33;border:1.3px solid #7b4d2c;border-radius:5px;font-size:13px;font-weight:700;text-align:center;line-height:21px}
.item{min-width:0;margin-top:1px;display:flex;align-self:stretch;flex:1;flex-direction:column;font-size:15px}.item p{line-height:1.3}.item b{font-size:14px;line-height:1.3;margin-top:5px;color:#144e3c}.item small{margin-top:4px;line-height:1.3;font-size:13px}.lines{margin-top:auto;border-bottom:1px solid #8a9991;border-top:1px solid #8a9991;height:26px;flex-shrink:0}
footer{font-size:12px;letter-spacing:.2px;color:#3e554e;padding-top:8px;border-top:1.6px solid #345848;margin-top:8px}

.example div{width:auto}.example p+p{margin-top:4px}
.item p{margin-bottom:15px}.key .item p{margin-bottom:0}
p,h1,small,b,span{overflow-wrap:anywhere;white-space:pre-line}
.junior .item,.junior .intro{font-size:17px}.junior .lines{height:31px}
.key .item p{font-size:14px}.key .item b{white-space:pre-line}
.signature{display:flex;gap:12px;align-items:end;margin-top:9px;font-size:12px}
.signature i{border-bottom:1px solid #708179;flex:1;height:18px}
.row span{font-size:12px;color:#16493d;font-weight:bold}
footer span:last-child{text-align:right}footer span:first-child{font-weight:bold}
"""
_CONTENT = {
    "questions",
    "packet_nights",
    "title",
    "instructions",
    "standards_glossary",
    "total_points",
    "description",
    "subject",
    "grade_level",
    "standards",
    "standards_ids",
    "learning_objective",
    "objective",
    "output_template_id",
    "template_id",
    "difficulty",
    "topic",
    "metadata",
}
_ITEM = {
    "question_number",
    "type",
    "question_type",
    "question_text",
    "answer",
    "correct_answer",
    "points",
    "standard_code",
    "standard_id",
    "difficulty",
    "explanation",
    "solution_work",
    "acceptable_alternatives",
    "scoring_notes",
    "skill",
    "id",
    "dok",
    "bloom_level",
    "standard_description",
    "topic",
    "objective",
}
_RICH = re.compile(r"<[/!]?[a-zA-Z]|\\[a-zA-Z()[\]]|\$\$|\$[^$\n]+\$(?!\d)|\*\*|!\[|_{9,}")
_SHORT = {"short_answer", "short_response", "fill_blank", "fill_in_the_blank", "numeric", "computation"}


class NotCompact(ValueError):
    """The original packet remains the authoritative print layout."""


def _unsupported(values, allowed):
    return any(k not in allowed and v for k, v in values.items())


def _plain(text, limit):
    return isinstance(text, str) and bool(text.strip()) and len(text) <= limit and not _RICH.search(text)


def _short_item(q):
    kind = q.get("type") or q.get("question_type")
    if kind and str(kind) not in _SHORT:
        return False
    # Ordinary generator items omit type. Only a plain prompt with an answer can qualify.
    if not kind and not has_key(str(q.get("answer") or q.get("correct_answer") or "")):
        return False
    return not re.search(
        r"\b(?:essay|paragraphs?|diagram|sketch|draw|plot|graph|table below|passage|on the map|"
        r"multiple choice|select all|choose from|circle the)\b|(?:^|\s)A[.)]\s.+\sB[.)]\s",
        str(q.get("question_text") or ""), re.I | re.S,
    )


def eligible(row):
    """Cheap availability check for the assignment toolbar. Never launch a browser here."""
    if row.get("output_template_id") != "homework_packet" or row.get("status") != "complete":
        return False
    order, content, qa = (row.get(k) or {} for k in ("work_order", "content_json", "qa_report"))
    if not all(isinstance(v, dict) for v in (order, content, qa)):
        return False
    if (
        row.get("renderer") == "compact"
        or row.get("accommodation_id")
        or str(row.get("work_order_id") or "").startswith("ACCOM-")
        or str(order.get("work_order_id") or "").startswith("ACCOM-")
        or order.get("week_version_profile")
        or qa.get("from_file")
        or qa.get("approved") is False
        or review_issues(qa)
        or (qa.get("key_check") or {}).get("problems")
        or not row.get("answer_key")
        or _unsupported(content, _CONTENT)
        or (row.get("file_paths") or {}).get("source")
        or any(
            order.get(k)
            for k in (
                "quarantined",
                "compact_review",
                "accommodations",
                "accommodation_id",
                "accommodation_profile_id",
                "browser_material",
                "reader_source",
                "humanities_activity",
                "humanities_map_id",
                "humanities_sources",
                "student_id",
            )
        )
    ):
        return False
    grade = str(order.get("grade_level") or row.get("class_grade") or "")
    qs = content.get("questions")
    if not (
        re.fullmatch(r"[3-9]|1[0-2]", grade)
        and isinstance(qs, list)
        and 1 <= len(qs) <= 10
        and qs == row.get("questions")
        and _plain(content.get("title"), 105)
        and _plain(content.get("instructions") or "Practice", 245)
    ):
        return False
    for n, q in enumerate(qs, 1):
        if (
            not isinstance(q, dict)
            or _unsupported(q, _ITEM)
            or str(q.get("question_number")) != str(n)
            or not _short_item(q)
            or not _plain(q.get("question_text"), 195)
            or re.search(
                r"\b(?:see|use|study|shown in|look at) (?:the |this )?(?:diagram|figure|graph|table|picture|map|passage)\b",
                q["question_text"],
                re.I,
            )
        ):
            return False
    return True


def _html(row, key):
    content = row["content_json"]
    order = row.get("work_order") or {}
    grade = int(order.get("grade_level") or row.get("class_grade"))
    subject = escape(str(order.get("subject") or row.get("class_subject") or "Practice"))
    key_copy = key is not None
    title = escape(content["title"])
    label = (
        "<strong>Teacher answer key</strong>"
        if key_copy
        else '<div class="name">Name<span></span>Date<span></span></div>'
    )
    css = _CSS
    if palette := theme_of_row(row):
        css += (
            f"body, .row h2, header, .example b, .item b, .row span {{ color:{palette.dark}; }}"
            f"h1 {{ font-family:{palette.display}; }}"
            f"header, footer, .example {{ border-color:{palette.dark}; }}"
            f".example {{ background:{palette.soft}; }}"
            f".q {{ background:{palette.primary}; color:white; border-color:{palette.primary}; }}"
            f".row div {{ background:{palette.muted}; }}"
        )
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        f"<title>{title}</title><style>{css}</style></head><body>",
        f'<main class="page {"junior" if grade < 6 else ""} {"key" if key_copy else ""}">',
        f'<header><div class="stamp"><span class="logo">Lulia</span> Grade {grade} &middot; {subject}</div>{label}</header>',
        f"<h1>{title}</h1>",
        f'<p class="intro">{escape(content.get("instructions") or "")}</p>',
    ]
    glossary = standards_glossary(content)
    if glossary:
        parts.append('<aside class="example"><div><b>Learning goals</b>')
        for code, wording in glossary.items():
            if not _plain(wording, 300):
                raise NotCompact("Keep the full packet for these learning goals.")
            parts.append(f"<p>{escape(code)} &middot; {escape(wording)}</p>")
        parts.append("</div></aside>")
    for day in packet_days(row["questions"], content.get("packet_nights")):
        points = ""
        if key_copy:
            subtotal = sum(key[int(q["question_number"]) - 1]["points"] for q in day["questions"])
            points = f"<span>{subtotal:g} pt</span>"
        parts.append(f'<div class="row"><h2>{escape(day["label"])}</h2><div></div>{points}</div><section>')
        for q in day["questions"]:
            n = int(q["question_number"])
            parts.append(
                f'<article><span class="q">{n}</span><div class="item"><p>{escape(q["question_text"])}</p>'
            )
            if key_copy:
                item = key[n - 1]
                answer = str(item["correct_answer"])
                if item["question_number"] != n or not _plain(answer, 320):
                    raise NotCompact("Review the answer key before making a shorter packet.")
                parts.append(f"<b>{escape(answer)} · {item['points']:g} pt</b>")
                # Don't resurface a superseded answer via an old explanation.
                if str(n) not in (row.get("key_corrections") or {}):
                    notes = [
                        str(v)
                        for v in (
                            item.get("scoring_notes"),
                            q.get("explanation"),
                            *(item.get("acceptable_alternatives") or []),
                        )
                        if v and str(v) != answer
                    ]
                    for note in dict.fromkeys(notes):
                        if not _plain(note, 320):
                            raise NotCompact("Keep the full packet for the teacher notes.")
                        parts.append(f"<small>{escape(note)}</small>")
            else:
                parts.append('<div class="lines"></div>')
            parts.append("</div></article>")
        parts.append("</section>")
    codes = dict.fromkeys(str(q["standard_code"]) for q in row["questions"] if q.get("standard_code"))
    if key_copy:
        notes = row["answer_key"].get("grading_notes")
        if notes:
            if not _plain(notes, 320):
                raise NotCompact("Keep the full packet for the grading instructions.")
            parts.append(f'<p class="intro"><b>Grading notes</b> {escape(notes)}</p>')
        caption = f"Teacher copy · {sum(item['points'] for item in key):g} points total"
    else:
        parts.append(
            '<div class="signature">Parent/Guardian Signature<i></i>Date<i></i>Teacher note<i></i></div>'
        )
        caption = "Weekly practice"
    parts.append(
        f"<footer><span>{caption}</span><span>{escape(' · '.join(codes))}</span></footer></main></body></html>"
    )
    doc = "".join(parts)
    return apply_ink_saver(doc) if row.get("design_theme") == "ink_saver" else doc


def _verify(views):
    import pymupdf
    from playwright.sync_api import Error, sync_playwright

    message = "This packet needs more room. Keep the original layout for legible questions, answers and working space."
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 816, "height": 1056})
                page.set_default_timeout(12000)
                page.route("**/*", lambda route: route.abort())
                page.emulate_media(media="print")
                for doc in views:
                    page.set_content(doc)
                    ok = page.evaluate("""async () => {
                      await document.fonts.ready
                      const box = e => e.getBoundingClientRect()
                      return box(document.querySelector('footer')).bottom <= 1023
                        && [...document.querySelectorAll('main *')].every(el =>
                          box(el).right <= 773 && box(el).left >= 43 && el.scrollWidth <= el.clientWidth + 1)
                        && [...document.querySelectorAll('.lines')].every(el =>
                          box(el).top - box(el.previousElementSibling).bottom >= 14 && box(el).height >= 26)
                    }""")
                    if not ok:
                        raise NotCompact(message)
                    raw = page.pdf(format="Letter", prefer_css_page_size=True, print_background=True)
                    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                        if len(pdf) != 1 or "\ufffd" in pdf[0].get_text():
                            raise NotCompact(message)
                        if any(
                            x0 < 25 or x1 > 587 or y0 < 20 or y1 > 772
                            for x0, y0, x1, y1, *_ in pdf[0].get_text("words")
                        ):
                            raise NotCompact(message)
            finally:
                browser.close()
    except Error as exc:
        raise NotCompact(
            "Could not check the printed pages. Please retry or keep the original packet."
        ) from exc


def _check_points(row, key):
    rubric, content = row["answer_key"], row["content_json"]
    if not isinstance(rubric, dict) or not isinstance(rubric.get("answer_key"), list):
        return False
    entries = rubric["answer_key"]
    if len(entries) != len(key) or any(not isinstance(k, dict) for k in entries):
        return False
    numbered = {str(k.get("question_number")): k for k in entries}
    try:
        for n, (q, entry) in enumerate(zip(row["questions"], key), 1):
            value = entry["points"]
            if (
                not math.isfinite(value)
                or value <= 0
                or str(n) not in numbered
                or ("points" not in q and "points" not in numbered[str(n)])
                or any(isinstance(obj.get("points"), bool) or float(obj.get("points", value)) != value
                       for obj in (q, numbered[str(n)]))
            ):
                return False
        total = sum(k["points"] for k in key)
        return all(not isinstance(obj.get("total_points"), bool)
                   and math.isclose(float(obj.get("total_points", total)), total) for obj in (content, rubric))
    except (ValueError, TypeError, OverflowError):
        return False


def prepare(row):
    if not eligible(row):
        raise NotCompact("Keep the full layout to preserve this packet’s content and supports.")
    key = grading_key(row, source=True)
    if (
        len(key) != len(row["questions"])
        or not _check_points(row, key)
        or any(not has_key(q.get("correct_answer")) for q in key)
    ):
        raise NotCompact("Check the answer key before making a shorter packet.")
    student, teacher = _html(row, None), _html(row, key)
    _verify((student, teacher))
    return {"student_html": student, "answer_key_html": teacher, "renderer": "compact"}


def digest(row, views):
    fields = (
        "assignment_id",
        "class_id",
        "teacher_id",
        "version",
        "title",
        "output_template_id",
        "design_theme",
        "status",
        "questions",
        "content_json",
        "answer_key",
        "key_corrections",
        "work_order",
        "standards_ids",
        "pack_id",
        "qa_report",
        "class_grade",
        "class_subject",
    )
    data = json.dumps([[row.get(k) for k in fields], views], sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


class MissingPacket(Exception):
    pass


def review_packet(aid, teacher_id, review):
    from src.lms_agents.crews import assignment_crew
    from .assignment_refiner import _work_order_from_row
    from .google_integration_sync import transaction

    def source(cur, lock=False):
        cur.execute(
            """SELECT a.* FROM assignments a
            WHERE a.assignment_id = %s AND a.teacher_id = %s AND
                (a.class_id IS NULL OR EXISTS (SELECT 1 FROM classes c
                  WHERE c.class_id = a.class_id AND c.teacher_id = a.teacher_id))"""
            + (" FOR UPDATE OF a" if lock else ""),
            (aid, teacher_id),
        )
        if not (row := cur.fetchone()):
            raise MissingPacket()
        return row

    with transaction() as cur:
        row = source(cur)
    views = prepare(row)
    token = digest(row, views)
    if review is None:
        return {"student_html": views["student_html"], "review": token}

    # Render outside the transaction, then serialize saves on the original.
    with transaction() as cur:
        row = source(cur, lock=True)
        if review != token or review != digest(row, views) or not eligible(row):
            raise NotCompact("The packet changed. Close this preview and review the latest version.")
        cur.execute(
            """SELECT assignment_id, version FROM assignments
            WHERE source_assignment_id = %s AND teacher_id = %s AND work_order->>'compact_review' = %s
              AND renderer = 'compact' ORDER BY created_at LIMIT 1""",
            (aid, teacher_id, review),
        )
        if existing := cur.fetchone():
            new_id, version = str(existing["assignment_id"]), existing["version"]
        else:
            order = _work_order_from_row(row)
            order.update(
                work_order_id=f"COMPACT-{uuid4().hex[:14]}",
                source_assignment_id=aid,
                output_template_id="homework_packet",
                output_format="html",
                plan_id=None,
                question_count=len(row["questions"]),
                prepared=False,
                compact_review=review,
                standards_ids=row["standards_ids"] or [],
                design_theme=row["design_theme"] or "retro_earth",
            )
            version = (row["version"] or 1) + 1
            new_id = assignment_crew._store_assignment(
                order,
                row["content_json"],
                row["answer_key"],
                row["qa_report"] or {},
                views,
                source_assignment_id=aid,
                version=version,
                connection=cur.connection,
                pack_id=row.get("pack_id"),
                key_corrections=row.get("key_corrections"),
            )
        return {
            "assignment_id": new_id,
            "version": version,
            "summary": "One-page homework saved. Your original packet and answer key are still available.",
        }
