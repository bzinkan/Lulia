"""Review one shared science drawing and reissue every affected copy together.

Only the two verified presentations of the very same unlabelled diagram are
interchangeable. Its letter, caption, observations and teaching days stay fixed.
"""
from __future__ import annotations

from contextlib import closing
import hmac
import re
from typing import Literal
from uuid import UUID, uuid4

from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, ConfigDict, Field

from src.lms_agents.tools import lesson_downloads, pack_changes, week_diagrams, week_figures
from src.lms_agents.tools import worksheet_layout, worksheet_visual_pack as families
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.worksheet_layout import LayoutError

_STALE = "This diagram or its materials changed. Open the current pack and review again."
_BROKEN = "The shared drawings do not match this pack. Review its materials before editing."
_COLOUR = re.compile(r"\b(?:colou?rs?|colou?red|red|orange|yellow|green|blue|purple|pink|brown|grey|gray)\b", re.I)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    class_id: UUID
    letter: Literal["A", "B"]
    display: Literal["ink", "colour"]
    review: str = Field(pattern=r"^[0-9a-f]{64}$")


def _token(kit, item):
    from src.lms_agents.tools.auth import _jwt_secret

    ids = [str(kit.plan[k]) for k in ("teacher_id", "class_id", "plan_id")]
    scope = "|".join(["pack-diagram-v1", *ids, kit.revision, item["letter"], item["key"]])
    return hmac.digest(_jwt_secret().encode(), scope.encode(), "sha256").hex()


def _checked_block(data):
    """Rebuild from the approved manifest, including captions and the allowed days."""
    block = data.get("figures") or {}
    if block.get("source") != "library" or not block.get("items"):
        raise LayoutError("Only shared library diagrams have alternate drawing styles.")
    sheet = {k: v for k, v in data.items() if k not in ("generation_progress", "figures")}
    choices = []
    for item in week_figures.items_of(data):
        art = week_diagrams._art(item["diagram"])
        if not art:
            raise LayoutError(_BROKEN)
        choices.append(week_diagrams.DiagramChoice(
            diagram=item["diagram"], digest=art["digest"], days=item["days"], display=item["display"]))
    if week_diagrams.checked(sheet, choices) != block:
        raise LayoutError(_BROKEN)
    return block


def _targets(kit):
    from src.lms_agents.tools.slide_artwork import question_art

    data = kit.plan["plan_data"]
    items = _checked_block(data)["items"]
    result = {item["letter"]: [] for item in items}
    for material in kit.materials:
        row = material.row
        order = row["work_order"]
        content = row["content_json"]
        day = lesson_downloads._reference_day(material, data)
        expected = (week_figures.for_day(data, day) if week_figures.prints_diagram(material.template) else [])
        printed = week_figures.attach({}, {"figures": expected})
        if ((order.get("figures") or []) != expected or (content.get("figures") or []) != printed.get("figures", [])
                or (expected and week_figures.letter_problems(content)[0])):
            raise LayoutError(_BROKEN)
        if expected and material.template == "student_slides":
            # A response slide has one media slot. Never replace a drawing in
            # the paper copy if a separate image masks it on that same slide.
            for q in content["questions"]:
                if (week_figures.letters_in(q.get("question_text"))
                        and (q.get("visual") or question_art(content, q.get("question_number")))):
                    raise LayoutError("A student slide needs both a picture and a shared figure. Review it first.")
        for figure in expected:
            result[figure["letter"]].append(material)
    if not all(result.values()):
        raise LayoutError(_BROKEN)
    return result


def _colour_task(material):
    """Keep a colour-dependent observation or answer linked to its original artwork."""
    row = material.row
    content = row["content_json"]
    parts = [content.get("instructions"), content.get("guide")]
    # The projection of a corrected key also contains a copy of the full
    # question, including unrelated raw table cells and drawing metadata.
    for entry in (row.get("answer_key") or {}).get("answer_key") or []:
        parts.extend(entry.get(k) for k in ("correct_answer", "acceptable_alternatives", "scoring_notes"))
    for q in content.get("questions") or []:
        parts.extend(q.get(k) for k in ("question_text", "text", "answer", "options", "explanation"))
    return any(_COLOUR.search(str(text)) for text in parts if text)


def _options(kit):
    targets = _targets(kit)
    for item in kit.plan["plan_data"]["figures"]["items"]:
        affected = targets[item["letter"]]
        art = week_diagrams._art(item["diagram"])
        if art["colour_uri"] and not any(_colour_task(m) for m in affected):
            yield item, art, affected


def _scope(cur, plan_id, teacher, room, *, lock):
    cur.execute("""SELECT c.subject, c.grade_level FROM lesson_plans p
                   JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                   WHERE p.plan_id=%s AND p.teacher_id=%s AND p.class_id=%s AND c.archived_at IS NULL""",
                (plan_id, teacher, room))
    cls = cur.fetchone()
    if not cls:
        raise lesson_downloads.NotFound()
    families._unused(cur, plan_id, teacher, room, lock=lock)
    kit = families._checked_kit(cur, plan_id, teacher, room)
    data = kit.plan["plan_data"]
    if cls["subject"] != data["subject"] or str(cls["grade_level"]) != str(data["grade_level"]):
        raise LayoutError(_STALE)
    return kit


