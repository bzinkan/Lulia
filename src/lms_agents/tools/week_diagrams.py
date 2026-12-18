"""Teacher-selected weekly diagrams. Only manifest entries can be chosen, always before approval."""
from __future__ import annotations

import base64
import hashlib
import io
import json
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.lms_agents.tools import diagram_library, week_figures as wf


class DiagramChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diagram: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    display: Literal["ink", "colour"]
    days: list[Literal["mon", "tue", "wed", "thu", "fri"]] = Field(min_length=1, max_length=5)


class SharedDiagrams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    class_id: UUID
    items: list[DiagramChoice] = Field(max_length=wf.MAX_PER_DAY)  # empty explicitly opts out of shared plates


def _art(name):
    entry = diagram_library._current()[0].get(name)
    if not entry or not (art := diagram_library.plan(entry["title"], [])) or art["id"] != name:
        return None
    # The manifest hashes are checked against the actual artwork by plan().
    if entry.get("colour") and not art["colour_uri"]:
        return None
    digest = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
    return {**art, "digest": digest, "parts": list(entry.get("parts") or {})}


def uri(figure, *, ink=False):
    """Resolve only a previously pinned version. Never silently substitute another file."""
    art = _art(figure.get("diagram"))
    if (not art or figure.get("display") not in ("ink", "colour")
            or figure.get("key") != _key(art, figure["display"])):
        return ""
    return art["uri"] if ink or figure["display"] == "ink" else art["colour_uri"] or ""


def _key(art, display):
    return f"library:{art['id']}:{display}:{art['digest']}"


def _preview(data):
    from PIL import Image

    with Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[1]))) as image:
        image.thumbnail((560, 340), Image.Resampling.LANCZOS)
        layer = image.convert("RGBA")
        page = Image.new("RGB", layer.size, "white")
        page.paste(layer, mask=layer.getchannel("A"))
        out = io.BytesIO()
        page.save(out, format="JPEG", quality=88)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def targets(data):
    """Each target lists what will actually use the day’s plate, including later unit warm-ups."""
    if (data.get("reader_lesson_date") or data.get("humanities_days") or data.get("generation_progress")
            or not wf.applies(data.get("subject"))):
        return {}
    days = data.get("daily_plans") or []
    mode = ((data.get("day_shape") or {}).get("package_request") or {}).get("mode")
    result = {}
    previous = None
    for day in days:
        key = wf.day_key(day.get("day"))
        if key not in wf._DAYS or key in result:
            return {}
        result[key] = {"day": key, "topic": day.get("topic") or day.get("title") or "", "materials": []}
        prior = wf.previous_review(mode, day, previous)
        for order in day.get("work_orders") or []:
            template = order.get("output_template_id", "worksheet")
            if not wf.prints_diagram(template, order.get("variant")):
                continue
            target = key
            label = wf._KINDS.get(wf._kind(order), "worksheet")
            if prior and template == "warm_up":
                target = wf.day_key(prior["day"])
                label = wf._DAY_NAMES[key] + " warm-up"
            result[target]["materials"].append(label)
        previous = day
    return {k: row for k, row in result.items() if row["materials"]}


def options(data):
    days = targets(data)
    if not days:
        raise ValueError("Choose a science preview with materials that can use shared diagrams.")
    choices = []
    for name in sorted(diagram_library._current()[0]):
        if art := _art(name):
            choices.append({"diagram": name, "title": art["title"], "digest": art["digest"],
                            "ink": _preview(art["uri"]),
                            "colour": _preview(art["colour_uri"]) if art["colour_uri"] else None})
    return {"days": list(days.values()), "choices": choices}


def checked(data, choices):
    """Rebuild all student captions and descriptions from the reviewed asset. Accept no client prose."""
    allowed = targets(data)
    if not allowed or data.get(wf.FIELD):
        raise ValueError("Review the science preview before choosing shared diagrams.")
    items = []
    used = set()
    for letter, choice in zip(wf.LETTERS, choices):
        art = _art(choice.diagram)
        if (not art or art["digest"] != choice.digest or choice.diagram in used
                or (choice.display == "colour" and not art["colour_uri"])):
            raise ValueError("The diagram is unavailable, changed or repeated. Review your selection.")
        if not set(choice.days) <= allowed.keys() or len(set(choice.days)) != len(choice.days):
            raise ValueError("Choose each linked lesson once and review its materials.")
        used.add(choice.diagram)
        items.append({"letter": letter, "diagram": choice.diagram, "display": choice.display,
                      "key": _key(art, choice.display), "days": [k for k in allowed if k in choice.days],
                      "job": "look", "caption": "Observation drawing",
                      "show": f"Unlabelled drawing of {art['title']}. Visible parts include {', '.join(art['parts'])}.",
                      "w": art["width"], "h": art["height"]})
    # The durable worker keeps an explicitly reviewed choice, even an empty list.
    return {"version": wf.VERSION, "source": "library", "drawn": True, "items": items,
            "chosen": [], "report": {"wanted": len(items), "kept": len(items)}}
