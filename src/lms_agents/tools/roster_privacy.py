"""Student names never reach a model (decision 10).

Everything Lulia sends to a model passes through a ``Roster``: a name, or part of one,
becomes a token such as ``STUDENT_2_7`` (class 2, number 7), and the token becomes the
name again in the reply the teacher reads. A name shared by two students becomes both
tokens, so the model can ask which one. Nothing here touches the network.
"""
from __future__ import annotations

import re
from typing import Any, Optional

TOKEN_RE = re.compile(r"\bSTUDENT_(\d+)_(\d+)\b")

# First names that are also everyday words. These match only when capitalized, so
# "will the class" stays a sentence while "Will" is still hidden.
_EVERYDAY = {
    "april", "art", "august", "autumn", "bill", "brook", "chase", "dawn", "drew", "faith", "frank", "grace",
    "grant", "guy", "hope", "hunter", "iris", "ivy", "jack", "jay", "joy", "june", "lily", "mark", "mason",
    "max", "may", "miles", "pat", "penny", "reed", "rich", "river", "rob", "rose", "ruby", "sage", "skip",
    "sky", "summer", "sue", "tanner", "taylor", "violet", "wade", "ward", "will", "win", "winter", "young",
}


def _pattern(names: list[str], flags: int = 0) -> Optional[re.Pattern]:
    if not names:
        return None
    alternatives = [r"\s+".join(re.escape(word) for word in name.split()) for name in
                    sorted(set(names), key=lambda n: (-len(n), n))]
    return re.compile(r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)", flags)


class Roster:
    """``rows`` carry class_id, class_name, class_number, display_name, student_id."""

    def __init__(self, rows: list[dict]):
        self.class_refs: dict[str, int] = {}
        self.students: dict[str, dict] = {}
        self.by_student_id: dict[str, str] = {}
        self._tokens_for: dict[str, set[str]] = {}
        loose: list[str] = []
        exact: list[str] = []
        for index, row in enumerate(rows):
            class_id = str(row["class_id"])
            ref = self.class_refs.setdefault(class_id, len(self.class_refs) + 1)
            number = row.get("class_number")
            slot = int(number) if number is not None else 900 + index       # a past student with no number
            token = f"STUDENT_{ref}_{slot}"
            name = " ".join(str(row.get("display_name") or "").split())
            self.students[token] = {"name": name or None, "number": number, "class_id": class_id,
                                    "class_name": row.get("class_name"),
                                    "student_id": str(row["student_id"]) if row.get("student_id") else None}
            if row.get("student_id"):
                self.by_student_id[str(row["student_id"])] = token
            if not name:
                continue
            self._tokens_for.setdefault(name.casefold(), set()).add(token)
            if re.search(r"[\s\-]", name):      # a one-word name is handled as a part just below
                loose.append(name)
            for part in re.split(r"[\s\-]+", name):
                part = part.strip(".,'’")
                if len(part) < 2:
                    continue
                self._tokens_for.setdefault(part.casefold(), set()).add(token)
                if part.casefold() in _EVERYDAY:
                    exact.append(part[0].upper() + part[1:])
                else:
                    loose.append(part)
        self._loose = _pattern(loose, re.IGNORECASE)
        self._exact = _pattern(exact)

    def _swap(self, match: re.Match) -> str:
        key = " ".join(match.group(0).split()).casefold()
        tokens = self._tokens_for.get(key)
        return " or ".join(sorted(tokens)) if tokens else "a student"

    def hide(self, text: Any) -> Any:
        """The text with every student name replaced by its token."""
        if not isinstance(text, str) or not text:
            return text
        out = self._loose.sub(self._swap, text) if self._loose else text
        return self._exact.sub(self._swap, out) if self._exact else out

    def hide_all(self, value: Any) -> Any:
        """Hide names in every string value of a JSON-like object (keys are ours)."""
        if isinstance(value, str):
            return self.hide(value)
        if isinstance(value, list):
            return [self.hide_all(v) for v in value]
        if isinstance(value, dict):
            return {k: self.hide_all(v) for k, v in value.items()}
        return value

    def _shown(self, match: re.Match) -> str:
        student = self.students.get(match.group(0))
        if not student:
            return "a student"
        if student["name"]:
            return student["name"]
        if student["number"] is None:
            return "a student"
        where = f" in {student['class_name']}" if len(self.class_refs) > 1 else ""
        return f"#{student['number']}{where}"

    def restore(self, text: Any) -> Any:
        """The model's reply with tokens turned back into what the teacher calls them."""
        if not isinstance(text, str):
            return text
        return TOKEN_RE.sub(self._shown, text)


def load_roster(cur, teacher_id: str) -> Roster:
    """Every student this teacher has, past ones too: an old name must stay hidden."""
    cur.execute(
        """SELECT st.student_id::text AS student_id, st.class_id::text AS class_id, c.name AS class_name,
                  st.class_number, st.display_name
           FROM students st JOIN classes c ON c.class_id = st.class_id
           WHERE c.teacher_id = %s::uuid
           ORDER BY c.name, c.class_id, st.class_number NULLS LAST""",
        (str(teacher_id),),
    )
    columns = [c.name for c in cur.description]
    rows = [row if isinstance(row, dict) else dict(zip(columns, row)) for row in cur.fetchall()]
    return Roster([dict(r) for r in rows])
