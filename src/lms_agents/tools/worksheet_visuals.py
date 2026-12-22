"""Reviewed worksheet visual revisions, without accepting drawing JSON or prompts from the client."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken

from src.lms_agents.tools import lesson_photos, slide_artwork, specimen_photos, visual_renderer as drawings
from src.lms_agents.tools import worksheet_layout as layout
from src.lms_agents.tools.worksheet_layout import LayoutError


def _cipher():
    from src.lms_agents.tools.auth import _jwt_secret
    key = hmac.digest(_jwt_secret().encode(), b"lulia/review-worksheet-visual/v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def _brief_for(content, q):
    """Keep existing art tied to its original question. A named specimen offers a second safe source."""
    if brief := slide_artwork.worksheet_image_request(content):
        return brief if brief["question_number"] == q["question_number"] else None
    v = q.get("visual") or {}
    if (v.get("type") != "specimen_photo" or content.get("instructional_image")
            or content.get(slide_artwork.WORKSHEET_FIELD) or content.get(slide_artwork.QUESTION_FIELD)):
        return None
    pid = specimen_photos.match(q.get("question_text") or q.get("text"))
    if pid and pid == v.get("specimen"):
        entry = specimen_photos.get(pid)
        brief = {"question_number": q["question_number"], "description": f"{entry['name']}, {entry['view']}."}
        # Only if this sheet can carry the drawing without changing the layout of other questions.
        return slide_artwork.worksheet_image_request({
            **content, "instructional_image": brief,
            "questions": [{**item, "visual": None} if item is q else item for item in content["questions"]],
        })


def uses_ai(row, number, action):
    return action == "illustration" or (action == "photo" and bool(slide_artwork.question_art(row.get("content_json") or {}, number)))


def _has_intermediate_ticks(v):
    """Avoid removing the sole scale reference from a line or exposing an intentionally blank scale."""
    if not v.get("show_labels", True):
        return False
    try:
        denom = int(v.get("denominator") or 0)
        interval = 1 / denom if denom else float(v.get("interval", 1))
        ticks = (float(v.get("max", 1 if denom else 10)) - float(v.get("min", 0))) / interval
        return 3 <= ticks <= 60 and math.isclose(ticks, round(ticks))
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return False


def _can_swap_counters(row, q):
    from src.lms_agents.tools.answer_rules import grading_key
    v = q["visual"]
    if v.get("label") or q.get("options") or q.get("choices"):
        return False
    icon = re.escape(str(v.get("icon") or "circle"))
    directions = str(row["content_json"].get("instructions") or "")
    if re.search(rf"\b(?:{icon}|apple|star|square|circle|dot|shape|colou?r)s?\b", directions, re.I):
        return False
    size = sum(drawings._counting_groups(v) or []) or v.get("count")
    key = next((item for item in grading_key(row, source=True) if item["question_number"] == q["question_number"]), {})
    # A keyed noun, a correction that does not match the visible count, or an invalid count must stay untouched.
    return (type(size) is int and 0 < size <= 20 and
            re.fullmatch(rf"{size}(?: (?:objects?|things?|counters?))?\.?", str(key.get("correct_answer") or "").strip(), re.I))


def _options(row, q):
    """An allowlist derived again on every request. Never replace a keyed visual with decorative artwork."""
    content = row["content_json"]
    order = row.get("work_order") or {}
    stem = str(q.get("question_text") or q.get("text") or "")
    task = f"{content.get('instructions') or ''} {stem}"
    v = q.get("visual") or {}
    if not isinstance(v, dict):
        return {}
    if row.get("plan_id"):
        from src.lms_agents.tools import week_figures
        # A shared plate, figure caption or lesson reference belongs to the full approved plan.
        # Local structured drawings elsewhere on that worksheet can still be adjusted.
        if week_figures.letters_in(task) or (not v and (content.get("figures") or order.get("figures"))):
            return {}
    kind = str(v.get("type") or "").lower()
    actions = {}

    def toggle(field, current, label):
        actions[("remove_" if current else "add_") + field] = ("Remove " if current else "Add ") + label

    if kind == "data_table" and drawings.table_quantities(v):
        if not re.search(r"\b(pictures?|icons?|pictographs?|pictograms?|symbols?)\b", task, re.I):
            toggle("picture_counts", v.get("picture_counts") is True, "pictures for the counts in the table")
    elif kind in drawings._CLOCK_TYPES:
        if not (isinstance(v.get("clocks"), list) and any("minute_labels" in c for c in drawings._clock_items(v))):
            if not re.search(r"\b(label|write|fill in)\b.{0,18}\b(minutes?|numbers?)\b|minute labels?", task, re.I):
                toggle("minute_labels", v.get("minute_labels"), "five-minute labels")
    elif kind in drawings._GRID_TYPES:
        if not re.search(r"\b(labels?|number|scale)\b.{0,18}\b(ax[ei]s|ticks?)\b|axis labels?", task, re.I):
            default = any(k in v for k in ("functions", "answer_functions", "answer_points", "answer_lines"))
            numbered = v.get("show_axis_labels", default)
            if numbered:
                try:
                    x0, x1, y0, y1 = drawings.function_graphs.bounds(v)
                except ValueError:
                    return {}
                # The renderer omits axes outside the plot and thins wide scales.
                # Without a visible origin and one box per unit there is no way to infer coordinates.
                if any(not lo <= 0 <= hi or drawings.function_graphs.ticks(lo, hi, 40).step != 1
                       for lo, hi in ((x0, x1), (y0, y1))):
                    return {}
            toggle("show_axis_labels", numbered, "axis numbers")
    elif kind == "number_line" and _has_intermediate_ticks(v):
        if not re.search(r"\b(labels?|missing|printed|unlabelled|unlabeled|scale)\b", task, re.I):
            if v.get("end_labels_only") is True:
                actions["full_ticks"] = "Restore numbers under every tick"
            else:
                actions["simple_ticks"] = "Keep only the two end numbers"
    elif kind in drawings.LABEL_TASK_TYPES:
        labels = v.get("labels") or []
        if not isinstance(labels, list):
            return {}
        plan = drawings._library_plan(v.get("subject"), labels)
        if plan and labels and len(labels) > 1 and not re.search(r"\b(word bank|word list|bank of words)\b", task, re.I):
            toggle("student_word_bank", v.get("student_word_bank") is not False, "word bank under the diagram")
        if plan and not re.search(r"\b(colou?r|red|blue|green|yellow|purple|orange|pink|brown|gray|grey)\b", task, re.I):
            if v.get("line_art"):
                actions["restore_diagram"] = "Restore the original diagram style"
            else:
                actions["simple_diagram"] = "Simplify to a line drawing"
    elif kind == "counting_objects":
        # Only exchange neutral counters. Never substitute the subject of a word problem.
        if (re.fullmatch(r"\s*(?:how many (?:objects|things|counters)(?: are there| do you see)?|"
                         r"count (?:the |these )?(?:objects|things|counters))[?.! ]*", stem, re.I)
                and _can_swap_counters(row, q)):
            for icon, name in (("circle", "plain dots"), ("star", "stars"), ("apple", "apples")):
                if icon == "apple" and not drawings.picture_library.resolve(icon):
                    continue
                if (v.get("icon") or "circle") != icon:
                    actions["count_" + icon] = "Use " + name + " for counters"
    elif kind in drawings._PICTURE_TYPES or kind in drawings._SHAPE_TYPES:
        shapes = kind in drawings._SHAPE_TYPES
        choices = drawings._shape_items(v) if shapes else drawings._picture_items(v)
        if (len(choices) > 1 and all(c["name"] and not c["label"] for c in choices)
                and not q.get("options") and not q.get("choices") and not re.search(r"(?i:\bletters?\b)|\b[A-Z]\b", task)):
            # Never strip lettering inherited from a question or scoring key that might refer to it.
            if not v.get("letters") or v.get("added_letters") is True:
                toggle("letters", v.get("letters"), "reference letters under " + ("shapes" if shapes else "pictures"))
    elif not v or kind == "specimen_photo":
        if order.get("reader_source") or order.get("browser_material") or order.get("humanities_map_id"):
            return {}
        if re.search(r"\b(count|how many|diagram|label|graph|map|figure|chart|table|measure|scale)\b", task, re.I):
            return layout.pack_space_actions(row, q)
        # Never send the question, key or grade records.
        brief = _brief_for(content, q)
        if brief and lesson_photos.image_enabled():
            actions["illustration"] = "Generate a new illustration"
        subject = order.get("subject") or row.get("class_subject")
        if not v and lesson_photos.kind_of(subject) == "science":
            if uses_ai(row, q["question_number"], "photo") and not brief:
                return actions  # Digital-only art on a print layout that cannot carry an illustration.
            pid = specimen_photos.match(stem)
            if pid and (not brief or specimen_photos.match(brief["description"]) == pid):
                actions["photo"] = "Use a real photo of " + specimen_photos.get(pid)["name"].lower()
    actions.update(layout.pack_space_actions(row, q))
    return actions


def _matching_options(row, q, support):
    """Intersect independent menus. A matching position or a shared profile is not an item ID."""
    options = _options(row, q)
    for copy in support:
        if not options:
            return {}
        adapted = next((item for item in copy["content_json"]["questions"]
                        if item["question_number"] == q["question_number"]), None)
        if adapted is None:
            continue  # The pack check proved this profile retains a reduced subset of the original IDs.
        if any(k in q and adapted.get(k) != q[k] for k in
               ("skill", "standard_code", "question_type", "response_mode", "points")):
            return {}
        # Allow simplified wording around the same problem and a different print size.
        # Reject a redrawn problem or a changed stem with no corroborating evidence.
        visual, other = q.get("visual") or {}, adapted.get("visual") or {}
        if not isinstance(other, dict):
            return {}
        drawing = {k: v for k, v in visual.items() if k != "size"}
        if drawing != {k: v for k, v in other.items() if k != "size"}:
            return {}
        same_text = q.get("question_text") == adapted.get("question_text")
        if not same_text and (not drawing or q.get("answer") is None or not str(q["answer"]).strip()
                              or adapted.get("answer") != q["answer"]):
            return {}
        own = _options(copy, adapted)
        options = {k: title for k, title in options.items() if own.get(k) == title}
        # A checked asset may be reused only for the same subject, description and original question.
        if ("photo" in options or "illustration" in options) and (
                not same_text or _brief_for(row["content_json"], q) != _brief_for(copy["content_json"], adapted)
                or uses_ai(row, q["question_number"], "photo") != uses_ai(copy, q["question_number"], "photo")):
            options.pop("photo", None)
            options.pop("illustration", None)
    return options


def items(row, *, approved_pack=False, support=()):
    result = []
    for q in layout._questions(row, approved_pack=approved_pack):
        if options := _matching_options(row, q, support):
            result.append({"number": q["question_number"],
                           "actions": [{"id": k, "title": v, "uses_ai": uses_ai(row, q["question_number"], k)}
                                       for k, v in options.items()]})
    return result


def _replace_art(row, content, q, action, made, saving):
    """A preview may create/check a picture. Saving only reads the exact picture that passed review."""
    number = q["question_number"]
    brief = _brief_for(content, q)
    if not uses_ai(row, number, action):
        made = {"photo": specimen_photos.match(q.get("question_text") or q.get("text"))}
    elif not saving:
        show = brief["description"]
        if action == "illustration":
            # Vary the composition while retaining the entire checked subject and the regular image budget.
            prefix = "Clean outlines. " if content.get("art_treatment") != "lines" else "Soft shading. "
            show = prefix + show if len(prefix + show) <= 320 else show
        order = row.get("work_order") or {}
        subject = lesson_photos.kind_of(order.get("subject") or row.get("class_subject"))
        grade = str(order.get("grade_level") or row.get("class_grade") or "")
        try:
            made = lesson_photos.paint(
                [show], teacher_id=str(row["teacher_id"]), subject=subject,
                grade=grade if re.fullmatch(r"[Kk]|[1-9]|1[0-2]", grade) else None,
                style="photo" if action == "photo" else "illustration", library_only=action == "photo",
            ).get(show)
        except Exception:
            raise LayoutError("The image service is unavailable. Your worksheet is unchanged.") from None
    made = lesson_photos.made_of(made)
    if action == "photo":
        if not made or not made.get("photo") or made["photo"] != specimen_photos.match(q.get("question_text") or q.get("text")):
            raise LayoutError("No verified photo fits this question. Your worksheet is unchanged.")
        q["visual"] = {"type": "specimen_photo", "specimen": made["photo"]}
        if brief:
            for key in ("instructional_image", slide_artwork.WORKSHEET_FIELD, slide_artwork.QUESTION_FIELD, "art_treatment"):
                content.pop(key, None)
    else:
        if not made or made.get("photo") or not (image := lesson_photos.art(made)):
            raise LayoutError("No checked illustration was available. Try again later or keep the original.")
        if image == slide_artwork.encoded_art(content, slide_artwork.WORKSHEET_FIELD):
            raise LayoutError("That image matches the original. Your worksheet is unchanged.")
        q.pop("visual", None)
        content["instructional_image"] = brief
        content[slide_artwork.WORKSHEET_FIELD] = image
        content.pop(slide_artwork.QUESTION_FIELD, None)
        content["art_treatment"] = "shading" if content.get("art_treatment") == "lines" else "lines"
        if not slide_artwork.encoded_art(content, slide_artwork.WORKSHEET_FIELD):
            raise LayoutError("That illustration cannot be printed on this worksheet.")
    return made


def _student_description(content, number, action):
    """Describe the selected change on this student page, never the key, image prompt or profile."""
    from src.lms_agents.tools.visual_images import drawing_description

    if number is None:
        return ""  # A shortened copy does not contain this question.
    item = next(q for q in content["questions"] if q["question_number"] == number)
    if action.startswith("space_"):
        space = (item.get("print_layout") or {}).get("space")
        return {"lines": "Extra ruled lines below the question.", "box": "Extra work box below the question."}.get(
            space, "Standard answer space.")
    visual = item.get("visual") or {}
    kind = str(visual.get("type") or "").strip().lower()
    if kind in drawings._CLOCK_TYPES or kind in ("number_line", "counting_objects", "specimen_photo"):
        return drawing_description(visual)
    # Compare the feature that the teacher can change. Shape names, picture names,
    # diagram labels and keyed coordinates can be the very answers students must supply.
    if kind in drawings._GRID_TYPES:
        default = any(k in visual for k in ("functions", "answer_functions", "answer_points", "answer_lines"))
        return ("Coordinate grid with axis numbers." if visual.get("show_axis_labels", default)
                else "Coordinate grid without axis numbers.")
    if kind in drawings._PICTURE_TYPES or kind in drawings._SHAPE_TYPES:
        noun = "Pictures" if kind in drawings._PICTURE_TYPES else "Shapes"
        return noun + (" with reference letters." if visual.get("letters") else " without reference letters.")
    if kind in drawings.LABEL_TASK_TYPES:
        style = "Simplified line drawing." if visual.get("line_art") else "Original diagram style."
        if not visual.get("labels"):
            return style
        bank = "No word bank." if visual.get("student_word_bank") is False else "Word bank below the diagram."
        return f"{style} {bank}"
    if kind == "data_table":
        return ("Table counts shown as numbers with matching pictures." if visual.get("picture_counts") is True
                else "Table counts shown as numbers only.")
    if action in ("illustration", "photo"):
        if not slide_artwork.question_art(content, number):
            return "No illustration for this question."
        return {"lines": "Outline illustration.", "shading": "Shaded illustration."}.get(
            content.get("art_treatment"), "Illustration.")
    return ""


@dataclass
class Edition:
    row: dict
    number: int | None
    content: dict
    views: dict
    original: str

    def student_pages(self, action):
        return {
            "original_student_html": self.original,
            "student_html": self.views["student_html"],
            "original_student_description": _student_description(self.row["content_json"], self.number, action),
            "student_description": _student_description(self.content, self.number, action),
        }


def proposed(row, thread, number, action, review=None, *, package_revision=None, support=()):
    """Authenticate the preview before reading any stored artwork. Invalidate on key, thread or source changes."""
    questions = layout._questions(row, approved_pack=bool(package_revision))
    q = next((q for q in questions if q["question_number"] == number), None)
    if not q or action not in _matching_options(row, q, support):
        raise LayoutError("This change is unavailable for that question. Reopen the visual editor.")
    source = row["content_json"]
    scope = thread or {"thread_id": None, "artifact_ids": [], "updated_at": None}
    linked_ids = [layout.review_id(scope, copy, copy["content_json"], copy.get("design_theme")) for copy in support]
    source_id = layout.review_id(scope, row, source, [number, action, row.get("plan_id"), package_revision, linked_ids,
                                                       row.get("design_theme"), row.get("class_subject"),
                                                       row.get("class_grade"), row.get("pack_id"), row.get("assigned_date")])
    stale = LayoutError("This preview has changed or expired. Preview the visual again.")
    made = None
    if review is not None:
        try:
            bound, made, expected = json.loads(_cipher().decrypt(review.encode(), ttl=1800))
        except (InvalidToken, ValueError, TypeError):
            raise stale from None
        if bound != source_id:
            raise stale
    main, made = _edition(row, number, action, made, saving=review is not None)
    # Never generate again for a linked copy. Every edition renders its own questions,
    # accommodations and corrected key. The signature covers every before/after page.
    editions = [main, *(_edition(copy, number, action, made, saving=True)[0] for copy in support)]
    rendered = [layout.review_id(scope, e.row, e.content, [e.number, e.original, e.views]) for e in editions]
    if review is not None:
        if rendered != expected:
            raise stale
        return editions, hashlib.sha256(review.encode()).hexdigest()
    token = _cipher().encrypt(json.dumps([source_id, made, rendered]).encode()).decode()
    return editions, token


def prepare(row, thread, number, action, review=None, *, package_revision=None):
    """Single-edition helper for callers without linked support copies."""
    editions, token = proposed(row, thread, number, action, review, package_revision=package_revision)
    return editions[0].content, editions[0].views, token


def _edition(row, number, action, made, *, saving):
    source = row["content_json"]
    content = deepcopy(source)
    q = next((q for q in source["questions"] if q["question_number"] == number), None)
    if q is None:
        views = layout.render_copy(row, content)
        return Edition(row, None, content, views, views["student_html"]), made
    target = next(item for item in content["questions"] if item["question_number"] == number)
    if action in ("photo", "illustration"):
        made = _replace_art(row, content, target, action, made, saving)
    elif action.startswith("space_"):
        settings = target.setdefault("print_layout", {})
        layout.set_space(settings, action.removeprefix("space_"))
        if not settings:
            target.pop("print_layout")
    else:
        v = target["visual"]
        verb, field = action.split("_", 1)
        if verb == "count":
            v["icon"] = field
        elif field == "diagram":
            v["line_art"] = verb == "simple"
        elif field == "ticks":
            v["end_labels_only"] = verb == "simple"
        else:
            v[field] = verb == "add"
            if field == "letters":
                v["added_letters"] = v[field]
    views = layout.render_copy(row, content)
    before = layout.render_copy(row, deepcopy(source))["student_html"]
    if views["student_html"] == before:
        raise LayoutError("That change would leave the student page the same.")
    if action.startswith("space_"):
        # A stylesheet change alone is not evidence the selected writing space actually printed.
        old, new = q.get("print_layout", {}).get("space"), target.get("print_layout", {}).get("space")
        for kind in ("lines", "box"):
            mark = f'<div data-extra-space="{kind}">'
            if views["student_html"].count(mark) - before.count(mark) != (new == kind) - (old == kind):
                raise LayoutError("This question cannot show that answer space.")
    return Edition(row, number, content, views, before), made
