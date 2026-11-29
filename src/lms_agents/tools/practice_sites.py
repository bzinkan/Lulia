"""Practice on the teacher's own sites, planned alongside Lulia's materials (Phase 82).

A teacher who also uses IXL, Quill or another practice site adds that site once,
then writes a practice line for a day of Next Week ("Tue · IXL · Graph points on a
coordinate plane"). Lulia never makes, signs in to or assigns anything on the site
by itself, and never guesses a skill: a line is the teacher's words, or a target
the teacher saved from their own export. The line is kept on the plan, shown on
the day and on the Calendar, and given to the planner so no sheet repeats it.
"""
from __future__ import annotations

import re

from psycopg2.extras import Json

CATALOG = (
    {"id": "ixl", "name": "IXL", "url": "https://www.ixl.com"},
    {"id": "quill", "name": "Quill", "url": "https://www.quill.org"},
    {"id": "khan", "name": "Khan Academy", "url": "https://www.khanacademy.org"},
    {"id": "deltamath", "name": "DeltaMath", "url": "https://www.deltamath.com"},
    {"id": "zearn", "name": "Zearn", "url": "https://www.zearn.org"},
    {"id": "freckle", "name": "Freckle", "url": "https://www.freckle.com"},
    {"id": "prodigy", "name": "Prodigy", "url": "https://www.prodigygame.com"},
    {"id": "edpuzzle", "name": "Edpuzzle", "url": "https://edpuzzle.com"},
    {"id": "newsela", "name": "Newsela", "url": "https://newsela.com"},
    {"id": "readworks", "name": "ReadWorks", "url": "https://www.readworks.org"},
    {"id": "commonlit", "name": "CommonLit", "url": "https://www.commonlit.org"},
    {"id": "brainpop", "name": "BrainPOP", "url": "https://www.brainpop.com"},
    {"id": "hmhed", "name": "HMH Ed", "url": "https://www.hmhco.com/ui/"},
    {"id": "iready", "name": "i-Ready", "url": "https://login.i-ready.com"},
    {"id": "lexia", "name": "Lexia", "url": "https://www.lexialearning.com"},
    {"id": "reflex", "name": "Reflex", "url": "https://www.explorelearning.com"},
    {"id": "desmos", "name": "Desmos", "url": "https://www.desmos.com"},
    {"id": "nearpod", "name": "Nearpod", "url": "https://nearpod.com"},
    {"id": "gimkit", "name": "Gimkit", "url": "https://www.gimkit.com"},
    {"id": "blooket", "name": "Blooket", "url": "https://www.blooket.com"},
    {"id": "kahoot", "name": "Kahoot!", "url": "https://kahoot.com"},
    {"id": "epic", "name": "Epic", "url": "https://www.getepic.com"},
    {"id": "razkids", "name": "Raz-Kids", "url": "https://www.raz-kids.com"},
)
BY_ID = {site["id"]: site for site in CATALOG}
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri")
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday"}
MAX_OWN_SITES = 10
MAX_LINES = 10   # practice lines a week; a line may be on several days (Phase 105)
MAX_ENTRIES = MAX_LINES * len(WEEKDAYS)   # stored entries, one a day per line
MAX_WHAT = 120
# No links, addresses or numbers that look like an ID: a line is instructional text.
NOT_INSTRUCTION = re.compile(r"@|://|\bwww\.|\b[\w-]+\.(?:com|org|net|edu|io|co|us)\b|[<>]|\d{6,}", re.I)


class PracticeProblem(ValueError):
    """A practice site or line the teacher needs to change."""


def _own_id(name: str) -> str:
    return "own:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]


def _site(entry: dict) -> dict | None:
    if entry.get("id") in BY_ID:
        return dict(BY_ID[entry["id"]])
    name = " ".join(str(entry.get("name") or "").split())[:40]
    if str(entry.get("id") or "").startswith("own:") and name:
        return {"id": _own_id(name), "name": name, "url": None}
    return None


def load_sites(cur, teacher_id: str) -> list[dict]:
    """The sites this teacher added, in the order they added them."""
    cur.execute("SELECT practice_sites FROM teachers WHERE teacher_id = %s", (teacher_id,))
    row = cur.fetchone()
    stored = (row["practice_sites"] if isinstance(row, dict) else row[0]) if row else []
    return [site for site in (_site(entry) for entry in stored or [] if isinstance(entry, dict)) if site]


