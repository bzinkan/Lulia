"""Load just the approved, current materials of one teacher's plan, never its history."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools import assessment_flow, assessment_quality, key_terms, lesson_collection, lesson_tables, quiz_key, week_figures, week_materials
from src.lms_agents.tools.accommodation_engine import DEFAULT_PROFILES
from src.lms_agents.tools.answer_rules import grading_key, has_key
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.trust import assessment_hold

# A complete unit can have twelve jobs on each of five days, plus teacher-selected copies.
MAX_JOBS = 60
MAX_COPIES = lesson_collection.MAX_COPIES
MAX_INPUT = 48 * 1024 * 1024
MAX_QUESTIONS = 640
TEMPLATES = frozenset(lesson_collection.CORE) | lesson_collection.FORMATS.keys()
INCOMPLETE = "Some materials are missing or no longer match the approved plan. Check the generated pack."
MISSING_COPY = "A selected support copy is missing or has changed. Check its original material before downloading."
TOO_LARGE = "This pack is too large for one ZIP. Download individual materials below."


class NotFound(LookupError):
    pass


class Unavailable(ValueError):
    """A teacher-facing reason, never raw database content or internal errors."""


@dataclass
class Material:
    day: str
    template: str
    row: dict
    profile: str = ""

    @property
    def label(self):
        return f"{week_materials.DAY_NAMES[self.day]} · {week_materials.LABELS[self.template]}"

    @property
    def needs_review(self):
        report = self.row.get("qa_report") or {}
        return bool(self.profile or report.get("approved") is False or report.get("defects"))


@dataclass
class Kit:
    plan: dict
    materials: list[Material]
    revision: str


def _slots(data):
    """Reconcile both progress lists with what was actually approved, including additions and drops."""
    progress = data["generation_progress"]
    jobs, shown = progress["materials"], progress["assignments"]
    if not 0 < len(jobs) <= MAX_JOBS:
        raise Unavailable(TOO_LARGE if jobs else INCOMPLETE)
    if not len(jobs) == len(shown) == progress["total"] == progress["completed"]:
        raise Unavailable(INCOMPLETE)
    if data.get("humanities_days"):
        raise Unavailable("This plan uses selected sources. Download its materials separately to keep their source files.")
    slots = []
    seen = set()
    for day in data["daily_plans"]:
        key = day["day"].lower()[:3]
        if key not in week_materials.DAY_NAMES or key in seen:
            raise Unavailable(INCOMPLETE)
        seen.add(key)
        for order in day.get("work_orders") or []:
            kind = order["output_template_id"]
            if kind not in TEMPLATES:
                raise Unavailable("This plan includes another format. Download those materials individually below.")
            slots.append((key, kind))
    if len(slots) != len(jobs):
        raise Unavailable(INCOMPLETE)
    result = {}
    for (day, kind), job, item in zip(slots, jobs, shown):
        aid = str(UUID(job["assignment_id"]))
        if aid in result or item.get("status") != "complete":
            raise Unavailable(INCOMPLETE)
        for entry in (job, item):
            if (entry["assignment_id"] != aid or entry["day"].lower()[:3] != day or entry["template"] != kind
                    or entry.get("status", "complete") != "complete"):
                raise Unavailable(INCOMPLETE)
        result[aid] = day, kind
    copies = []
    for day, formats in (data.get("collection_versions") or {}).items():
        for kind, profiles in formats.items():
            parents = [aid for aid, slot in result.items() if slot == (day, kind)]
            if (len(parents) != 1 or kind not in lesson_collection.ADAPTABLE or not isinstance(profiles, list)
                    or not profiles or len(set(profiles)) != len(profiles) or not set(profiles) <= DEFAULT_PROFILES.keys()):
                raise Unavailable(MISSING_COPY)
            copies.extend((parents[0], p) for p in profiles)
    if len(copies) > MAX_COPIES:
        raise Unavailable(TOO_LARGE)
    return result, copies


def _reference_day(material, data):
    """An approved unit warm-up can review the immediately preceding teaching day."""
    mode = ((data.get("day_shape") or {}).get("package_request") or {}).get("mode")
    if (material.template == "warm_up" and mode in ("lesson", "unit")
            and material.row["work_order"].get("package_mode") == mode):
        previous = None
        for lesson in data["daily_plans"]:
            selected = (lesson.get("package_request") or {}).get("mode") == mode
            if lesson["day"].lower()[:3] == material.day:
                topic = (lesson.get("warm_up_review") or {}).get("topic")
                if selected and previous and topic and topic == (previous.get("topic") or previous.get("title")):
                    return previous["day"].lower()[:3]
                break
            previous = lesson if selected else None
    return material.day


def _check_review(material):
    """A complete job can still contain a blocking defect. Never echo private checker text."""
    row = material.row
    report = row.get("qa_report") or {}
    failed = {k for k, check in (report.get("checks") or {}).items()
              if isinstance(check, dict) and check.get("pass") is False}
    problem = Unavailable(f"{material.label} needs review. Open the material and check its flagged items.")
    if (any(d.get("severity") == "blocking" for d in report.get("defects") or [] if isinstance(d, dict))
            or (report.get("key_check") or {}).get("problems") or report.get("score") == 0):
        raise problem
    if "unreadable_math" in failed:
        # Re-run this deterministic check with the current renderer. Older versions
        # misread two currency blanks as one formula. Keep the stored review intact.
        from src.lms_agents.crews.assignment_crew import _detect_unreadable_math
        if _detect_unreadable_math(row["content_json"], row["answer_key"], row["output_template_id"]):
            raise problem
        if failed == {"unreadable_math"}:
            return
    if report.get("approved") is False:
        # Non-quiz support copies are separate private review drafts by design.
        if material.profile and failed == {"assessment_revision"} and material.template != "quiz_test":
            return
        raise problem


def _check(material, owner):
    """Validate the stored mapping before grading_key can fall back to an inline answer."""
    row, kind = material.row, material.template
    order, content = row["work_order"], row["content_json"]
    template = "worksheet" if kind == "student_slides" else kind
    if (row["status"] != "complete" or row["output_template_id"] != template
            or order.get("output_template_id") != template or order.get("compact_review") or order.get("quarantined")
            or any(str(order.get(k)) != str(owner[k]) for k in ("plan_id", "class_id", "teacher_id"))
            or (kind == "student_slides") != (order.get("delivery") == "student_slides")
            or (not material.profile and ("week_version_profile" in order or row["support_order"]))):
        raise Unavailable(INCOMPLETE)
    label = material.label
    if not row["has_key_view"] or (kind != "teacher_guide" and not row["has_student_view"]):
        raise Unavailable(f"{label} is missing a finished copy. Check this material first.")
    snapshot = order.get("lesson_collection") or {}
    reference = _reference_day(material, owner["plan_data"])
    if (snapshot.get("day") and snapshot["day"][:3].lower() != reference
            or (material.profile and str(order.get("source_assignment_id")) != row["parent"])):
        raise Unavailable(INCOMPLETE)
    if (not lesson_tables.matches_plan(order, owner["plan_data"], reference, kind)
            or lesson_tables.issue(order, content)):
        raise Unavailable(f"{label} needs a table that matches the approved lesson. Check its rows and values.")
    if not material.profile and assessment_flow.ordinary(order):
        if conflict := assessment_quality.duration_issue(content, order.get("assessment_plan")):
            raise Unavailable(f"{label}. {conflict}")
    if assessment_hold(row):
        raise Unavailable(f"{label} needs review. Open the assessment and check the flagged questions and key.")
    _check_review(material)
    if kind == "teacher_guide":
        if not (content.get("guide") or {}).get("steps"):
            raise Unavailable(f"{label} needs its teaching steps.")
        return
    if content.get("guide") or (kind != "slide_deck" and content.get("deck")):
        raise Unavailable(INCOMPLETE)
    if kind == "key_terms":
        terms = key_terms.terms_of(content)
        if not key_terms.blank(content) or not terms or not all(t.get("term") and t.get("definition") for t in terms):
            raise Unavailable(f"{label} needs blank student notes and a filled teacher copy.")
        return
    questions = content.get("questions") or []
    if kind == "slide_deck" and not (content.get("deck") or {}).get("teach"):
        raise Unavailable(f"{label} needs its teaching slides.")
    if not questions or len(questions) > 64 or not all(q.get("question_text") for q in questions):
        raise Unavailable(f"{label} needs a complete set of questions.")
    if kind == "homework_packet":
        from src.lms_agents.tools.template_renderer import packet_schedule_issues
        if packet_schedule_issues(content):
            raise Unavailable(f"Check the nightly directions and weekday labels on {label} against its printed pages.")
    if (week_figures.letter_problems(content)[0] or any(
            (q.get("visual") or {}).get("reveal") for q in questions)):
        raise Unavailable(f"Review the figures and hidden labels on {label} before sharing.")
    if (order.get("package_mode") and not material.profile and kind != "slide_deck"
            and len(questions) != order.get("question_count")):
        raise Unavailable(f"The question count changed on {label}. Check its questions and key.")
    if quiz_key.key_issues(content, row["answer_key"]):
        raise Unavailable(f"{label} needs a matching answer and points for every question. Review its key first.")
    if kind == "vocab_cards":
        if not all(has_key(q.get("answer") or "") and q.get("explanation") for q in questions):
            raise Unavailable(f"{label} needs a definition and example on every card.")
        return  # These definitions and examples are public study material.
    key = grading_key(row, source=True)
    if len(key) != len(questions) or not all(has_key(e["correct_answer"]) for e in key):
        raise Unavailable(f"{label} needs a complete answer key.")
    content = assessment_flow.without_old_explanations(content, row.get("key_corrections"))
    # PowerPoint reads answers from the questions. PDF also takes points and notes from the rubric.
    row["content_json"] = {**content, "questions": [
        {**q, "answer": e["correct_answer"]} for q, e in zip(content["questions"], key)]}
    row["answer_key"] = {"answer_key": key}


def _load(cur, plan_id, teacher_id, class_id):
    cur.execute("""SELECT p.plan_id, p.teacher_id, p.class_id, p.week_start_date, p.status, p.approved_at,
                          p.xmin::text AS stamp, c.name, c.xmin::text AS class_stamp,
                          CASE WHEN octet_length(p.plan_data::text) <= %s THEN
                            p.plan_data - 'pack_changes' END AS plan_data
                     FROM lesson_plans p JOIN classes c ON c.class_id=p.class_id AND c.teacher_id=p.teacher_id
                    WHERE p.plan_id=%s AND p.teacher_id=%s AND p.class_id=%s""",
                (MAX_INPUT, plan_id, teacher_id, class_id))
    plan = cur.fetchone()
    if not plan:
        raise NotFound()
    if plan["status"] != "complete" or not plan["approved_at"]:
        raise Unavailable("Approve the plan and wait for all materials to finish. Check any failed jobs below.")
    if not plan["plan_data"]:
        raise Unavailable(INCOMPLETE)
    if any(map(lesson_collection.private_table, plan["plan_data"].get("daily_plans") or [])):
        raise Unavailable("The plan contains a teacher-only table. Check the source before preparing class files.")
    slots, copies = _slots(plan["plan_data"])
    parents = list({aid for aid, _ in copies})
    # No cached HTML, object paths, profile notes, roster or undo history in either export.
    # Bound the result in SQL before transferring any potentially large illustrated sheets.
    cur.execute("""WITH scoped AS (
                       SELECT assignment_id::text AS id, source_assignment_id::text AS parent,
                              work_order->>'week_version_profile' AS profile, status, xmin::text AS stamp,
                              work_order_id LIKE 'ACCOM-%%' AS support_order, output_template_id,
                              length(btrim(file_paths->>'answer_key_html')) > 0 AS has_key_view,
                              length(btrim(file_paths->>'student_html')) > 0 AS has_student_view,
                              design_theme, title, work_order, content_json, answer_key, key_corrections, qa_report
                         FROM assignments WHERE teacher_id=%s AND class_id=%s AND plan_id=%s
                          AND (assignment_id=ANY(%s::uuid[]) OR
                               (source_assignment_id=ANY(%s::uuid[]) AND work_order ? 'week_version_profile'))
                        LIMIT %s)
                   SELECT * FROM (SELECT scoped.*, sum(octet_length(scoped::text)) OVER () AS total_bytes
                                    FROM scoped) bounded WHERE total_bytes <= %s""",
                (teacher_id, class_id, plan_id, list(slots), parents, len(slots) + len(copies) + 1, MAX_INPUT))
    rows = cur.fetchall()
    main = {r["id"]: r for r in rows if r["id"] in slots}
    extras = {(r["parent"], r["profile"]): r for r in rows if r["id"] not in slots}
    if main.keys() != slots.keys():
        raise Unavailable(INCOMPLETE if rows else "The pack is incomplete or too large. Check individual materials below.")
    if extras.keys() != set(copies) or len(rows) != len(slots) + len(copies):
        raise Unavailable(MISSING_COPY)
    materials = [Material(*slot, main[aid]) for aid, slot in slots.items()]
    materials.extend(Material(*slots[aid], extras[aid, profile], profile) for aid, profile in copies)
    if any(not main[aid]["work_order"].get("week_versions")
           or profile not in (main[aid]["work_order"].get("accommodation_versions") or []) for aid, profile in copies):
        raise Unavailable(MISSING_COPY)
    if sum(len(m.row["content_json"].get("questions") or []) for m in materials) > MAX_QUESTIONS:
        raise Unavailable(TOO_LARGE)
    for material in materials:
        _check(material, plan)
    stamps = [plan["stamp"], plan["class_stamp"], *sorted(f"{r['id']}/{r['stamp']}" for r in rows)]
    return Kit(plan, materials, sha256("|".join(stamps).encode()).hexdigest())


def load(plan_id, teacher_id, class_id):
    try:
        with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            return _load(cur, str(plan_id), str(teacher_id), str(class_id))
    except Unavailable:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        raise Unavailable(INCOMPLETE) from exc
