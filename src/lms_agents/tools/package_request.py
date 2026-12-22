"""Translate a teacher-selected bundle into ordinary, editable Week Plan days."""
from __future__ import annotations

from datetime import date
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.lms_agents.tools import day_shape, lesson_collection as collection
from src.lms_agents.tools.week_focus import MAX_NOTE_CHARS


def check_available(cur, teacher_id, class_id, first_day, plan_id=None):
    """A Create request never authorizes replacing previously approved work."""
    from datetime import timedelta
    from fastapi import HTTPException
    from src.lms_agents.tools import week_replace

    monday = first_day - timedelta(days=first_day.weekday())
    week = week_replace.built_week(cur, teacher_id, class_id, monday, plan_id)
    if week_replace.replaces(week, first_day):
        raise HTTPException(409, "This part of the week already has materials. Choose a later date or edit the existing Week Plan.")


class PackageRequest(BaseModel):
    """Choices for this preview. Support and illustration suggestions still need approval."""
    model_config = {"extra": "forbid"}
    mode: Literal["lesson", "unit"]
    formats: list[str] = Field(default_factory=lambda: [*collection.CORE, *collection.FORMATS],
                               min_length=1, max_length=12)
    quiz_day: Literal["mon", "tue", "wed", "thu", "fri"] | None = None
    illustrated: bool = True
    profiles: list[Literal["iep_reading_reduced", "504_extended_time", "ell_beginner",
                           "ell_intermediate", "gifted_enriched"]] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def check_choices(self):
        selected = set(self.formats)
        if (len(selected) != len(self.formats) or len(set(self.profiles)) != len(self.profiles)
                or selected - set(collection.CORE) - collection.FORMATS.keys()):
            raise ValueError("Choose each available format and support at most once.")
        if self.quiz_day and "quiz_test" not in selected:
            raise ValueError("Choose a quiz to schedule it.")
        if self.profiles and "worksheet" not in selected:
            raise ValueError("Include a worksheet for the requested support copies.")
        return self

    def schedule(self, req, monday: date | None) -> list[str]:
        """The existing preview API uses a weekday limit, including any preceding weekdays."""
        dates = req.expected_dates or []
        if (not monday or monday.weekday() or not dates or dates != sorted(set(dates))
                or any(not 0 <= (d - monday).days <= 4 for d in dates)
                or len(dates) != req.days or (self.mode == "lesson") != (req.days == 1)):
            raise ValueError("Choose one lesson or two to five teaching days in the same school week.")
        if (req.pacing or req.humanities_selections or req.collection_additions or req.assessment_plan
                or req.custom_prompt or req.standards_input or req.replace_from or req.content_source != "curriculum"):
            raise ValueError("Use Week Plan to combine calendar, source or assessment settings.")
        if not (req.note or "").strip() or len(req.note.strip()) > MAX_NOTE_CHARS:
            raise ValueError(f"Describe the lesson in 1 to {MAX_NOTE_CHARS} characters.")
        if req.standards and not req.unit_id:
            raise ValueError("Select the unit for these standards in Week Plan.")
        days = [("mon", "tue", "wed", "thu", "fri")[d.weekday()] for d in dates]
        self.for_days(days)
        return days

    def for_days(self, days):
        """Daily instruction, one final assessment and spaced independent practice."""
        if not days or (self.quiz_day and self.quiz_day not in days):
            raise ValueError("Choose a quiz day in the selected teaching dates.")
        end = len(days) - 1
        once = {"quiz_test": days.index(self.quiz_day) if self.quiz_day else end,
                "key_terms": 0, "vocab_cards": 0, "homework_packet": 0,
                "study_guide": min(1, end), "task_cards": min(2, end)}
        result = {}
        for i, day in enumerate(days):
            result[day] = [k for k in self.formats if k not in once or once[k] == i]
            if not result[day]:
                raise ValueError("Keep a daily resource or choose a shorter package.")
        return result

    def prompt(self, days):
        import json

        schedule = self.for_days(days)
        return (
            "\nCOMPLETE PACKAGE. Return exactly one day per selected date. The teacher chose "
            f"{json.dumps(schedule)}. Code creates these materials. Leave work_orders empty. "
            "Plan named procedures for each day including timing and how to use the selected materials. "
            "Use one coherent progression. Make each day's topic, student goal and success criteria specific. "
            "Populate lesson_connections with a worked example, useful terms, a factual anchor and a purposeful "
            "visual plan. Keep repeated terms, quantities, example data, diagrams and units consistent. "
            "Check prerequisites first, model, practice and collect evidence. Write an assessment about what "
            "was taught, using a fresh question. Cite only supplied sources and standards. "
            "If the teacher provides a fixed data table or observation series, copy it faithfully into "
            "lesson_connections.record on EACH day that uses it, including review and assessment days. "
            "Use a rectangular array of rows with a unique text header row, 2-5 columns, 1-8 data rows, "
            "short labels and numbers only, no identifiers or instructions. Put common units and conditions "
            "in lesson_connections.caption. Never vary fixed data. Otherwise omit record and caption. "
            "For a selected homework packet, specify homework as a short string on each teaching date, "
            "using 'No homework' on nights off. Start with known skills and build toward the final objective.\n"
        )