def clean_sites(entries: list[dict], roster) -> list[dict]:
    """The teacher's chosen sites: catalog ids, plus up to ten sites named by the teacher."""
    sites, own = [], 0
    for entry in entries:
        if entry.get("id") in BY_ID:
            site = dict(BY_ID[entry["id"]])
        else:
            name = " ".join(str(entry.get("name") or "").split())
            if not name or len(name) > 40 or not re.search(r"[A-Za-z]", name) or NOT_INSTRUCTION.search(name):
                raise PracticeProblem("Name the site in up to 40 characters, without a link.")
            if roster.hide(name) != name:
                raise PracticeProblem("Remove student names from the site's name.")
            match = next((site for site in CATALOG if site["name"].casefold() == name.casefold()), None)
            site = dict(match) if match else {"id": _own_id(name), "name": name, "url": None}
            own += 0 if match else 1
        if site["id"] not in {s["id"] for s in sites}:
            sites.append(site)
    if own > MAX_OWN_SITES:
        raise PracticeProblem(f"Add up to {MAX_OWN_SITES} sites of your own.")
    return sites


def save_sites(cur, teacher_id: str, sites: list[dict]) -> list[dict]:
    stored = [{"id": site["id"]} if site["id"] in BY_ID else {"id": site["id"], "name": site["name"]} for site in sites]
    cur.execute("UPDATE teachers SET practice_sites = %s WHERE teacher_id = %s", (Json(stored), teacher_id))
    return sites


def clean_lines(lines: list[dict], sites: list[dict], days: list[str], roster) -> list[dict]:
    """The week's practice lines, each on a planned day and one of the teacher's sites.
    A line on several days arrives as one entry a day; the limit counts lines, not days.
    A line that names a student on the teacher's class lists is refused (decision 10)."""
    if len(lines) > MAX_ENTRIES:
        raise PracticeProblem(f"Add up to {MAX_LINES} practice lines a week.")
    by_id = {site["id"]: site for site in sites}
    out = []
    for line in lines:
        day = str(line.get("day") or "").lower()[:3]
        site = by_id.get(line.get("site"))
        what = " ".join(str(line.get("what") or "").split())
        ref = " ".join(str(line.get("ref") or "").split()) or None
        if day not in days:
            raise PracticeProblem("Choose one of the week's planned days for each practice line.")
        if not site:
            raise PracticeProblem("Add the site first, then choose it for the practice line.")
        if not what or len(what) > MAX_WHAT or not re.search(r"[A-Za-z]", what) or NOT_INSTRUCTION.search(what):
            raise PracticeProblem(f"Say what to practice in up to {MAX_WHAT} characters, without links.")
        if ref and (len(ref) > 40 or NOT_INSTRUCTION.search(ref)):
            raise PracticeProblem("Check the skill code.")
        if roster.hide(what) != what or (ref and roster.hide(ref) != ref):
            raise PracticeProblem("Remove student names from the practice line.")
        entry = {"day": day, "site": site["id"], "site_name": site["name"], "what": what,
                 **({"ref": ref} if ref else {}), **({"url": site["url"]} if site.get("url") else {})}
        if entry not in out:
            out.append(entry)
    if len({(entry["site"], entry["what"], entry.get("ref")) for entry in out}) > MAX_LINES:
        raise PracticeProblem(f"Add up to {MAX_LINES} practice lines a week.")
    return sorted(out, key=lambda entry: WEEKDAYS.index(entry["day"]))


def prompt_section(lines: list[dict]) -> str:
    """The practice the teacher assigns elsewhere, for the planner."""
    if not lines:
        return ""
    rows = "\n".join(
        f"- {DAY_NAMES[line['day']]}: {line['site_name']}: {line['what']}" for line in lines
    )
    return (
        "\nPRACTICE THE TEACHER ASSIGNS ON OTHER SITES (Lulia does not make it). Mention each in its day's plan "
        "as independent practice or homework, and do not make a worksheet that repeats it:\n" + rows + "\n"
    )


def for_weekday(plan_data: dict, weekday: str) -> list[dict]:
    """The practice lines a stored plan gives one weekday ('mon' to 'fri')."""
    return [line for line in plan_data.get("practice") or [] if isinstance(line, dict) and line.get("day") == weekday]


def saved_targets(cur, teacher_id: str, class_id: str) -> list[dict]:
    """Skills the teacher saved from their own IXL or Quill exports for this class, as
    line suggestions; never a student. Empty unless the browser assistant is on."""
    from src.lms_agents.config.feature_flags import browser_assistant_enabled
    if not browser_assistant_enabled(teacher_id, cur=cur):
        return []
    cur.execute(
        """SELECT DISTINCT ON (provider, skill, practice_ref) provider, skill, practice_ref
             FROM student_practice_plans WHERE teacher_id = %s AND class_id = %s
            ORDER BY provider, skill, practice_ref LIMIT 20""",
        (teacher_id, class_id),
    )
    return [{"site": row["provider"], "what": row["skill"], "ref": row["practice_ref"]} for row in cur.fetchall()]
