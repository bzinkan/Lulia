"""Knowledge Base routes — search and list sources."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from src.lms_agents.tools.db import get_connection as _pool_get_connection
from psycopg2.extras import RealDictCursor

from src.lms_agents.tools.rag_search import ClassUnavailable, require_class_owner, search_kb
from src.lms_agents.tools.auth import require_teacher

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


def get_db():
    # Borrowed from the shared pool (tools/db.py). `conn.close()` below
    # releases the connection back rather than tearing the socket down.
    conn = _pool_get_connection()
    try:
        yield conn
    finally:
        conn.close()


@router.get("/search")
def search_knowledge_base(
    query: str = Query(..., min_length=1, max_length=4000, description="Search query text"),
    class_id: Optional[str] = Query(None),
    subject: Optional[str] = Query(None),
    grade: Optional[str] = Query(None),
    top_k: int = Query(5, ge=1, le=20),
    teacher_id: str = Depends(require_teacher),
):
    """
    Semantic search over the Knowledge Base using pgvector.
    Embeds the query via Bedrock, returns ranked results by cosine similarity.
    When class_id is provided, scopes results to that class + teacher-wide content.
    """
    try:
        results = search_kb(query, teacher_id=teacher_id, class_id=class_id,
                            subject=subject, grade=grade, top_k=top_k)
    except ClassUnavailable:
        raise HTTPException(404, "Class not found") from None
    return {"query": query, "results": results, "count": len(results)}


@router.get("/sources")
def list_sources(
    class_id: Optional[str] = Query(None),
    teacher_id: str = Depends(require_teacher),
    conn=Depends(get_db),
):
    """List all knowledge sources with processing status. Optionally filter by class_id."""
    try:
        require_class_owner(teacher_id, class_id, connection=conn)
    except ClassUnavailable:
        raise HTTPException(404, "Class not found") from None
    cur = conn.cursor(cursor_factory=RealDictCursor)
    conditions = ["teacher_id = %s::uuid"]
    params = [teacher_id]
    if class_id:
        conditions.append("class_id = %s::uuid")
        params.append(class_id)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cur.execute(
        f"""SELECT source_id, name, file_type, subject, grade_level, unit,
                   upload_lane, chunk_count, processing_status, uploaded_at,
                   class_id, scope
            FROM knowledge_sources
            {where}
            ORDER BY uploaded_at DESC""",
        params,
    )
    rows = cur.fetchall()
    cur.close()
    return {"sources": [dict(r) for r in rows]}
