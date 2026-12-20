"""Teacher-selected teaching preferences. Never store inferred or free-form notes here."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

Support = Literal["clear_steps", "worked_example", "everyday_context", "reasoning"]
AnswerSpace = Literal["normal", "lines", "box"]
PrintSize = Literal["normal", "large", "extra_large"]
WorksheetColumns = Literal["normal", "single"]
SlideIntro = Literal["normal", "tutorial", "reading", "questions_only"]
SlideSpace = Literal["normal", "large"]
LAYOUT_FIELDS = ("answer_space", "worksheet_print_size", "worksheet_columns", "student_slide_intro", "student_slide_space")
FIELD = "instructional_supports"
_LABELS = {
    "clear_steps": "Give directions one step at a time",
    "worked_example": "Show a worked example before worksheet practice",
    "everyday_context": "Use familiar, everyday situations",
    "reasoning": "Ask students to explain their thinking",
}
_RULES = {
    "clear_steps": "Use brief, ordered directions with one action per step.",
    "worked_example": "Model one different example before independent practice. Never solve a student task.",
    "everyday_context": "When appropriate, ground an example in a familiar everyday situation.",
    "reasoning": "When the requested task allows it, invite students to justify a choice or explain a step.",
}
_EXCLUSIONS = {
    "clear_steps": r"steps?|directions?|instructions?",
    "worked_example": r"examples?|tutorials?|hints?|introductions?|intros?|scaffolds?",
    "everyday_context": r"contexts?|stories|story problems?|word problems?|real[- ](?:life|world)(?: examples?)?",
    "reasoning": r"reasoning|explanations?|explaining|justifications?|written responses?",
}


def choices() -> list[dict]:
    return [{"id": key, "label": label} for key, label in _LABELS.items()]


def selected(prefs) -> list[str]:
    raw = prefs.get(FIELD) if isinstance(prefs, dict) else None
    return [key for key in _LABELS if isinstance(raw, list) and key in raw]


class PracticePreferences(BaseModel):
    """Sparse choices for one request. Never persist these in classes.template_prefs."""
    model_config = ConfigDict(extra="forbid")
    level: Literal["easier", "on_grade", "challenge"] | None = None
    question_count: int | None = Field(None, ge=4, le=24, strict=True)
    worked_example: StrictBool | None = None
    answer_space: AnswerSpace | None = None
    worksheet_print_size: PrintSize | None = None
    worksheet_columns: WorksheetColumns | None = None
    student_slide_intro: SlideIntro | None = None
    student_slide_space: SlideSpace | None = None

    def applied(self, prefs: dict, grade, subject) -> dict:
        from src.lms_agents.tools import sheet_counts

        result = dict(prefs)
        for field in LAYOUT_FIELDS:
            value = getattr(self, field)
            if value is not None:
                result[field] = value
        if self.level:
            result["level"] = self.level
        if self.question_count:
            counts = sheet_counts.clean_counts(prefs.get("question_counts"), grade, subject)
            counts["worksheet"] = sheet_counts.clean_counts({"worksheet": self.question_count}, grade, subject)["worksheet"]
            result["question_counts"] = counts
        if self.worked_example is not None:
            choices = set(selected(prefs))
            if self.worked_example:
                choices.add("worked_example")
            else:
                choices.discard("worked_example")
            result[FIELD] = [key for key in _LABELS if key in choices]
        return result


def for_request(prefs, request: str) -> list[str]:
    """A one-time opt-out cannot mutate the class settings."""
    words = str(request or "").lower()
    if re.search(r"\b(?:(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:preferences|defaults|supports)"
                 r"|(?:just|only) (?:the )?(?:questions|problems)|(?:questions|problems) only)\b", words):
        return []
    return [key for key in selected(prefs) if not re.search(
        r"\b(?:no|without|omit|skip|avoid|remove|exclude|do not include|don['’]t include) "
        r"(?:(?:a|an|the|any|extra|worked|sample|step-by-step) ){0,3}(?:" + _EXCLUSIONS[key] + r")\b", words)]


_SLIDE_SPACE = re.compile(
    r"\b(?P<size>standard|normal|default|automatic|large|larger|bigger|taller|extra|more) "
    r"(?:(?:student )?slide (?:answer|response|writing) (?:space|box(?:es)?)"
    r"|(?:answer|response|writing) (?:space|box(?:es)?) (?:on|for) (?:the )?(?:student )?slides)\b")


def answer_space(prefs, request="") -> AnswerSpace:
    """Resolve explicit writing space before the confirmed class choice."""
    # A package can ask for taller slide answer boxes but keep lines on paper.
    words = _SLIDE_SPACE.sub("", " ".join(str(request or "").lower().split()))
    # Remove negated requests before looking for a replacement, e.g. "No answer
    # lines, use a work box." Leave subject matter such as number lines alone.
    words, cleared = re.subn(
        r"\b(?:no|without|skip|omit|avoid|remove|exclude|do not (?:add|include)|don['’]t (?:add|include)) "
        r"(?:(?:a|an|any|the|extra|blank|three|3) ){0,3}"
        r"(?:(?:answer|writing|work|response|calculation|ruled) (?:space|boxes|box|lines)|"
        r"extra space|lines for (?:writing|answers)|box(?:es)? for (?:showing )?work|lines)\b", "", words)
    if re.search(r"\b(?:work|answer|calculation|response) (?:box|boxes)\b|\bbox(?:es)? for (?:showing )?work\b", words):
        return "box"
    if re.search(r"\b(?:ruled|answer|writing|response|extra) lines\b|\blines for (?:writing|answers)\b", words):
        return "lines"
    if cleared or re.search(r"\b(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:preferences|defaults|supports)\b"
                            r"|\b(?:normal|standard|default) (?:(?:answer|writing|work|response) )?space\b", words):
        return "normal"
    stored = prefs.get("answer_space") if isinstance(prefs, dict) else None
    return stored if stored in ("lines", "box") else "normal"


def worksheet_print_size(prefs, request="") -> PrintSize:
    """Resolve a print instruction without interpreting 'large numbers' or a diagram's size."""
    words = " ".join(str(request or "").lower().split())
    size_words = r"(?:extra[ -]large|larger?|big(?:ger)?)"
    type_words = r"(?:print|type|font|text)(?: size)?"
    enlarge = rf"make (?:the )?{type_words} (?:larger|bigger)"
    words, cleared = re.subn(
        rf"\b(?:no|skip|without|avoid|remove|do not use|don['’]t use) (?:the |a )?{size_words}[ -]{type_words}\b"
        rf"|\b(?:do not|don['’]t) {enlarge}\b",
        "", words)
    if re.search(rf"\bextra[ -]large[ -]{type_words}\b", words):
        return "extra_large"
    if re.search(rf"\b{size_words}[ -]{type_words}\b|\b{enlarge}\b", words):
        return "large"
    if (cleared or re.search(rf"\b(?:regular|standard|normal|default)[ -]{type_words}\b", words)
            or re.search(r"\b(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:defaults|preferences|supports)\b", words)):
        return "normal"
    saved = prefs.get("worksheet_print_size") if isinstance(prefs, dict) else None
    return saved if saved in ("large", "extra_large") else "normal"


