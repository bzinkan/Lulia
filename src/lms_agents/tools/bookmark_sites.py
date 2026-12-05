"""Which of the 🟧 Lulia bookmark's sites a teacher uses (Phase 142).

The bookmark reads IXL's Score Grid, reads HMH Ed's lessons and student book pages, and fills OptionC's grades page.
Most teachers use none of the three, so Settings names only the ones this teacher has shown Lulia they use, and keeps
the card out of the way for everyone else. Nothing is asked: each answer comes from what the teacher already did.

- IXL: IXL is on their practice sites (Next Week), they imported IXL scores, or a class has an IXL grading rule.
- HMH: HMH Ed is on their practice sites, or a class holds lessons or student book pages read from HMH.
- OptionC: a class sends grades to OptionC or has imported OptionC grades.

No model call, and nothing about a student.
"""
from __future__ import annotations

SITES = ("ixl", "hmh", "optionc")

_QUERY = """
SELECT
  EXISTS (SELECT 1 FROM teachers WHERE teacher_id = %(t)s::uuid AND practice_sites @> '[{"id": "ixl"}]'::jsonb)
  OR EXISTS (SELECT 1 FROM gradebook_columns WHERE teacher_id = %(t)s::uuid AND source->>'provider' = 'ixl')
  OR EXISTS (SELECT 1 FROM gradebook_settings WHERE teacher_id = %(t)s::uuid AND ixl_rule IS NOT NULL) AS ixl,
  EXISTS (SELECT 1 FROM teachers WHERE teacher_id = %(t)s::uuid AND practice_sites @> '[{"id": "hmhed"}]'::jsonb)
  OR EXISTS (SELECT 1 FROM class_textbook_lessons WHERE teacher_id = %(t)s::uuid AND publisher = 'hmh')
  OR EXISTS (SELECT 1 FROM class_textbook_pages WHERE teacher_id = %(t)s::uuid) AS hmh,
  EXISTS (SELECT 1 FROM school_gradebook_classes WHERE teacher_id = %(t)s::uuid AND system = 'optionc')
  OR EXISTS (SELECT 1 FROM gradebook_columns WHERE teacher_id = %(t)s::uuid
             AND source->>'provider' = 'file' AND source->>'site' = 'OptionC') AS optionc
"""


def sites_used(cur, teacher_id: str) -> dict[str, bool]:
    """{"ixl": bool, "hmh": bool, "optionc": bool} for this teacher."""
    cur.execute(_QUERY, {"t": teacher_id})
    row = cur.fetchone()
    if not row:
        return {site: False for site in SITES}
    values = row if isinstance(row, dict) else dict(zip(SITES, row))
    return {site: bool(values.get(site)) for site in SITES}
