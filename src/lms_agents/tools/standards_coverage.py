"""Edition-specific review of the exact standards a teacher can see.

A raw import is not a review. Per-list receipts and agency batch spot checks
bind their edition and database IDs. Source or content changes invalidate them.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import hashlib
import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

from src.lms_agents.tools.grade_levels import grade_label, grade_span, grade_to_int
from src.lms_agents.tools.standards_batches import approved_batch, matches_active_batch
from src.lms_agents.tools.standards_sources import (
    PUBLICATIONS, REFERENCE, SOURCE_HOLDS, canonical_code, comparison, page_hold, wording_digest,
)


def read_reviews(path):
    """A second decision for the same sampled code must never overwrite a failure."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate key in the standards review file.")
        return result

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict) or any(not isinstance(value, dict) for value in data.values()):
        raise ValueError("Expected an object of standards review records.")
    return data


@lru_cache(maxsize=1)
def reviews():
    path = Path(__file__).resolve().parents[1] / "config" / "standards_reviews.json"
    try:
        return read_reviews(path)
    except (OSError, ValueError):
        logging.getLogger(__name__).error("Invalid or missing review file. State lists are unchecked.")
        return {}


def digest(state, grade, subject, standards, source_url="", edition=""):
    fields = ("framework_id", "framework_name", "standard_id", "code", "description", "grade_level",
              "strand", "topic", "tier", "state_code", "subject")
    content = [{field: row.get(field) for field in fields} for row in standards]
    content.sort(key=lambda row: (str(row["code"]), str(row["standard_id"])))
    payload = [state, grade, subject, source_url, edition, content]
    if name := REFERENCE.get((state, grade, subject)):
        # An agency can replace a file in place without changing the URL or year.
        payload.append(PUBLICATIONS[name].sha256)
        if companion := PUBLICATIONS[name].companion_sha256:
            payload.append(companion)
    data = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _prose_spacing(text):
    # Restrict punctuation folding to apostrophes inside words and a
    # detached final period after a word. Primes, quotes and decimals stay exact.
    text = re.sub(r"(?<=[a-zA-Z])’(?=[a-z])", "'", text)
    return re.sub(r"(?<=[a-z]) +\.$", ".", text)


def _same_printed_words(first, texts):
    # Only the documented pairs within the named strand and grade. Never
    # remove spaces, dashes, or other operators throughout an expression.
    pairs = {
        ("ID", "Math", "5", "5.MD.C"): ("Geometric measurement: Understand concepts", "Geometric measurement: understand concepts"),
        ("ID", "Math", "8", "8.G.A"): ("trans- parencies", "transparencies"),
        ("ID", "Science", "4", "LS1-4-2"): ("differentways.", "different ways."),
        ("RI", "Math", "1", "1.G.A.2"): ("quarter- circles", "quarter-circles"),
        ("RI", "Math", "K", "K.CC.B.5"): ("number from 1—20,", "number from 1–20,"),
        ("LA", "Math", "K", "K.NBT.A"): ("numbers 11—19 to", "numbers 11–19 to"),
        ("PA", "Math", "6", "M06.A-N.3.1.2"): ("– ( – 3) = 3;", "–(–3) = 3;"),
        ("MO", "Math", "5", "5.GM.A"): ("two- and three- dimensional", "two-and three-dimensional"),
    }
    key = (first["state_code"], first["subject"], first["grade_level"],
           first["code"].removeprefix("CCSS.Math.Content."))
    if key not in pairs:
        return False
    before, after = pairs[key]
    return any(text.count(before) == 1 and text.replace(before, after) in texts for text in texts)


_ID_SCIENCE_PUNCTUATED = "61465f09864d857a5db138c2b2d5ee02ae9c9731238dcf808fcadc3940783937"


def prefer_catalog_punctuation(row):
    """Break a display tie only. The conflict and publication checks still use both copies."""
    return (row.get("state_code") == "ID" and row.get("code") == "ESS3-5-1"
            and row.get("grade_level") == "5" and row.get("subject") == "Science"
            and row.get("tier") == "state" and row.get("domain") == "Earth and Space Sciences"
            and not row.get("uploaded_by") and not row.get("course_id")
            and wording_digest(row.get("description") or "") == _ID_SCIENCE_PUNCTUATED)


