"""Plan from HMH's own lessons when a class has no lesson calendar (Phase 124).

Next Week plans from the class's pacing map, and a map came only from a Drive calendar or one the teacher typed, so a class
without either could see its HMH lessons and not use them. Here the teacher picks the lessons, in the book's order, and they
become the class's map: each carries its HMH lesson as the teacher's own match, so its pages, I Can, standards and link reach
the day the way a matched calendar lesson's do (`class_textbook.enrich_units`). No model call and no student data.

- It is one plan, never a second calendar: a class that plans from its Drive calendar or a typed map is refused.
- A Drive calendar chosen later takes its place (`google_integration_sync.use_drive_pacing`); its lessons are archived there.
- A lesson keeps its id by its HMH lesson, so choosing again keeps what was taught, and what the teacher changed on the map
  (a title, how many days, a lesson of their own) stays.
"""
from __future__ import annotations

from uuid import UUID, uuid5

from src.lms_agents.tools import textbook_match, textbook_shelf
from src.lms_agents.tools.class_textbook import PUBLISHER, textbook_for

_SPACE = UUID("6d0a6f2c-5c5d-4d0a-9a55-0c8f4a0b7e21")
MAX_PLANNED = 400
MAX_PERIODS = 5


def lesson_id(class_id: str, key: str) -> str:
    return str(uuid5(_SPACE, f"{class_id}|{key}"))


def plan_state(stored: dict) -> str | None:
    """What the class's map was made from: "hmh", "drive", "typed", or None when it has no live lesson."""
    if stored.get("textbook_source"):
        return "hmh"
    live = any(not lesson.get("archived") for unit in stored.get("units") or [] for lesson in unit.get("lessons") or [])
    return ("drive" if stored.get("drive_source") else "typed") if live else None


def _possible_ids(class_id: str, candidate: dict, found: list[dict]) -> list[str]:
    """The ids a lesson's place on the map may have: by HMH's own lesson id, and, for a book's numbered lesson, by its number,
    which is all there was when it was planned before its HMH page was read."""
    kept = textbook_match.permanent([candidate["key"]], found)[0]
    return [lesson_id(class_id, key) for key in dict.fromkeys([kept, *([candidate["key"]] if "." in candidate["key"] else [])])]


def map_ids(class_id: str, found: list[dict], stored: dict) -> dict[str, str]:
    """Each HMH lesson's id on the class's map, by its key now: the one it has there, else the one it will have."""
    lessons = [lesson for unit in stored.get("units") or [] for lesson in unit.get("lessons") or []]
    live, any_of = {x["id"] for x in lessons if not x.get("archived")}, {x["id"] for x in lessons}
    out = {}
    for candidate in found:
        ids = _possible_ids(class_id, candidate, found)
        out[candidate["key"]] = next((i for i in ids if i in live), None) or next((i for i in ids if i in any_of), None) or ids[0]
    return out


def planned_keys(class_id: str, found: list[dict], stored: dict) -> list[str]:
    """The HMH lessons in the class's plan, by their keys now."""
    live = {lesson["id"] for unit in stored.get("units") or [] for lesson in unit.get("lessons") or [] if not lesson.get("archived")}
    return [key for key, this in map_ids(class_id, found, stored).items() if this in live]


def _titles(chosen: list[tuple[dict, dict]]) -> dict[str, str]:
    """Each lesson's title on the map, told apart where a unit number and a title are the same in two disciplines."""
    plain = {c["key"]: ": ".join(x for x in (c["lesson_label"], c["title"]) if x)[:160] for c, _ in chosen}
    seen: dict[str, int] = {}
    for c, home in chosen:
        mark = textbook_match.lesson_key(unit_title(home), plain[c["key"]])
        seen[mark] = seen.get(mark, 0) + 1
    out = {}
    for c, home in chosen:
        title = plain[c["key"]]
        twice = seen[textbook_match.lesson_key(unit_title(home), title)] > 1
        out[c["key"]] = f"{title} ({home['group'] or home['name']})"[:160] if twice else title
    return out


def unit_title(home: dict) -> str:
    return (": ".join(x for x in (home["label"], home["name"]) if x) or "Lessons")[:160]


