"""Assignment-versioned classroom writing rubrics and criterion totals."""
from copy import deepcopy
import re

# Scoring criteria are independently phrased for classroom practice. The AP source defines the
# point distribution and evidence thresholds; the rubric is specific to U.S. History.
AP_GUIDELINES = "https://apcentral.collegeboard.org/media/pdf/ap26-sg-us-history.pdf"


def _criterion(key, label, *levels):
    return {"id": key, "label": label, "min_points": 0, "max_points": len(levels),
            "levels": ["No evidence for this criterion.", *levels]}


CLAIM = _criterion("claim", "Claim", "States a topic.", "Takes a position that partly answers the prompt.",
                   "States a defensible claim that answers the prompt.", "Makes a precise claim that guides the whole argument.")
EVIDENCE = _criterion("evidence", "Textual evidence", "Refers generally to a text.", "Identifies a relevant detail.",
                      "Uses accurate, attributed details to support the claim.", "Selects and connects evidence across the response.")
REASON = _criterion("reasoning", "Reasoning", "Repeats a detail.", "Offers a partial link between evidence and claim.",
                    "Explains how the evidence supports the claim.", "Weighs what the evidence establishes and what it leaves open.")
COUNTER = _criterion("counterclaim", "Counterclaim", "Mentions another view.", "Describes an alternative claim.",
                     "Responds to a plausible alternative with evidence.", "Uses an alternative interpretation to refine the argument.")
CONVENTIONS = _criterion("conventions", "Clarity and conventions", "The main idea is difficult to follow.",
                         "Some sentences communicate clearly.", "Organization and conventions make the argument clear.",
                         "Precise language and transitions clarify relationships throughout.")
SOURCING = _criterion("sourcing", "Historical sourcing", "Names the source of a document.",
                      "Identifies an author's situation, perspective or audience.",
                      "Explains how a source's circumstances affect its meaning.",
                      "Weighs how the origin and purpose of a source shape its use as evidence.")
CORROBORATION = _criterion("corroboration", "Corroboration", "Mentions two documents.",
                          "Identifies a point of agreement or disagreement.",
                          "Compares specific evidence across documents to test a claim.",
                          "Explains the significance and limits of agreement or conflict across documents.")
COMMENTARY = _criterion("reasoning", "Commentary", "Restates a detail.",
                        "Suggests what a detail might mean.",
                        "Explains how a particular detail or language choice supports the interpretation.",
                        "Connects details to explain a pattern, tension or implication in the text.")
CONTEXT = _criterion("context", "Historical context", "Names a related event or condition.",
                     "Locates the topic in its time or place.", "Explains a relevant historical development.",
                     "Shows how historical conditions shape the claim and its limits.")
EXAMPLES = _criterion("evidence", "Supporting evidence", "Offers a general example.",
                      "Identifies a relevant example.", "Uses specific evidence to support the claim.",
                      "Selects and connects specific examples to build the argument.")
AP_ROWS = [
    _criterion("claim", "Historical claim", "Makes a historically defensible claim that answers the prompt and directs the argument."),
    _criterion("context", "Context", "Explains a wider historical development that helps make sense of the prompt."),
    _criterion("documents", "Document evidence", "Accurately describes relevant material from three or more documents.",
               "Uses accurate content from at least four documents to support an argument."),
    _criterion("outside_evidence", "Outside evidence", "Develops a relevant historical example beyond the documents to support the argument, distinct from context."),
    _criterion("sourcing", "Sourcing", "Connects the origin, audience, perspective or purpose of at least two documents to the argument."),
    _criterion("complexity", "Complex understanding", "Develops a nuanced historical argument through reasoning or effective use of evidence."),
]
_RUBRICS = {
    "essay_planner": ("Essay writing rubric", [CLAIM, EVIDENCE, REASON, COUNTER, CONVENTIONS]),
    "classroom_dbq": ("Document-based writing rubric", [CLAIM, EVIDENCE, SOURCING, CORROBORATION, REASON]),
    "ap_us_history_dbq": ("AP U.S. History DBQ practice rubric", AP_ROWS),
}


def build_rubric(kind: str, *, subject: str | None = None, source_count: int | None = None) -> dict | None:
    definition = _RUBRICS.get(kind)
    if not definition:
        return None
    title, rows = definition
    if kind != "ap_us_history_dbq":
        history = bool(re.search(r"history|social studies|social science|government|political science|"
                                 r"geography|economics|civics|apush", subject or "", re.I))
        if history or (not subject and kind == "classroom_dbq"):
            framework = "history"
            rows = [CLAIM, EVIDENCE if source_count != 0 else EXAMPLES,
                    SOURCING if source_count != 0 else COUNTER,
                    CORROBORATION if source_count is None or source_count >= 2 else CONTEXT, REASON]
        else:
            framework = "english"
            rows = [CLAIM, EVIDENCE if source_count != 0 else EXAMPLES, COMMENTARY, COUNTER, CONVENTIONS]
    else:
        framework = "ap_us_history"
    result = {"id": kind, "version": 1, "title": title, "discipline": framework, "criteria": deepcopy(rows),
              "total_points": sum(row["max_points"] for row in rows)}
    if kind == "ap_us_history_dbq":
        result["source_url"] = AP_GUIDELINES
    return result


def edited_rubric(original: dict, rows: list[dict]) -> dict:
    """Change the teacher-facing wording; IDs and point values belong to this assignment version."""
    criteria = original["criteria"]
    if [row.get("id") for row in rows] != [criterion["id"] for criterion in criteria]:
        raise ValueError("Keep the original rubric criteria in order.")
    updated = deepcopy(original)
    for criterion, row in zip(updated["criteria"], rows):
        texts = row.get("levels")
        label = row.get("label")
        if not isinstance(label, str) or not 0 < len(label.strip()) <= 120:
            raise ValueError("Give every criterion a label of up to 120 characters.")
        if (not isinstance(texts, list) or len(texts) != criterion["max_points"] + 1
                or any(not isinstance(text, str) or not 0 < len(text.strip()) <= 500 for text in texts)):
            raise ValueError("Describe each listed score in up to 500 characters.")
        criterion.update(label=label.strip(), levels=[text.strip() for text in texts])
    if updated != original:
        updated["teacher_edited"] = True
    return updated


def score_rubric(rubric: dict, scores: dict) -> int:
    criteria = rubric["criteria"]
    if not isinstance(scores, dict) or set(scores) != {c["id"] for c in criteria}:
        raise ValueError("Choose one score for each rubric criterion.")
    for criterion in criteria:
        score = scores[criterion["id"]]
        if type(score) is not int or not criterion["min_points"] <= score <= criterion["max_points"]:
            raise ValueError(f"Choose a listed score for {criterion['label']}.")
    return sum(scores.values())