# Some duplicated legacy rows display two strand titles. Recognize the
# observed titles and both complete texts together. The readable fixtures
# are in test_standards_catalog_typography.py. No publication match is implied.
_CATALOG_PAIRS = {
    ("IA", "7", "Science", "MS-ESS1-4"): {
        ("Earth's Place in the Universe",
         "5462deb0e2e02ec57bcacd4eda18109b6700c7eef884ef9f6a542f54a9cd4604"),
        ("Earth and Space Sciences",
         "3e66c394d446a0c974ee44a93127def96256ce27df945a5b1436dd6b88e9523a"),
    },
    ("ID", "5", "Science", "ESS3-5-1"): {
        ("Earth and Space Sciences",
         "669b79247192808e3f7503820222d8cd1f7d73f8928662506716a6f18485a0f3"),
        ("Earth and Space Sciences",
         _ID_SCIENCE_PUNCTUATED),
    },
    ("ID", "K", "Social Studies", "K.SS.4.2.3"): {
        ("Civics and Government",
         "196256e42e0ab69ec45adcab6b15582d358e6a6c278f4d937dffc66e038fb5ee"),
        ("Social Studies",
         "11f7dadd4a71ffa42f9946d0138c054b8bec090544191be62a3809c11edf6de3"),
    },
    ("KY", "6", "Social Studies", "6.H.CH.1"): {
        ("Grade 6 (Development of Civilizations)",
         "c9650ac1cbc1911b43e56d3eb4331c85393c3e33382d1e7a8fb71eaa63c290f3"),
        ("Grade 6: Development of Civilizations",
         "44fc0a1328d756083e14cbd55cb06fec5c49f26e2ad25acacd7b12e0f2ee2879"),
    },
    ("MD", "2", "Math", "2.OA.B"): {
        ("Operations & Algebraic Thinking",
         "88244375e6482f8f556e1f525643ae64a7998da39f085b2c8ac6a50faf647595"),
        ("Operations And Algebraic Thinking",
         "1b1d82b50ded9078526d914ac9704b468fc5b0be166ff78cb12824e1e8de897c"),
    },
    ("WY", "3", "Math", "3.NF.F"): {
        ("Number and Operations – Fractions",
         "063448aeeeaa3e40004bfbe862535ee5f54ebbeb7890b61f29121499d568741f"),
        ("Number And Operations - Fractions",
         "2d44ff3786f3ac4bf856799ad3da8446c7cbbf79dfecdb335bca858719c3b6ef"),
    },
}


def _catalog_pair(rows, codes):
    if len(rows) != 2 or str(rows[0]["standard_id"]) == str(rows[1]["standard_id"]):
        return False
    first = rows[0]
    key = first["state_code"], first["grade_level"], first["subject"], first["code"].rstrip("\u00a0")
    pair = _CATALOG_PAIRS.get(key)
    if not pair:
        return False
    # The second Iowa display label has a trailing nonbreaking space.
    expected = {key[3], key[3] + "\u00a0"} if key[0] == "IA" else {key[3]}
    return codes == expected and {(r["domain"], wording_digest(r["description"])) for r in rows} == pair


