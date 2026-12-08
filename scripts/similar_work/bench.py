"""How well Lulia makes "one like this" from a teacher's own sheet (the similar-work bench).

For every sheet that ``fixtures.py`` built, the bench does what a teacher does on Create: it attaches the file,
says what they want ("Make one like this"), and lets the real turn code and the real writer make the sheet. Then
it scores the made sheet against what is on the teacher's: by code (the kind of sheet, how many questions, the
kinds of question and drawing in order, the features, the word problems, nothing copied) and by a judge of
another model family that looks at both pages side by side (the same skill, the same level, the same parts).

It also scores the reading alone (what Lulia understood the sheet to be), which costs one call a sheet and no
writing, so a change to the reader can be measured cheaply before the writer is run.

Run it inside a keyed api container (the real models, a database with one teacher):

    PYTHONPATH=/app python scripts/similar_work/bench.py --fixtures /scratch/fixtures --out /scratch/runs/base
    PYTHONPATH=/app python scripts/similar_work/bench.py ... --read-only           # the reader alone
    PYTHONPATH=/app python scripts/similar_work/bench.py ... --pages               # send page pictures, not files

Each run writes ``results.json`` and ``summary.md`` into ``--out``, and the made sheets' pages as PNGs.
"""
from __future__ import annotations

import argparse
import asyncio
import difflib
import io
import json
import os
import re
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEACHER = "00000000-0000-0000-0000-000000000001"
MESSAGE = "Make one like this"

# Drawings that stand for one another when a sheet is made again.
_SAME_VISUAL = {
    "pictures": "pictures", "picture_choice": "pictures", "counting_objects": "pictures",
    "data_table": "table", "function_table": "table",
    "flow_chart": "diagram", "concept_map": "diagram", "cycle_diagram": "diagram",
    "fraction_bar": "fraction", "fraction_circle": "fraction",
    "labeled_diagram": "drawing", "science_drawing": "drawing",
}


def visual_family(name: Any) -> str:
    name = str(name or "none")
    return _SAME_VISUAL.get(name, name)


# ---------------------------------------------------------------------------
# What a made sheet's questions are, in the bench's terms
# ---------------------------------------------------------------------------
_OPEN_RE = re.compile(r"\b(explain|why|describe|justify|how do you know|how did you|claim|evidence|reasoning|"
                      r"in a (?:complete )?sentence|use (?:it|each word|the word) in a sentence|tell how|support)\b", re.I)
_CHOICE_RE = re.compile(r"\b(choose one|circle (?:the|one|a|each)|which (?:one|of)|true or false|multiple choice)\b", re.I)
_DRAW_RE = re.compile(r"\b(draw|plot|graph|sketch|shade|color)\b", re.I)


def made_kind(question: dict) -> str:
    visual = question.get("visual") if isinstance(question.get("visual"), dict) else {}
    kind = str(visual.get("type") or "")
    text = str(question.get("question_text") or "")
    if kind == "picture_choice" or (isinstance(question.get("options"), list) and len(question["options"]) >= 2):
        return "choice"
    if kind == "clock" and visual.get("hands") in ("hour", "minute", "none"):
        return "draw"
    if kind == "labeled_diagram" or (kind == "science_drawing" and visual.get("labels")):
        return "label"
    if re.search(r"\bmatch\b", text, re.I):
        return "match"
    if _CHOICE_RE.search(text):
        return "choice"
    if _DRAW_RE.search(text) and kind in ("coordinate_grid", "clock", "number_line", "array", "shapes", "hundredths_grid", "fraction_bar"):
        return "draw"
    if "___" in text or visual.get("blanks") or "?" in json.dumps(visual.get("part2", "")) \
            or re.search(r"\b(fill in|complete the (?:table|sentence|ratio table))\b", text, re.I):
        return "fill"
    if _OPEN_RE.search(text):
        return "open"
    return "short"


