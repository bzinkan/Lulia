"""Grade-specific links for missing, disputed or unchecked state lists."""
from functools import lru_cache
import json
from pathlib import Path
from urllib.parse import urlsplit

from src.lms_agents.tools.standards_match import STATE_NAMES, STANDARDS_SUBJECTS
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE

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


# The files are pinned for other grades. A printed error or a course boundary
# still prevents comparison here. Give teachers the physical pages to inspect.
_OREGON_SECONDARY = (107, 106, "Oregon prints 11-12.RL.9 in both reading tables. Check which text type you need.")
_KANSAS_COURSES = (63, 62, "Check your math course and sequence. Some standards span several years or apply to every course.")
_CHECK_PAGES = {
    "or-ela-2019": {
        "2": (34, 29, "Oregon prints K.L.2 under grade 2 and prints the phonics code as 2RF.3a. Check both labels."),
        "5": (58, 57, "Oregon prints 5.RL.9 for both informational text and literature. Check the task before selecting."),
        "11": _OREGON_SECONDARY,
        "12": _OREGON_SECONDARY,
    },
    "sd-ela": {
        "6": (37, 31, "South Dakota prints 5.RI.5 between 6.RI.4 and 6.RI.6. Check the grade 5 entry before using it."),
    },
    "tn-ela-2019": {
        "K": (7, None, "Tennessee prints 2.F.L.PC.1 in the kindergarten row. Check the grade and code with your school."),
        "1": (35, None, "The sentence for 1.RI.CS.6 ends mid-phrase. Check your school’s full wording."),
        "3": (36, None, "The last line of 3.RI.IKI.7 is clipped. Check the full wording before using it."),
        "4": (36, 9, "Check the ending of 4.RI.IKI.7. The phonics table also prints 5.FL.PWR.3 in both grades 4 and 5."),
        "5": (61, 9, "Check the last line of 5.W.TTP.3. The phonics table prints 5.FL.PWR.3 in both grades 4 and 5."),
        "6": (34, 38, "Check the ending of 6.RL.CS.5 and the wording of 6.RI.IKI.8 against your school’s copy."),
        "7": (36, None, "The last word of 7.RL.IKI.7 is clipped. Check your school’s full wording."),
    },
    "al-social-2024": {
        "12": (116, 122, "United States Government and Economics both start at 1. Check the course before choosing a code."),
    },
    "ks-math-2025": {grade: _KANSAS_COURSES for grade in ("9", "10", "11")},
}


def _check_pages(state, grade, subject):
    if (state, grade, subject) in REFERENCE:
        return None
    for name, grades in _CHECK_PAGES.items():
        publication = PUBLICATIONS[name]
        if publication.state == state and publication.subject == subject and grade in grades:
            page, other, note = grades[grade]
            guide = {"url": f"{publication.url}#page={page}", "note": note}
            if other is not None:
                guide["compare_page"] = other
            return guide
    return None


# A link alone confers no verification. Show it only where the picker has no state list.
_GUIDES = {
    ("AK", "Social Studies"): "https://education.alaska.gov/standards/social",
    ("MA", "Social Studies"): "https://www.doe.mass.edu/frameworks/hss/2018-12.pdf",
    ("MN", "Math"): "https://education.mn.gov/MDE/dse/stds/Math",
    ("NH", "Social Studies"): "https://www.education.nh.gov/sites/g/files/ehbemt326/files/inline-documents/standards-socialstudies-framework.pdf?2",
    ("OR", "Social Studies"): "https://www.oregon.gov/ode/educator-resources/standards/socialsciences/pages/default.aspx",
}


# One-based PDF pages, including front matter. These are navigation aids only.
# Alaska uses side-by-side columns, Kentucky prints two introductory pages
# before page 1, and Virginia numbers its cover in the page sequence.
_ELA_PAGES = {
    "AK": ("https://education.alaska.gov/akstandards/ela/Adopted_ELA.pdf",
           (20, 20, 20, 22, 22, 22, 49, 49, 49, 51, 51, 51, 51)),
    "KY": ("https://www.education.ky.gov/curriculum/standards/kyacadstand/Documents/"
           "Kentucky_Academic_Standards_for_Reading_and_Writing_2025.pdf",
           (23, 51, 80, 109, 139, 169, 202, 230, 259, 291, 291, 320, 320)),
    "VA": ("https://www.doe.virginia.gov/home/showpublisheddocument/53643/639050229877730000",
           (12, 19, 26, 32, 39, 46, 53, 60, 67, 75, 82, 90, 98)),
}


def _ela_guide(state, grade):
    url, pages = _ELA_PAGES[state]
    page = pages[GRADES.index(grade)]
    group = grade
    if state in {"AK", "KY"}:
        group = {"9": "9–10", "10": "9–10", "11": "11–12", "12": "11–12"}.get(grade, grade)
    label = "kindergarten" if group == "K" else f"grades {group}" if "–" in group else f"grade {group}"
    if state == "AK":
        note = (f"Alaska’s 2012 literature table starts on PDF page {page} for this group. "
                f"Use the {label} column. Other strands are listed on PDF page 3.")
    elif state == "KY":
        note = (f"Kentucky’s October 2025 reading and writing guide lists the strands for {label} "
                f"on PDF page {page}. Confirm the edition your school uses.")
    else:
        note = f"Virginia’s 2024 English standards for {label} begin on PDF page {page}."
    return {"url": f"{url}#page={page}", "note": note}


@lru_cache(maxsize=1)
def _notes():
    return exceptions()


def agency_note(state, grade, subject, status):
    if grade not in GRADES or status not in {"unavailable", "national_fallback", "ambiguous", "unverified"}:
        return None
    if record := _notes().get((state, grade, subject)):
        return {"url": record["agency_url"], "note": record["reason"]}
    if status in {"ambiguous", "unverified"}:
        return _check_pages(state, grade, subject)
    if subject == "ELA" and state in _ELA_PAGES:
        return _ela_guide(state, grade)
    if url := _GUIDES.get((state, subject)):
        message = "Check the state publication for this class. You can also upload your own standards."
        if (state, grade, subject) == ("OR", "K", "Social Studies"):
            url = ("https://www.oregon.gov/ode/educator-resources/standards/Documents/"
                   "Oregon%20Social%20Science%202025%20Standards%20-%20Kindergarten.pdf#page=10")
            message = "Oregon prints K.G.GR.2 twice with different wording. Check both statements with your district."
        return {"url": url, "note": message}
    return None