def same_public_prose(rows):
    """Recognize narrowly equivalent printed copies in the same public strand.

    Apply only the documented typographic conventions or a pair of pinned
    legacy copies. Keep row IDs, wording, numeric values and review digests intact.
    """
    if len(rows) < 2:
        return False
    first = rows[0]
    scope = ("state_code", "subject", "grade_level", "framework_id")
    if not all(str(first.get(k) or "").strip() for k in (*scope, "domain")):
        return False
    if not first.get("code") or any(not r.get("domain") or not r.get("code") for r in rows):
        return False
    from src.lms_agents.tools.standards_sources import source_disagreement

    texts = set()
    for row in rows:
        if (row.get("tier") != "state" or row.get("uploaded_by") is not None
                or row.get("course_id") or not row.get("standard_id")
                or any(row.get(k) != first[k] for k in scope) or source_disagreement(row)):
            return False
        texts.add(" ".join((row.get("description") or "").split()))
    if len(texts) != 2:
        return False
    codes = {r["code"] for r in rows}
    if _catalog_pair(rows, codes):
        return True
    domains = {_prose_spacing(" ".join(r["domain"].split())) for r in rows}
    if len(domains) != 1:
        return False
    if len(codes) != 1:
        # A Common Core prefix may accompany only the documented pairs below.
        plain = first["code"].removeprefix("CCSS.Math.Content.")
        if first["subject"] != "Math" or codes != {plain, "CCSS.Math.Content." + plain}:
            return False
        return _same_printed_words(first, texts)
    if len({_prose_spacing(text) for text in texts}) == 1 or _same_printed_words(first, texts):
        return True
    short, long = sorted(texts, key=len)
    return long == short + "." and len(short.split()) >= 5 and bool(re.search(r" [a-z]{4,}$", short))


def conflicting_codes(standards, raw_rows):
    """Inspect identities before the cleaner chooses its representative row."""
    from src.lms_agents.tools.standards_match import code_key

    kept = {code_key(row["code"]) for row in standards}
    variants = {}
    for row in raw_rows:
        key = code_key(row["code"])
        if key in kept:
            variants.setdefault(key, []).append(row)
    conflicts = []
    for key, rows in variants.items():
        if len(rows) < 2:
            continue
        meanings = {(str(row.get("framework_id")), " ".join((row.get("description") or "").split()))
                    for row in rows}
        if len(meanings) > 1 and not same_public_prose(rows):
            conflicts.append(key)
    return sorted(conflicts)


def _edition_print_forms(name, code, text):
    """Only restore attested typography before comparing the entire printed objective."""
    if name == "la-math-2017":
        # Only the literal Louisiana row can win. Compare the complete printed
        # sentence after the specific glyph change, including every number.
        if code == "K.MD.A.2":
            yield text.replace('"more of"/"less of"', '“more of”/“less of”')
        elif code == "1.OA.C.6":
            yield text.replace(" - ", " – ")
        elif code == "4.NF.A.2":
            yield text.replace("such as ½.", "such as 1/2.")
        elif code == "4.OA.A.1":
            yield text.replace("35 = 5 × 7", "35 = 5 x 7")
    elif name == "ky-science-2022":
        if code == "HS-LS2-8":
            yield text.replace("species' chances", "species’ chances")
        if code == "7-PS1-6" and text.endswith("energy.*"):
            yield text[:-1]
    elif name == "ia-science-2025" and code == "1-PS4-2":
        yield text.replace("evidencebased account", "evidence-based account")
    elif name == "oh-science-2018":
        yield re.sub(r"(?<=[a-zA-Z])'(?=[a-z])", "’", text)
    elif name == "oh-math-2017" and code == "K.CC.4" and text.endswith("one larger"):
        yield text.replace("object.b. ", "object. b. ").replace("counted.c. ", "counted. c. ") + "."
    elif name == "wv-math-2024" and code == "M.K.16":
        yield text.replace('"more of" or "less of"', '“more of” or “less of”')
    elif name == "nj-science-2026" and code in {"MS-ESS3-5", "5-ESS3-1"}:
        # The NJ climate marker is a publication annotation. Never add climate language.
        if code == "5-ESS3-1":
            text = text.replace("Earth's resources, environment, and", "Earth’s resources, environment and")
        yield text + " 🌱"
    elif name == "wa-ngss-2013":
        # Bracketed Washington teaching annotations follow a complete
        # printed statement. Keep them on the selected classroom copy.
        marker = {"5-ESS2-2": " [ESE]", "4-ESS3-1": " [ESE]", "MS-ESS2-5": " [Climate] [ESE]"}.get(code)
        if marker and text.endswith("." + marker):
            yield text.removesuffix(marker)
    elif name == "tx-math-2012-a" and code == "4.1" and text.endswith("mathematical understanding"):
        yield text + "."
    elif name == "ga-social" and code == "SS3E1":
        # The Georgia CASE export stores SS3E1.a–d as separate elements.
        # The legacy row appends all four in order. Require the exact list
        # from the pinned file, then compare the entire parent statement.
        stem, marker, items = text.partition("<ul>")
        if (marker and PUBLICATIONS[name].sha256 ==
                "151c7afc75ce085c104b83ce27d10364cab69007fd1113c5ca1d895fd7dbfb1a"
                and wording_digest(marker + items) ==
                "8a66bd58a0e75691c557e7779d98b8ed4846e15c3a6cdd029bd0bba0469be3f9"):
            yield stem
    elif name == "tx-ela-2017-a" and code in {"1.4", "3.4", "4.4", "5.4"}:
        yield text.replace("fluency rate, accuracy, and prosody when", "fluency (rate, accuracy, and prosody) when")
    elif name in {"tx-math-2012-a", "tx-math-2012-b"} and text.startswith("The student applies "):
        if text.endswith(("properties", "rational numbers", "place value")):
            yield text + "."
    elif name == "or-math-2021" and code == "4.OA.A.3":
        yield text.replace("whole-number answers", "whole- number answers")
    elif name == "or-math-2021" and code == "6.NS.B.4":
        yield text.replace("numbers 1–100 with", "numbers 1– 100 with")