def made_word_problem(question: dict) -> bool:
    text = str(question.get("question_text") or "")
    return len(text.split()) >= 14 and bool(re.search(r"\d", text)) and not _OPEN_RE.search(text.split(".")[0])


def made_features(row: dict) -> set[str]:
    content = row.get("content_json") or {}
    scaffolds = content.get("scaffolds") if isinstance(content.get("scaffolds"), dict) else {}
    out = set()
    if isinstance(content.get("passage"), dict) and len(str(content["passage"].get("text") or "").split()) >= 40:
        out.add("passage")
    if scaffolds.get("vocabulary_box"):
        out.add("vocabulary_box")
    if scaffolds.get("worked_example") or scaffolds.get("worked_examples"):
        out.add("worked_example")
    if scaffolds.get("cer_frame"):
        out.add("cer_frame")
    if scaffolds.get("graphic_organizer"):
        out.add("graphic_organizer")
    if scaffolds.get("self_check_prompt"):
        out.add("self_check")
    if row.get("output_template_id") == "quiz_test":
        out.add("score_box")
    if row.get("output_template_id") == "task_cards":
        out.add("recording_sheet")
    blob = json.dumps(content).lower()
    if "word bank" in blob or content.get("word_bank"):
        out.add("word_bank")
    return out


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
def _aligned(a: list, b: list) -> float:
    if not a and not b:
        return 1.0
    return sum(1 for x, y in zip(a, b) if x == y) / max(len(a), len(b))


def score_made(truth: dict, row: dict, asked_same_problems: bool = False) -> dict:
    content = row.get("content_json") or {}
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    t_kinds = [i["kind"] for i in truth["items"]]
    m_kinds = [made_kind(q) for q in questions]
    t_vis = [visual_family(i["visual"]) for i in truth["items"]]
    m_vis = [visual_family((q.get("visual") or {}).get("type") if isinstance(q.get("visual"), dict) else None) for q in questions]
    with_visual = [i for i, v in enumerate(t_vis) if v != "none"]
    visual_recall = (sum(1 for i in with_visual if i < len(m_vis) and m_vis[i] == t_vis[i]) / len(with_visual)) if with_visual else None
    wanted = [v for v in t_vis if v != "none"]
    have = [v for v in m_vis if v != "none"]
    pool = list(have)
    found = 0
    for v in wanted:
        if v in pool:
            pool.remove(v)
            found += 1
    visual_types = (found / len(wanted)) if wanted else None
    extra_visuals = sum(1 for i, v in enumerate(m_vis) if v != "none" and (i >= len(t_vis) or t_vis[i] == "none"))
    t_wp = sum(1 for i in truth["items"] if i["word_problem"])
    m_wp = sum(1 for q in questions if made_word_problem(q))
    feats_t = set(truth["features"])
    feats_m = made_features(row)
    features = (len(feats_t & feats_m) / len(feats_t)) if feats_t else None
    texts = [i["text"] for i in truth["items"] if len(i["text"]) >= 12]
    copied = 0
    numbers = lambda s: re.findall(r"\d[\d,./]*", s)                   # noqa: E731 - "6 × 5" is not "6 × 3"
    for q in questions:
        text = str(q.get("question_text") or "")
        if any(difflib.SequenceMatcher(None, text.lower(), t.lower()).ratio() >= 0.85 and numbers(text) == numbers(t)
               for t in texts):
            copied += 1
    count_diff = len(questions) - truth["count"]

    points = 0.0
    points += 15 if row.get("output_template_id") == truth["template"] else 0
    points += 15 if count_diff == 0 else 10 if abs(count_diff) == 1 else 5 if abs(count_diff) == 2 else 0
    points += 25 * _aligned(t_kinds, m_kinds)
    points += 25 * (visual_recall if visual_recall is not None else (1.0 if extra_visuals <= 2 else 0.5))
    points += 10 * (features if features is not None else 1.0)
    points += 10 * ((min(t_wp, m_wp) / max(t_wp, m_wp)) if max(t_wp, m_wp) else 1.0)
    if copied > 1 and not asked_same_problems:
        points -= 20
    return {
        "template": row.get("output_template_id"), "template_ok": row.get("output_template_id") == truth["template"],
        "count": len(questions), "count_diff": count_diff,
        "kinds_truth": t_kinds, "kinds_made": m_kinds, "kinds_aligned": round(_aligned(t_kinds, m_kinds), 3),
        "kinds_order": round(difflib.SequenceMatcher(None, t_kinds, m_kinds).ratio(), 3),
        "visuals_truth": t_vis, "visuals_made": m_vis,
        "visual_recall": None if visual_recall is None else round(visual_recall, 3),
        "visual_types": None if visual_types is None else round(visual_types, 3), "extra_visuals": extra_visuals,
        "word_problems": [t_wp, m_wp], "features_truth": sorted(feats_t), "features_made": sorted(feats_m),
        "features": None if features is None else round(features, 3), "copied": copied,
        "code_score": round(max(0.0, points), 1),
    }


