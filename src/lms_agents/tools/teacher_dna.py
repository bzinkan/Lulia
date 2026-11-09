"""Teacher Curriculum DNA.

Builds the class-level "What Lulia learned" summary from systems that already
exist: uploads, reference metadata, teacher style analysis, curriculum calendar,
and class intelligence. This module does not re-ingest files or call an LLM.
"""
from __future__ import annotations

import logging
from typing import Any

from psycopg2.extras import Json, RealDictCursor

from src.lms_agents.tools.class_intelligence import (
    get_current_curriculum_context,
    get_standards_coverage,
)
from src.lms_agents.tools.db import get_connection
from src.lms_agents.tools.teacher_style_analyzer import get_teacher_style_profile

log = logging.getLogger(__name__)


def _json(value: Any, fallback):
    return value if value is not None else fallback


def _fetch_class(class_id: str, teacher_id: str) -> dict | None:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT c.class_id, c.teacher_id, c.name, c.subject, c.grade_level,
                      c.school_year, c.period, t.state_code
               FROM classes c
               JOIN teachers t ON t.teacher_id = c.teacher_id
               WHERE c.class_id = %s::uuid AND c.teacher_id = %s::uuid""",
            (class_id, teacher_id),
        )
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None
    finally:
        conn.close()


def _fetch_sources(class_id: str, teacher_id: str) -> list[dict]:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT ks.source_id, ks.name, ks.file_type, ks.subject, ks.grade_level,
                      ks.unit, ks.standards_covered, ks.upload_lane,
                      ks.chunk_count, ks.processing_status, ks.uploaded_at,
                      kc.reference_metadata
               FROM knowledge_sources ks
               LEFT JOIN LATERAL (
                   SELECT reference_metadata
                   FROM knowledge_chunks
                   WHERE source_id = ks.source_id
                     AND reference_metadata IS NOT NULL
                   ORDER BY chunk_number ASC
                   LIMIT 1
               ) kc ON true
               WHERE ks.teacher_id = %s::uuid
                 AND ks.upload_lane IN ('materials', 'curriculum', 'teacher_archive', 'teacher_reference')
                 AND (
                     ks.class_id = %s::uuid
                     OR ks.scope = 'teacher'
                     OR ks.class_id IS NULL
                 )
               ORDER BY ks.uploaded_at DESC
               LIMIT 50""",
            (teacher_id, class_id),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def _summarize_sources(sources: list[dict]) -> dict:
    artifact_counts: dict[str, int] = {}
    scaffolds: dict[str, int] = {}
    structures: dict[str, int] = {}
    visual_density: dict[str, int] = {}
    question_counts: list[int] = []
    shapes: list[str] = []
    standards: set[str] = set()

    for source in sources:
        meta = source.get("reference_metadata") or {}
        artifact = meta.get("artifact_type")
        if artifact:
            artifact_counts[artifact] = artifact_counts.get(artifact, 0) + 1
        density = meta.get("visual_density")
        if density:
            visual_density[density] = visual_density.get(density, 0) + 1
        for feat in meta.get("scaffolding_features") or []:
            scaffolds[feat] = scaffolds.get(feat, 0) + 1
        for feat in meta.get("structural_features") or []:
            structures[feat] = structures.get(feat, 0) + 1
        q_count = meta.get("question_count_estimate")
        if isinstance(q_count, (int, float)):
            question_counts.append(int(q_count))
        shape = meta.get("content_shape_description")
        if shape:
            shapes.append(shape)
        for code in source.get("standards_covered") or []:
            if isinstance(code, str):
                standards.add(code)

    def top_keys(counts: dict[str, int], limit: int = 6) -> list[str]:
        return [k for k, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:limit]]

    return {
        "sources_total": len(sources),
        "curriculum_sources": sum(1 for s in sources if s.get("upload_lane") == "curriculum"),
        "material_sources": sum(1 for s in sources if s.get("upload_lane") in ("materials", "teacher_archive", "teacher_reference")),
        "primary_artifact_type": top_keys(artifact_counts, 1)[0] if artifact_counts else None,
        "artifact_type_distribution": artifact_counts,
        "preferred_scaffolds": top_keys(scaffolds),
        "preferred_structures": top_keys(structures),
        "visual_density": top_keys(visual_density, 1)[0] if visual_density else None,
        "question_count_avg": round(sum(question_counts) / len(question_counts), 1) if question_counts else None,
        "recent_shape_patterns": shapes[:4],
        "standards_detected": sorted(standards)[:25],
        "latest_sources": [
            {
                "source_id": str(s.get("source_id")),
                "name": s.get("name"),
                "lane": s.get("upload_lane"),
                "status": s.get("processing_status"),
                "chunks": s.get("chunk_count") or 0,
            }
            for s in sources[:8]
        ],
    }