def _legacy_print_forms(name, text):
    """Reconstruct only documented display conventions. Always compare the entire result."""
    if name == "ok-ela-2021" and re.match(r"^[A-Z][a-z]+ ", text):
        yield "Students will " + text[0].lower() + text[1:]
    if name in {"tx-science-2021-a", "tx-science-2021-b", "tx-social-2022-a", "tx-social-2022-b"}:
        intro = " The student is expected to:"
        if text.startswith(("The student ", "The student, for at least ")) and text.endswith(intro):
            yield text.removesuffix(intro)
    if name == "tn-social-2017" and re.search(r" [a-z]{3,}$", text):
        yield text + "."
    if name in {"tn-social-2017", "wa-ngss-2013", "ky-science-2022", "ga-science",
                "ks-ela-vertical-2025", "ma-ela-2017", "wv-ela-2020", "mo-ela-2016", "ok-ela-2021"}:
        # Within words only. Do not modify primes, quotes, hyphens or arithmetic.
        corrected = re.sub(r"(?<=[a-zA-Z])'(?=[a-z])", "’", text)
        if corrected != text:
            yield corrected


def publication_choice(state, grade, subject, candidates):
    """Resolve only the printed code and wording within one public framework and grade.

    Search can group a national spelling with a state code. Never infer that
    two objectives are equivalent or that a sentence identifies an edition.
    """
    grade = grade_label(grade)
    name = REFERENCE.get((state, grade, subject))
    source = PUBLICATIONS.get(name)
    if not source or not source.wording or len(candidates) < 2:
        return None
    scopes = {(r.get("framework_id"), r.get("grade_level")) for r in candidates}
    if len(scopes) == 1:
        framework, label = next(iter(scopes))
    elif (name == "wy-social-2018" and grade in {"6", "7", "8"}
          and {g for _, g in scopes} == {"5-8", "6-8"} and len(scopes) == 2
          and len({f for f, _ in scopes}) == 1 and len({r.get("code") for r in candidates}) == 1):
        # An older Wyoming band starts one year earlier. Only the printed
        # 6–8 band may win, and only on an exact, unique text match below.
        code = canonical_code(candidates[0].get("code"))
        if (any(r.get("course_id") for r in candidates)
                or {g for g, codes in source.codes.items() if code in codes} != {"6", "7", "8"}):
            return None
        framework, label = candidates[0]["framework_id"], "6-8"
    elif (state, grade, subject) == ("WV", "9", "Math"):
        # Typed requests recheck this proposal against state_selection.
        from src.lms_agents.tools.west_virginia_math import proposed_choice
        return proposed_choice(name, source, candidates)
    elif (name == "ok-ela-2021" and {g for _, g in scopes} == {grade, "6-12"}
          and len({f for f, _ in scopes}) == 1 and len({r.get("code") for r in candidates}) == 1):
        # The legacy band overlaps a single-grade copy. Compare only the
        # literal identifier in its unique printed grade. Do not relabel
        # the winning row or allow an alias or a second edition to break a tie.
        from src.lms_agents.tools.standards_scope import oklahoma_ela_grade
        if any(r.get("course_id") or (r["grade_level"] == "6-12" and oklahoma_ela_grade(r) != grade)
               for r in candidates):
            return None
        framework, label = candidates[0]["framework_id"], grade
    else:
        return None
    span = grade_span(label)
    if not framework or not span or not span[0] <= grade_to_int(grade) <= span[1]:
        return None
    if any(r.get("tier") != "state" or r.get("state_code") != state or r.get("subject") != subject
           or r.get("uploaded_by") is not None or not r.get("standard_id") for r in candidates):
        return None
    codes = {str(r.get("code") or "").strip() for r in candidates}
    index = source.wording.get(grade, {})
    if len(codes) == 1:
        printed = canonical_code(codes.pop())
    else:
        from src.lms_agents.tools.standards_match import code_key, NGSS_KEY_RE
        keys = {code_key(c) for c in codes}
        if len(keys) != 1:
            return None
        key = keys.pop()
        published = [c for c in index if code_key(c) == key]
        if len(published) != 1:
            return None
        printed = published[0]
        spellings = {canonical_code(c) for c in codes}
        if subject == "ELA":
            if spellings != {printed, "CCSS.ELA-LITERACY." + printed}:
                return None
        elif subject == "Math":
            if (not re.fullmatch(r"(?:K|[1-8])\.[A-Z]+\.[A-Z]\.\d+", printed)
                    or spellings != {printed, "CCSS.MATH.CONTENT." + printed}):
                return None
        elif subject == "Science":
            if not re.fullmatch(NGSS_KEY_RE, key) or not all(c.replace(".", "-") == key for c in spellings):
                return None
        else:
            return None
    if printed in SOURCE_HOLDS.get(name, ()) or any(page_hold(r) for r in candidates):
        return None
    matches = [r for r in candidates if canonical_code(r["code"]) == printed
               and wording_digest(r.get("description")) == index.get(printed)]
    if (not matches and printed in index and len(scopes) == 1
            and (name in {"or-math-2021", "la-math-2017"} or len({r["code"] for r in candidates}) == 1)
            and {g for g, group in source.codes.items() if printed in group}
            == {str(i) if i else "K" for i in range(span[0], span[1] + 1)}
            and not any(r.get("course_id") for r in candidates)):
        # These states also import Common Core spellings. Only the original state
        # identifier can match, even if the alias has the expected statement.
        matches = [r for r in candidates if r["code"] == printed
                   and any(wording_digest(form) == index[printed]
                           for form in _edition_print_forms(name, printed, " ".join((r.get("description") or "").split())))]
    if (not matches and printed in index and len({r["code"] for r in candidates}) == 1
            and not any(r.get("course_id") for r in candidates)):
        # Only recover a unique public row. Never use typography to break an
        # exact tie or resolve two spellings, different editions or grade bands.
        # The result retains its original wording. source_matches prevents
        # these imported lists from acquiring either kind of approval.
        matches = [r for r in candidates if r["grade_level"] == label
                   and any(wording_digest(form) == index[printed]
                           for form in _legacy_print_forms(name, " ".join((r.get("description") or "").split())))]
    if len(matches) != 1 or (name == "wy-social-2018" and matches[0]["grade_level"] != label):
        return None
    return matches[0]