# What the reader said, in the same terms as the truth.
_READ_KIND = {"multiple_choice": "choice", "true_false": "choice", "fill_in_blank": "fill", "short_answer": "short",
              "computation": "short", "word_problem": "short", "open_response": "open", "matching": "match",
              "drawing": "draw", "labeling": "label", "other": "short",
              # the newer reading's own words
              "choice": "choice", "fill": "fill", "short": "short", "open": "open", "match": "match", "draw": "draw",
              "label": "label"}


def score_reading(truth: dict, reading: dict) -> dict:
    items = [i for i in reading.get("items") or [] if isinstance(i, dict)]
    r_kinds = [_READ_KIND.get(str(i.get("type") or i.get("kind") or "other"), "short") for i in items]
    t_kinds = [i["kind"] for i in truth["items"]]
    r_vis = [visual_family(i.get("visual") or "none") for i in items]
    t_vis = [visual_family(i["visual"]) for i in truth["items"]]
    with_visual = [i for i, v in enumerate(t_vis) if v != "none"]
    has_visuals = any("visual" in i for i in items)
    visual_recall = (sum(1 for i in with_visual if i < len(r_vis) and r_vis[i] == t_vis[i]) / len(with_visual)) \
        if with_visual and has_visuals else (None if not with_visual else 0.0)
    wp = sum(1 for i in items if i.get("type") == "word_problem" or i.get("word_problem"))
    template = reading.get("template") or {"quiz": "quiz_test", "worksheet": "worksheet", "exit_ticket": "exit_ticket",
                                           "task_cards": "task_cards"}.get(str(reading.get("kind")))
    return {"count": len(items), "count_diff": len(items) - truth["count"], "kinds": r_kinds,
            "kinds_aligned": round(_aligned(t_kinds, r_kinds), 3), "visuals": r_vis,
            "visual_recall": None if visual_recall is None else round(visual_recall, 3),
            "template": template, "template_ok": template == truth["template"],
            "word_problems": [sum(1 for i in truth["items"] if i["word_problem"]), wp],
            "topic": reading.get("topic"), "shows": reading.get("shows")}


# ---------------------------------------------------------------------------
# The judge: both pages side by side, closed answers, scored by code
# ---------------------------------------------------------------------------
_JUDGE = """The first {n_src} image(s) are a teacher's own sheet. The teacher gave it to Lulia and said: "{said}".
The last {n_made} image(s) are the student copy Lulia made.

Compare them as a teacher would, and answer with JSON only:
{{"same_kind": true or false (the same kind of material: worksheet, quiz, exit ticket, task cards),
 "skill": "same" | "close" | "different" (what students practise),
 "level": "same" | "easier" | "harder" (how hard the numbers, words and thinking are),
 "parts": "all" | "most" | "some" | "none" (of the teacher's sheet's parts or sections, how many have a counterpart in Lulia's, in the same order),
 "question_forms": "all" | "most" | "some" | "none" (of the teacher's ways to answer: circle a choice, fill a blank, write a number, explain, match, draw, label, fill a table; how many Lulia's sheet also uses),
 "visuals": "all" | "most" | "some" | "none" | "na" (of the teacher's drawings, tables and diagrams, how many have the same kind in Lulia's; "na" when the teacher's has none),
 "copied": true or false (Lulia's questions repeat the teacher's word for word or with the same numbers),
 "missing": ["up to 4 short phrases: what the teacher's sheet has that Lulia's lacks"],
 "would_use": "yes" | "with_changes" | "no" (would this teacher, who asked for one like theirs, use it)}}"""