def analyze_class_dna(class_id: str, teacher_id: str) -> dict:
    """Build and persist the class DNA summary."""
    cls = _fetch_class(class_id, teacher_id)
    if not cls:
        raise ValueError("Class not found")

    sources = _fetch_sources(class_id, teacher_id)
    source_summary = _summarize_sources(sources)
    teacher_style = get_teacher_style_profile(teacher_id) or {"has_profile": False}

    try:
        curriculum = get_current_curriculum_context(class_id) or {}
    except Exception as e:
        log.warning("[DNA] curriculum context failed: %s", e)
        curriculum = {}

    try:
        coverage = get_standards_coverage(class_id) or {}
    except Exception as e:
        log.warning("[DNA] standards coverage failed: %s", e)
        coverage = {}

    style_json = {
        "teacher_style": teacher_style,
        "source_patterns": source_summary,
        "preferred_formats": [
            x for x in [
                source_summary.get("primary_artifact_type"),
                teacher_style.get("primary_artifact_type") if isinstance(teacher_style, dict) else None,
            ] if x
        ],
    }
    pacing_json = {
        "has_curriculum": bool(curriculum),
        "current_unit": curriculum.get("current_unit") or cls.get("name"),
        "current_topic": curriculum.get("current_topic") or "",
        "year_progress_pct": curriculum.get("year_progress_pct") or coverage.get("year_progress_pct") or 0,
        "position_source": curriculum.get("position_source") or "not_set",
    }
    standards_json = {
        "state_code": cls.get("state_code"),
        "covered_count": coverage.get("total_covered") or 0,
        "total_standards": coverage.get("total_standards") or 0,
        "detected_from_uploads": source_summary.get("standards_detected") or [],
        "current_unit_standards": curriculum.get("standards_to_teach") or [],
    }

    summary_json = {
        "product_name": "Lulia Lesson Lab",
        "class_name": cls.get("name"),
        "grade_level": cls.get("grade_level"),
        "subject": cls.get("subject"),
        "state_code": cls.get("state_code"),
        "headline": _headline(cls, source_summary, pacing_json),
        "what_lulia_learned": [
            f"Class: Grade {cls.get('grade_level')} {cls.get('subject')}",
            _unit_line(pacing_json),
            _format_line(style_json),
            _scaffold_line(source_summary),
            _standards_line(standards_json),
        ],
        "next_best_action": _next_best_action(source_summary, pacing_json),
    }

    payload = {
        "teacher_id": teacher_id,
        "class_id": class_id,
        "sources_analyzed": source_summary["sources_total"],
        "style_json": style_json,
        "pacing_json": pacing_json,
        "standards_json": standards_json,
        "summary_json": summary_json,
        "status": "ready" if source_summary["sources_total"] else "needs_sources",
    }
    return upsert_class_dna(payload)


def _headline(cls: dict, source_summary: dict, pacing_json: dict) -> str:
    if source_summary.get("sources_total"):
        return (
            f"Lulia knows this Grade {cls.get('grade_level')} {cls.get('subject')} class "
            f"from {source_summary['sources_total']} uploaded source"
            f"{'' if source_summary['sources_total'] == 1 else 's'}."
        )
    if pacing_json.get("has_curriculum"):
        return "Lulia has your curriculum position and is ready for more sample materials."
    return "Upload a pacing guide and a few examples so Lulia can learn this class."