# Keep a row count out of the total number of problems requested in Create.
ROW_INSTRUCTION = re.compile(
    r"\b(?P<count>1|one|2|two) (?:questions?|problems?|items?) "
    r"(?:per|(?:on|in|to) (?:a|each)|each) (?:line|row)\b(?! (?:of|chart|plot|graph)\b)", re.I)


def worksheet_columns(prefs, request="") -> WorksheetColumns:
    """Automatic allows pairing only when it fits. Never force two columns."""
    words = " ".join(str(request or "").lower().split())
    row = ROW_INSTRUCTION.search(words)
    if row:
        negated = re.search(r"\b(?:no|without|avoid|skip|do not|don['’]t) (?:(?:use|put|print) )?$", words[:row.start()])
        single = row["count"] in ("1", "one")
        return "single" if single != bool(negated) else "normal"
    # Anchor column instructions to the page or questions. A table's columns
    # and a graph's data are unrelated to the layout of the sheet.
    if re.search(r"\b(?:no|without|avoid|skip) (?:side[ -]by[ -]side questions|two[ -]column layout)\b", words):
        return "single"
    if re.search(r"\b(?:no|without|avoid|skip|do not use|don['’]t use) (?:a )?(?:one|single)[ -]column\b"
                 r"|\b(?:automatic|standard|normal|default) columns\b", words):
        return "normal"
    setting = re.search(
        r"\b(?P<kind>single|one|1|two|2)[ -]columns?\b(?= (?:worksheet|layout|format|practice sheet)\b)"
        r"|\b(?:questions|problems|items|worksheet|print|use|layout) (?:in )?(?:a )?"
        r"(?P<columns>single|one|1|two|2)[ -]columns?\b(?! (?:of|for|table|graph|chart)\b)", words)
    if setting:
        return "single" if (setting["kind"] or setting["columns"]) in ("one", "single", "1") else "normal"
    if re.search(r"\b(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:defaults|preferences|supports)\b", words):
        return "normal"
    return "single" if isinstance(prefs, dict) and prefs.get("worksheet_columns") == "single" else "normal"


