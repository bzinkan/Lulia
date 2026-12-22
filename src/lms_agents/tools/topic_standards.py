"""Which standards a topic typed on Create carries (Phase 130).

Brian typed "Animal Body Systems 6.LS.4" and the sheet came back under 68.NS.2. Two things did it. The code was read as
a word of the topic (in brackets it matched nothing), and the search ran over every imported row: the "Nature of
Science" practices that Curriculum leaves out, the alternate-assessment ladders, headings and copies.

- A code the teacher types is the match, whatever grade or subject it belongs to. Nothing is searched for.
- Otherwise the topic is matched to the state's own clean list (`custom_units.grade_catalog`: this grade and the grades
  beside it, one row a real standard, read with its lettered parts) and the teacher's own uploads: the words first,
  with no model, then one call that only picks from the list and may answer that nothing fits. "Nothing fits" is an
  answer: the material carries no code and the reply says so.
- A state whose list Lulia does not have is left to `standards_match.match_topic`.
- A teacher may want none ("no standards", "just for fun", or the choice on the page): nothing is looked up.
"""
from __future__ import annotations

from src.lms_agents.tools.model_roles import model_for
import logging
import os
import re
from typing import Any, Optional

from src.lms_agents.tools.claude_client import get_client, llm_api_key, response_text
from src.lms_agents.tools.llm_usage import usage_context
from src.lms_agents.tools.standards_match import (
    CODE_KEY_SQL, STATE_NAMES, code_key, fitting_rows, grade_phrase, match_stems, resolve_standard_rows, standards_subject,
)

log = logging.getLogger(__name__)

MOST = 4                     # codes a material takes
MAX_TEXT = 420               # of one standard's wording, with its lettered parts
# A code: at least two dots or dashes between short groups, with a letter and a digit in it (6.LS.4, 4.NF.A.2a,
# CCSS.Math.Content.4.NF.A.2, RL.5.1, MS-LS1-3, OH.Math.6.NS.1, SC.5.E.7.1).
_CODE = re.compile(r"(?<![\w.-])[A-Za-z0-9]{1,12}(?:[.\-][A-Za-z0-9]{1,12}){2,6}(?![\w-])")
_NGSS = re.compile(r"^(?:K|\d{1,2}|MS|HS)-[A-Z]{2,4}\d-\d+$", re.I)
_LINK_WORDS = re.compile(r"\bopen in (?:hmh|ixl|quill|google \w+|classroom|drive)\b", re.I)     # copied with a lesson's link
_NONE = re.compile(
    r"(?:\b(?:with|using|and|but|please)\s+)?\b(?:no|without|skip(?:ping)?|ignor(?:e|ing)|forget|not\s+(?:tied|linked|aligned|connected)\s+to|"
    r"do(?:es)?\s*n[o'’]?t\s+(?:use|need|have|include|worry\s+about|match|follow)(?:\s+to\s+(?:match|follow|use))?)\s+"
    r"(?:any\s+|the\s+|a\s+|my\s+|our\s+)?(?:state\s+)?(?:standards?|curriculum)(?:\s+(?:or|and)\s+(?:the\s+)?(?:standards?|curriculum))?\b"
    r"|\b(?:just|only|purely)\s+for\s+fun\b", re.I)
_CLUSTER = re.compile(r"^([A-Z0-9]+\.[A-Z]+)\.[A-Z]\.(\d)")
# Common Core's cluster letter left out, as Ohio and other states write it (4.NF.A.2 and 4.NF.2 are one standard).
_SHORT_KEY_SQL = f"regexp_replace({CODE_KEY_SQL}, '^([A-Z0-9]+\\.[A-Z]+)\\.[A-Z]\\.([0-9])', '\\1.\\2')"
_MEMO: dict[tuple, tuple[str, ...]] = {}
_MEMO_MAX = 512


def without_links(text: str) -> str:
    """The message without the link words copied along with a lesson ("Open in HMH")."""
    return re.sub(r"\s+", " ", _LINK_WORDS.sub(" ", text or "")).strip()


def wants_none(text: str) -> bool:
    """The teacher says this is not about standards ("no standards", "not tied to the curriculum", "just for fun")."""
    return bool(_NONE.search(text or ""))