def state_selection(state, grade, subject, rows, *, counts=None):
    """Apply the same source comparison in the audit, Curriculum and new planning lists."""
    from src.lms_agents.tools.curriculum_units import clean_standards
    from src.lms_agents.tools.standards_match import code_key

    from src.lms_agents.tools.standards_scope import prepare_state_rows, repeated_labels

    rows = prepare_state_rows(state, grade, subject, rows, counts)
    cleaned = clean_standards(rows, subject)
    labels = repeated_labels(state, grade, subject, rows, cleaned)
    if labels:
        removed = sorted({code_key(r["code"]) for r in cleaned} & labels)
        if counts is not None and removed:
            counts["legacy_labels"] = len(removed)
            counts["legacy_label_keys"] = removed
        cleaned = [r for r in cleaned if code_key(r["code"]) not in labels]
    conflicts = conflicting_codes(cleaned, rows)
    # Reconcile identical skills and structurally duplicated headings in the
    # imported copy. These decisions are never agency publication matches.
    accepted = {}
    if conflicts:
        from src.lms_agents.tools.standards_import_copies import import_choices
        choices = import_choices(state, grade_label(grade), subject, rows, conflicts)
        if choices:
            eligible = clean_standards(rows, subject, preferred_ids=set(choices.values()))
            accepted = {code_key(r["code"]): r for r in eligible
                        if choices.get(code_key(r["code"])) == r["standard_id"]}
            cleaned = [accepted.get(code_key(r["code"]), r) for r in cleaned]
            conflicts = [k for k in conflicts if k not in accepted]
    if not conflicts or (state, grade_label(grade), subject) not in REFERENCE:
        return cleaned, conflicts, []
    variants = {key: [] for key in conflicts}
    for row in rows:
        key = code_key(row["code"])
        if key in variants:
            variants[key].append(row)
    if (state, grade_label(grade), subject) == ("WV", "9", "Math"):
        from src.lms_agents.tools.west_virginia_math import matching_courses
        allowed = matching_courses(rows, variants)
        variants = {k: group for k, group in variants.items()
                    if k in allowed or len({r.get("grade_level") for r in group}) == 1}
    preferred = {str(choice["standard_id"]): key for key, group in variants.items()
                 if (choice := publication_choice(state, grade, subject, group))}
    from src.lms_agents.tools.standards_leaf_copies import repeated_leaf_choices
    preferred.update(repeated_leaf_choices(state, grade, subject, rows, variants))
    if not preferred:
        return cleaned, conflicts, []
    # Never reintroduce a heading, practice, support or excluded lettered part.
    selected = clean_standards(rows, subject, preferred_ids=set(preferred))
    if accepted:
        selected = [accepted.get(code_key(r["code"]), r) for r in selected]
    resolved = {preferred[r["standard_id"]] for r in selected if r["standard_id"] in preferred}
    selected = [r for r in selected if code_key(r["code"]) not in labels
                and (code_key(r["code"]) not in resolved or r["standard_id"] in preferred)]
    return selected, sorted(set(conflicts) - resolved), sorted(resolved)


