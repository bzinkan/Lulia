"""The sheets a teacher can print for a class, as lessons (Phase 135). No model.

The Scan page's list of sheets showed every row of ``assignments`` by title, newest made first: an edited sheet and
the version it came from had the same name, a worksheet and its exit ticket were two unrelated lines, and nothing said
which day a sheet was for or whether it had been printed. Brian, 2026-12-02: "rather hard to read and find a sheet".

Here a sheet is shown once, as its newest version (the calendar's rule: a refined or re-styled copy carries no date
and belongs to the sheet it came from), the sheets made for one lesson are one line, and each says what has happened
to it in this class: printed, how many papers are scanned, how many approved.

Since Phase 153 the list is the Materials tab of the class folder, where a teacher looks for a sheet, and a day on the
Calendar prints its own sheets (``can_print``). The Scan page only reads papers.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional

# What a student hands in, so what can be printed with a scan code. Key terms (Phase 184) are kept, never handed in:
# they print plain from their own page, and a plain copy is not recorded as printed, so they are not on this list.
PRINTABLE = ("worksheet", "quiz_test", "homework_packet", "study_guide", "task_cards", "exit_ticket", "warm_up",
             "own_sheet")
KIND = {"worksheet": "Worksheet", "exit_ticket": "Exit ticket", "warm_up": "Warm-up", "quiz_test": "Quiz",
        "homework_packet": "Homework packet", "study_guide": "Study guide", "task_cards": "Task cards",
        "own_sheet": "Your sheet"}
ORDER = {kind: n for n, kind in enumerate(("worksheet", "own_sheet", "homework_packet", "study_guide", "task_cards",
                                           "quiz_test", "warm_up", "exit_ticket"))}
_PREFIX = re.compile(r"^\s*(?:exit\s*ticket|warm[\s-]*up|quiz|homework(?:\s*packet)?|study\s*guide|task\s*cards)\s*[:\-–—]\s*",
                     re.I)


def can_print(template: Optional[str], delivery: Optional[str] = None) -> bool:
    """Whether a material shown on its own (a day on the Calendar) gets a Print button: a sheet a student hands in on
    paper. Student slides are a worksheet given as slides, so they are opened, not printed (the class folder's rule)."""
    return (template or "") in PRINTABLE and delivery != "student_slides"


def topic_of(title: Optional[str]) -> str:
    """A sheet's title without the kind in front of it: "Exit Ticket: Adding Fractions" is "Adding Fractions"."""
    text = _PREFIX.sub("", (title or "").strip())
    return text or (title or "").strip() or "Untitled sheet"


def _same(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split())


def _when(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return None


def shelf(rows: list[dict], *, class_id: str, printed: dict[str, Any], papers: dict[str, tuple[int, int]],
          include_key_terms: bool = False) -> list[dict]:
    """Lessons from a teacher's assignment rows. Pure.

    ``rows``: every one of the teacher's assignments, with ``assignment_id``, ``source_assignment_id``, ``title``,
    ``output_template_id``, ``status``, ``class_id``, ``assigned_date``, ``version`` and ``created_at``. ``printed``:
    ``{assignment_id: first printed}`` for this class; ``papers``: ``{assignment_id: (papers, approved)}``.
    A sheet is listed when it is finished, printable, and filed in this class, printed for it, or in no class and
    printed for none (the same rule as ``GET /assignments/mine``). Games opts into key terms for vocabulary only,
    leaving printable lists unchanged. ``printed`` may also hold sheets printed for another
    class, as ``{"other": True}``: those are not this class's unless they are filed in it.
    """
    by_id = {str(r["assignment_id"]): r for r in rows}

    def root(row: dict) -> dict:
        seen = 0
        while row.get("source_assignment_id") and str(row["source_assignment_id"]) in by_id and seen < 25:
            row, seen = by_id[str(row["source_assignment_id"])], seen + 1
        return row

    def day(row: dict) -> Optional[str]:
        seen = 0
        while row is not None and seen < 25:
            if row.get("assigned_date"):
                return _when(row["assigned_date"])
            parent = row.get("source_assignment_id")
            row, seen = (by_id.get(str(parent)) if parent else None), seen + 1
        return None

    def here(row: dict) -> bool:
        aid = str(row["assignment_id"])
        if str(row.get("class_id") or "") == class_id:
            return True
        mark = printed.get(aid)
        if mark is not None and not (isinstance(mark, dict) and mark.get("other")):
            return True
        return not row.get("class_id") and mark is None

    # The newest version of each sheet, in each of its kinds. What happened to any version of it is the sheet's:
    # a sheet printed and scanned, then edited, is still printed and scanned.
    newest: dict[tuple[str, str, bool], dict] = {}
    versions: dict[tuple[str, str, bool], int] = {}
    first_print: dict[tuple[str, str, bool], Any] = {}
    handed_in: dict[tuple[str, str, bool], tuple[int, int]] = {}
    for row in rows:
        kind = row.get("output_template_id") or ""
        if kind not in PRINTABLE and not (include_key_terms and kind == "key_terms"):
            continue
        if row.get("status") not in ("complete", "ready") or not (row.get("reused_here") or here(row)):
            continue
        reused = bool(row.get("reused_here"))
        key = (str(row["assignment_id"] if reused else root(row)["assignment_id"]), kind, reused)
        versions[key] = versions.get(key, 0) + 1
        mark = printed.get(str(row["assignment_id"]))
        if mark is not None and not isinstance(mark, dict) and (key not in first_print or mark < first_print[key]):
            first_print[key] = mark
        count, approved = papers.get(str(row["assignment_id"]), (0, 0))
        was = handed_in.get(key, (0, 0))
        handed_in[key] = (was[0] + count, was[1] + approved)
        best = newest.get(key)
        rank = (int(row.get("version") or 1), row.get("created_at") or datetime.min)
        if best is None or rank > (int(best.get("version") or 1), best.get("created_at") or datetime.min):
            newest[key] = row

    lessons: dict[tuple, dict] = {}
    for (root_id, kind, reused), row in newest.items():
        aid = str(row["assignment_id"])
        when = _when(row.get("reuse_date")) if reused else day(row)
        topic = topic_of(by_id[root_id].get("title") if kind == by_id[root_id].get("output_template_id") else row.get("title"))
        lesson = lessons.setdefault((when, _same(topic)), {"title": topic, "day": when, "made": None, "sheets": []})
        count, approved = handed_in.get((root_id, kind, reused), (0, 0))
        mark = first_print.get((root_id, kind, reused))
        lesson["sheets"].append({
            "assignment_id": aid, "kind": kind, "label": "Key terms" if kind == "key_terms" else KIND[kind],
            "title": row.get("title") or topic,
            "class_id": class_id if reused else row.get("class_id"),
            "version": int(row.get("version") or 1), "versions": versions[(root_id, kind, reused)],
            "printed_at": _when(mark),
            "papers": count, "approved": approved,
        })
        made = _when(row.get("created_at"))
        if made and (lesson["made"] is None or made > lesson["made"]):
            lesson["made"] = made
    out = []
    for lesson in lessons.values():
        lesson["sheets"].sort(key=lambda s: (ORDER.get(s["kind"], 99), s["title"]))
        out.append(lesson)
    out.sort(key=lambda l: (l["day"] or "", l["made"] or ""), reverse=True)
    return out


def for_class(cur, teacher_id: str, class_id: str, *, include_key_terms: bool = False) -> dict:
    """``{"lessons": [...], "roster": n}`` for one class of this teacher. ``cur`` returns dict rows."""
    from src.lms_agents.tools.assignment_reuse import material_rows
    rows = material_rows(cur, teacher_id, class_id)
    cur.execute(
        """SELECT assignment_id::text, class_id::text, MIN(created_at) AS first
           FROM sheet_codes WHERE teacher_id = %s::uuid GROUP BY assignment_id, class_id""",
        (teacher_id,),
    )
    printed: dict[str, Any] = {}
    reused_ids = {row["assignment_id"] for row in rows if row["reused_here"]}
    for r in cur.fetchall():
        if r["class_id"] is None and r["assignment_id"] in reused_ids:
            continue
        if r["class_id"] in (class_id, None):
            old = printed.get(r["assignment_id"])
            printed[r["assignment_id"]] = r["first"] if not isinstance(old, datetime) or r["first"] < old else old
        else:
            printed.setdefault(r["assignment_id"], {"other": True})
    cur.execute(
        """SELECT s.assignment_id::text, COUNT(*) AS n, COUNT(*) FILTER (WHERE s.approved_at IS NOT NULL) AS approved
           FROM submissions s JOIN assignments a ON a.assignment_id = s.assignment_id
           WHERE a.teacher_id = %s::uuid AND COALESCE(s.class_id, a.class_id) = %s::uuid
           GROUP BY s.assignment_id""",
        (teacher_id, class_id),
    )
    papers = {r["assignment_id"]: (int(r["n"]), int(r["approved"])) for r in cur.fetchall()}
    cur.execute("SELECT COUNT(*) AS n FROM students WHERE class_id = %s::uuid AND active", (class_id,))
    roster = int(cur.fetchone()["n"])
    return {"lessons": shelf(rows, class_id=class_id, printed=printed, papers=papers, include_key_terms=include_key_terms),
            "roster": roster}