def without_none(text: str) -> str:
    """The message without those words, and without the joining words left hanging round them."""
    t = re.sub(r"\s+", " ", _NONE.sub(" ", text or "")).strip(" ,.;:!-")
    for _ in range(3):
        t = re.sub(r"(?:^|[\s,]+)(?:please|that|which|and|but|with|thanks)[\s,.!]*$", "", t, flags=re.I).strip(" ,.;:!-")
        t = re.sub(r"^(?:please|and|but|also|ok(?:ay)?|now)\b[\s,]*", "", t, flags=re.I).strip(" ,.;:!-")
    return "" if re.fullmatch(r"(?:(?:for|on|with|this|it|that|these|them|one|here|time)\s*)+", t, re.I) else t


def typed_codes(text: str) -> list[str]:
    """The words of a message that are written like a standard's code, as typed, in order."""
    out: list[str] = []
    for m in _CODE.finditer(text or ""):
        word = m.group(0)
        if re.search(r"[A-Za-z]", word) and re.search(r"\d", word) and ("." in word or _NGSS.match(word)):
            if word.upper() not in (w.upper() for w in out):
                out.append(word)
    return out[:MOST * 2]


def topic_without(text: str, codes: list[str]) -> str:
    """The topic with its codes, and the brackets left round them, taken out."""
    t = text or ""
    for code in codes:
        t = re.sub(r"(?<![\w.-])" + re.escape(code) + r"(?![\w-])", " ", t, flags=re.I)
    t = re.sub(r"[(\[{]\s*[,;:\s]*[)\]}]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" ,.;:-()")


def _keys(code: str, state: Optional[str], subject: Optional[str]) -> list[str]:
    """The ways a framework may spell a code the teacher typed."""
    word = re.sub(r"\s+", "", code)
    for name in {standards_subject(subject) or "", (subject or "").replace(" ", "")}:
        prefix = f"{state}.{name.replace(' ', '')}." if state and name else ""
        if prefix and word.casefold().startswith(prefix.casefold()):
            word = word[len(prefix):]       # OH.Math.6.NS.1 is 6.NS.1 in the list
    key = code_key(word)
    keys = [key]
    for k in (re.sub(r"(\d)\.([A-Z])$", r"\1\2", key), re.sub(r"(\d)([A-Z])$", r"\1.\2", key), _CLUSTER.sub(r"\1.\2", key)):
        if k not in keys:
            keys.append(k)
    return keys


def find_typed(cur: Any, codes: list[str], *, state_code: Optional[str], subject: Optional[str],
               grade: Optional[str], teacher_id: Optional[str]) -> dict[str, dict]:
    """{code as typed: its row} for the codes the teacher's state, the national lists or the teacher's own uploads have."""
    if not codes:
        return {}
    from src.lms_agents.tools.standards_switch import CURRENT_SQL, visible_sql
    by_code = {c: _keys(c, state_code, subject) for c in codes}
    every = sorted({k for keys in by_code.values() for k in keys})
    cur.execute(
        f"""SELECT {CODE_KEY_SQL} AS code_key, {_SHORT_KEY_SQL} AS short_key, s.standard_id, s.code, s.description,
                   s.grade_level, s.subject, f.tier, f.state_code
              FROM standards s JOIN standards_frameworks f ON f.framework_id = s.framework_id
             WHERE {CURRENT_SQL} AND {visible_sql(grade)}
               AND (((f.tier = 'state' AND f.state_code = %s OR f.tier = 'national') AND f.uploaded_by IS NULL)
                    OR (f.tier = 'custom' AND f.uploaded_by = %s::uuid))
               AND ({CODE_KEY_SQL} = ANY(%s) OR {_SHORT_KEY_SQL} = ANY(%s))
             ORDER BY s.standard_id""",
        (state_code, teacher_id, every, every),
    )
    rows = [dict(r) for r in cur.fetchall()]
    wanted_subject = standards_subject(subject)
    resolved = resolve_standard_rows(cur, [r["code"] for r in rows], teacher_id=teacher_id,
                                     state_code=state_code, grade=grade, subject=subject, allow_other_grade=True)
    from src.lms_agents.tools.curriculum_units import grade_fits
    tiers = {"custom": 0, "state": 1, "national": 2}
    found: dict[str, dict] = {}
    for code, keys in by_code.items():
        def rank(row: dict) -> tuple:
            k, short = row["code_key"], row["short_key"]
            near = keys.index(k) if k in keys else len(keys) + keys.index(short)
            return (not grade_fits(row["grade_level"], grade), tiers.get(row["tier"], 3),
                    row["subject"] != wanted_subject, near)
        # Choose the applicable tier before filtering conflicts. Otherwise an
        # unresolved exact state code can disappear in favor of a national alias.
        mine = [r for r in rows if (r["code_key"] in keys or r["short_key"] in keys)
                and (not wanted_subject or r["subject"] == wanted_subject
                     or (r["tier"] == "custom" and not r["subject"]))]
        if mine:
            best = min(map(rank, mine))
            if any(rank(r) == best and r["code"].strip().casefold() == code.strip().casefold()
                   and r["code"] not in resolved for r in mine):
                continue
            choices = [r for r in mine if rank(r) == best and r["code"] in resolved
                       and str(resolved[r["code"]]["standard_id"]) == str(r["standard_id"])]
            if len(choices) == 1:
                selected = choices[0]
                found[code] = {**selected, "description": resolved[selected["code"]]["description"]}
    return found


def catalog(*, state_code: Optional[str], subject: Optional[str], grade: Optional[str],
            teacher_id: Optional[str]) -> list[dict]:
    """The closed list a topic is matched to: the teacher's own uploads, then the state's, each with its lettered parts.
    Teacher uploads remain available when the public list has no usable matches."""
    from psycopg2.extras import RealDictCursor

    from src.lms_agents.tools.curriculum_units import _fetch_rows, is_real_code
    from src.lms_agents.tools.custom_units import grade_catalog
    from src.lms_agents.tools.db import get_connection
    from src.lms_agents.tools.lesson_standards import _with_parts

    if not (subject and grade and (state_code or teacher_id)):
        return []
    found = grade_catalog(state_code, str(grade), subject) if state_code else None
    public = found["standards"] if found and not found["fallback"] else []
    if not public and not teacher_id:
        return []
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        uploads = _fetch_rows(cur, str(grade), subject, "f.tier = 'custom' AND f.uploaded_by = %s::uuid",
                              (teacher_id,)) if teacher_id else []
        from src.lms_agents.tools.standards_coverage import conflicting_codes
        entries = [r for r in uploads if is_real_code(r["code"])]
        seen = {code_key(r["code"]) for r in entries}
        blocked = set(conflicting_codes(entries, entries))
        own = {}
        for row in entries:
            key = code_key(row["code"])
            text = " ".join((row.get("description") or "").split())
            if key in blocked or not text or key in own:
                continue
            own[key] = {"code": row["code"], "tier": "custom", "description": text,
                        "standard_id": str(row["standard_id"]), "grade": row["grade_level"] or str(grade),
                        "domain": row.get("domain") or "", "other_grade": False}
        listed = list(own.values()) + [x for x in public if code_key(x["code"]) not in seen]
        return _with_parts(cur, {"state_code": state_code, "subject": subject, "standards": listed})["standards"]
    finally:
        cur.close()
        conn.close()


def _pick(topic: str, standards: list[dict], *, grade: str, subject: str, teacher_id: Optional[str],
          client=None) -> Optional[list[str]]:
    """One call: the codes of the list that teach the topic, [] when none does, None when the model could not answer."""
    from src.lms_agents.crews.assignment_crew import _extract_json

    if client is None and not llm_api_key("openai"):
        return None
    memo = (teacher_id, topic.casefold(), grade, subject, tuple((s["code"], s.get("standard_id")) for s in standards))
    if memo in _MEMO:
        return list(_MEMO[memo])
    listing = "\n".join(
        f"[grade {s['grade']}] {s['code']}: {(s.get('full') or s['description'])[:MAX_TEXT]}" for s in standards)
    user = f"""A grade {grade} {subject} teacher wants material on this topic:
{topic}

Choose the standards that teach this topic itself, from this list only.

STANDARDS:
{listing}

RULES:
- 1 standard is usual, 2 when the topic covers both, never more than 3.
- Use the class's own grade ({grade}) whenever a standard there names the topic, in its own words or in others ("body systems" is living systems working together). A topic that is an earlier or later grade's own takes that grade's standard.
- A standard that only shares a word with the topic does not count: a comet model that uses water is not the water cycle.
- Fewer is better than a loose fit. If none of them teaches the topic, return an empty list.

Return ONLY a JSON object: {{"codes": ["CODE"]}}"""
    try:
        model = client or get_client(provider="openai", api_key=llm_api_key("openai"))
        model_id = os.getenv("OPENAI_LESSON_STANDARDS_MODEL") or model_for("routine")
        with usage_context(agent="topic_standards", teacher_id=teacher_id):
            response = model.messages.create(
                model=model_id, max_tokens=400,
                system="You match a teacher's topic to education standards. You only use codes from the list.",
                messages=[{"role": "user", "content": user}],
            )
        reply = _extract_json(response_text(response))
    except Exception as exc:  # noqa: BLE001 - a material can be made with no code
        log.warning("[TopicStandards] match failed (%s)", type(exc).__name__)
        return None
    if not isinstance(reply, dict) or not isinstance(reply.get("codes"), list):
        return None
    known = {s["code"] for s in standards}
    codes = [c for c in dict.fromkeys(str(c) for c in reply["codes"]) if c in known]
    if reply["codes"] and not codes:
        return None                 # only codes that do not exist: not an answer
    if len(_MEMO) >= _MEMO_MAX:
        _MEMO.clear()
    _MEMO[memo] = tuple(codes[:3])
    return codes[:3]


def match(topic: str, *, state_code: Optional[str], subject: Optional[str], grade: Optional[str],
          teacher_id: Optional[str], client=None, candidates: Optional[list[dict]] = None) -> Optional[dict]:
    """{"matches": [...], "fallback": None | {...}} in `match_topic`'s shape, or None when Lulia does not have the
    state's list (the caller then uses `match_topic`)."""
    from src.lms_agents.tools.lesson_standards import keyword_codes

    if candidates is None:
        standards = catalog(state_code=state_code, subject=subject, grade=grade, teacher_id=teacher_id)
    else:
        standards = [{**s, "grade": s["grade_level"], "domain": s.get("domain") or s.get("strand") or "",
                      "full": " ".join(filter(None, (s.get("topic"), s["description"]))), "other_grade": False}
                     for s in candidates]
    if not standards and candidates is None:
        return None
    by_code = {s["code"]: s for s in standards}
    picks: Optional[list[str]] = keyword_codes(topic, standards)
    if standards and not picks:
        picks = _pick(topic, standards, grade=str(grade), subject=str(subject), teacher_id=teacher_id, client=client)
        if picks is None:           # no model: the words alone, over the class's own grade
            stems = match_stems(topic)
            rows = [{"code": s["code"], "description": s.get("full") or s["description"], "domain": s["domain"]}
                    for s in standards if not s["other_grade"]]
            picks = [r["code"] for r in fitting_rows(rows, stems)][:MOST]
    own = [c for c in picks if not by_code[c]["other_grade"]]
    chosen = own or picks
    note = {"reason": "no_fit", "topic": (topic or "").strip(), "state_code": state_code, "grade": grade,
            "subject": subject, "used": None, "used_grade": None, "framework": None}
    if chosen and not own:
        note.update(used="adjacent_grade", used_grade=by_code[chosen[0]]["grade"])
    return {
        "matches": [by_code[c] if candidates is not None else
                    {"code": c, "description": by_code[c]["description"], "standard_id": None}
                    for c in chosen[:MOST]],
        "method": "catalog", "fallback": None if own else note,
    }


def not_found_note(missing: list[str], state_code: Optional[str]) -> str:
    """"I couldn't find 6.LS.9 in Ohio's standards." """
    where = f"{STATE_NAMES.get((state_code or '').upper(), state_code)}'s standards" if state_code else "the standards"
    return f"I couldn't find {', '.join(missing)} in {where}."


def other_grade_note(rows: list[dict], grade: Optional[str]) -> Optional[str]:
    """Said when every code the teacher typed is another grade's: it is used, and they can see that it is."""
    from src.lms_agents.tools.curriculum_units import grade_fits

    other = [r for r in rows if not grade_fits(r.get("grade_level"), grade)]
    if not grade or not rows or len(other) < len(rows):
        return None
    label = grade_phrase(other[0].get("grade_level"))
    return f"That is a {label} standard." if len(rows) == 1 else f"Those are {label} standards."