def classroom_coverage(state, grade, subject, standards, *, course=None, conflicts=None,
                       source_matches=None, cursor=None):
    """Explain differences next to the displayed codes without saving flags in lesson content."""
    from src.lms_agents.tools.standards_match import code_key

    review = coverage_for(state, grade, subject, standards, course=course, conflicts=conflicts,
                          source_matches=source_matches)
    if not course and not review.get("publication"):
        from src.lms_agents.tools.standards_guidance import agency_note
        if note := agency_note(state, grade_label(grade), subject, review["status"]):
            review["agency_note"] = note
    if review["status"] == "spot_checked":
        # One list alone cannot establish that the other sampled grades
        # still belong to the reviewed batch. Keep showing the codes on drift.
        if cursor is None or not matches_active_batch(cursor, state, reviews()["state_batches"][state]):
            review = coverage_for(state, grade, subject, standards, receipts={})
    if source_matches:
        matched = set(source_matches)
        review["source_matches"] = [r["code"] for r in standards if code_key(r["code"]) in matched]
    if course or review["status"] not in {"ambiguous", "unverified"}:
        return review
    publication = review.get("publication", {})
    contested = set(publication.get("source_disagreements", ()))
    held = set(publication.get("source_review", ()))
    changed = set(publication.get("different_wording", ()))
    extra = set(publication.get("unexpected", ()))
    blocked = set(review.get("conflicting_codes", ()))
    checks = {}
    pages = {}
    for row in standards:
        code = row["code"]
        if row.get("tier") != "state" or row.get("state_code") != state:
            continue
        if note := page_hold(row):
            pages[code] = note
        if code_key(code) in blocked:
            checks[code] = "conflict"
        elif note:
            checks[code] = "review"
        elif canonical_code(code) in contested:
            checks[code] = "sources"
        elif canonical_code(code) in held:
            checks[code] = "review"
        elif canonical_code(code) in changed:
            checks[code] = "wording"
        elif canonical_code(code) in extra:
            checks[code] = "other"
    if pages:
        review["review_pages"] = pages
    return {**review, "code_checks": checks} if checks else review


