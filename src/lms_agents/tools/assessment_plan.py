"""One assessment plan for Create, Week Plan, the writer and the checker.

The request contains just the teacher's choices. The normalized plan is a snapshot,
so that a worker retry does not pick new counts or change a class preference.
"""
from __future__ import annotations

import json
import math
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.lms_agents.tools.grade_levels import grade_label, grade_to_int

Purpose = Literal["quiz", "unit_test", "exam"]
Format = Literal["multiple_choice", "multi_select", "short_answer", "open_response", "performance"]
Count = Annotated[int, Field(strict=True, ge=1, le=50)]
Points = Annotated[int, Field(strict=True, ge=1, le=500)]


class AssessmentSkill(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=180)
    code: str | None = Field(None, min_length=1, max_length=100)
    question_count: Count | None = None
    points: Points | None = None

    @field_validator("name", "code")
    @classmethod
    def skill_text(cls, value):
        if value and re.search(r"[\x00-\x1f]|<[/!a-zA-Z][^>]*>|@|\bSTUDENT_\d+_\d+\b|"
                               r"\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b", value, re.I):
            raise ValueError("Use a skill or standard without personal details or markup.")
        return value


class AssessmentPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Purpose | None = None
    minutes: int | None = Field(None, strict=True, ge=1, le=240)
    question_count: Count | None = None
    total_points: Points | None = None
    level: Literal["easier", "on_grade", "challenge"] | None = None
    skills: list[AssessmentSkill] = Field(default_factory=list, max_length=50)
    formats: list[Format] = Field(default_factory=list, max_length=5)
    format_counts: dict[Format, Count] = Field(default_factory=dict, max_length=5)

    @model_validator(mode="after")
    def consistent(self):
        if len(set(self.formats)) != len(self.formats) or self.formats and set(self.format_counts) - set(self.formats):
            raise ValueError("Choose each question format once and include every counted format.")
        if len({s.name.casefold() for s in self.skills}) < len(self.skills):
            raise ValueError("Give each skill a distinct name.")
        count = self.question_count or 50
        if sum(self.format_counts.values()) > count or sum(s.question_count or 1 for s in self.skills) > count:
            raise ValueError("The skill or format counts exceed the number of questions.")
        if any(s.points and s.points < (s.question_count or 1) for s in self.skills):
            raise ValueError("Allow at least one point per question in each skill.")
        if self.total_points is not None and self.total_points < (self.question_count or 1):
            raise ValueError("Allow at least one point per question.")
        if sum(s.points or s.question_count or 1 for s in self.skills) > (self.total_points or 500):
            raise ValueError("The points by skill exceed the total.")
        return self


_EXAM = re.compile(r"\b(?:exams?|examinations?|mid[\s-]?terms?|finals|final(?=$|[.,!?:]|\s+(?:on|for|in)\b)|"
                   r"(?:final|cumulative)\s+(?:test|assessment))\b", re.I)
_TEST = re.compile(r"\b(?:tests?(?!\s+(?:tube|statistic|case|result|score)s?\b)|(?:unit|chapter|summative|end[- ]of[- ]unit)\s+assessments?)\b", re.I)
_QUIZ = re.compile(r"\b(?:quiz(?:zes)?|quick check|formative (?:assessment|check))\b", re.I)


def purpose_from_text(text) -> str | None:
    """Recognize explicit requests without reading 'test tubes' or 'final answer' as a test."""
    words = str(text or "")
    if _EXAM.search(words):
        return "exam"
    if _QUIZ.search(words):
        return "quiz"
    if _TEST.search(words):
        return "unit_test"
    return None


def grade_band(grade) -> str:
    """A numbered grade wins. Named courses in the planning catalog are secondary."""
    label = grade_label(grade) or ""
    if re.fullmatch(r"pre[- ]?calc(?:ulus)?", label, re.I):
        return "g912"
    if re.fullmatch(r"pre[- ]?algebra", label, re.I):
        return "g68"
    n = 0 if label.startswith("K-") else grade_to_int(label)
    if n is not None and -1 <= n <= 12:
        return "k2" if n <= 2 else "g35" if n <= 5 else "g68" if n <= 8 else "g912"
    if re.search(r"\b(?:high school|hs|ap|ib|level [1-4]|algebra|geometry|calculus|statistics|english \d+|"
                 r"biology|chemistry|physics|anatomy|environmental science|earth & space science|computer science|"
                 r"economics|geography|psychology|sociology|government|history|choir|band|music theory|"
                 r"theatre|drama|visual art)\b", label, re.I):
        return "g912"
    return "g35"


