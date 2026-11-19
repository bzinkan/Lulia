"""
Label the Diagram: an online activity built from a diagram library drawing.

The student sees the drawing (in colour) with numbered callouts and picks the
name of each numbered part from a dropdown of a few choices. Nothing is
dragged: Brian's students have trouble dragging (2026-11-19), so the activity
is the sheet's fill-in task with the writing replaced by a choice.

Everything here is deterministic and offline. The drawing, its parts and the
anchors come from `diagram_library`; the choices for each number are the right
part plus a few of the other parts, picked by a hash, so the same activity is
built the same way every time. No model is called.

The content stored on the activity is the usual interactive shape (title,
instructions, questions with `answer` and `options`), so the existing submit
route grades it as it grades every other activity, plus a `diagram_activity`
block ({diagram_id, subject, labels}) that the page builder turns into the
drawing when the HTML is made.
"""
from __future__ import annotations

import hashlib
import logging
import random
import re
from uuid import uuid4

from src.lms_agents.tools import diagram_library

log = logging.getLogger(__name__)

TEMPLATE_ID = "label_diagram"
CHOICES = 4            # choices in each dropdown: the right part and three others
MIN_PARTS = 2
INSTRUCTIONS = "Choose the right word for each number on the drawing."


class DiagramActivityError(ValueError):
    """A request the library cannot draw; the message is for the teacher."""


def _entry(diagram_id: str) -> dict:
    entries, _ = diagram_library._current()
    entry = entries.get(diagram_id)
    if not entry:
        raise DiagramActivityError(_no_drawing_message())
    return entry


def _no_drawing_message() -> str:
    names = ", ".join(diagram_library.subjects()) or "none yet"
    return f"Lulia has a drawing for: {names}. Pick one of those."


def _title(entry: dict, diagram_id: str) -> str:
    name = str(entry.get("title") or diagram_id)
    if name.lower().startswith("the "):
        name = name[4:]
    return f"Label the {name}"


def reading_order(diagram_id: str, parts: list[str] | None = None) -> list[str]:
    """Part names in the order a student reads the callouts: the left side top
    to bottom, then the right side top to bottom. `parts` limits it to those
    part names; None is every part of the drawing."""
    entry = _entry(diagram_id)
    spec = entry.get("parts") or {}
    names = [p for p in (parts if parts is not None else list(spec)) if p in spec]
    width = float(entry["width"])

    def side(name: str) -> str:
        s = spec[name].get("side")
        return s if s in diagram_library.SIDES else ("left" if spec[name]["anchor"][0] < width / 2 else "right")

    return sorted(names, key=lambda p: (side(p) != "left", float(spec[p]["anchor"][1]), p))


