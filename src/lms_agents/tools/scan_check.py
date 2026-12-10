"""Look over a scanned stack before any of it is graded (Phase 133).

A one-sided scanner gives one PDF a side, and an assignment may be several. Nothing is graded while the
teacher is still adding files: ``check_batch`` reads the codes off whatever is in (no model, no marks,
no pictures kept) and stores a report: whose papers are here, which pages are missing, and which pages
could not be read and why. Grading starts only when the teacher says so.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from src.lms_agents.tools import plain_pages as pp
from src.lms_agents.tools import scan_ingest as si
from src.lms_agents.tools import sheet_codes as sc

log = logging.getLogger(__name__)

UNREAD_DAYS = 14          # how long the picture of a page that could not be read is kept


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------
def _runs(numbers: list[int]) -> str:
    """``1–4, 7``."""
    out: list[list[int]] = []
    for n in sorted(set(numbers)):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in out)


def group_problems(problems: list[dict]) -> list[dict]:
    """The pages that were not matched, one line for each reason: ``{"status", "note", "count", "where"}``.
    ``problems`` have ``status``, ``note``, ``filename`` and ``file_page`` (``seq`` for an old stack)."""
    groups: dict[tuple, dict] = {}
    for p in problems:
        group = groups.setdefault((p["status"], p.get("note")), {"status": p["status"], "note": p.get("note"),
                                                                 "count": 0, "files": {}})
        group["count"] += 1
        name = p.get("filename")
        group["files"].setdefault(name, []).append(p.get("file_page") if name else p.get("seq"))
    out = []
    for group in groups.values():
        where = [f"{name}, page {_runs(n)}" if name else f"page {_runs(n)} of the stack"
                 for name, n in group.pop("files").items() if any(n)]
        out.append({**group, "where": "; ".join(w.replace(", page ", ", pages ") if "–" in w or w.count(",") > 1 else w
                                                for w in where)})
    return sorted(out, key=lambda g: -g["count"])


def report(conn, batch: dict, read: dict, found: dict) -> dict[str, Any]:
    """What the teacher is shown before grading."""
    from psycopg2.extras import RealDictCursor

    cur = conn.cursor(cursor_factory=RealDictCursor)
    only_class = si._only_class(conn, batch["teacher_id"])
    known: dict[str, Any] = {}
    sheets: dict[str, dict] = {}
    papers: list[dict] = []
    held: list[dict] = []
    for copy in found["copies"]:
        info = found["codes"][copy["code"]]
        pages = [copy["pages"][i] for i in sorted(copy["pages"])]
        plain = copy["code"] == pp.PLAIN                   # its Name boxes come from the sheet it was placed on
        if not plain and si.names_to_cover(conn, info, known) is None:
            held += [{**p, "status": "unknown_code", "note": si.held_note(info, known)} for p in pages]
            continue
        class_id = info.get("class_id") or batch.get("class_id") or only_class
        student_id, label, class_id, notes = si.whose(cur, copy, class_id)
        if not class_id and not student_id:
            notes = ["No class is on this sheet. Lulia asks which class before grading it."]
        expected = max(p["pages"] for p in pages)
        missing = [i for i in range(1, expected + 1) if i not in copy["pages"]]
        if missing and student_id:                         # a page an earlier scan already has is not missing
            earlier = si.earlier_scans(cur, copy["assignment_id"], student_id, [])
            if earlier:
                missing = [i for i in missing if i not in si.earlier_pages(cur, earlier[0]["submission_id"], missing)]
        title = si._title(conn, copy["assignment_id"])
        if copy.get("earlier"):
            title = f"{title} (the version printed before it was changed)"
        sheet = sheets.setdefault(copy["assignment_id"], {
            "assignment_id": copy["assignment_id"], "title": title, "pages": expected,
            "papers": 0, "complete": 0, "classes": set(), "missing": Counter(), "ways": set()})
        sheet["papers"] += 1
        sheet["complete"] += not missing
        sheet["missing"].update(missing)
        sheet["ways"].add(tuple(missing))
        if class_id:
            sheet["classes"].add(class_id)
        papers.append({"assignment_id": copy["assignment_id"], "student_id": student_id, "class_id": class_id,
                       "label": label or ("A copy with no code" if plain else None), "missing": missing,
                       "notes": [n for n in notes if n != pp.WHOSE], "key": (copy["assignment_id"], student_id),
                       "plain": plain, "earlier": bool(copy.get("earlier"))})
    twice = Counter(p["key"] for p in papers if p["student_id"])
    for p in papers:
        if p["student_id"] and twice[p["key"]] > 1:
            p["notes"].append("Two copies of this paper are in the stack.")

    class_names = _class_names(cur, {c for s in sheets.values() for c in s["classes"]})
    absent = _absent(conn, papers, class_names)
    cur.close()
    # A page with no code is counted on its own card, where the teacher can say which sheet it is.
    problems = group_problems([p for p in found["problems"] if p["status"] != "blank"
                               and not (p["status"] == "unreadable" and p.get("why") == "no_code")] + held)
    out_sheets = []
    for s in sheets.values():
        every = [n for n, count in sorted(s["missing"].items()) if count == s["papers"] and s["papers"] > 1]
        out_sheets.append({"assignment_id": s["assignment_id"], "title": s["title"], "pages": s["pages"],
                           "papers": s["papers"], "complete": s["complete"], "missing_from_all": every,
                           "missing_per_paper": "mixed" if len(s["ways"]) > 1 else "same",
                           "classes": sorted(class_names.get(c) or "A class" for c in s["classes"])})
    return {
        "pages": len(read["pages"]),
        "blank": sum(p["status"] == "blank" for p in read["pages"]),
        "files": read["files"],
        "sheets": sorted(out_sheets, key=lambda s: -s["papers"]),
        "papers": len(papers),
        "complete": sum(not p["missing"] for p in papers),
        "incomplete": [{"label": p["label"] or "A paper with no number", "assignment_id": p["assignment_id"],
                        "missing": p["missing"]} for p in papers if p["missing"]],
        "look_at": [{"label": p["label"] or "A paper with no number", "assignment_id": p["assignment_id"],
                     "notes": p["notes"]} for p in papers if p["notes"]],
        "absent": absent,
        "problems": problems,
        "sides": {"offers": found["offers"], "chosen": found["sides"],
                  "waiting": sum(p["status"] == "needs_pairing" for p in found["problems"])},
        "uncoded": _uncoded(conn, batch, read.get("plain") or {}, papers),
    }


def _uncoded(conn, batch: dict, plain: dict, papers: list[dict]) -> dict[str, Any]:
    """The stack's pages with no code: how many, the sheet and class the teacher said they are, how many lined up
    and how many papers they make. ``reads_names`` says whether the name on each will be read (``name_reader``).
    A worksheet of the teacher's own says what it still needs from them (``setup``) and whether it was made from
    this stack (``made``, ``stack_blank``)."""
    from src.lms_agents.tools import name_reader
    out: dict[str, Any] = {"pages": int(plain.get("pages") or 0), "placed": int(plain.get("placed") or 0),
                           "papers": sum(1 for p in papers if p.get("plain")), "error": plain.get("error"),
                           "earlier": sum(1 for p in papers if p.get("earlier")), "chosen": None,
                           "reads_names": name_reader.enabled()}
    if plain.get("assignment_id"):
        from psycopg2.extras import RealDictCursor
        class_id = plain.get("class_id")
        cur = conn.cursor(cursor_factory=RealDictCursor)
        names = _class_names(cur, {class_id} if class_id else set())
        cur.close()
        row = pp.sheet_row(conn, plain["assignment_id"]) or {}
        own = row.get("output_template_id") == "own_sheet"
        asked = batch.get("plain") if isinstance(batch.get("plain"), dict) else {}
        out["chosen"] = {"assignment_id": plain["assignment_id"],
                         "title": plain.get("title") or si._title(conn, plain["assignment_id"]),
                         "class_id": class_id, "class_name": names.get(class_id), "own": own,
                         "setup": (pp.why_not(row) if own else None),
                         "made": bool(own and asked.get("made") and asked.get("assignment_id") == plain["assignment_id"])}
    return out


def _class_names(cur, class_ids: set[str]) -> dict[str, str]:
    if not class_ids:
        return {}
    cur.execute("SELECT class_id::text, name FROM classes WHERE class_id = ANY(%s::uuid[])", (sorted(class_ids),))
    return {r["class_id"]: r["name"] for r in cur.fetchall()}


def _absent(conn, papers: list[dict], class_names: dict[str, str]) -> list[dict]:
    """Students on a class list with no paper of a sheet most of the class handed in, by sheet and class."""
    out = []
    for assignment_id, class_id in sorted({(p["assignment_id"], p["class_id"]) for p in papers if p["class_id"]}):
        if any(p.get("plain") and p["assignment_id"] == assignment_id for p in papers):
            continue                                       # nobody can say who is missing until they have names
        here = {p["student_id"] for p in papers if p["assignment_id"] == assignment_id}
        students = sc.roster(conn, class_id)
        gone = [sc.student_label(s) for s in students if s["student_id"] not in here]
        if gone and len(gone) < len(students):
            out.append({"assignment_id": assignment_id, "class": class_names.get(class_id), "students": gone})
    return out


# ---------------------------------------------------------------------------
# The job
# ---------------------------------------------------------------------------
def check_batch(batch_id: str) -> dict:
    """Read the files that are in and keep the report. SYNC: run it off the request. A file added while this
    runs is read before it ends; one whose upload has not finished is left for the next check."""
    from psycopg2.extras import Json, RealDictCursor
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    try:
        out: dict = {}
        looked: set[str] = set()
        for _ in range(50):                                # each pass takes in what was added during the last one
            cur = conn.cursor(cursor_factory=RealDictCursor)
            batch, files = si.load_batch(cur, batch_id)
            cur.close()
            if not batch:
                return {"error": "Batch not found"}
            here = [f for f in files if f["reading"] or storage.size(si.scans_bucket(), f["storage_key"])]
            looked = {f["file_id"] for f in here}
            stack = si.Stack(here, storage)
            try:
                read = si.read_and_place(conn, batch, stack)
            finally:
                stack.close()
            out = report(conn, batch, read, si.sort_stack(conn, batch, read["pages"], read.get("plain")))
            cur = conn.cursor()
            cur.execute("UPDATE scan_batches SET checked = %s, heartbeat_at = NOW() WHERE batch_id = %s::uuid",
                        (Json(out), batch_id))
            conn.commit()
            cur.execute("SELECT file_id::text, storage_key FROM scan_files WHERE batch_id = %s::uuid AND reading IS NULL", (batch_id,))
            more = [r for r in cur.fetchall() if r[0] not in looked and storage.size(si.scans_bucket(), r[1])]
            # A file given only the quick look (the teacher said the stack is not Lulia sheets) is read again in
            # full when they took that back while this was running.
            cur.execute("SELECT 1 FROM scan_files WHERE batch_id = %s::uuid AND reading->>'quick' = 'true' LIMIT 1", (batch_id,))
            stale = cur.fetchone() is not None and not si.said_no_codes(conn, batch_id)
            cur.execute("SELECT COUNT(*) FROM scan_files WHERE batch_id = %s::uuid", (batch_id,))
            same = cur.fetchone()[0] >= len(looked) and not more and not stale
            if same:
                cur.execute("UPDATE scan_batches SET status = 'open' WHERE batch_id = %s::uuid AND status = 'checking'", (batch_id,))
                conn.commit()
            cur.close()
            if same:
                break
        return out
    except Exception as exc:  # noqa: BLE001 - the batch must never stay "checking"
        log.exception(f"[scan_check] batch {batch_id} could not be checked")
        conn.rollback()
        cur = conn.cursor()
        cur.execute("UPDATE scan_batches SET status = 'open', checked = %s WHERE batch_id = %s::uuid AND status = 'checking'",
                    (Json({"error": "Lulia could not look at these files. Try again."}), batch_id))
        conn.commit()
        cur.close()
        return {"error": str(exc)}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Pictures of pages that could not be read do not stay
# ---------------------------------------------------------------------------
def forget_unread(days: int = UNREAD_DAYS) -> int:
    """Delete the pictures of unread pages older than ``days``. They show the whole page, name and all, so they
    are kept only long enough for the teacher to look. The page's line in its stack stays."""
    from src.lms_agents.tools import storage
    from src.lms_agents.tools.db import get_connection

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT page_id::text, storage_key FROM scan_pages WHERE status = 'unreadable' "
                    "AND storage_key LIKE %s AND submission_id IS NULL AND created_at < %s ORDER BY created_at LIMIT 2000",
                    ("scan-batches/%/unread/%", (datetime.now(timezone.utc) - timedelta(days=days)).replace(tzinfo=None)))
        gone = 0
        for page_id, key in cur.fetchall():
            storage.delete(si.scans_bucket(), key)
            if storage.exists(si.scans_bucket(), key):      # a delete that failed says nothing: it is tried again tomorrow
                continue
            cur.execute("UPDATE scan_pages SET storage_key = NULL WHERE page_id = %s::uuid", (page_id,))
            gone += 1
        # The picture of where a copy printed without codes has its name (plain_pages.name_picture) goes too.
        cur.execute("SELECT page_id::text, name_key FROM scan_pages WHERE name_key IS NOT NULL AND created_at < %s "
                    "ORDER BY created_at LIMIT 2000",
                    ((datetime.now(timezone.utc) - timedelta(days=days)).replace(tzinfo=None),))
        for page_id, key in cur.fetchall():
            storage.delete(si.scans_bucket(), key)
            if storage.exists(si.scans_bucket(), key):
                continue
            cur.execute("UPDATE scan_pages SET name_key = NULL WHERE page_id = %s::uuid", (page_id,))
            gone += 1
        conn.commit()
        return gone
    finally:
        cur.close()
        conn.close()