def build_units(class_id: str, chosen: list[tuple[dict, dict]], found: list[dict], stored: dict, periods: int) -> list[dict]:
    """The map's units: the chosen lessons in the book's order, each as the teacher left it if it was there before, and any
    lesson of the teacher's own where it was."""
    before = {lesson["id"]: lesson for unit in stored.get("units") or [] for lesson in unit.get("lessons") or []}
    ours = {this for candidate in found for this in _possible_ids(class_id, candidate, found)}
    ids = map_ids(class_id, found, stored)
    titles = _titles(chosen)
    units: dict[str, dict] = {}
    for candidate, home in chosen:
        key = "|".join((home["program"], home["group"], home["label"], home["name"]))
        unit = units.setdefault(key, {"id": str(uuid5(_SPACE, f"{class_id}|unit|{key}")), "name": unit_title(home), "lessons": []})
        this = ids[candidate["key"]]
        was = before.get(this)
        row = candidate["row"]
        unit["lessons"].append({
            "id": this, "title": was["title"] if was else titles[candidate["key"]], "objective": was["objective"] if was else titles[candidate["key"]],
            "periods": was["periods"] if was else periods, "hmh_url": (was or {}).get("hmh_url") or (row["hmh_url"] if row else None),
            "kind": (was or {}).get("kind") or "lesson", "archived": False,
            "target_standards": list((was or {}).get("target_standards") or []), "review_standards": list((was or {}).get("review_standards") or [])})
    out = list(units.values())
    by_id = {unit["id"]: unit for unit in out}
    for unit in stored.get("units") or []:
        own = [lesson for lesson in unit["lessons"] if not lesson.get("archived") and lesson["id"] not in ours and lesson.get("source") != "google_drive"]
        if own and unit["id"] in by_id:
            by_id[unit["id"]]["lessons"].extend(own)
            by_id[unit["id"]]["name"] = unit["name"]
        elif own:
            out.append({"id": unit["id"], "name": unit["name"], "lessons": own})
    return out


def use_lessons(class_id: str, teacher_id: str, keys: list[str], periods: int = 1) -> dict:
    """Make the chosen HMH lessons the class's plan, or with none, take the HMH lessons out of it."""
    from src.lms_agents.tools.class_pacing import PacingProblem, _class_info, _cursor, _load_stored, save_pacing

    wanted = set(keys)
    if len(wanted) > MAX_PLANNED:
        raise PacingProblem(f"Choose up to {MAX_PLANNED} lessons.")
    if not 1 <= periods <= MAX_PERIODS:
        raise PacingProblem(f"A lesson can take 1 to {MAX_PERIODS} days here. Change one lesson on My Plan.")
    with _cursor() as cur:
        _class_info(cur, class_id, teacher_id)
        rows, pages, _ = textbook_for(cur, class_id)
        stored = _load_stored(cur, class_id)
        links = textbook_match.links_for(cur, class_id)
    made_from = plan_state(stored)
    if made_from in ("drive", "typed"):
        raise PacingProblem("This class already plans from its own lesson calendar. Match that calendar to HMH instead.", 409)
    found = textbook_match.candidates(rows, pages)
    if wanted - {c["key"] for c in found}:
        raise PacingProblem("One of those HMH lessons is no longer in this class's list. Reload this page.", 409)
    chosen = sorted(((c, textbook_shelf.place(c, rows)) for c in found if c["key"] in wanted), key=lambda pair: textbook_shelf.order(*pair))
    units = build_units(class_id, chosen, found, stored, periods)
    if not units and not stored["revision"]:
        raise PacingProblem("Choose at least one HMH lesson.")
    programs = list(dict.fromkeys(home["program"] for _, home in chosen)) or [stored.get("program") or "HMH"]
    saved = save_pacing(class_id, teacher_id, {
        "program": " and ".join(programs)[:160], "edition": "HMH lessons", "units": units, "revision": stored["revision"],
        "textbook_source": {"publisher": PUBLISHER}})
    # The teacher chose the lesson itself, so its match is theirs; an answer they gave before is never replaced.
    names = {lesson["id"]: (unit["name"], lesson["title"]) for unit in saved["units"] for lesson in unit["lessons"] if not lesson["archived"]}
    ids = map_ids(class_id, found, stored)
    with _cursor() as cur:
        for candidate, _ in chosen:
            kept = textbook_match.permanent([candidate["key"]], found)
            unit_name, title = names[ids[candidate["key"]]]
            link = links.get(textbook_match.lesson_key(unit_name, title))
            if not link or link["source"] != "teacher":
                textbook_match._keep(cur, class_id, teacher_id, unit_name, title, kept, "teacher", len(found))
    return textbook_shelf.shelf(class_id, teacher_id)