_PTS = {"skill": {"same": 25, "close": 12}, "parts": {"all": 15, "most": 10, "some": 5},
        "question_forms": {"all": 15, "most": 10, "some": 5}, "visuals": {"all": 10, "most": 7, "some": 3, "na": 10},
        "would_use": {"yes": 10, "with_changes": 5}}


def judge_score(verdict: dict) -> float:
    points = 10.0 if verdict.get("same_kind") is True else 0.0
    for key, table in _PTS.items():
        points += table.get(str(verdict.get(key)), 0)
    points += 15 if verdict.get("level") == "same" else 5 if verdict.get("level") in ("easier", "harder") else 0
    return points


def judge(source_pngs: list[bytes], made_pngs: list[bytes], said: str) -> dict:
    from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
    from src.lms_agents.tools.ocr_processor import _image_block
    model = os.environ.get("BENCH_JUDGE_MODEL") or os.environ.get("ANTHROPIC_QA_MODEL") or "anthropic:claude-sonnet-5-5"
    blocks = [_image_block(p, model, None) for p in source_pngs[:3]] + [_image_block(p, model, None) for p in made_pngs[:3]]
    text = _JUDGE.format(n_src=min(3, len(source_pngs)), n_made=min(3, len(made_pngs)), said=said)
    response = get_client(api_key=llm_api_key()).messages.create(
        model=model, max_tokens=900, system="You compare two school worksheets. You answer with JSON only.",
        messages=[{"role": "user", "content": [*blocks, {"type": "text", "text": text}]}])
    raw = response_text(response)
    start, end = raw.find("{"), raw.rfind("}")
    verdict = json.loads(raw[start:end + 1]) if start >= 0 and end > start else {}
    verdict["judge_score"] = judge_score(verdict)
    return verdict


# ---------------------------------------------------------------------------
# Files and pages
# ---------------------------------------------------------------------------
def page_pngs(path: str, fixtures_dir: str, fixture_id: str, dpi: int = 110, limit: int = 4) -> list[bytes]:
    """A file's pages as PNGs, for the judge and for --pages. A Word file is shown as the sheet it prints as."""
    import fitz
    if path.endswith(".docx"):
        path = os.path.join(fixtures_dir, f"{fixture_id}__as_printed.pdf")
    if path.endswith(".pdf"):
        doc = fitz.open(path)
        try:
            return [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(limit, len(doc)))]
        finally:
            doc.close()
    with open(path, "rb") as fh:
        return [fh.read()]


def made_pngs(row: dict, dpi: int = 80, limit: int = 3) -> list[bytes]:
    import fitz
    from src.lms_agents.tools.assignment_pdf import html_for, html_to_pdf_bytes
    pdf = html_to_pdf_bytes(html_for(row, "student"))
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        return [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(limit, len(doc)))]
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Setup and one run
# ---------------------------------------------------------------------------
def ensure_classes(truths: list[dict]) -> dict[tuple, str]:
    from src.lms_agents.tools.db import get_connection
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE teachers SET state_code = COALESCE(state_code, 'OH'), onboarding_complete = true "
                    "WHERE teacher_id = %s::uuid", (TEACHER,))
        out = {}
        for truth in truths:
            key = (truth["grade"], truth["subject"])
            if key in out:
                continue
            name = f"Bench {truth['grade']} {truth['subject']}"
            cur.execute("SELECT class_id FROM classes WHERE teacher_id = %s::uuid AND name = %s", (TEACHER, name))
            row = cur.fetchone()
            if row:
                out[key] = str(row[0] if not isinstance(row, dict) else row["class_id"])
                continue
            cur.execute("INSERT INTO classes (teacher_id, name, subject, grade_level, school_year) "
                        "VALUES (%s::uuid, %s, %s, %s, '2026-2027') RETURNING class_id",
                        (TEACHER, name, truth["subject"], truth["grade"]))
            row = cur.fetchone()
            out[key] = str(row[0] if not isinstance(row, dict) else row["class_id"])
        conn.commit()
        return out
    finally:
        cur.close()
        conn.close()