def dropdown_choices(labels: list[str], size: int = CHOICES) -> dict[str, list[str]]:
    """The choices for each label's dropdown: the label itself and up to
    size - 1 of the other labels. Fair by construction: the labels are put in
    a ring in a hashed order and each one's wrong choices are the labels that
    follow it there, so every label is a wrong choice equally often; the right
    answer's place in the list turns round the slots, so it is not first more
    often than last. The same labels always give the same choices (a hash, not
    the clock)."""
    seed = int(hashlib.sha256("|".join(labels).encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    ring = list(labels)
    rng.shuffle(ring)
    k = min(size, len(ring))
    out: dict[str, list[str]] = {}
    for i, label in enumerate(ring):
        wrong = [ring[(i + j) % len(ring)] for j in range(1, k)]
        rng.shuffle(wrong)
        slot = i % k
        out[label] = wrong[:slot] + [label] + wrong[slot:]
    return {label: out[label] for label in labels}


def build_content(diagram_id: str, labels: list[str], title: str | None = None) -> dict:
    """The activity's content for these labels, numbered in the order given.
    Raises DiagramActivityError when the drawing cannot show them."""
    entry = _entry(diagram_id)
    labels = [str(l).strip() for l in labels if str(l or "").strip()]
    if len(labels) < MIN_PARTS:
        raise DiagramActivityError(f"Pick at least {MIN_PARTS} parts to label.")
    subject = str(entry.get("title") or diagram_id)
    if diagram_library.plan(subject, labels) is None:
        raise DiagramActivityError(
            "Every label has to name a different part of the drawing. "
            f"The {subject} has: {', '.join(reading_order(diagram_id))}."
        )
    choices = dropdown_choices(labels)
    questions = [
        {
            "question_number": n,
            "question_text": f"Number {n}",
            "question_type": "multiple_choice",
            "answer": label,
            "options": choices[label],
        }
        for n, label in enumerate(labels, 1)
    ]
    return {
        "title": title or _title(entry, diagram_id),
        "instructions": INSTRUCTIONS,
        "diagram_activity": {"diagram_id": diagram_id, "subject": subject, "labels": labels},
        "questions": questions,
    }


def content_for_diagram(diagram_id: str, parts: list[str] | None = None) -> dict:
    """A teacher's pick: a drawing and, optionally, which of its parts to
    label (part names or their aliases). None or empty labels every part."""
    _entry(diagram_id)
    if parts:
        names = []
        for p in parts:
            name = diagram_library.part_for(diagram_id, p)
            if name is None:
                raise DiagramActivityError(
                    f"\"{p}\" is not a part of this drawing. "
                    f"It has: {', '.join(reading_order(diagram_id))}."
                )
            if name not in names:
                names.append(name)
    else:
        names = None
    return build_content(diagram_id, reading_order(diagram_id, names))


def find_in_text(text: str) -> tuple[str | None, list[str]]:
    """The drawing a typed topic names, and any of its parts the topic lists
    after a colon ("plant cell: nucleus, vacuole, chloroplast"). A drawing is
    named by the whole topic or by one of its names of two words or more
    inside it, the longest first, so "label the parts of a plant cell" finds
    the plant cell and not the flowering plant."""
    head, _, tail = str(text or "").partition(":")
    did = diagram_library.find(head)
    if not did:
        _, names = diagram_library._current()
        key = f" {diagram_library.normalize(head)} "
        for name in sorted(names, key=len, reverse=True):
            if " " in name and f" {name} " in key:
                did = names[name]
                break
    if not did:
        return None, []
    pieces = [p.strip() for chunk in tail.split(",") for p in chunk.split(" and ")]
    return did, [p for p in pieces if p]


def content_for_topic(text: str) -> dict:
    """Content for a typed topic, or DiagramActivityError naming the drawings
    there are."""
    did, parts = find_in_text(text)
    if not did:
        raise DiagramActivityError(_no_drawing_message())
    return content_for_diagram(did, parts or None)


def content_from_questions(title: str, questions: list) -> dict:
    """An activity from a sheet: the first question whose labeled diagram is a
    library drawing, keeping the sheet's own labels and numbering so the page
    and the paper agree."""
    for q in questions or []:
        v = q.get("visual") if isinstance(q, dict) else None
        if not isinstance(v, dict) or v.get("type") not in ("labeled_diagram", "diagram"):
            continue
        labels = [str(l) for l in (v.get("labels") or []) if str(l or "").strip()]
        did = diagram_library.find(v.get("subject"))
        if not did or len(labels) < MIN_PARTS or diagram_library.plan(v.get("subject"), labels) is None:
            continue
        return build_content(did, labels, title=f"Label the diagram: {title}" if title else None)
    raise DiagramActivityError(
        "This assignment has no diagram from Lulia's drawings to label. " + _no_drawing_message()
    )


WIDE = 1.3   # a drawing this many times wider than tall goes above the dropdowns


def diagram_html(content: dict) -> str:
    """The drawing with its numbered callouts for the activity page, or ""
    when the drawing cannot be drawn (the page then says so)."""
    block = content.get("diagram_activity") or {}
    plan = diagram_library.plan(block.get("subject"), block.get("labels") or [])
    if not plan:
        return ""
    from src.lms_agents.tools.visual_renderer import render_diagram_numbers
    return render_diagram_numbers(plan)


def is_wide(svg: str) -> bool:
    """Whether a drawing is wide enough to sit above the dropdowns, full width,
    rather than beside them (a cell or the water cycle; not a tall plant)."""
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg or "")
    return bool(m) and float(m.group(1)) >= WIDE * float(m.group(2))


def catalog() -> list[dict]:
    """What a teacher can pick from: each drawing with its parts in reading
    order and a small picture (the colour copy, else the ink)."""
    entries, _ = diagram_library._current()
    out = []
    for did, entry in sorted(entries.items(), key=lambda kv: str(kv[1].get("title", kv[0]))):
        plan = diagram_library.plan(entry.get("title") or did, [])
        if not plan:
            continue
        out.append({
            "id": did,
            "title": _title(entry, did),
            "subject": entry.get("title") or did,
            "parts": reading_order(did),
            "image": plan.get("colour_uri") or plan["uri"],
        })
    return out


def create_activity(
    teacher_id: str,
    class_id: str | None = None,
    diagram_id: str | None = None,
    parts: list[str] | None = None,
    topic: str | None = None,
) -> dict:
    """Build, store and deploy a Label the Diagram activity from a picked
    drawing (and parts) or a typed topic. Returns what
    generate_interactive_activity returns, plus `assignment_id`, or
    {"error": message} when the library cannot draw the request."""
    try:
        if diagram_id:
            content = content_for_diagram(diagram_id, parts)
        else:
            content = content_for_topic(topic or "")
    except DiagramActivityError as exc:
        return {"error": str(exc)}
    assignment_id = save_assignment_row(content, teacher_id, class_id)
    from src.lms_agents.tools.interactive_generator import generate_interactive_activity
    activity = generate_interactive_activity(
        assignment_id=assignment_id,
        teacher_id=teacher_id,
        interactive_template_id=TEMPLATE_ID,
        class_id=class_id,
        content_override=content,
    )
    return {**activity, "assignment_id": assignment_id}


def save_assignment_row(content: dict, teacher_id: str, class_id: str | None) -> str:
    """A minimal `assignments` row for the activity to point at, as the other
    activities have."""
    from psycopg2.extras import Json

    from src.lms_agents.tools.db import get_connection

    assignment_id = str(uuid4())
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO assignments
               (assignment_id, class_id, teacher_id, title,
                output_template_id, output_format, design_theme,
                standards_ids, questions, answer_key, qa_report,
                status, file_paths)
               VALUES (%s, %s::uuid, %s::uuid, %s,
                       %s, %s, %s,
                       %s, %s, %s, %s,
                       'complete', %s)""",
            (
                assignment_id, class_id, teacher_id, content.get("title", "Label the diagram"),
                TEMPLATE_ID, "interactive", "retro_earth",
                Json([]),
                Json(content.get("questions", [])),
                Json({str(q["question_number"]): q["answer"] for q in content.get("questions", [])}),
                Json({"approved": True, "source": "diagram_library"}),
                Json({"note": "interactive activity, no worksheet HTML"}),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    return assignment_id
