"""Reviewed, deterministic print changes for one item in a Create worksheet.

Never take drawing data, HTML, answers, asset IDs or question text from a client.
The settings affect the worksheet renderer only. A save copies the source into
a new version together with its key corrections and the original QA report.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from uuid import uuid4


class LayoutError(ValueError):
    """The requested worksheet change is unavailable."""


SPACES = {"lines": "Add ruled lines", "box": "Add a work box", "normal": "Restore normal answer space"}


def set_space(settings, value):
    """Only change the per-item extra space. Keep all required lines and accommodation settings."""
    if value not in SPACES:
        raise LayoutError("Choose an available answer space.")
    if value == "normal":
        settings.pop("space", None)
    else:
        settings["space"] = value


def pack_space_actions(row, q):
    """Offer writing room only on a pack worksheet with a writable, local question."""
    if not row.get("plan_id"):
        return {}
    return _space_actions(row["content_json"], row.get("work_order") or {}, q, row.get("class_grade"))


def _space_actions(content, order, q, grade=None):
    from src.lms_agents.tools import visual_renderer, week_figures
    from src.lms_agents.tools.template_renderer import MERMAID_TYPES, answers_on_picture

    snapshot = order.get("lesson_collection") or {}
    v = q.get("visual") or {}
    if not isinstance(v, dict):
        return {}
    kind = str(v.get("type") or "").lower()
    settings = q.get("print_layout", {})
    if (not isinstance(settings, dict) or settings.get("space", "normal") not in ("normal", "lines", "box")
            or not str(q.get("question_text") or "").strip()
            or q.get("options") or q.get("choices") or order.get("delivery") == "student_slides"
            or q.get("question_type") in ("multiple_choice", "multi_select", "true_false", "matching",
                                          "fill_blank", "fill_in_blank", "fill_in_the_blank")
            or content.get("figures") or order.get("figures") or not isinstance(snapshot, dict) or snapshot.get("figures")
            or week_figures.letter_problems(content)[0]
            or (v and (kind not in visual_renderer.VISUAL_HANDLERS or kind in MERMAID_TYPES or kind == "file_picture"))
            or answers_on_picture(q, grade=order.get("grade_level") or grade)):
        return {}
    current = settings.get("space", "normal")
    return {"space_" + key: title for key, title in SPACES.items() if key != current}


def apply_answer_space(order, content):
    """Apply print defaults once to new practice sheets, preserving individual supports."""
    space = order.get("answer_space")
    size = order.get("worksheet_print_size")
    single = order.get("worksheet_columns") == "single"
    if space not in ("lines", "box") and size not in ("large", "extra_large") and not single:
        return content
    if (order.get("output_template_id") != "worksheet"
            or order.get("delivery") or order.get("assessment_plan") or order.get("browser_material")
            or order.get("reader_source") or order.get("shape_reference") or order.get("no_standards")
            or order.get("sources") or content.get("sources")):
        return content
    if size in ("large", "extra_large") or single:
        # Merge a class choice with other layout settings. Never shrink existing
        # enlarged print or replace a separately applied accommodation minimum.
        from src.lms_agents.tools.template_renderer import page_layout

        if content.get("layout") is None:
            content["layout"] = {}
        layout = content["layout"]
        if isinstance(layout, dict):
            if single:
                layout["columns"] = "single"
            if size in ("large", "extra_large") and page_layout(content).get("text_size") != "extra_large":
                layout["text_size"] = size
    if space not in ("lines", "box"):
        return content
    questions = content.get("questions") or []
    for q in questions:
        if not isinstance(q, dict) or "space_" + space not in _space_actions(content, order, q):
            continue
        q.setdefault("print_layout", {}).setdefault("space", space)
    return content


def _questions(row, *, approved_pack=False):
    content = row.get("content_json") or {}
    order = row.get("work_order") or {}
    questions = content.get("questions") if isinstance(content, dict) else None
    if (row.get("status") != "complete" or row.get("output_template_id") != "worksheet"
            or order.get("quarantined") or (row.get("plan_id") and not approved_pack)
            or (row.get("file_paths") or {}).get("source")
            or not isinstance(questions, list) or not questions or not isinstance(row.get("answer_key"), dict)):
        raise LayoutError("Open a finished, editable Create worksheet to adjust its print layout.")
    numbers = [q.get("question_number") for q in questions if isinstance(q, dict)]
    if (len(numbers) != len(questions) or any(type(n) is not int or n < 1 for n in numbers)
            or len(set(numbers)) != len(numbers)):
        raise LayoutError("The question numbers on this worksheet need review.")
    return questions


def _item(q, art_number):
    from src.lms_agents.tools.template_renderer import MERMAID_TYPES, _visual_for
    from src.lms_agents.tools.visual_renderer import can_resize, drawing_size, render_visual

    settings = q.get("print_layout") if isinstance(q.get("print_layout"), dict) else {}
    v = _visual_for(q, False)
    labels, sizes = False, []
    if isinstance(v, dict) and v.get("type") not in {*MERMAID_TYPES, "file_picture"}:
        drawing = render_visual(v)
        # Only offer emphasis for labels already visible to the student.
        labels = any(mark in drawing for mark in ("<text ", 'class="visual-label"', 'class="diagram-word-bank"'))
        if can_resize(v):
            sizes = ["normal", "large"]
            if render_visual({**v, "size": "large"}) != render_visual({**v, "size": "full"}):
                sizes.append("full")
            elif drawing_size(v) == "full":
                sizes = ["normal", "full"]
    return {"number": q["question_number"], "sizes": sizes, "labels_available": labels,
            "art_available": art_number == q["question_number"],
            "settings": {"size": drawing_size(v) or "normal", "labels": settings.get("labels") is True,
                         "space": settings.get("space", "normal"), "art": settings.get("art", "normal")}}


def _art_number(content):
    from src.lms_agents.tools.slide_artwork import WORKSHEET_FIELD, encoded_art, worksheet_image_request
    brief = worksheet_image_request(content)
    if brief and encoded_art(content, WORKSHEET_FIELD):
        return brief["question_number"]


def items(row):
    questions = _questions(row)
    art = _art_number(row["content_json"])
    return [_item(q, art) for q in questions]


def prepare(row, number, changes):
    """Apply a closed list of presentation settings to a private copy and render both views."""
    original = next((q for q in _questions(row) if q["question_number"] == number), None)
    if not original:
        raise LayoutError("Select a question on this worksheet.")
    content = deepcopy(row["content_json"])
    q = next(q for q in content["questions"] if q["question_number"] == number)
    options = _item(q, _art_number(content))
    allowed = {"size": options["sizes"], "labels": [True, False] if options["labels_available"] else [],
               "space": list(SPACES),
               "art": ["normal", "larger", "compact"] if options["art_available"] else []}
    if not isinstance(q.get("print_layout"), dict):
        q["print_layout"] = {}
    layout = q["print_layout"]
    for field, value in changes.items():
        if value not in allowed.get(field, []) or (field == "labels" and type(value) is not bool):
            raise LayoutError("That adjustment is unavailable for this question.")
        if value == options["settings"][field]:
            continue
        if field == "space":
            set_space(layout, value)
        elif field == "size":
            if value == "normal":
                q["visual"].pop("size", None)
            else:
                q["visual"]["size"] = value
        elif value in ("normal", False):
            layout.pop(field, None)
        else:
            layout[field] = value
    if not layout:
        q.pop("print_layout", None)
    if original == q:
        raise LayoutError("Choose an adjustment before previewing.")
    return content, render_copy(row, content)


def render_copy(row, content):
    """Render both reviewed copies with the current teacher corrections, without rewriting the rubric."""
    from src.lms_agents.tools.answer_rules import grading_key
    from src.lms_agents.tools.assignment_refiner import _work_order_from_row, render_views
    from src.lms_agents.tools.visual_images import has_placeholder

    order = _work_order_from_row(row)
    rubric = row["answer_key"]
    if row.get("key_corrections"):
        # Keep provenance on the original items. Only a teacher correction wins over its stored answer.
        stored = {str(item.get("question_number")): item for item in rubric.get("answer_key") or []
                  if isinstance(item, dict)}
        rubric = {**rubric, "answer_key": [
            {**stored.get(str(item["question_number"]), {}), **item}
            for item in grading_key(row, source=True)
        ]}
    views = render_views("worksheet", content, rubric, row.get("design_theme") or order["design_theme"],
                         work_order=order)
    for name in ("student_html", "answer_key_html"):
        if not views[name] or has_placeholder(views[name]):
            raise LayoutError("A drawing could not be shown. Your original worksheet is unchanged.")
    return views


def review_id(thread, row, content, views):
    """Invalidate review after a thread change, correction, or a different print rendering."""
    state = [thread["thread_id"], thread["updated_at"], thread["artifact_ids"], row["assignment_id"],
             row["version"], row["teacher_id"], row.get("class_id"), row["work_order"], row["standards_ids"],
             row["answer_key"], row["key_corrections"], row["qa_report"], content, views]
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def store_copy(conn, thread, row, content, views, *, visual_review=None, linked_parent=None):
    """Insert a new version on the caller's transaction, without publishing or committing it."""
    from src.lms_agents.crews import assignment_crew as crew
    from src.lms_agents.tools.assignment_refiner import _work_order_from_row

    # A pack support copy belongs to the newly reviewed class sheet. The previous
    # copy stays paired with its original parent for one-step undo.
    source_id = str(linked_parent or row["assignment_id"])
    version = int(row.get("version") or 1) + 1
    order = _work_order_from_row(row)
    kind = "VISUAL" if visual_review else "LAYOUT"
    if linked_parent:
        if not (visual_review and order.get("plan_id") and order.get("week_version_profile")):
            raise LayoutError("This copy needs its reviewed class worksheet.")
        kind = f"ACCOM-{order['week_version_profile']}"
    order.update(work_order_id=f"{kind}-{source_id[:8]}-{uuid4().hex[:6]}", source_assignment_id=source_id,
                 design_theme=row.get("design_theme") or order["design_theme"],
                 output_template_id=row.get("output_template_id") or "worksheet",
                 standards_ids=row.get("standards_ids") or [])
    if order["output_template_id"] != "teacher_guide":
        order["question_count"] = len(content["questions"])
    order.pop("create_thread_id", None)
    order.pop("visual_review", None)
    if thread:
        order["create_thread_id"] = thread["thread_id"]
    if visual_review:
        order["visual_review"] = visual_review
    if row.get("assigned_date"):
        order["_assigned_date"] = str(row["assigned_date"])
    new_id = crew._store_assignment(order, content, row["answer_key"], row["qa_report"] or {}, views,
                                   source_assignment_id=source_id, version=version, connection=conn,
                                   pack_id=row.get("pack_id"), key_corrections=row.get("key_corrections"))
    return new_id, version


def save(conn, thread, row, number, content, views, *, visual_review=None):
    """Insert the worksheet and update its Create thread, if open, in one transaction."""
    from src.lms_agents.tools import create_orchestrator as orch

    if row.get("plan_id"):
        raise LayoutError("Open the current pack worksheet to review this change.")
    new_id, version = store_copy(conn, thread, row, content, views, visual_review=visual_review)
    if not thread:
        conn.commit()
        return {"applied": True, "assignment_id": new_id, "version": version,
                "summary": f"Updated the visual in question {number}. Earlier copies are saved."}
    thread["artifact_ids"].append(new_id)
    thread["context"].update(artifact_id=new_id, template_id="worksheet")
    what = "visual" if visual_review else "print layout"
    reply = orch._message("lulia", f"Adjusted the {what} of question {number} in version {version}. "
                           "The earlier worksheet and its answers are saved.", kind="look", artifact_id=new_id)
    thread["messages"].append(reply)
    from psycopg2.extras import RealDictCursor
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        artifacts = orch.load_artifacts(cur, str(row["teacher_id"]), thread["artifact_ids"])
    return orch._finish(conn, thread, thread["context"], reply, artifacts)