def attach(truth: dict, fixtures_dir: str, pages: bool) -> list[str]:
    """The file(s) of a sheet kept as a teacher's attachments. ``pages``: send page pictures (Phase 144's way)."""
    from src.lms_agents.tools import chat_pictures
    ids = []
    for name in truth["files"]:
        path = os.path.join(fixtures_dir, name)
        if pages or not hasattr(chat_pictures, "save_file"):
            for png in page_pngs(path, fixtures_dir, truth["id"], dpi=130, limit=chat_pictures.MAX_PICTURES):
                ids.append(chat_pictures.save(TEACHER, png)["picture_id"])
        else:
            with open(path, "rb") as fh:
                ids.append(chat_pictures.save_file(TEACHER, fh.read(), name)["picture_id"])
    return ids[:chat_pictures.MAX_PICTURES]


_CAPTURED: dict[str, dict] = {}
_LOCK = threading.Lock()


def _patch_dispatch() -> None:
    from src.lms_agents.routers import assignments

    async def capture(assignment_id: str, payload: dict):
        with _LOCK:
            _CAPTURED[str(assignment_id)] = payload
    assignments.dispatch_generation = capture


def run_one(truth: dict, args, class_id: str) -> dict:
    from psycopg2.extras import RealDictCursor
    from src.lms_agents.crews.assignment_crew import run_assignment_crew
    from src.lms_agents.tools import chat_pictures
    from src.lms_agents.tools.create_orchestrator import run_turn
    from src.lms_agents.tools.db import get_connection

    result: dict[str, Any] = {"id": truth["id"], "files": truth["files"], "message": args.message}
    started = time.time()
    try:
        ids = attach(truth, args.fixtures, args.pages)
        result["attachments"] = len(ids)
        readings = chat_pictures.read(TEACHER, ids)
        result["readings"] = readings
        merged = readings[0] if len(readings) == 1 else {
            **readings[0], "items": [i for r in readings for i in r.get("items") or []]}
        result["reading_score"] = score_reading(truth, merged)
        if args.read_only:
            return result
        conn = get_connection()
        try:
            reply = asyncio.run(run_turn(conn, TEACHER, message=args.message, class_id=class_id, pictures=ids))
            conn.commit()
        finally:
            conn.close()
        result["reply"] = (reply.get("message") or {}).get("text")
        artifact = reply.get("artifact") or {}
        assignment_id = artifact.get("assignment_id") or artifact.get("id")
        result["assignment_id"] = assignment_id
        with _LOCK:
            payload = _CAPTURED.get(str(assignment_id))
        if not payload:
            result["error"] = "nothing was made"
            return result
        result["work_order"] = {k: payload.get(k) for k in ("output_template_id", "topic", "question_count", "grade_level",
                                                             "subject", "sheet_level", "standards_ids")}
        made_started = time.time()
        run_assignment_crew(payload, False, assignment_id)
        result["make_seconds"] = round(time.time() - made_started, 1)
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cur.execute("SELECT assignment_id, output_template_id, content_json, file_paths, work_order, design_theme, "
                        "qa_report, status, answer_key FROM assignments WHERE assignment_id = %s::uuid", (assignment_id,))
            row = dict(cur.fetchone() or {})
            cur.execute("SELECT COALESCE(SUM(cost_usd), 0) AS cost FROM llm_usage WHERE assignment_id = %s::uuid", (assignment_id,))
            result["cost_usd"] = float((cur.fetchone() or {}).get("cost") or 0)
        finally:
            cur.close()
            conn.close()
        result["status"] = row.get("status")
        content = row.get("content_json") or {}
        result["made"] = {"title": content.get("title"), "instructions": content.get("instructions"),
                          "questions": [{"text": q.get("question_text"), "visual": (q.get("visual") or {}).get("type")
                                         if isinstance(q.get("visual"), dict) else None}
                                        for q in content.get("questions") or [] if isinstance(q, dict)],
                          "qa_score": (row.get("qa_report") or {}).get("score"),
                          "approved": (row.get("qa_report") or {}).get("approved")}
        result["score"] = score_made(truth, row, asked_same_problems="same problems" in args.message.lower())
        made = made_pngs(row)
        for n, png in enumerate(made, start=1):
            with open(os.path.join(args.out, f"{truth['id']}__made_{n}.png"), "wb") as fh:
                fh.write(png)
        if args.judge:
            source = [p for name in truth["files"] for p in page_pngs(os.path.join(args.fixtures, name), args.fixtures, truth["id"])]
            result["judge"] = judge(source, made, args.message)
    except Exception as exc:  # noqa: BLE001 - one sheet's failure is a result, not the end of the run
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["trace"] = traceback.format_exc()[-2000:]
    finally:
        result["seconds"] = round(time.time() - started, 1)
        print(f"[bench] {truth['id']}: {result.get('error') or 'done'} in {result['seconds']} s", flush=True)
    return result


