"""Only class-level facts explicitly saved from a local report may appear in Today."""
from datetime import date
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from psycopg2.extras import Json
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.lms_agents.tools.google_integration_sync import transaction


class BrowserFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["ixl", "quill"]
    method: Literal["csv", "teacher"]
    # Only instructional names from the local report review catalog cross the API.
    skill: Literal["Fraction operations", "Comparing fractions", "Unit rates", "Ratios", "Place value",
                   "Linear functions", "Coordinate plane", "Multiplication", "Division", "Sentence combining",
                   "Verb tense", "Subject–verb agreement", "Sentence fragments", "Run-on sentences",
                   "Capitalization", "Punctuation", "Transitions", "Text evidence", "Rock cycle", "Water cycle",
                   "Ecosystems", "Photosynthesis"]
    numerator: int = Field(strict=True, ge=0, le=999)
    denominator: int = Field(strict=True, ge=5, le=999)
    target: float = Field(strict=True, ge=0, le=100, allow_inf_nan=False)
    dateFrom: date
    dateTo: date

    @model_validator(mode="after")
    def check_range(self):
        if self.numerator > self.denominator or self.dateFrom > self.dateTo:
            raise ValueError("Check the recorded counts and date range.")
        return self


def describe_fact(fact: BrowserFact) -> str:
    source = "IXL" if fact.source == "ixl" else "Quill"
    method = "export" if fact.method == "csv" else "teacher-entered totals"
    return (f"{source} {method} · {fact.dateFrom} to {fact.dateTo}. "
            f"{fact.numerator} of {fact.denominator} learners with a recorded score "
            f"were below the target of {fact.target:g} on {fact.skill}.")


def fact_key(class_id, fact):
    fingerprint = sha256(fact.model_dump_json().encode()).hexdigest()
    return f"browser-coaching:{class_id}:{fingerprint}"


def save_fact(teacher_id, class_id, fact: BrowserFact):
    item_id = str(uuid4())
    key = fact_key(class_id, fact)
    action = {"type": "link", "label": "Open in Lulia",
              "href": f"/dashboard?browser=1&class={class_id}&coaching={item_id}"}
    with transaction() as cur:
        cur.execute("SELECT name FROM classes WHERE class_id=%s AND teacher_id=%s AND archived_at IS NULL FOR SHARE",
                    (class_id, teacher_id))
        classroom = cur.fetchone()
        if not classroom:
            raise LookupError("Class unavailable.")
        cur.execute(
            """INSERT INTO lulia_items
               (item_id,teacher_id,class_id,kind,repeat_key,title,body,action,facts,rank)
               VALUES (%s,%s,%s,'browser_coaching',%s,%s,%s,%s,%s,45)
               ON CONFLICT (teacher_id,repeat_key) DO NOTHING""",
            (item_id, teacher_id, class_id, key, f"{classroom['name']} · {fact.skill}", describe_fact(fact),
             Json(action), Json(fact.model_dump(mode="json"))),
        )
        cur.execute("SELECT item_id::text,status,body FROM lulia_items WHERE teacher_id=%s AND repeat_key=%s",
                    (teacher_id, key))
        return dict(cur.fetchone())


def get_fact(teacher_id, class_id, item_id):
    with transaction() as cur:
        cur.execute("""SELECT i.item_id::text,i.status,i.body,i.facts AS fact FROM lulia_items i
                       JOIN classes c ON c.class_id=i.class_id AND c.teacher_id=i.teacher_id
                       WHERE i.item_id=%s AND i.class_id=%s AND i.teacher_id=%s AND i.kind='browser_coaching'
                         AND c.archived_at IS NULL""", (item_id, class_id, teacher_id))
        row = cur.fetchone()
        if not row:
            raise LookupError("Saved recommendation unavailable.")
        return dict(row)


def list_quill_reports(teacher_id, class_id=None):
    """Index previously confirmed class totals without exposing a raw source export."""
    with transaction() as cur:
        if class_id:
            cur.execute("SELECT 1 FROM classes WHERE teacher_id=%s AND class_id=%s AND archived_at IS NULL",
                        (teacher_id, class_id))
            if not cur.fetchone():
                raise LookupError("Class unavailable.")
        sql = """SELECT i.item_id::text AS id, i.class_id::text, c.name AS class_name, i.facts AS fact
                 FROM lulia_items i
                 JOIN classes c ON c.class_id=i.class_id AND c.teacher_id=i.teacher_id
                 WHERE i.teacher_id=%s AND c.archived_at IS NULL AND i.kind='browser_coaching'
                   AND i.facts->>'source'='quill'"""
        params = [teacher_id]
        if class_id:
            sql += " AND i.class_id=%s"
            params.append(class_id)
        cur.execute(sql + " ORDER BY i.created_at DESC, i.item_id", params)
        return cur.fetchall()
