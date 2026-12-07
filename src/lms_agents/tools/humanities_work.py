"""Writing tasks and teacher feedback for source-based assignments."""
import re
from copy import deepcopy


def attach_writing_rubric(content, activity, *, subject=None):
    from src.lms_agents.tools.humanities_rubrics import build_rubric
    if activity not in ("essay_planner", "writing_prompts", "classroom_dbq", "ap_us_history_dbq"):
        return
    questions = content.get("questions") or []
    if not questions or not isinstance(questions[-1], dict):
        return
    rubric = build_rubric("essay_planner" if activity == "writing_prompts" else activity,
                         subject=subject, source_count=len(content.get("sources") or []))
    number = str(questions[-1].get("question_number") or "")
    rubric["question_number"] = int(number) if number.isdecimal() and int(number) > 0 else len(questions)
    questions[-1]["question_number"] = rubric["question_number"]
    questions[-1]["points"] = rubric["total_points"]
    content["analytic_rubric"] = rubric


def update_key(content, key):
    """Bind the graded writing item and keep the source anchors with each answer."""
    questions = {str(q.get("question_number")): q for q in content.get("questions") or [] if isinstance(q, dict)}
    rubric = content.get("analytic_rubric") or {}
    for row in key.get("answer_key") or []:
        if not isinstance(row, dict):
            continue
        number = str(row.get("question_number"))
        question = questions.get(number, {})
        if question.get("evidence_refs"):
            row["evidence_refs"] = deepcopy(question["evidence_refs"])
        visual = question.get("visual") or {}
        if isinstance(visual, dict) and visual.get("type") == "historical_map":
            row["map_ref"] = {"map_id": visual.get("map_id"), "feature_ids": deepcopy(visual.get("feature_ids"))}
        if number == str(rubric.get("question_number")) and rubric.get("total_points"):
            row["points"] = rubric["total_points"]


def adapted_key(content, original):
    """An adaptation keeps the keyed answer, points and references of each retained writing task."""
    from src.lms_agents.crews.assignment_crew import _recompute_total_points
    retained = {str(q.get("question_number")) for q in content.get("questions") or []}
    original = original or {}
    result = {**original, "answer_key": [deepcopy(row) for row in original.get("answer_key") or []
                                        if str(row.get("question_number")) in retained]}
    update_key(content, result)
    issues = evidence_errors(content, result)
    if issues:
        raise ValueError(" ".join(issues))
    return _recompute_total_points(result)


def evidence_errors(content, rubric=None):
    from src.lms_agents.tools.humanities_sources import validate_evidence
    from src.lms_agents.tools.humanities_maps import feature_issues
    errors = list(validate_evidence(content))
    questions = [q for q in content.get("questions") or [] if isinstance(q, dict)]
    for question in questions:
        visual = question.get("visual")
        if isinstance(visual, dict) and visual.get("type") == "historical_map":
            errors.extend(feature_issues(visual))
    if content.get("sources") and rubric is not None:
        keyed = {str(row.get("question_number")): row for row in rubric.get("answer_key") or [] if isinstance(row, dict)}
        for question in questions:
            number = question.get("question_number")
            row = keyed.get(str(number), {})
            if not row.get("correct_answer") or row.get("evidence_refs") != question.get("evidence_refs"):
                errors.append(f"Question {number} needs a complete answer key with matching document references.")
        if questions and not errors:
            key_content = {**content, "questions": [
                {**q, "answer": keyed[str(q["question_number"])]["correct_answer"],
                 "explanation": keyed[str(q["question_number"])].get("scoring_notes", "")}
                for q in questions]}
            errors.extend(validate_evidence(key_content))
    return errors


def requested_map_errors(work_order, content, rubric=None):
    from src.lms_agents.tools.humanities_maps import MAPS, feature_issues
    expected = work_order.get("humanities_map_id")
    if not expected:
        return []
    visuals = [q["visual"] for q in content.get("questions") or []
               if isinstance(q, dict) and isinstance(q.get("visual"), dict)
               and q["visual"].get("type") == "historical_map"]
    if not visuals or any(v.get("map_id") != expected for v in visuals):
        return ["Include the selected map with a question and its keyed features."]
    errors = [issue for visual in visuals for issue in feature_issues(visual)]
    if errors or rubric is None:
        return errors
    keys = {str(k.get("question_number")): k for k in rubric.get("answer_key") or [] if isinstance(k, dict)}
    for q in content.get("questions") or []:
        if not isinstance(q, dict) or q.get("visual") not in visuals:
            continue
        ids = q["visual"]["feature_ids"]
        entry = keys.get(str(q.get("question_number"))) or {}
        if entry.get("map_ref") != {"map_id": expected, "feature_ids": ids} or any(
                MAPS[expected]["features"][key][0].casefold() not in str(entry.get("correct_answer") or "").casefold()
                for key in ids):
            errors.append(f"Question {q.get('question_number')} needs its named map features in the answer key.")
    return errors


def preserve_sources(old, revised):
    """A model edits questions and scaffolds. Only an explicit source action replaces texts."""
    for field in ("sources", "humanities_activity", "analytic_rubric"):
        if field in old:
            revised[field] = deepcopy(old[field])
        else:
            revised.pop(field, None)
    if old.get("sources"):
        revised.pop("passage", None)
    return revised


def readability_advisory(content, grade):
    """Estimate Flesch–Kincaid on original English prose; flag deviations of >2 grade levels."""
    passage = content.get("passage")
    if content.get("sources") or not isinstance(passage, dict):
        return None
    if str(passage.get("genre") or "prose").lower() in ("poetry", "poem", "verse", "drama", "lyrics"):
        return None
    if str(passage.get("source") or "").strip().lower() not in ("lulia original", "lulia original passage", "original"):
        return None
    text = str(passage.get("text") or "").strip()
    words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", text.lower())
    sentences = sum(bool(part.strip()) for part in re.split(r"[.!?]+(?:[”’\"']+)?(?:\s+|$)", text))
    if len(words) < 100 or not sentences or not str(grade).isdigit():
        return None
    syllables = 0
    for word in words:
        if word.endswith("e") and not word.endswith(("le", "ye")):
            word = word[:-1]
        syllables += max(1, len(re.findall("[aeiouy]+", word)))
    estimate = round(0.39 * len(words) / sentences + 11.8 * syllables / len(words) - 15.59, 1)
    return {"grade_estimate": estimate, "review": abs(estimate - int(grade)) > 2}