def subject_family(subject, course="") -> str:
    """Use the full discipline name before shorter substrings such as 'science' or 'composition'."""
    words = f"{subject or ''} {course or ''}".lower()
    for family, pattern in (
        ("computing", r"computer science|comp sci|computer programming|computing|informatics|coding|programming|cs[ap]?"),
        ("pe", r"physical education|pe|p\.e|gym|fitness"),
        ("health", r"health|wellness"),
        ("business", r"cte|business|personal finance|accounting|career|financial literacy|marketing"),
        ("languages", r"world languages?|foreign languages?|spanish|french|german|latin|mandarin|chinese|japanese|asl|"
                      r"italian|arabic|korean|portuguese|russian|american sign language"),
        ("music", r"choir|band|orchestra|music|chorus"),
        ("drama", r"theat(?:er|re)|drama|dance"),
        ("arts", r"visual arts?|art(?:s)? & design|studio art|performing arts"),
        ("social", r"social(?: studies| science)?|political science|history|civics?|geography|economics|government|"
                   r"apush|sociology|psychology|macroeconomics|microeconomics"),
        ("math", r"math(?:s|ematics)?|algebra|geometry|calculus|trig(?:onometry)?|statistics?|pre-?calc(?:ulus)?"),
        ("ela", r"english|ela|language arts?|reading|writing|literature|grammar|composition|rhetoric|humanities|literacy"),
        ("science", r"science|biology|physics|chemistry|earth|anatomy|physiology|geology|astronomy"),
        ("arts", r"arts?|design"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", words):
            return family
    return "generalist"


_FORMAT_WORDS = {
    "multiple_choice": r"multiple[- ]choice|mcqs?|selected[- ]responses?",
    "multi_select": r"multi[- ]?select|select[- ]all(?:[- ]that[- ]apply)?",
    "short_answer": r"short[- ]answers?|short[- ]responses?|fill[- ]in(?:[- ]the[- ]blank)?",
    "open_response": r"open[- ](?:responses?|ended)|constructed[- ]responses?|essays?|explanations?|extended[- ]responses?",
    "performance": r"performances?|demonstrations?|oral responses?",
}
_COUNTS = {"quiz": (5, 6, 7, 8), "unit_test": (10, 12, 16, 20), "exam": (15, 20, 25, 30)}
_BANDS = ("k2", "g35", "g68", "g912")
_QUANTITIES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def _amount(words, unit):
    found = re.search(r"\b(\d{1,4}|" + "|".join(_QUANTITIES) + r")[\s-]*(?:" + unit + r")\b", words, re.I)
    if found:
        return int(found[1]) if found[1].isdigit() else _QUANTITIES.index(found[1].lower()) + 1
    return None


def _mix(words):
    counts, formats = {}, []
    for kind, pattern in _FORMAT_WORDS.items():
        if (n := _amount(words, pattern)) is not None:
            counts[kind] = n
        if re.search(r"\b(?:all|only)\s+(?:" + pattern + r")\b|\b(?:" + pattern + r")"
                     r"(?:\s+(?:questions?|items?))?\s+only\b", words, re.I):
            formats.append(kind)
    if not formats and not counts:
        for kind, pattern in _FORMAT_WORDS.items():
            if re.search(r"\b(?:" + pattern + r")\s+(?:quiz|test|exam)\b", words, re.I):
                formats.append(kind)
    return formats, counts


def _distribute(skills, total, field):
    """Keep explicit allocations. Distribute the remainder across open skills, with caps."""
    open_skills = [s for s in skills if not s.get(field)]
    for s in open_skills:
        s[field] = s["question_count"] if field == "points" else 1
    remaining = total - sum(s[field] for s in skills)
    while remaining > 0:
        eligible = [s for s in open_skills if field == "points" or s[field] < s.get("points", 50)]
        if not eligible:
            break
        # For extra points, balance by number of questions, not by number of skills.
        best = min(eligible, key=lambda s: s[field] / (s["question_count"] if field == "points" else 1))
        best[field] += 1
        remaining -= 1
    if remaining:
        noun = "question counts" if field == "question_count" else "points"
        raise ValueError(f"Adjust the {noun} by skill to add up to {total}.")


def _skills(order, curriculum, req, notes):
    source = (curriculum or {}).get("standards_source")
    rows = (curriculum or {}).get("standards") or order.get("catalog_standards") or []
    codes = {str(row["code"]): str(row.get("description") or "") for row in rows if isinstance(row, dict) and row.get("code")}
    if curriculum is None:
        for code in order.get("standards_ids") or []:
            codes.setdefault(str(code), "")
    if not codes:
        notes.append("No standard is attached. Check the learning goal before use.")
    elif source not in (None, "selected") or order.get("standards_origin") == "matched":
        notes.append("Standards were suggested from the topic. Check which skills the class covered.")
    if req.skills:
        if any(s.code and s.code not in codes for s in req.skills):
            raise ValueError("Choose a standard available for this assessment, or leave its code blank.")
        return [s.model_dump(exclude_none=True) for s in req.skills]
    if codes and source in (None, "selected") and order.get("standards_origin") != "matched":
        labels = [" ".join((label or code).split())[:180] for code, label in codes.items()]
        return [{"name": label if labels.count(label) == 1 else code, "code": code}
                for code, label in zip(codes, labels)]
    topic = order.get("topic") or order.get("objective") or order.get("course_name") or order.get("subject")
    return [{"name": " ".join(str(topic or "Selected topic").split())[:180]}]


def make_plan(work_order: dict, curriculum: dict | None = None) -> dict:
    """Resolve the teacher's choices before writing. Never send the raw request on to a model."""
    raw = work_order.get("assessment_plan") or {}
    if isinstance(raw, AssessmentPlanRequest):
        raw = raw.model_dump(exclude_none=True)
    if not isinstance(raw, dict):
        raise ValueError("Check the assessment settings.")
    # Grade and course labels (e.g. "Grade 7 multiple-choice quiz") are not item counts.
    words = re.sub(r"\b(?:grade|level|algebra|english|spanish|french)\s*\d{1,2}\b", "",
                   str(work_order.get("original_prompt") or ""), flags=re.I)
    purpose = raw.get("purpose") or purpose_from_text(words) or "quiz"
    formats, mix = _mix(words)
    if raw.get("formats") or raw.get("format_counts"):
        formats, mix = raw.get("formats") or [], raw.get("format_counts") or {}
    minutes = raw.get("minutes") or _amount(words, r"mins?|minutes?")
    # "Three 2-point explanations" and "2 points each" refer to individual items.
    total_words = re.sub(r"\b(?:\d+|\w+)[\s-]+(?:points?|pts?)\s+(?:each|per|apiece|explanations?|questions?|essays?)\b",
                         "", words, flags=re.I)
    points = raw.get("total_points") or _amount(total_words, r"points?|pts?")
    count = raw.get("question_count") or _amount(words, r"questions?|items?|problems?")
    # "With five multiple choice" specifies the whole mix. "Including two
    # explanations" reserves two places within an otherwise full assessment.
    partial_mix = False
    if count is None and mix and not raw.get("format_counts"):
        qualifier = re.search(r"\b(?:includes?|including|at least|of them)\b", words, re.I)
        partial_mix = bool(qualifier and _mix(words[qualifier.end():])[1])
        if not partial_mix:
            count = sum(mix.values())
    if count is None and work_order.get("assessment_count_explicit", True):
        count = work_order.get("question_count")
    try:
        req = AssessmentPlanRequest(purpose=purpose, minutes=minutes, question_count=count, total_points=points,
                                    level=raw.get("level") or work_order.get("level") or "on_grade",
                                    skills=raw.get("skills") or [], formats=formats, format_counts=mix)
    except ValueError as exc:
        raise ValueError("Check the assessment settings. Use 1–50 questions, 1–240 minutes and up to 500 points, "
                         "with at least one point per question.") from exc
    band = grade_band(work_order.get("grade_level"))
    age = _BANDS.index(band)
    notes = []
    skills = _skills(work_order, curriculum, req, notes)
    if len(skills) > 50:
        raise ValueError("Choose up to 50 skills for one assessment.")
    explicit_mix = sum(mix.values())
    requested_count = sum(s.get("question_count", 0) for s in skills)
    if count is None:
        default = _COUNTS[purpose][age]
        if points:
            default = min(default, points)
        if all(s.get("question_count") for s in skills):
            count = requested_count
        elif explicit_mix and not partial_mix:
            count = explicit_mix
        else:
            count = max(default, explicit_mix, sum(s.get("question_count", 1) for s in skills))
    if explicit_mix > count or (formats and set(mix) == set(formats) and explicit_mix != count):
        raise ValueError("Adjust the question formats to match the number of questions.")
    if formats:
        unassigned = [f for f in formats if f not in mix]
        if len(unassigned) > count - explicit_mix:
            raise ValueError("Allow at least one question per selected format.")
        mix = dict(mix)
        for i, f in enumerate(unassigned):
            mix[f] = (count - explicit_mix) // len(unassigned) + (i < (count - explicit_mix) % len(unassigned))
    if count < len(skills):
        raise ValueError("Choose at least one question per selected skill or reduce the number of skills.")
    _distribute(skills, count, "question_count")
    if not points:
        minimum = sum(s.get("points", s["question_count"]) for s in skills)
        points = minimum if all(s.get("points") for s in skills) else max(
            minimum, math.ceil(count * {"quiz": 1, "unit_test": 1.5, "exam": 2}[purpose]))
    if points < count or points > 500:
        raise ValueError("Use at least one point per question and no more than 500 points.")
    _distribute(skills, points, "points")
    extended = sum(mix.get(k, 0) for k in ("open_response", "performance"))
    if formats and set(formats) <= {"open_response", "performance"}:
        extended = count
    estimate = math.ceil(count * (1 if purpose == "quiz" else 1.5) + .5 * (points - count) + 2 * extended)
    if minutes and minutes < estimate:
        notes.append(f"Allow about {estimate} minutes for this mix. Consider a shorter task in the available time.")
    if max(minutes or 0, estimate) > (15, 30, 45, 60)[age]:
        notes.append("Consider breaking this assessment into shorter sessions.")
    if purpose != "quiz" and len(skills) == 1:
        notes.append("Only one learning goal is listed. Confirm the scope or add other taught skills.")
    return dict(purpose=purpose, minutes=minutes or min(estimate, 240), question_count=count,
                total_points=points, level=req.level, skills=skills, formats=formats, format_counts=mix, notes=notes)


def week_settings(settings: dict, grade=None, level=None, *, revised_count=None) -> dict:
    """Resolve preview defaults without inventing a topic before the day's lesson exists."""
    raw = dict(settings)
    if revised_count and revised_count != raw.get("question_count"):
        # A new length supersedes the old allocations. Keep each selected skill and format
        # and the teacher's total if the new questions can still be scored within it.
        raw["question_count"] = revised_count
        raw["skills"] = [{k: v for k, v in s.items() if k in ("name", "code")} for s in raw.get("skills") or []]
        raw["formats"] = raw.get("formats") or list(raw.get("format_counts") or {})
        raw.pop("format_counts", None)
        if revised_count < max(len(raw["skills"]), len(raw["formats"])):
            raise ValueError("Use at least one question per assessment skill and per selected format.")
        if revised_count > (raw.get("total_points") or 0):
            raw.pop("total_points", None)
    codes = [s["code"] for s in raw.get("skills") or [] if s.get("code")]
    resolved = make_plan({"assessment_plan": raw, "grade_level": grade, "level": level, "standards_ids": codes})
    resolved.pop("notes")
    if not raw.get("skills"):
        resolved["skills"] = []
    return resolved


_EVIDENCE = {
    "math": "Use accurate models, calculations and contextual applications. Ask for a comparison, an error analysis "
            "or a justification. Distinguish setup, calculation, representation and units in the key.",
    "ela": "For reading, require evidence from the actual supplied or printed text and explain how it supports the "
           "inference. For phonics, distinguish hearing from reading. For writing, use a revision in context and "
           "separate the targeted conventions from unrelated spelling.",
    "science": "Use a phenomenon, an observation or a labeled dataset with consistent units. Ask students to "
               "interpret results, improve a fair comparison or explain a model. Score evidence and reasoning separately.",
    "social": "Use a dated source, map or supplied economic data where relevant. Ask students to compare evidence, "
              "context, causation or perspective. Accept alternative supported conclusions. Never invent a quotation.",
    "computing": "Trace a small program in the course language, predict its output, or supply a test input exposing "
                 "a logic error. Check each visited index, its character or value and the exact final output. "
                 "Score correct behavior and explanation independently. Accept equivalent algorithms.",
    "languages": "Use messages and exchanges at this course's target proficiency in the target language. Separate "
                 "communication from the specific language feature. Supply the script for any listening task.",
    "arts": "Ask for an observation about a supplied visual, a sketch, or a deliberate revision. Score observable "
            "use of media or contrast and explanation of the choice, never taste.",
    "music": "Use a playable pattern or a described listening example. Assess timing, pitch, interpretation or "
             "revision with observable criteria. Supply every pattern and cue needed.",
    "drama": "Ask for a staged choice, performance or revision of a supplied scene. Score observable movement, "
             "timing and use of cues, never personality.",
    "pe": "Ask for an accessible demonstration or a tactical choice in a described situation. Give concrete "
          "observable indicators for a teacher to record. Avoid body measurements and comparisons between students.",
    "health": "Evaluate a fictional message or decision using provided evidence. Score the reasoning without asking "
              "students to disclose private health information.",
    "business": "Use a fictional workplace decision, invoice or budget. Include every rate, constraint and datum. "
                "Score accurate use of the figures and a justified decision separately.",
    "generalist": "Use the actual course's tools, examples and observable practices. Include the inputs needed to "
                  "demonstrate the skill and state what successful work looks like.",
}
_AGE = {
    "k2": "Use short concrete directions, familiar visuals and small steps. Allow pointing, drawing, or an oral "
          "answer where reading and writing are incidental. Supply a teacher observation criterion.",
    "g35": "Use familiar settings, simple labeled representations, and short reasons tied to visible details.",
    "g68": "Use accessible data, comparisons, models or sources. Ask students to check a claim with evidence.",
    "g912": "Respect the named course and proficiency. Include transfer, constraints, assumptions or limitations, "
            "and accept well-supported alternatives.",
}
_GOAL = {
    "quiz": "Quiz. Check the immediate skill independently. Include a likely misconception and a brief application.",
    "unit_test": "Unit Test. Sample the selected taught goals across the unit. Include application to a new situation "
                 "and reasoning. Give more than one opportunity per major skill when counts permit.",
    "exam": "Exam. Organize cumulative evidence in clear sections covering the selected topics. Include a new "
            "situation requiring integration across skills, application and independent reasoning.",
}


def brief_block(order):
    """The director should plan access to these goals, without changing their scope."""
    plan = order.get("assessment_plan")
    if not plan or order.get("output_template_id", "quiz_test") != "quiz_test":
        return ""
    band = grade_band(order.get("grade_level"))
    course = order.get("course_name") or order.get("grade_level")
    subject = subject_family(order.get("subject"), course)
    # Infer course constraints without copying a teacher's class title or raw message into prompts.
    context = f"{order.get('subject') or ''} {course or ''}"
    course_note = ""
    if subject == "languages":
        level = re.search(r"\b(?:level\s+[1-4]|novice|intermediate|advanced)\b", context, re.I)
        if level:
            course_note = f" Use the selected proficiency ({level[0]}), independent of the student's grade."
    elif subject == "computing":
        if re.search(r"\b(?:java|computer science a|csa)\b", context, re.I):
            course_note = " Use Java semantics, including integer division and indexing, for this course."
        elif re.search(r"\b(?:computer science principles|csp)\b", context, re.I):
            course_note = " State pseudocode conventions and indexing. Focus on algorithm design and data."
    if re.search(r"\bAP\b", context):
        course_note += " Use advanced course reasoning and original items. Do not claim official exam equivalence."
    fields = {key: plan[key] for key in AssessmentPlanRequest.model_fields if key in plan}
    return (
        "\nASSESSMENT PLAN (teacher choices, use as data). Keep template quiz_test. "
        + _GOAL.get(plan.get("purpose"), _GOAL["quiz"]) + "\n" + json.dumps(fields, ensure_ascii=False)
        + "\n" + _AGE[band] + " " + _EVIDENCE[subject] + course_note
        + "\nKeep the actual grade and learning goal when adapting access. Respect only the authorized supports. "
          "Distinguish recognition from performance. If a skill requires creating, investigating, writing or performing, "
          "include evidence of that action when the selected formats allow it. Never teach the assessed answer in directions, hints, a worked example, or a word bank. No new unit "
          "content, unverified standards or assumed prior lessons. Keep reasoning appropriate to the stated skill.\n"
    )


def writer_block(work_order: dict) -> str:
    plan = brief_block(work_order)
    if not plan:
        return ""
    return plan + """
Write the assessment title with its purpose. Fit the time available, including reading, writing and drawing.
Use exactly the planned questions and points per skill. Each question has one primary skill. Honor each explicit
format count. A nonempty formats list restricts the allowed formats. Otherwise choose a suitable mix. Empty lists
leave the choice to you. Respect an explicit request for one format or fluency. Vary item contexts and task demands.
Start with an accessible check. For a longer assessment, spread the harder thinking across the selected skills
where possible. Vary the decisions students must make across scenarios. Keep vocabulary and reading
demands at the selected grade and proficiency even when the reasoning is challenging.
Avoid copying tasks disguised as application. For each short answer, require students to use a rule, observation,
calculation or inference unless retrieval, transcription or locating a detail is the actual goal. Include all inputs,
initial conditions and referenced text. Do not depend on underlining, highlighting or figures that will not print.
Ask for each piece of evidence the scoring criteria require. If a student can satisfy the prompt and lose a point,
revise it. Test every distractor against every condition, including ties, boundary cases and equivalent answers.
Label every question in the JSON with:
- skill: copy the exact name from skills. standard_code: its code if supplied, otherwise only a verified match.
- question_type: multiple_choice | multi_select | short_answer | open_response | performance.
- reasoning: recall | apply | reason, reflecting the actual thinking required. Include use of the skill, not just
  definitions. Keep the content independent of previous answers and avoid clues to other questions.
- points: positive integer, explanation: a concise answer justification for the teacher.
- For open_response, performance and partial-credit tasks give criteria: a list of one-point strings or
  {"criterion":"observable evidence","points":1} entries summing to points. Give an example answer and accepted
  variations. Reserve performance for observable teacher-scored demonstrations, oral work and physical products.
  Include response_mode draw, model or oral where applicable, with adequate space and concrete directions.
  Put any required demonstration, listening script or pitch pattern for the teacher in teacher_cue. Supply the
  full cue, including any required timing or notes. Only ask for actions that the criteria actually assess.
- When the target requires it, supply scoring_rules with case_sensitive, punctuation_sensitive or require_units true,
  or required_form set to decimal, fraction, simplest, percent, mixed or improper. Never infer these from the subject alone.
For choice questions, print options once, via visual.type picture_choice with options and words:true for printed words,
or newline-separated A. B. C. options in question_text after a question mark when the visual is used for evidence.
Avoid bare option letters that could mean another position (use Note C or District A).
Use the exact choice text as the answer. For multi_select ask to select all and list all correct choices as a
single semicolon-separated string.
Make each wrong option reflect a DIFFERENT plausible student error. Include misconceptions, a teacher-only
array in choice order with a short diagnostic hypothesis for each wrong option and "" at correct options.
Check equivalent choices, grammatical clues, implausible answers, answer length, and predictable positions.
Refer to the content of an option in the explanation so shuffling cannot change the meaning. Give a literal
alternative only if it meets every requested constraint, including symbols, units, precision and answer form.
For a reading assessment, separate prose paragraphs with blank lines. The template numbers them automatically.
Ask for evidence and interpretation in a reading task. A calculation using numbers in the passage is not
evidence of textual analysis. In advanced courses, test transfer and limits of the argument in context.
Include every required stimulus. Keep scoring, explanations, skill labels and diagnostic notes off the student page.
"""


def rubric_block(work_order: dict) -> str:
    if not work_order.get("assessment_plan"):
        return ""
    return """
For this assessment use each question's exact number and integer points. Independently solve each item.
For choices, use the exact printed answer text. List every correct answer on a multi-select.
Keep alternatives consistent with scoring_rules. For each constructed or performance response include an exemplar,
acceptable variations, and concrete partial-credit scoring_notes following the question's criteria point by point.
Recompute the answer from the task before comparing with the writer's answer. Trace any loops one iteration
at a time and compare the exact output, including letter case and order. Confirm that the teacher explanation
actually leads to the keyed result. Give literal alternate answers in acceptable_alternatives and put descriptive
guidance about valid reasoning in scoring_notes. Check that the item and skill points add up to the plan.
Do not invent bonus points or renumber questions.
"""