def coverage_for(state, grade, subject, standards, *, receipts=None, course=None, conflicts=None, source_matches=None):
    """Used both by Curriculum and the read-only operator report. No student or teacher data."""
    grade = grade_label(grade)
    key = f"{state}/{grade}/{subject}" + (f"/{course}" if course else "")
    base = {"key": key, "count": len(standards)}
    publication = None
    if not course and all(r.get("tier") == "state" and r.get("state_code") == state for r in standards):
        publication = comparison(state, grade, subject, (r["code"] for r in standards), rows=standards)
        if publication:
            base["publication"] = publication
    if not standards:
        return {**base, "status": "unavailable"}
    if source_matches:
        base["source_matches"] = source_matches
    if conflicts:
        return {**base, "status": "ambiguous", "conflicting_codes": conflicts}
    tiers = {row.get("tier") for row in standards}
    if tiers == {"national"}:
        if not course and (reference := comparison(state, grade, subject, ())):
            base["publication"] = reference
        return {**base, "status": "national_fallback"}
    if tiers == {"custom"}:
        return {**base, "status": "custom"}
    if tiers != {"state"} or any(r.get("state_code") != state for r in standards):
        return {**base, "status": "mixed"}
    receipts = reviews() if receipts is None else receipts
    record = receipts.get(key) or {}
    batches = receipts.get("state_batches", {})
    batch = batches.get(state) if isinstance(batches, dict) else None
    candidate = (publication and isinstance(batch, dict)
                 and all(r.get("framework_id") == batch.get("framework_id")
                         and r.get("framework_name") == batch.get("title")
                         and r.get("subject") == subject and r.get("uploaded_by") is None
                         and not r.get("course_id") for r in standards))
    url = publication["source_url"] if candidate else str(record.get("source_url") or "").strip()
    edition = publication["edition"] if candidate else str(record.get("edition") or "").strip()
    value = digest(state, grade, subject, standards, url, edition)
    base.update(status="unverified", digest=value)
    if source_matches or (not course and any(page_hold(r) for r in standards)):
        # A comparison may guide new work but it never authorizes a mixed import.
        return base
    # An exact list of codes is necessary but never sufficient. Reviews for
    # an unrelated source or edition cannot attest to this agency publication.
    if publication and (
            publication["missing"] or publication["unexpected"] or publication.get("different_wording")
            or publication.get("source_disagreements") or publication.get("source_review")
            or (publication.get("wording_available") and publication.get("matching_wording") != len(standards))
            or publication["expected"] != len(standards)
            or publication["source_url"] != url or publication["edition"] != edition):
        return base
    if not url.startswith("https://") or not edition:
        return base
    try:
        source = urlsplit(url)
    except ValueError:
        return base
    if (not source.hostname or source.username or source.password
            or not all(r.get("framework_id") and r.get("standard_id") and r.get("description") for r in standards)):
        return base
    if record:
        try:
            reviewed_at = date.fromisoformat(record.get("reviewed_at", ""))
        except (TypeError, ValueError):
            reviewed_at = None
        if (reviewed_at and reviewed_at <= date.today()
                and isinstance(record.get("reviewer"), str) and record["reviewer"].strip()
                and str(record.get("source_url") or "").strip() == url
                and str(record.get("edition") or "").strip() == edition and record.get("digest") == value):
            return {**base, "status": "verified", "source_url": url, "edition": edition,
                    "reviewed_at": reviewed_at.isoformat()}
    if (candidate and publication.get("matching_wording") == len(standards)
            and not any(canonical_code(r["code"]) in SOURCE_HOLDS.get(publication["id"], ()) for r in standards)
            and approved_batch(state, batch) and batch["lists"].get(key) == value):
        base.update(status="spot_checked", source_url=url, edition=edition, reviewed_at=batch["reviewed_at"])
    return base