def prepare(days, shape, request: PackageRequest):
    """Persist choices using the same overrides as manual revisions, ignoring model-selected jobs."""
    schedule = request.for_days([day["day"] for day in days])
    shape["package_request"] = request.model_dump(exclude_none=True)
    # A nonempty include enables the standard by-lesson settlement even for an extras-only lesson.
    shape["include"] = [k for k in collection.CORE if k in request.formats] or ["worksheet"]
    shape["collection_additions"] = [k for k in collection.FORMATS if k in request.formats]
    result = []
    captions = {}
    for raw in days:
        day = {k: raw[k] for k in ("day", "date", "topic", "title", "objective", "learning_objectives",
                                   "standards", "procedures", "materials_needed", "differentiation", "homework",
                                   "lesson_connections", "story_step", "story_question") if k in raw}
        if not (isinstance(day.get("topic"), str) and day["topic"].strip()):
            day["topic"] = collection._field(day.get("title"))
        shared = raw.get("lesson_connections")
        shared = shared if isinstance(shared, dict) else {}
        day["lesson_connections"] = {
            "terms": collection._list(shared.get("terms")),
            **{k: collection._field(shared.get(k)) for k in ("fact", "example", "source", "visual", "evidence")},
        }
        # Some planning models group the source table with the supplies. Promote only the
        # bounded rows and caption, never free-form planner rules or the full teacher note.
        supplies = raw.get("materials_needed")
        supplies = supplies if isinstance(supplies, dict) else {}
        if collection.private_source(shared) or collection.private_table(raw):
            raise ValueError("This source is teacher-only. Choose a student-safe source before building the lesson.")
        if collection.private_source(supplies):
            supplies = {}  # never copy a private caption or rule onto an otherwise public table
        table = shared.get("record") or supplies.get("local_record")
        if table:
            rows = collection.table_rows(table)
            if not rows:
                raise ValueError("Review the source table. Use short labels and the same columns in each row.")
            caption = shared.get("caption") or supplies.get("caption")
            if not caption and isinstance(rules := supplies.get("shared_generation_rules_for_all_days"), str):
                if match := re.search(r"\bCaption:\s*([^\n]{1,180}?(?:\.(?=\s|$)|$))", rules):
                    caption = match[1]
            key = tuple(map(tuple, rows))
            caption = collection._field(caption) or captions.get(key, "")
            if caption:
                captions[key] = caption
            day["lesson_connections"].update(record=rows, caption=caption)
            if isinstance(raw.get("materials_needed"), dict) and isinstance(supplies.get("selected"), list):
                day["materials_needed"] = collection._list(supplies["selected"], 12)
        if not (day.get("topic") and day_shape.learning_objectives(day) and day["lesson_connections"]["evidence"]
                and isinstance(day.get("procedures"), list) and any(
                    isinstance(p, dict) and collection._field(p.get("description")) for p in day["procedures"])):
            raise ValueError("A day is missing its focus, objective, teaching steps or success criteria. Try the preview again.")
        chosen = schedule[day["day"]]
        day["package_request"] = {"mode": request.mode}
        # Replaying an older approved plan must still reproduce its work order signature.
        day["package_schedule"] = 1
        day["asked_materials"] = {"add": [k for k in collection.CORE if k in chosen],
                                  "drop": [k for k in collection.CORE if k not in chosen]}
        day["collection_additions"] = [k for k in collection.FORMATS if k in chosen]
        day["work_orders"] = []
        result.append(day)
    settled = day_shape.settle_days(result, shape["period"], shape["include"], by_lesson=True, counts=shape.get("counts"))
    if "homework_packet" in request.formats:
        # Resolve impossible schedules while the teacher can still change the preview.
        collection.packet_nights({"daily_plans": settled})
    for day in settled:
        planned = [w["output_template_id"] for w in day["work_orders"]]
        if sorted(planned) != sorted(schedule[day["day"]]):
            raise ValueError("A selected material is missing. Review the formats before building.")
    return settled
