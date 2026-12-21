"""Official next steps for lists that have no selectable state copy."""
from functools import lru_cache
import json
from pathlib import Path
from urllib.parse import urlsplit

from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS
from src.lms_agents.tools.standards_sources import REFERENCE

EXCEPTIONS = Path(__file__).resolve().parents[1] / "config" / "standards_exceptions"
GRADES = ("K", *(str(n) for n in range(1, 13)))


def exceptions(directory=EXCEPTIONS):
    """A download error is never a curriculum exception. Only explicit agency decisions belong here."""
    result = {}
    for file in sorted(directory.glob("*.json")):
        for row in json.loads(file.read_text("utf8")):
            state, subject, grades = row["state"], row["subject"], row["grades"]
            reason, link = row["reason"].strip(), urlsplit(row["agency_url"])
            if (state not in STATE_NAMES or state != file.stem or subject not in STANDARDS_SUBJECTS.values()
                    or not isinstance(grades, list) or not grades or not reason
                    or link.scheme != "https" or not link.hostname or link.username or link.password):
                raise ValueError(f"Invalid agency explanation in {file.name}")
            for grade in grades:
                key = state, grade, subject
                if grade not in GRADES or key in REFERENCE or key in result:
                    raise ValueError(f"Duplicate, indexed or invalid exception {key}")
                result[key] = row
    return result


# A link alone confers no verification. Show it only where the picker has no state list.
_GUIDES = {
    ("AK", "Social Studies"): "https://education.alaska.gov/standards/social",
    ("AK", "ELA"): "https://education.alaska.gov/standards/english-language-arts",
    ("KY", "ELA"): "https://content.govdelivery.com/accounts/KYDE/bulletins/4174283",
    ("MA", "Social Studies"): "https://www.doe.mass.edu/frameworks/hss/2018-12.pdf",
    ("MN", "Math"): "https://education.mn.gov/MDE/dse/stds/Math",
    ("NH", "Social Studies"): "https://www.education.nh.gov/sites/g/files/ehbemt326/files/inline-documents/standards-socialstudies-framework.pdf?2",
    ("OR", "Social Studies"): "https://www.oregon.gov/ode/educator-resources/standards/socialsciences/pages/default.aspx",
    ("VA", "ELA"): "https://www.doe.virginia.gov/teaching-learning-assessment/k-12-standards-instruction/english-reading-literacy/standards-of-learning",
}


@lru_cache(maxsize=1)
def _notes():
    return exceptions()


def agency_note(state, grade, subject, status):
    if grade not in GRADES or status not in {"unavailable", "national_fallback", "ambiguous", "unverified"}:
        return None
    if record := _notes().get((state, grade, subject)):
        return {"url": record["agency_url"], "note": record["reason"]}
    if status not in {"unavailable", "national_fallback"}:
        return None
    if url := _GUIDES.get((state, subject)):
        message = "Check the state publication for this class. You can also upload your own standards."
        if (state, grade, subject) == ("OR", "K", "Social Studies"):
            url = ("https://www.oregon.gov/ode/educator-resources/standards/Documents/"
                   "Oregon%20Social%20Science%202025%20Standards%20-%20Kindergarten.pdf#page=12")
            message = "Oregon prints K.G.GR.2 twice with different wording. Check both statements with your district."
        return {"url": url, "note": message}
    return None
