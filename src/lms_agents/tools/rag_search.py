"""
RAG Search Tool — semantic search over knowledge_chunks using pgvector.

Used by Content Agent, QA Agent, and Video Script Agent to find relevant
curriculum materials before generating content.
"""
import logging
from contextlib import closing
from uuid import UUID

from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.bedrock_embedding import embed_text
from src.lms_agents.tools.db import get_connection

log = logging.getLogger(__name__)

# Open, shared sources any teacher's search may use.
SHARED_LANES = ("oer_textbook", "openstax", "libretexts", "loc")
SYSTEM_TEACHER = "00000000-0000-0000-0000-000000000000"


class ClassUnavailable(ValueError):
    """The requested class does not belong to the signed-in teacher."""


def require_class_owner(teacher_id, class_id, *, connection=None):
    """Check before incurring embedding costs, including in background tasks."""
    if class_id is None:
        return
    try:
        owner, course = str(UUID(str(teacher_id))), str(UUID(str(class_id)))
    except ValueError as exc:
        raise ClassUnavailable from exc
    from contextlib import nullcontext
    lease = nullcontext(connection) if connection is not None else closing(get_connection())
    with lease as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s", (owner, course))
        if not cur.fetchone():
            raise ClassUnavailable


def search_kb(
    query: str,
    teacher_id: str | None = None,
    class_id: str | None = None,
    subject: str | None = None,
    grade: str | None = None,
    standards_ids: list[str] | None = None,
    top_k: int = 5,
) -> list[dict]:
    """
    Semantic search over the knowledge base.

    1. Embeds the query via Bedrock Titan V2
    2. Searches knowledge_chunks using pgvector cosine similarity (<=>)
    3. Filters by teacher, subject, grade, standards if provided
    4. Returns ranked results with content, source, distance

    Returns empty list if embedding fails (Bedrock unavailable).
    """
    require_class_owner(teacher_id, class_id)
    query_embedding = embed_text(query)
    if query_embedding is None:
        log.warning("Query embedding failed — returning empty results")
        return []

    embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

    conditions = ["ks.processing_status = 'complete'"]
    params: list = []

    # A lane name alone never makes an upload public. prod_seed.py assigns
    # shared books to the zero UUID and never attaches them to a class.
    allowed = ["(ks.teacher_id = %s::uuid AND ks.class_id IS NULL AND ks.upload_lane IN %s)"]
    params.extend([SYSTEM_TEACHER, SHARED_LANES])
    if teacher_id and str(teacher_id) != SYSTEM_TEACHER:
        private = "ks.teacher_id = %s::uuid"
        params.append(teacher_id)
        if class_id:
            private += " AND (ks.class_id = %s::uuid OR (ks.class_id IS NULL AND ks.scope = 'teacher'))"
            params.append(class_id)
        allowed.append(f"({private})")
    conditions.append("(" + " OR ".join(allowed) + ")")
    if subject:
        conditions.append("ks.subject ILIKE %s")
        params.append(f"%{subject}%")
    if grade:
        conditions.append("ks.grade_level = %s")
        params.append(grade)
    if standards_ids:
        # Match chunks where any standards_tag overlaps with the query
        conditions.append("kc.standards_tags ?| %s")
        params.append(standards_ids)

    where = " AND ".join(conditions)

    # Build params in SQL order: SELECT embedding, WHERE filters, ORDER embedding, LIMIT
    all_params = [embedding_str] + params + [embedding_str, top_k]

    sql = f"""
        SELECT kc.chunk_id, kc.content, kc.section_heading, kc.page_number,
               kc.standards_tags, kc.chunk_number,
               ks.source_id, ks.name AS source_name, ks.file_type,
               ks.subject, ks.grade_level,
               kc.embedding <=> %s::vector AS distance
        FROM knowledge_chunks kc
        JOIN knowledge_sources ks ON kc.source_id = ks.source_id
        WHERE {where}
          AND kc.embedding IS NOT NULL
        ORDER BY kc.embedding <=> %s::vector ASC
        LIMIT %s
    """

    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Guard the vector scan. HNSW makes the nearest-neighbour lookup
        # O(log n), but a filter miss (wrong subject/grade/etc.) can force
        # the planner to fall back to a seq-scan over the full chunk table.
        # A 5s cap keeps a pathological request from starving the pool while
        # still leaving plenty of headroom for normal traffic (~50-200ms).
        cur.execute("SET LOCAL statement_timeout = '5s'")
        cur.execute(sql, all_params)
        results = [dict(r) for r in cur.fetchall()]
        cur.close()
    finally:
        conn.close()

    return results


def search_teacher_plans(query: str, teacher_id: str | None, class_id: str | None,
                         top_k: int = 3, max_distance: float = 0.62) -> list[dict]:
    """Passages from the teacher's own linked Drive files for this class (Phase 77).

    Only the class's 'google_drive' lane, closest first, and only passages near
    enough to the Topic, so an unrelated plan never steers a sheet. Names were
    hidden before the passages were stored. Empty when anything is missing.
    """
    if not query or not teacher_id or not class_id:
        return []
    try:
        require_class_owner(teacher_id, class_id)
    except ClassUnavailable:
        return []
    query_embedding = embed_text(query)
    if query_embedding is None:
        return []
    embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"
    conn = get_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SET LOCAL statement_timeout = '5s'")
        cur.execute(
            """SELECT kc.content, kc.section_heading, ks.name AS source_name,
                      kc.embedding <=> %s::vector AS distance
                 FROM knowledge_chunks kc JOIN knowledge_sources ks ON kc.source_id = ks.source_id
                WHERE ks.upload_lane = 'google_drive' AND ks.teacher_id = %s::uuid AND ks.class_id = %s::uuid
                  AND ks.processing_status = 'complete' AND kc.embedding IS NOT NULL
                ORDER BY kc.embedding <=> %s::vector ASC LIMIT %s""",
            (embedding_str, teacher_id, class_id, embedding_str, top_k),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
    except Exception as exc:  # grounding is a help, never a reason to fail a sheet
        log.warning(f"Teacher plan search failed: {exc}")
        return []
    finally:
        conn.close()
    return [row for row in rows if row["distance"] is not None and row["distance"] <= max_distance]


def search_kb_simple(query: str, top_k: int = 5) -> list[dict]:
    """
    Simplified search — no filters, just query text and top_k.
    Useful for quick testing and the chat sidebar.
    """
    return search_kb(query=query, top_k=top_k)
