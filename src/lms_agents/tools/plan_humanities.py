"""Carry a teacher's selected primary texts through a planned lesson and both approval paths."""
import re

from src.lms_agents.tools import humanities_sources as sources

HELP = "Choose texts for that day in Next Week, or open Create and attach the readings."
_DAYS = {"mon", "tue", "wed", "thu", "fri"}


PILOT_ONLY = sources.PILOT_MESSAGE


def permitted(teacher, grade, subject):
    return sources.supported_class(grade, subject) and sources.pilot_enabled(teacher)


def resolve(cur, teacher, grade, subject, days, selections):
    """Only request IDs cross the client boundary. Store the server's edition as the plan's snapshot."""
    if selections and not sources.supported_class(grade, subject):
        raise sources.SourceError("Source activities are available for grades 6–12 English and social studies.")
    if selections and not sources.pilot_enabled(teacher, cur=cur):
        raise sources.SourceError(PILOT_ONLY)
    from src.lms_agents.tools.roster_privacy import load_roster
    roster = load_roster(cur, teacher)
    saved = {}
    for row in selections:
        day, activity = row.get("day"), row.get("activity")
        if day not in _DAYS or day not in days or day in saved:
            raise sources.SourceError("Choose one source activity per teaching day.")
        if activity not in sources.ACTIVITIES:
            raise sources.SourceError("Choose an available source activity.")
        ids, set_id = row.get("source_ids") or [], row.get("source_set_id")
        try:
            docs = sources.select_sources(cur, teacher, ids, set_id)
            prompt = str(row.get("prompt") or "")[:1500]
            private_words = [part for doc in docs if doc.get("origin") == "teacher" for part in
                             (doc["title"], doc["attribution"], doc["text"])]
            if sources.has_personal_details(roster, prompt, *private_words):
                raise sources.SourceError("Remove student names and email addresses before using these texts.")
            if set_id and sources.resolve_set(set_id)["activity"] == "ap_us_history_dbq" and activity != "ap_us_history_dbq":
                raise sources.SourceError("Select the AP U.S. History activity to use its seven-document set.")
            entry = {"humanities_activity": activity, "humanities_sources": docs,
                     **({"source_set_id": set_id} if set_id else {})}
            errors = sources.preflight({**entry, "subject": subject, "grade_level": grade})
            if errors:
                raise sources.SourceError(" ".join(errors))
        except sources.SourceError as exc:
            raise sources.SourceError(f"{exc} {HELP}") from exc
        saved[day] = {**entry, "source_ids": list(ids), "prompt": prompt}
    return saved


def apply_days(days, selections):
    """Place the chosen practice in the day's worksheet slot; preserve other materials and their order."""
    if not selections:
        return days
    result = []
    for day in days:
        picked = selections.get(day.get("day"))
        if not picked:
            result.append(day)
            continue
        orders = list(day.get("work_orders") or [])
        activity = picked["humanities_activity"]
        index = next((i for i, wo in enumerate(orders) if wo.get("output_template_id") == activity), None)
        if index is None:
            index = next((i for i, wo in enumerate(orders) if wo.get("output_template_id") in
                          {"worksheet", "reading_comprehension", "writing_prompts"}), len(orders))
        previous = orders[index] if index < len(orders) else {}
        count = (previous.get("config") or {}).get("question_count") or previous.get("question_count") or 5
        item = {key: previous[key] for key in ("accommodations", "difficulty_distribution", "output_format",
                                               "design_theme", "question_count") if key in previous}
        item.update(output_template_id=activity, standards_ids=previous.get("standards_ids", day.get("standards", [])),
                    config={"question_count": count})
        if index == len(orders):
            orders.append(item)
        else:
            orders[index] = item
        result.append({**day, "work_orders": orders})
    return result


_CLOSE_READING = re.compile(r"\bclose[- ]read(?:ing)?\b", re.I)
_ORIGINAL_TEXT = re.compile(r"\boriginal(?:\s+[\w-]+){0,4}\s+(?:passage|text|story|poem|narrative)\b", re.I)


def inferred_activity(words, *, enabled):
    """A close-reading strategy on a regular lesson does not select the source-bank format."""
    activity = sources.requested_activity(words)
    if activity == "close_reading" and _CLOSE_READING.search(words) and not sources.requested_titles(words):
        if _ORIGINAL_TEXT.search(words):
            return None
        if not enabled:
            # Keep an independent request for an excerpt, author or document after removing the teaching strategy.
            return sources.requested_activity(_CLOSE_READING.sub("", words))
    return activity


def for_order(day, order, selections, grade, subject, *, enabled):
    """Resolve an order only against the server snapshot. Model-authored documents have no authority."""
    template = order.get("output_template_id") or "worksheet"
    variant = order.get("variant")
    activity = next((value for value in (template, variant, order.get("humanities_activity"))
                     if isinstance(value, str) and value in sources.ACTIVITIES), None)
    if not sources.supported_class(grade, subject):
        if activity:
            raise sources.SourceError("Source activities are available for grades 6–12 English and social studies.")
        return {}
    if enabled and not activity and "writing_prompts" in (template, variant):
        activity = "essay_planner"
    selected = selections.get(day.get("day"), {})
    words = " ".join(str(value or "") for value in (order.get("title"), day.get("topic"), day.get("title")))
    if not activity and template in {"worksheet", "reading_comprehension", "quiz_test", "student_slides"}:
        activity = inferred_activity("Worksheet: " + words, enabled=enabled)
        # Another requested material on the same reading can use the day's selected sources.
        if activity and selected:
            activity = selected["humanities_activity"]
    if not activity:
        return {}
    if not enabled:
        raise sources.SourceError(PILOT_ONLY)
    if selected and selected["humanities_activity"] == activity:
        payload = {key: selected[key] for key in ("humanities_activity", "humanities_sources", "source_set_id") if key in selected}
        if selected.get("prompt"):
            payload["topic"] = selected["prompt"]
    else:
        payload = {"humanities_activity": activity, "humanities_sources": []}
    if issue := sources.named_source_error(words + " " + (selected.get("prompt") or ""), payload["humanities_sources"]):
        raise sources.SourceError(issue + " " + HELP)
    errors = sources.preflight({**payload, "grade_level": grade, "subject": subject})
    if errors:
        raise sources.SourceError(" ".join(errors) + " " + HELP)
    return payload


def validate_plan(data, *, enabled):
    selections = data.get("humanities_days") or {}
    days = apply_days(data.get("daily_plans") or [], selections)
    if set(selections) - {day.get("day") for day in days}:
        raise sources.SourceError("A day with a selected text is missing from the preview. Review the teaching dates.")
    for day in days:
        for order in day.get("work_orders") or []:
            for_order(day, order, selections, data.get("grade_level"), data.get("subject"), enabled=enabled)
