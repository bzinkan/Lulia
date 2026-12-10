"""Compare criterion suggestions to independently marked writing, offline.

Run python -B -m scripts.evaluate_writing_rubrics D:/path/to/comparisons.json.
Use one anonymous row per paper. Two teachers mark the same rubric without seeing
one another's marks or model suggestions. A reviewer separately checks whether the
paper supports each positive high-confidence model award. Record unresolved
reviews explicitly. No student text, names, IDs or credentials belong in the file.

Example row, shown with real criterion IDs and illustrative scores only:

    {"rubric":"classroom_dbq", "subject":"History", "source_count":2,
     "blinded_independent":true,
     "teacher":{"claim":2,"evidence":3,"sourcing":1,"corroboration":1,"reasoning":2},
     "second_teacher":{"claim":2,"evidence":2,"sourcing":1,"corroboration":2,"reasoning":2},
     "suggested":{"claim":2,"evidence":3,"sourcing":3,"corroboration":1},
     "abstained":["reasoning"], "high_confidence":["claim","sourcing"],
     "support_review":{"claim":"supported","sourcing":"unsupported"}}

Suggestions may omit abstained criteria. The script prints comparison counts and
rates. It neither admits a scoring model to production nor changes student grades.
"""
import argparse
import json
from pathlib import Path

from src.lms_agents.tools.humanities_rubrics import build_rubric, score_rubric


def _comparison():
    return {"eligible": 0, "scored": 0, "exact": 0, "absolute_error": 0, "overawards": 0, "underawards": 0}


def _mark(counts, truth, other):
    counts["eligible"] += 1
    if other is None:
        return
    difference = other - truth
    counts["scored"] += 1
    counts["exact"] += int(difference == 0)
    counts["absolute_error"] += abs(difference)
    if difference:
        counts["overawards" if difference > 0 else "underawards"] += 1


def _rates(counts):
    n = counts["scored"]
    counts["coverage"] = n / counts["eligible"] if counts["eligible"] else None
    counts["exact_agreement"] = counts["exact"] / n if n else None
    counts["mean_absolute_error"] = counts["absolute_error"] / n if n else None


def _criteria_list(value, allowed, field):
    if not isinstance(value, list) or any(not isinstance(key, str) or key not in allowed for key in value) or len(set(value)) != len(value):
        raise ValueError(f"Use distinct rubric criterion IDs in {field}.")
    return set(value)


def compare(records):
    if not isinstance(records, list) or not records:
        raise ValueError("Provide at least one independently marked paper.")
    allowed = {"rubric", "subject", "source_count", "teacher", "second_teacher", "suggested", "abstained",
               "blinded_independent", "high_confidence", "support_review"}
    overall = {"teacher_vs_teacher": _comparison(), "suggestion_vs_teacher": _comparison()}
    reviews = {"supported": 0, "unsupported": 0, "unresolved": 0}
    report = {"papers": len(records), "overall": overall, "high_confidence_awards": reviews, "criteria": {}}
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict) or set(record) - allowed or record.get("blinded_independent") is not True:
            raise ValueError(f"Paper {index} needs two independently blinded sets of criterion marks.")
        rubric = build_rubric(record.get("rubric"), subject=record.get("subject"), source_count=record.get("source_count"))
        if not rubric:
            raise ValueError(f"Paper {index} needs a supported writing rubric.")
        actual, independent, predicted = record.get("teacher"), record.get("second_teacher"), record.get("suggested")
        score_rubric(rubric, actual)
        score_rubric(rubric, independent)
        abstained = _criteria_list(record.get("abstained", []), actual, "abstained")
        if not isinstance(predicted, dict) or not set(actual) - abstained <= predicted.keys() <= actual.keys():
            raise ValueError(f"Paper {index} needs a suggestion or abstention on every criterion.")
        score_rubric(rubric, {**actual, **predicted})
        certain = _criteria_list(record.get("high_confidence", []), predicted.keys() - abstained, "high_confidence")
        reviewed = record.get("support_review", {})
        awards = {key for key in certain if predicted[key] > 0}
        if not isinstance(reviewed, dict) or set(reviewed) != awards or any(value not in reviews for value in reviewed.values()):
            raise ValueError(f"Paper {index} needs a support review for every positive high-confidence award.")
        for key, truth in actual.items():
            name = f"{rubric['id']}/{rubric['discipline']}/{key}"
            by_row = report["criteria"].setdefault(name, {"teacher_vs_teacher": _comparison(),
                        "suggestion_vs_teacher": _comparison(), "high_confidence_awards": dict.fromkeys(reviews, 0)})
            for group in (by_row, overall):
                _mark(group["teacher_vs_teacher"], truth, independent[key])
                _mark(group["suggestion_vs_teacher"], truth, None if key in abstained else predicted[key])
            if key in reviewed:
                reviews[reviewed[key]] += 1
                by_row["high_confidence_awards"][reviewed[key]] += 1
    for group in [overall, *report["criteria"].values()]:
        for comparison in ("teacher_vs_teacher", "suggestion_vs_teacher"):
            _rates(group[comparison])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparisons", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(json.loads(args.comparisons.read_text(encoding="utf-8"))), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
