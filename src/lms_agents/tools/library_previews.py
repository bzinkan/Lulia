"""Private student questions and teaching excerpts. No HTML, files, personal print jobs or model calls."""
from __future__ import annotations

import base64
import math
import re
from threading import Lock

from src.lms_agents.tools.roster_privacy import TOKEN_RE, load_roster

BATCH = 12

# Only a hint for the list. Recheck ownership and all source conditions on the preview read.
CANDIDATE = """(
    a.class_id IS NOT DISTINCT FROM %(class)s::uuid AND a.status='complete' AND a.visibility='private'
    AND a.renderer='python' AND a.output_format IN ('html','print')
    AND (a.prepared_at IS NULL OR a.kept_at IS NOT NULL)
    AND a.output_template_id IN ('worksheet','quiz_test','exit_ticket','warm_up','homework_packet',
                                  'task_cards','study_guide','reading_comprehension','slide_deck')
    AND COALESCE(a.work_order_id, '') NOT LIKE 'ACCOM-%%'
)"""


def samples(cur, teacher_id, class_id, ids):
    """Read only display fields from the exact owned, completed revision."""
    # The Library also lists work printed for this class, adopted files and fixed shelf copies.
    # Those keep their icons. Do not follow those references or read any storage objects.
    cur.execute(
        """SELECT a.assignment_id::text AS id, a.version, teaching,
                  excerpt->field AS prompt, excerpt->'visual' AS visual,
                  CASE WHEN teaching THEN excerpt->'bullets' END AS bullets
             FROM assignments a
            CROSS JOIN LATERAL (SELECT COALESCE(
                a.output_template_id='slide_deck' AND a.work_order->>'deck_from'='topic'
                AND a.content_json #> '{deck,teach,0}' IS NOT NULL, FALSE) AS teaching) mode
            CROSS JOIN LATERAL (SELECT
                CASE WHEN teaching THEN a.content_json #> '{deck,teach,0}'
                     ELSE a.content_json #> '{questions,0}' END AS excerpt,
                CASE WHEN teaching THEN 'title' ELSE 'question_text' END AS field) display
            WHERE a.teacher_id=%(teacher)s::uuid AND a.assignment_id=ANY(%(ids)s::uuid[])
              AND """ + CANDIDATE + """
              AND a.work_order->>'output_template_id'=a.output_template_id
              AND COALESCE(a.work_order->>'teacher_id', a.teacher_id::text)=a.teacher_id::text
              AND (NOT (a.work_order ? 'class_id') OR
                   (a.work_order->>'class_id') IS NOT DISTINCT FROM a.class_id::text)
              AND COALESCE(a.work_order->>'delivery','') IN ('','print','student_slides')
              AND NOT (a.work_order ?| ARRAY['week_version_profile','compact_review','student_id','student_ids',
                  'student_name','student_number','profile_id','accommodation_profile','class_game_id',
                  'quarantined','browser_material','reader_source',
                  'file_quiz','source','own_sheet','qr_code','sheet_code'])
              AND NOT (a.file_paths ?| ARRAY['source','accommodation_profile','parent_assignment_id',
                  'student_id','student_ids','student_name','student_number','profile_id','sheet_code','qr_code'])
              AND jsonb_typeof(a.file_paths->'student_html')='string' AND a.file_paths->>'student_html'<>''
              AND jsonb_typeof(a.content_json->'questions')='array'
              AND NOT (a.content_json ?| ARRAY['student_id','student_ids','student_name','source','qr_code','sheet_code','teacher_only'])
              AND NOT (excerpt ?| ARRAY['student_id','student_ids','student_name','qr_code','sheet_code','teacher_only'])
              AND jsonb_typeof(excerpt->field)='string'
              AND length(excerpt->>field) BETWEEN 1 AND 420
              AND COALESCE(length((excerpt->'visual')::text),0) <= 4096
              AND (NOT teaching OR (
                   a.qa_report->'approved'='true'::jsonb AND a.content_json #>> '{deck,meta,from}'='topic'
                   AND jsonb_typeof(a.content_json #> '{deck,teach}')='array'
                   AND NOT COALESCE((a.content_json #> '{questions,0}') ?| ARRAY[
                       'student_id','student_ids','student_name','qr_code','sheet_code','teacher_only'], FALSE)
                   AND NOT ((a.content_json->'deck') ?| ARRAY['teacher_only','student_id','student_ids','student_name'])
                   AND jsonb_typeof(excerpt->'bullets')='array' AND length((excerpt->'bullets')::text)<=1024))
              AND (a.plan_id IS NULL OR EXISTS (
                    SELECT 1 FROM lesson_plans p WHERE p.plan_id=a.plan_id AND p.teacher_id=a.teacher_id
                      AND p.class_id IS NOT DISTINCT FROM a.class_id AND p.status='complete'
                      AND p.approved_at IS NOT NULL))""",
        {"teacher": teacher_id, "class": str(class_id) if class_id else None, "ids": [str(i) for i in ids]},
    )
    rows = cur.fetchall()
    if not rows:
        return []
    roster = load_roster(cur, teacher_id)
    return [sample for row in rows if (sample := _sample(row, roster))]