def student_slide_intro(prefs, request="") -> SlideIntro:
    """Resolve only introduction instructions. A reading topic is not a format request."""
    words = " ".join(str(request or "").casefold().split())
    if re.search(r"\b(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:preferences|defaults|supports)\b"
                 r"|\bautomatic (?:slide )?intro(?:duction)?s?\b", words):
        return "normal"
    if re.search(r"\b(?:questions|problems) only\b|\b(?:only|just) (?:the )?(?:questions|problems)\b"
                 r"|\b(?:skip|without|no|omit) (?:a |the )?(?:short )?(?:slide )?(?:intros?|introductions?|tutorials?)\b", words):
        return "questions_only"
    for kind in ("tutorial", "reading"):
        if re.search(rf"\b(?:student slides? with (?:a )?|(?:start|begin) (?:the )?slides? with (?:a )?)"
                     rf"(?:short )?{kind}\b|\b{kind} (?:before (?:the )?questions|first on (?:the )?slides)\b", words):
            return kind
    saved = prefs.get("student_slide_intro") if isinstance(prefs, dict) else None
    return saved if saved in ("tutorial", "reading", "questions_only") else "normal"


def student_slide_space(prefs, request="") -> SlideSpace:
    """Only interpret requests about slide responses, never the size of a worksheet or a drawing."""
    words = " ".join(str(request or "").casefold().split())
    if re.search(r"\b(?:ignore|skip|without|no) (?:the |my )?(?:class )?(?:preferences|defaults|supports)\b", words):
        return "normal"
    choice = _SLIDE_SPACE.search(words)
    if choice:
        if (choice["size"] in ("standard", "normal", "default", "automatic")
                or re.search(r"\b(?:no|without|avoid|skip|do not use|don['’]t use) (?:a |the )?$", words[:choice.start()])):
            return "normal"
        return "large"
    return "large" if isinstance(prefs, dict) and prefs.get("student_slide_space") == "large" else "normal"


def apply(order: dict, prefs, request: str = "") -> None:
    """Attach only validated IDs. Preserve explicit choices, assessments and isolated source jobs."""
    template = order.get("output_template_id")
    extra = (template in ("study_guide", "task_cards", "vocab_cards", "homework_packet")
             and order.get("collection_item") == template)
    if (order.get("no_standards") or order.get("browser_material") or order.get("reader_source")
            or order.get("shape_reference") or order.get("assessment_plan")
            or (not extra and template not in ("teacher_guide", "worksheet", "warm_up", "exit_ticket", "student_slides"))):
        return
    words = request or order.get("original_prompt") or order.get("topic")
    if (order.get("delivery") == "student_slides" and template in ("worksheet", "student_slides")
            and not order.get("sources")
            and not order.get("humanities_activity") and not order.get("humanities_map_id")):
        slide_request = request or order.get("original_prompt")
        if student_slide_space(prefs, slide_request) == "large":
            order.setdefault("student_slide_space", "large")
        intro = order.get("student_support") or student_slide_intro(prefs, slide_request)
        if intro != "normal":
            order["student_support"] = intro
            if intro in ("reading", "questions_only"):
                # Removing a tutorial must never remove the shared data students need.
                order["retain_slide_record"] = True
    if template == "worksheet" and not order.get("delivery") and not order.get("sources"):
        space = answer_space(prefs, words)
        if space != "normal":
            order.setdefault("answer_space", space)
        size = worksheet_print_size(prefs, words)
        if size != "normal":
            order.setdefault("worksheet_print_size", size)
        columns = worksheet_columns(prefs, request or order.get("original_prompt"))
        if columns != "normal":
            order.setdefault("worksheet_columns", columns)
    # Questions-only suppresses instruction and hints, not space to write an answer.
    if order.get("student_support") == "questions_only":
        return
    supports = for_request(prefs, words)
    if extra and template == "vocab_cards":
        # Definitions and examples are visible on study cards. No assessment prompts.
        supports = [key for key in supports if key in ("clear_steps", "everyday_context")]
    if "worked_example" in supports and template != "teacher_guide":
        # The existing tutorial path has its own rendering, quality checks and length limit.
        if template == "worksheet" and not order.get("student_support") and order.get("delivery") != "student_slides":
            order["student_support"] = "tutorial"
        else:
            supports.remove("worked_example")
    if supports:
        order[FIELD] = supports


def guidance(data: dict, *, planning: bool = False) -> str:
    selected_ids = selected(data)
    if not planning and data.get("output_template_id") != "teacher_guide":
        selected_ids = [key for key in selected_ids if key != "worked_example"]
    if not selected_ids:
        return ""
    return ("\nCLASS PREFERENCES for new instruction and practice only. The teacher's current request, "
            "chosen format, sources, timing and question count always take priority. Never add assessment hints. "
            + " ".join(_RULES[key] for key in selected_ids))