def summary(results: list[dict], read_only: bool) -> str:
    lines = ["| sheet | read count | read kinds | read visuals | template | count | kinds | visuals | code | judge | would use | missing |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    totals: dict[str, list[float]] = {}

    def add(key, value):
        if value is not None:
            totals.setdefault(key, []).append(float(value))

    for r in results:
        rs = r.get("reading_score") or {}
        s = r.get("score") or {}
        j = r.get("judge") or {}
        add("read_count_ok", 1.0 if rs.get("count_diff") == 0 else 0.0) if rs else None
        add("read_kinds", rs.get("kinds_aligned"))
        add("read_visuals", rs.get("visual_recall"))
        if s:
            add("template_ok", 1.0 if s.get("template_ok") else 0.0)
            add("count_ok", 1.0 if s.get("count_diff") == 0 else 0.0)
            add("kinds", s.get("kinds_aligned"))
            add("visuals", s.get("visual_recall"))
            add("code", s.get("code_score"))
        if j:
            add("judge", j.get("judge_score"))
            add("would_use_yes", 1.0 if j.get("would_use") == "yes" else 0.0)
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            r["id"], rs.get("count_diff"), rs.get("kinds_aligned"), rs.get("visual_recall"),
            "ok" if s.get("template_ok") else s.get("template"), s.get("count_diff"), s.get("kinds_aligned"),
            s.get("visual_recall"), s.get("code_score"), j.get("judge_score"), j.get("would_use"),
            "; ".join(j.get("missing") or [])[:120] or r.get("error", "")[:80]))
    lines.append("")
    for key, values in totals.items():
        lines.append(f"- **{key}**: {sum(values) / len(values):.3f} (n={len(values)})")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fixtures", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--message", default=MESSAGE)
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--pages", action="store_true", help="send page pictures, as a teacher had to before files")
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.fixtures, "truth.json"), encoding="utf-8") as fh:
        truths = [t for t in json.load(fh) if not args.only or t["id"] in args.only]
    os.environ.setdefault("CHAT_PICTURE_DAILY_READS", "0")
    os.environ.setdefault("CREATE_DAILY_FRESH_CAP", "0")
    classes = ensure_classes(truths)
    _patch_dispatch()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(lambda t: run_one(t, args, classes[(t["grade"], t["subject"])]), truths))
    with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, ensure_ascii=False, default=str)
    text = summary(results, args.read_only)
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)


if __name__ == "__main__":
    main()