def choices(plan_id, teacher, room):
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        kit = _scope(cur, plan_id, teacher, room, lock=False)
        return {"items": [
            {"letter": item["letter"], "title": art["title"], "display": item["display"],
             "review": _token(kit, item), "ink": week_diagrams._preview(art["uri"]),
             "colour": week_diagrams._preview(art["colour_uri"]),
             "affected": [{"day": m.day, "material": week_figures._KINDS[m.template],
                           "support": bool(m.profile)} for m in affected]}
            for item, art, affected in _options(kit)]}


def _revise(figures, replacement):
    """The plan, each order and the stored content have different whitelists of fields."""
    return [{**f, "display": replacement["display"], "key": replacement["key"]}
            if f["letter"] == replacement["letter"] else f for f in figures]


def _render(material, order, replacement):
    from src.lms_agents.tools.assignment_refiner import render_views
    from src.lms_agents.tools.teacher_guide_pages import render_guide
    from src.lms_agents.tools.visual_images import has_placeholder

    row = material.row
    # The download view already includes corrected keys. Persist the raw originals separately.
    content = week_figures.attach(dict(row["content_json"]), order)
    if material.template == "teacher_guide":
        views = {"student_html": "", "answer_key_html": render_guide(content, order), "renderer": "python"}
        required = ("answer_key_html",)
    else:
        views = render_views(row["output_template_id"], content, row["answer_key"],
                             row["design_theme"] or order["design_theme"], order)
        required = ("student_html", "answer_key_html")
    # The ink layer is present in either mode. Check the screen layer
    # specifically, so switching to ink cannot leave the old colour image.
    selected = f'<img class="fig-colour" alt="" src="{week_diagrams.uri(replacement)}">'
    for name in required:
        html = views[name]
        if (not html or has_placeholder(html) or selected not in html
                or f'Figure {replacement["letter"]}</span>' not in html):
            raise LayoutError("A revised drawing could not be displayed. The original pack is unchanged.")
    return views


def _store(cur, material, parent, replacement, token):
    from src.lms_agents.tools.create_orchestrator import _load_assignment_row

    aid = material.row["id"]
    row = _load_assignment_row(cur, material.row["work_order"]["teacher_id"], aid)
    content = row["content_json"]
    if ((row.get("questions") and row["questions"] != content["questions"])
            or (row.get("file_paths") or {}).get("original_file")):
        raise LayoutError(_BROKEN)
    order = row["work_order"]
    order["figures"] = _revise(order["figures"], replacement)
    revised = week_figures.attach(dict(content), order)
    views = _render(material, order, replacement)
    new_id, _ = worksheet_layout.store_copy(cur.connection, None, row, revised, views,
                                            visual_review=token, linked_parent=parent)
    return new_id


def _change(cur, plan_id, teacher, req):
    room = str(req.class_id)
    kit = _scope(cur, plan_id, teacher, room, lock=True)
    match = next((entry for entry in _options(kit) if entry[0]["letter"] == req.letter), None)
    if not match or not hmac.compare_digest(req.review, _token(kit, match[0])):
        raise LayoutError(_STALE)
    item, art, affected = match
    if item["display"] == req.display:
        raise LayoutError("Choose a different drawing style first.")
    replacement = {**item, "display": req.display, "key": week_diagrams._key(art, req.display)}
    plan = pack_changes._plan(cur, plan_id, teacher, lock=True)
    data = plan["plan_data"]
    before = pack_changes._snapshot(data)
    previous = data["figures"]
    data["figures"] = {**previous, "items": _revise(previous["items"], replacement)}
    moved = {}
    # The kit always enumerates class materials first, followed by their linked versions.
    for material in affected:
        aid = material.row["id"]
        parent = moved[material.row["parent"]] if material.profile else None
        moved[aid] = _store(cur, material, parent, replacement, req.review)
        if not material.profile:
            pack_changes._swap(data, aid, moved[aid], material.row["title"], "complete")
    record = {"id": uuid4().hex, "before": before, "after": pack_changes._ids(data),
              "created": list(moved.values()), "retired": {}, "diagram_before": previous,
              "diagram_after": data["figures"],
              "visual_family": families._family_stamps(cur, plan, [*moved, *moved.values()])}
    data["pack_changes"] = [*(data.get("pack_changes") or []), record][-pack_changes.MAX_UNDO:]
    style = "line art" if req.display == "ink" else "color"
    summary = f"Updated Figure {req.letter} to {style} across {len(moved)} linked copies."
    data["pack_chat"] = [*(data.get("pack_chat") or []),
                         {"role": "lulia", "text": summary}][-pack_changes.MAX_CHAT:]
    pack_changes._save(cur, plan, data)
    revised = families._checked_kit(cur, plan_id, teacher, room)
    if {m.row["id"] for m in _targets(revised)[req.letter]} != set(moved.values()):
        raise LayoutError(_BROKEN)
    return {"applied": True, "summary": summary}


def change(plan_id, teacher, req):
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        return _change(cur, plan_id, teacher, req)