# Reject, rather than rewrite, a questionable prompt. Every returned string is displayed as text.
_BLOCKED = re.compile(
    r"[<>@\x00-\x08\x0b\x0c\x0e-\x1f]|(?:https?://|www\.|data:|javascript:|mailto:|file:|&lt;|&gt;)"
    r"|\b(?:answer|solution|key)\s*:|\b(?:answer[ _-]*key|teacher[-_ ]only|teacher['’]?s?[-_ ](?:notes?|key)|correct[-_ ]answer|"
    r"q[- ]?r[- ]?code|student[-_ ]?(?:id|name|\d+_\d+)|[0-9a-f]{8}-[0-9a-f]{4}-)\b|\d{7,}", re.I,
)


def _public(value, roster):
    return (isinstance(value, str) and bool(value.strip()) and not _BLOCKED.search(value)
            and not TOKEN_RE.search(value) and roster.hide(value) == value)


def _table(v, roster):
    headers, rows = v.get("headers"), v.get("rows")
    pair = v["type"] != "data_table"
    if pair:
        headers = [v.get("x_label", "x"), v.get("y_label", "y")]
    if (not isinstance(headers, list) or not 1 <= len(headers) <= 4
            or not all(isinstance(h, str) and h.strip() for h in headers)
            or any(re.search(r"\b(?:answers?|solutions?)\b", h, re.I) for h in headers)
            or not isinstance(rows, list) or not 1 <= len(rows) <= 6):
        return None
    result = [headers]
    for row in rows:
        if isinstance(row, dict):
            row = [row.get(h, "") for h in (["x", "y"] if pair else headers)]
        if not isinstance(row, list) or len(row) != len(headers) or not all(type(c) in (str, int, float) for c in row):
            return None
        result.append(list(map(str, row)))
    if any(len(c) > 36 or (c.strip() and not _public(c, roster)) for row in result for c in row):
        return None
    return result


# Each handler below is a local, deterministic SVG. No file_picture, URL, pasted SVG,
# Mermaid, remote art, generated drawings or unknown fallback. Omit captions and reveal flags.
_FIELDS = {
    "ten_frame": "value", "number_bond": "whole part1 part2", "array": "rows cols",
    "base_ten_blocks": "hundreds tens ones", "hundredths_grid": "shaded shaded_more fill",
    "fraction_bar": "numerator denominator", "fraction_circle": "numerator denominator",
    "letter_box": "letter case", "word_box": "word", "sight_word_box": "word",
    "equation_box": "top bottom operator", "punnett_square": "parents",
    "area_model": "row_parts col_parts products",
    "number_line": "min max denominator interval highlights show_labels end_labels_only",
    "clock": "time clock hour minute hands minute_labels answer_box",
    "rectangle_grid": ("name columns rows compare other_columns other_rows "
                       "count_rows edge_dots edge_bracket boundary_arrows unmarked"),
}
_RASTER = Lock()


def _picture(v, roster):
    from src.lms_agents.tools import visual_renderer, visual_images

    kind = v["type"]
    if kind in ("analog_clock", "clock_face"):
        kind = "clock"
    if kind not in _FIELDS or any(v.get(k) for k in ("bars", "circles", "clocks", "choices", "digital_times", "match_times")):
        return None
    safe = {"type": kind}
    for field in _FIELDS[kind].split():
        if field not in v:
            continue
        value = v[field]
        values = value if isinstance(value, list) else [value]
        if isinstance(value, list) and field not in ("highlights", "parents", "row_parts", "col_parts"):
            return None
        if len(values) > 20:
            return None
        for x in values:
            if type(x) is str and len(x) <= 32 and _public(x, roster):
                continue
            if type(x) not in (int, float, bool) or not math.isfinite(x) or abs(x) > 1_000_000:
                return None
        safe[field] = value
    alt = visual_images.drawing_description(safe)
    if not alt or len(alt) > 900:
        return None
    svg = visual_renderer.VISUAL_HANDLERS[kind](safe)
    if not svg.startswith("<svg") or len(svg) > 60000:
        return None
    # Use the renderer's explicit fallback colors for the standalone thumbnail.
    svg = re.sub(r"var\(--t-[\w-]+,\s*(#[0-9a-fA-F]{6})\)", r"\1", svg)
    import pymupdf
    with _RASTER, pymupdf.open(stream=svg.encode("utf-8"), filetype="svg") as document:
        page = document[0]
        scale = min(480 / page.rect.width, 240 / page.rect.height, 2)
        data = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
    if len(data) > 64_000:
        return None
    return {"png": base64.b64encode(data).decode("ascii"), "alt": alt}


def _sample(row, roster):
    prompt, visual = row["prompt"], row["visual"]
    if not _public(prompt, roster):
        return None
    sample = {"id": row["id"], "version": row["version"], "prompt": prompt.strip()}
    if row.get("teaching"):
        # The same two fields slide_html_builder projects. Never read or merge speaker notes.
        bullets = row.get("bullets")
        if (len(prompt) > 120 or not isinstance(bullets, list) or not 2 <= len(bullets) <= 4
                or not all(_public(line, roster) and len(line) <= 180 for line in bullets)):
            return None
        sample["bullets"] = [line.strip() for line in bullets]
    if visual is None:
        return sample
    if (not isinstance(visual, dict) or not isinstance(visual.get("type"), str) or visual.get("hide_labels")
            or visual.get("teacher_only")):
        return None
    if visual["type"] in ("data_table", "function_table", "input_output_table"):
        table = _table(visual, roster)
        return {**sample, "table": table} if table else None
    try:
        picture = _picture(visual, roster)
    except Exception:  # One malformed legacy image must not abort the other previews. Never log its contents.
        return None
    return {**sample, **picture} if picture else None