def _unit_line(pacing_json: dict) -> str:
    unit = pacing_json.get("current_unit") or "not set yet"
    topic = pacing_json.get("current_topic")
    return f"Current curriculum position: {unit}{f' - {topic}' if topic else ''}"


def _format_line(style_json: dict) -> str:
    formats = style_json.get("preferred_formats") or []
    if formats:
        return f"Preferred material shape: {formats[0]}"
    return "Preferred material shape: still learning from uploads"


def _scaffold_line(source_summary: dict) -> str:
    scaffolds = source_summary.get("preferred_scaffolds") or []
    if scaffolds:
        return f"Common scaffolds: {', '.join(scaffolds[:4])}"
    return "Common scaffolds: still learning"


def _standards_line(standards_json: dict) -> str:
    codes = standards_json.get("current_unit_standards") or standards_json.get("detected_from_uploads") or []
    if codes:
        return f"Standards in view: {', '.join(str(c) for c in codes[:5])}"
    state = standards_json.get("state_code")
    return f"Standards in view: {state} defaults" if state else "Standards in view: not set yet"


def _next_best_action(source_summary: dict, pacing_json: dict) -> str:
    if not pacing_json.get("has_curriculum"):
        return "Upload or generate a pacing guide."
    if source_summary.get("material_sources", 0) < 3:
        return "Upload 3-10 worksheets, quizzes, or lesson plans so Lulia can match your style."
    return "Build next week's lesson pack."


def upsert_class_dna(payload: dict) -> dict:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """INSERT INTO teacher_dna_summaries
               (teacher_id, class_id, sources_analyzed, style_json, pacing_json,
                standards_json, summary_json, status, updated_at)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, NOW())
               ON CONFLICT (class_id) DO UPDATE SET
                 sources_analyzed = EXCLUDED.sources_analyzed,
                 style_json = EXCLUDED.style_json,
                 pacing_json = EXCLUDED.pacing_json,
                 standards_json = EXCLUDED.standards_json,
                 summary_json = EXCLUDED.summary_json,
                 status = EXCLUDED.status,
                 updated_at = NOW()
               RETURNING *""",
            (
                payload["teacher_id"], payload["class_id"], payload["sources_analyzed"],
                Json(payload["style_json"]), Json(payload["pacing_json"]),
                Json(payload["standards_json"]), Json(payload["summary_json"]),
                payload["status"],
            ),
        )
        row = dict(cur.fetchone())
        conn.commit()
        cur.close()
        return row
    finally:
        conn.close()


def get_class_dna(class_id: str, teacher_id: str) -> dict | None:
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """SELECT * FROM teacher_dna_summaries
               WHERE class_id = %s::uuid AND teacher_id = %s::uuid""",
            (class_id, teacher_id),
        )
        row = cur.fetchone()
        cur.close()
        return dict(row) if row else None
    finally:
        conn.close()


def update_class_dna(class_id: str, teacher_id: str, edits: dict) -> dict:
    existing = get_class_dna(class_id, teacher_id)
    if not existing:
        existing = analyze_class_dna(class_id, teacher_id)

    summary = dict(_json(existing.get("summary_json"), {}))
    teacher_edits = dict(_json(existing.get("teacher_edits_json"), {}))
    teacher_edits.update(edits or {})
    summary.update({k: v for k, v in (edits or {}).items() if k in {
        "headline", "what_lulia_learned", "next_best_action"
    }})

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """UPDATE teacher_dna_summaries
               SET summary_json = %s, teacher_edits_json = %s,
                   status = 'confirmed', updated_at = NOW()
               WHERE class_id = %s::uuid AND teacher_id = %s::uuid
               RETURNING *""",
            (Json(summary), Json(teacher_edits), class_id, teacher_id),
        )
        row = dict(cur.fetchone())
        conn.commit()
        cur.close()
        return row
    finally:
        conn.close()
