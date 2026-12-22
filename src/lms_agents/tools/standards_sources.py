"""Official, document-specific grade code lists. No downloaded text or teacher data.

Each reference is checked against pinned agency bytes by the offline checker.
Structured editions also compare per-code wording. A human still reviews scope,
grade placement and effective dates before any catalog can be approved.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import unicodedata


@dataclass(frozen=True)
class Publication:
    state: str
    subject: str
    edition: str
    url: str
    sha256: str
    pages: tuple[int, int] | None  # PDF page numbers, counting the cover as 1
    codes: dict[str, frozenset[str]]
    transition: str = ""
    guidance: str = ""
    suffix: str = "pdf"
    info_url: str = ""
    wording: dict[str, dict[str, str]] | None = None
    companion_sha256: str = ""


def _numbered(prefix, counts):
    return {f"{prefix}.{strand}.{n}" for strand, count in counts.items() for n in range(1, count + 1)}


def _math(prefix, rows):
    return {grade: frozenset(_numbered(prefix + grade, counts))
            for grade, counts in zip(("K", "1", "2", "3", "4", "5", "6", "7", "8"), rows, strict=True)}


_OH_MATH = _math("", (
    dict(CC=7, OA=5, NBT=1, MD=3, G=6),
    dict(OA=8, NBT=6, MD=4, G=3),
    dict(OA=4, NBT=9, MD=10, G=3),
    dict(OA=9, NBT=3, NF=3, MD=8, G=2),
    dict(OA=5, NBT=6, NF=7, MD=7, G=2),
    dict(OA=3, NBT=7, NF=7, MD=5, G=4),
    dict(RP=3, NS=8, EE=9, G=4, SP=5),
    dict(RP=3, NS=3, EE=4, G=6, SP=8),
    dict(NS=2, EE=8, F=5, G=9, SP=4),
))
# The publication reserves this number but explicitly marks it deleted on page 50.
_OH_MATH["7"] -= {"7.SP.4"}


def _fl_counts(**strands):
    return {f"{strand}.{n}": count for strand, counts in strands.items()
            for n, count in enumerate(counts, 1)}


_FL_MATH = _math("MA.", (
    _fl_counts(NSO=[4, 3, 2], AR=[3, 1], M=[3], GR=[5], DP=[1]),
    _fl_counts(NSO=[4, 5], FR=[1], AR=[2, 3], M=[2, 3], GR=[4], DP=[2]),
    _fl_counts(NSO=[4, 4], FR=[2], AR=[1, 2, 2], M=[3, 2], GR=[3, 2], DP=[2]),
    _fl_counts(NSO=[4, 4], FR=[3, 2], AR=[2, 3, 3], M=[2, 2], GR=[3, 4], DP=[2]),
    _fl_counts(NSO=[5, 7], FR=[4, 4], AR=[3, 2, 2], M=[2, 2], GR=[3, 2], DP=[3]),
    _fl_counts(NSO=[5, 5], FR=[1, 4], AR=[3, 4, 2], M=[1, 1], GR=[2, 1, 3, 2], DP=[2]),
    _fl_counts(NSO=[4, 3, 5, 2], AR=[4, 4, 5], GR=[3, 4], DP=[6]),
    _fl_counts(NSO=[2, 3], AR=[2, 2, 3, 5], GR=[5, 3], DP=[5, 4]),
    _fl_counts(NSO=[7], AR=[3, 3, 5, 3], F=[3], GR=[6, 4], DP=[3, 3]),
))


def _fl_ela(grade):
    n = 0 if grade == "K" else int(grade)
    counts = _fl_counts(R=[4, 4, 4 if n >= 6 else 3], C=[5, 1, 1, 1, 2], V=[3], F=[4 if n <= 5 else 0])
    codes = _numbered(f"ELA.{grade}", counts)
    if n == 0:
        codes -= {"ELA.K.R.1.2", "ELA.K.R.2.3", "ELA.K.C.5.2"}
    if n >= 2:
        codes -= {f"ELA.{grade}.F.1.1", f"ELA.{grade}.F.1.2"}
    if n >= 6:
        codes.remove(f"ELA.{grade}.C.1.1")
    return frozenset(codes)


def ohio_placeholders(revised):
    # A numbered slot can say “not applicable” or specify a later starting grade.
    ignored = {f"RL.{g}.8" for g in (*_OH_MATH, "9-10", "11-12")}
    ignored |= {f"W.{g}.{n}" for g in ("K", "1", "2") for n in (4, 9, 10)}
    ignored |= {"W.3.9", "L.K.3", "L.1.3"}
    if revised:
        ignored.add("RI.K.8")
    return ignored


def _oh_ela(grade, revised=False):
    n = 0 if grade == "K" else int(grade)
    band = grade if n < 9 else "9-10" if n < 11 else "11-12"
    counts = dict(RL=10, RI=10, W=10, SL=6, L=6)
    if n <= (8 if revised else 5):
        counts["RF"] = 4
    if revised and n <= 8:
        counts["WF"] = 3 if n <= 5 else 2
    codes = {f"{strand}.{band}.{i}" for strand, count in counts.items() for i in range(1, count + 1)}
    if n >= 2:
        codes -= {f"RF.{grade}.1", f"RF.{grade}.2"}
    return frozenset(codes - ohio_placeholders(revised))


_GRADES = (*_OH_MATH, "9", "10", "11", "12")
_TRANSITION = "Ohio’s revised K–8 ELA standards start in 2027–28. The 2026–27 school year is a transition year."
_GUIDANCE = "https://education.ohio.gov/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards"
PUBLICATIONS = {
    "oh-math-2017": Publication("OH", "Math", "2017",
        "https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/Mathematics/Ohio-s-Learning-Standards-in-Mathematics/MATH-Standards-2017.pdf.aspx?lang=en-US",
        "c856882ec60dfd9e332efc449714bb16d01489e7a69943df5eba7864775dc200", (10, 55), _OH_MATH),
    "oh-ela-2017": Publication("OH", "ELA", "2017",
        "https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards/ELA-Learning-Standards-2017.pdf.aspx?lang=en-US",
        "80154d6de8442b4ec95fd68df9acfdaf3cce821732741b613cd9bc9b9471d137", (15, 62),
        {g: _oh_ela(g) for g in _GRADES}, _TRANSITION, _GUIDANCE),
    "oh-ela-2026": Publication("OH", "ELA", "2026",
        "https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/English-Language-Art/English-Language-Arts-Standards/2026-Revised-ELA-Standards-K-12.pdf.aspx?lang=en-US",
        "47134ad5c37d8721966bb522ab34f11c8b7b12bd89e93cbd6ec0209c7624f8f5", (6, 71),
        {g: _oh_ela(g, True) for g in _OH_MATH}, _TRANSITION, _GUIDANCE),
    "fl-math-best": Publication("FL", "Math", "B.E.S.T. 2020",
        "https://cpalmsmediaprod.blob.core.windows.net/uploads/docs/standards/best/ma/mathbeststandardsfinal.pdf",
        "8767ed58e5c5b94992c444391c217f6ce121f03a36007deba0566ed3d7e0b0fc", (18, 100), _FL_MATH),
    "fl-ela-best": Publication("FL", "ELA", "B.E.S.T. 2025",
        "https://cdn.fldoe.org/core/fileparse.php/7539/urlt/elabeststandardsfinal.pdf",
        "27c1ee5138c07d8185bfc959b762b1c975f9667c23fbbd56aa507489f6e5332a", (27, 142),
        {g: _fl_ela(g) for g in _GRADES}),
}


def canonical_code(code):
    return str(code).strip().upper().replace("–", "-")


def wording_digest(description):
    # Only canonical Unicode and whitespace differences are ignored. The punctuation,
    # case and math symbols in a state's text can all carry instructional meaning.
    text = unicodedata.normalize("NFC", " ".join((description or "").split()))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _editions():
    path = Path(__file__).resolve().parents[1] / "config" / "standards_editions.json"
    for name, data in json.loads(path.read_text(encoding="utf-8")).items():
        wording = data.pop("wording")
        codes = {grade: frozenset(rows) for grade, rows in wording.items()}
        # For editions with a separately enumerated code list, require the wording
        # index to match it exactly. Retain the transition notice and source pages.
        previous = PUBLICATIONS.get(name)
        if previous:
            if previous.codes != codes or any(getattr(previous, key) != data[key]
                                              for key in ("state", "subject", "edition", "url", "sha256")):
                raise ValueError(f"{name}: publication metadata or grade codes changed")
            data.update(transition=previous.transition, guidance=previous.guidance)
        yield name, Publication(**data, pages=previous.pages if previous else None, codes=codes, wording=wording)


PUBLICATIONS.update(_editions())


def _adopted_science():
    """Bind one publisher's document to each independently documented adoption."""
    path = Path(__file__).resolve().parents[1] / "config" / "ngss_adoptions.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for state, (year, agency_url) in data["adoptions"].items():
        wording = {g: dict(index) for g, index in data["wording"].items()}
        transition = guidance = ""
        if state == "NH":
            transition = ("New Hampshire names the 2017 edition in Ed 306.36(b). "
                          "Compare the performance expectations with the state copy before use.")
            guidance = ("https://www.education.nh.gov/sites/g/files/ehbemt326/files/inline-documents/"
                        "standards-science.pdf")
        elif state == "WA":
            transition = ("Washington begins implementing revised science standards in 2027–28. "
                          "They are required in 2028–29. Check your district's edition.")
            guidance = "https://ospi.k12.wa.us/sites/default/files/2026-10/bulletin-035-26.pdf"
        yield f"{state.lower()}-ngss-{year}", Publication(
            state, "Science", f"NGSS (adopted {year})", data["url"], data["sha256"], None,
            {g: frozenset(index) for g, index in wording.items()}, info_url=agency_url, wording=wording,
            transition=transition, guidance=guidance)


def _adopted_common_core():
    """Each state must name the publisher's edition and retain its local adoption terms."""
    path = Path(__file__).resolve().parents[1] / "config" / "ccss_adoptions.json"
    for subject, data in json.loads(path.read_text(encoding="utf-8")).items():
        for state, (agency_url, transition) in data["adoptions"].items():
            wording = {g: dict(index) for g, index in data["wording"].items()}
            name = f"{state.lower()}-ccss-{subject.lower()}-2010"
            yield name, Publication(
                state, subject, data["edition"], data["url"], data["sha256"], None,
                {g: frozenset(index) for g, index in wording.items()},
                transition=transition, guidance=agency_url if transition else "",
                info_url=agency_url, wording=wording,
            )


PUBLICATIONS.update(_adopted_science())
PUBLICATIONS.update(_adopted_common_core())


# Deliberately separate the adopted next edition from the one used for comparisons.
# A calendar change must never switch a teacher's selected codes or authorize a release.
def _references(publications):
    references = {}
    for name, pub in publications.items():
        if name == "oh-ela-2026":
            continue
        for grade in pub.codes:
            key = pub.state, grade, pub.subject
            if key in references:
                raise ValueError(f"Conflicting publications for {key}: {references[key]} and {name}")
            references[key] = name
    return references


REFERENCE = _references(PUBLICATIONS)


# These STEELS statements differ from the corresponding State Board tables.
# Keep their printed identifiers in comparisons, but do not use them to decide
# between descriptions or to certify a list. See docs/STANDARDS_REVIEW.md.
SOURCE_DISAGREEMENTS = {
    # Oregon's assessment copy repeats RL.9, alters RI.2 and misprints L.4c.
    "or-ela-high-2019": frozenset({"9-10.RI.2", "9-10.RL.9", "9-10.RI.9", "9-10.L.4C"}),
    # KSDE's horizontal p.55 has W.6.10.g, missing in the vertical chart.
    "ks-ela-vertical-2025": frozenset({"W.6.10"}),
    # Both NJ documents assign two different expectations to each of these codes.
    "nj-social-2020": frozenset({"6.1.12.ECONEM.5.A", "6.2.12.ECONGE.1.A"}),
    "hi-social-2018": frozenset({"SS.K-2.5.3", "SS.6-8.5.1", "SS.6-8.5.4", "SS.9-12.1.1",
                                 "SS.9-12.4.2", "SS.9-12.5.4"}),
    "mt-social-2021": frozenset({"SS.E.4.1"}),
    "pa-science-2022": frozenset({
        "3.3.5.D", "3.4.K-2.D", "3.4.6-8.G", "3.4.9-12.G", "3.5.3-5.B", "3.5.K-2.W",
    }),
}


# Printed examples or code assignments need confirmation within one PDF.
# Keep the agency transcription intact. The review hold covers the parent
# statement, including any problematic subpart (docs/STANDARDS_REVIEW.md).
SOURCE_REVIEW = {
    # MS, PDF pp. 29–30. The informational table repeats the literature labels.
    "ms-ela-2025": frozenset({"RL.K.7", "RL.K.8", "RL.K.9"}),
    # RI PDF p.22 cites W.2.7 under item 8 and appends later-grade notes to 5 and 9.
    "ri-ela-2021": frozenset({"W.2.5", "W.2.6", "W.2.7", "W.2.8", "W.2.9"}),
    # Montana p. 48 prints q/b = (n × a)/(n × b), with different numerator letters.
    "mt-math-2026": frozenset({"MT.5.NF.5"}),
    # The printed identifier on page 52 has an extra terminal period.
    "ok-social-2026": frozenset({"6.C.2.2"}),
    # Two distinct geography tasks share this identifier in both Oregon tables.
    "or-social-2024": frozenset({"K.G.GR.2"}),
    # Page 54 prints 8.TTP.1 without W. Page 51 prints a final period on 8.SL.PKI.6.
    "tn-ela-2019": frozenset({"8.TTP.1", "8.SL.PKI.6"}),
    # Differences from the April 2025 individual-code PDF. See docs/standards/nevada-ela.md.
    "nv-ela-v1-3": frozenset({
        "L.2.1", "L.3.1", "L.3.3", "L.3.4", "L.4.1", "L.4.3", "L.5.1",
        "L.5.2", "L.6.1", "L.6.2", "L.6.3", "L.7.1", "L.7.3", "L.8.1",
        "L.9-10.1", "L.K.2", "RF.K.1", "RF.K.2", "RI.1.3", "RI.1.7", "RI.1.9",
        "RI.11-12.7", "RI.11-12.9", "RI.2.7", "RI.2.9", "RI.3.4", "RI.3.7", "RI.3.9",
        "RI.4.4", "RI.4.7", "RI.4.9", "RI.5.10", "RI.5.4", "RI.5.7", "RI.5.9",
        "RI.6.7", "RI.6.9", "RI.7.7", "RI.7.8", "RI.7.9", "RI.8.7", "RI.8.8",
        "RI.8.9", "RI.9-10.10", "RI.9-10.7", "RI.9-10.8", "RI.9-10.9", "RI.K.7", "RI.K.9",
        "RL.1.7", "RL.1.9", "RL.11-12.7", "RL.11-12.9", "RL.2.5", "RL.2.7", "RL.2.9",
        "RL.3.7", "RL.3.9", "RL.4.7", "RL.4.9", "RL.5.7", "RL.5.9", "RL.6.7",
        "RL.6.9", "RL.7.7", "RL.7.9", "RL.8.7", "RL.8.9", "RL.9-10.7", "RL.9-10.9",
        "RL.K.7", "RL.K.9", "SL.1.6", "SL.11-12.6", "SL.2.6", "SL.3.1", "SL.3.6",
        "SL.4.1", "SL.4.6", "SL.5.6", "SL.6.1", "SL.6.6", "SL.7.1", "SL.7.6",
        "SL.8.1", "SL.8.6", "SL.9-10.4", "SL.9-10.6", "W.11-12.1", "W.11-12.2", "W.11-12.3",
        "W.11-12.5", "W.11-12.9", "W.2.2", "W.2.3", "W.3.5", "W.4.5", "W.4.8",
        "W.5.2", "W.5.3", "W.5.5", "W.5.8", "W.6.2", "W.6.3", "W.6.5",
        "W.7.2", "W.7.3", "W.7.4", "W.7.5", "W.7.9", "W.8.1", "W.8.2",
        "W.8.3", "W.8.4", "W.8.5", "W.8.9", "W.9-10.1", "W.9-10.3", "W.9-10.4",
        "W.9-10.5", "W.9-10.9",
    }),
    # Empty fourth geometry line before the note on grade 1 page 11.
    "nv-math-1": frozenset({"1.G.A.3"}),
    "mt-ela-k-2011": frozenset({
        "RL.K.2", "RI.K.2", "RI.K.3", "RF.K.1", "RF.K.2", "RF.K.3",
        "RW.K.1", "RW.K.2", "RW.K.3", "RW.K.5", "RW.K.6", "RW.K.7",
        "RW.K.8", "L.K.1", "L.K.2",
    }),
    "mt-ela-1-2011": frozenset({
        "RF.1.1", "RF.1.2", "W.1.7",
    }),
    "mt-ela-2-2011": frozenset({
        "RW.2.1", "RW.2.2", "RW.2.3", "RW.2.5",
        "RW.2.6", "RW.2.7", "RW.2.8",
    }),
    "mt-ela-3-2011": frozenset({
        "L.3.3", "RF.3.4A", "RF.3.4B", "RF.3.4C",
        "RF.3.4D", "RI.3.5",
    }),
    "mt-ela-4-2011": frozenset({
        "SL.4.1", "SL.4.6", "W..4.1", "W..4.10",
        "W..4.2", "W..4.3", "W..4.4", "W..4.5",
        "W..4.6", "W..4.7", "W..4.8", "W..4.9",
    }),
    "mt-ela-5-2011": frozenset({
        "L.5.6", "SL.5.6",
    }),
    "mt-ela-6-2011": frozenset({
        "L.6.2", "L.6.3", "L.6.4", "L.6.5",
        "L.6.6", "SL.6.4",
    }),
    "mt-ela-7-2011": frozenset({
        "L.7.3", "L.7.4", "L.7.5", "L.7.6",
        "RW.7.1", "RW.7.10", "RW.7.2", "RW.7.3",
        "RW.7.4", "RW.7.5", "RW.7.6", "RW.7.7",
        "RW.7.8", "RW.7.9",
    }),
    "mt-ela-8-2011": frozenset({
        "L.8.3", "L.8.4", "L.8.5", "L.8.6",
        "RW.8.1", "RW.8.10", "RW.8.2", "RW.8.3",
        "RW.8.4", "RW.8.5", "RW.8.6", "RW.8.7",
        "RW.8.8", "RW.8.9",
    }),
    "mt-ela-9-10-2011": frozenset({
        "RL.9-10.1", "RL.9-10.2", "RL.9-10.3", "RL.9-10.4", "RL.9-10.5", "RL.9-10.6",
        "RL.9-10.7", "RL.9-10.9", "RL.9-10.10", "RI.9-10.2", "RI.9-10.4", "RI.9-10.8",
        "W.9-10.1", "W.9-10.2", "W.9-10.3", "W.9-10.7", "W.9-10.8", "W.9-10.9",
        "W.9-10.10", "SL.9-10.1", "SL.9-10.3", "SL.9-10.6", "L.9-10.2", "L.9-10.3",
        "L.9-10.4", "L.9-10.5",
    }),
    "mt-ela-11-12-2011": frozenset({
        "L.11-12.4", "L.11-12.5", "RL.11-12.1", "RL.11-12.10",
        "RL.11-12.2", "RL.11-12.3", "RL.11-12.4", "RL.11-12.5",
        "RL.11-12.6", "RL.11-12.7", "RL.11-12.9",
    }),
    "wa-ela-2026": frozenset({
        "ELA.1.R.2", "ELA.1.R.3", "ELA.1.RML.5", "ELA.1.W.1",
        "ELA.11-12.L.1", "ELA.11-12.L.3", "ELA.11-12.R.1", "ELA.11-12.R.4",
        "ELA.11-12.R.5", "ELA.11-12.R.6", "ELA.11-12.RML.1", "ELA.11-12.RML.4",
        "ELA.11-12.RML.5", "ELA.11-12.SLDF.1", "ELA.11-12.SLDF.2", "ELA.11-12.SLDF.3",
        "ELA.11-12.SLDF.4", "ELA.11-12.SLDF.5", "ELA.11-12.W.2", "ELA.11-12.W.3",
        "ELA.11-12.W.4", "ELA.11-12.W.5", "ELA.2.L.4", "ELA.2.R.3",
        "ELA.2.R.4", "ELA.2.RML.5", "ELA.2.SLDF.1", "ELA.3.L.1",
        "ELA.3.L.2", "ELA.3.L.3", "ELA.3.R.3", "ELA.3.R.5",
        "ELA.3.RML.2", "ELA.3.SLDF.1", "ELA.3.W.3", "ELA.4.L.3",
        "ELA.4.R.3", "ELA.4.R.4", "ELA.4.RML.2", "ELA.5.L.3",
        "ELA.5.RML.2", "ELA.5.W.3", "ELA.6.L.4", "ELA.6.R.4",
        "ELA.6.RML.5", "ELA.6.W.3", "ELA.6.W.5", "ELA.7.L.1",
        "ELA.7.R.6", "ELA.7.RML.4", "ELA.7.RML.5", "ELA.7.W.5",
        "ELA.8.R.1", "ELA.8.R.6", "ELA.8.RML.5", "ELA.8.SLDF.3",
        "ELA.8.SLDF.5", "ELA.8.W.2", "ELA.8.W.5", "ELA.9-10.L.1",
        "ELA.9-10.L.4", "ELA.9-10.R.6", "ELA.9-10.RML.2", "ELA.9-10.RML.4",
        "ELA.9-10.RML.5", "ELA.9-10.SLDF.1", "ELA.9-10.SLDF.2", "ELA.9-10.W.2",
        "ELA.9-10.W.3", "ELA.9-10.W.5", "ELA.K.L.5", "ELA.K.R.1",
        "ELA.K.R.3", "ELA.K.R.4", "ELA.K.RML.1", "ELA.K.SLDF.4",
        "ELA.K.W.1",
    }),
    "ar-social-2022": frozenset({
        "E.1.3.7E.G.,", "H.1.4.4", "H32.7.7", *(f"G.1.5.{i}" for i in range(1, 8)),
    }),
    "hi-social-2018": frozenset({"SS 1.3.17.1"}),
    # Duplicated line at a page break, and two atypical printed course separators.
    "pa-social-2026": frozenset({"7.4.12.B"}),
    "nm-social-2022": frozenset({"9-12 CIV.23", "9-12 US.131"}),
    "ny-high-social-2017": frozenset({"12.E2"}),
    "nc-social-2026": frozenset({"K.C&G.1.2", "K.C&G.1.3", "1 B.1.1", "1 B.1.2", "1 B.1.3", "1 B.1.4",
                                 "5.G1.1", "5 G 1.4", "6.C&G. 1.2", "6.C&G. 1.3", "6.C&G. 1.4", "8.G1.5"}),
    "ct-ela-2010": {"3.L.4"},
    "nc-math-2017": frozenset({"NC.2.MD.4", "NC.4.NBT. 7", "NC.5MD.1", "NC.8.EE.2"}),
    "nc-science-2023": frozenset({"PS.3 1.3", "ESS.8.4.1"}),
    "ny-science-2016": frozenset({"HS. ESS2-2", "HS. ESS2-3", "HS. ESS2-4", "HS.ESS3-6"}),
    # Irregular print, punctuation, truncated or overwritten lines. Never infer a correction.
    "wy-social-2018": frozenset({"SS.5.2.1", "SS5.1.2", "SS8.1.2", "SS8.1.5", "SS5.4.2", "SS12.6.4"}),
    "pa-ela-2014-k5": frozenset({"CC.1.4.5G"}),
    "pa-ela-2014-612": frozenset({"CC.1.5.11-12E"}),
    "pa-math-2014-core": frozenset({"C.2.3.4.A.2"}),
    "il-ela-2010": frozenset({"CC.3.L.1"}),
    "il-math-2010": frozenset({"CC.8.NS.1", "CC.9-12.N.CN.2"}),
    # ISBE reprints a few labels with an omitted S, a space or a missing period.
    # Preserve each printed code and withhold it pending individual review.
    "il-social-2025": frozenset({
        "SS.3-5 IS.7", "S.9-12.IS.12", "S.6-8.CV.2.MDC", "SS 6-8.CV.3.MC", "SS.3.EC.FL1",
        "S.9-12.EC.FL.2", "SS. 9-12.G.8", "SS. 9-12.G.10", "SS. 9-12.G.11", "SS.1 H.2",
    }),
    # Minnesota's library and assessment materials print 8.2.4.7. The
    # reformatted department table appears to run the final digits together.
    "mn-math-2007": frozenset({"8.2.4.7"}),
    # Wisconsin math pp. 71 and 130. Ambiguous fraction subpart
    # numbering and an exponent with a missing base.
    "wi-math-2021": frozenset({"M.3.NF.A.3", "M.8.NS.A.2"}),
    # Wisconsin pp. 59–60 and 75–76 repeat a code under a different
    # priority or disagree with the printed row heading.
    "wi-science-2017": frozenset({
        "SCI.LS4.A.3", "SCI.LS1.D.2", "SCI.PS4.C.M", "SCI.LS4.D.3", "SCI.LS4.D.M", "SCI.LS4.D.H",
    }),
    # Page 82 asks for "at least" in the salesperson example but prints >.
    "ia-math-2024": frozenset({"7.EE.B.4"}),
    # The workbook and PDF do not have both a matching code and verbatim
    # wording on one page for these rows. Keep discrepancies for manual review.
    "wa-math-2026": frozenset({
        "M.1.Q.OA.1", "M.1.R.NBT.4", "M.2.R.OA.1", "M.2.SR.G.2", "M.3.Q.OA.9",
        "M.4.R.MD.5", "M.5.DA.OA.3", "M.5.Q.NBT.3", "M.5.Q.NF.4", "M.5.R.OA.2",
        "M.5.SR.G.1", "M.5.SR.G.3", "M.5.SR.MD.5", "M.6.Q.NS.7", "M.6.R.EE.7",
        "M.6.R.RP.3", "M.6.SR.G.2", "M.6.SR.G.3", "M.6.SR.NS.8", "M.7.SR.G.5",
        "M.8.Q.EE.4", "M.8.R.F.3", "M.8.R.F.4", "M.8.SR.G.3", "M.8.SR.G.4",
        "M.8.SR.G.6",
    }),
    "ks-math-2025": frozenset({
        "3.OA.8", "3.NF.3", "3.MD.8", "4.OA.3", "4.NF.6", "5.NBT.3", "6.RP.3", "6.NS.6",
        "6.EE.4", "6.EE.5", "6.EE.7", "8.NS.2", "8.EE.1", "8.EE.5", "8.G.7", "8.G.9",
    }),
}
SOURCE_HOLDS = {name: SOURCE_DISAGREEMENTS.get(name, frozenset()) | SOURCE_REVIEW.get(name, frozenset())
                for name in SOURCE_DISAGREEMENTS.keys() | SOURCE_REVIEW.keys()}


# Partial page evidence, not a verified Arizona edition. These identifiers
# denote non-objectives or deferred learning in the original grade documents.
ARIZONA_ELA = json.loads((Path(__file__).resolve().parents[1] / "config" / "arizona_ela_markers.json")
                         .read_text(encoding="utf-8"))


def page_hold(row):
    """Only a literal public state code can acquire these source notes."""
    if row.get("tier") != "state" or row.get("uploaded_by") is not None:
        return None
    code = canonical_code(row.get("code"))
    scope = row.get("state_code"), (row.get("subject") or "").casefold()
    if scope == ("AZ", "ela"):
        return ARIZONA_ELA.get(code)
    if scope == ("WA", "math") and code in {"M.8.SR.G.6", "M.8.G.B.6"}:
        return {"kind": "geometry", "page": 59, "url": PUBLICATIONS["wa-math-2026"].guidance}
    return None


# State imports can carry a Common Core prefix and separate clause rows.
_ELA_CLAUSE_HOLDS = {
    "RI": "ri-ela-2021", "KS": "ks-ela-vertical-2025", "MS": "ms-ela-2025", "OR": "or-ela-high-2019",
}


def source_disagreement(row):
    """Keep held state codes out of automatic planning, even in an adjacent grade search."""
    if row.get("tier") != "state" or row.get("uploaded_by") is not None:
        return False
    if page_hold(row):
        return True
    code = canonical_code(row.get("code"))
    publication = _ELA_CLAUSE_HOLDS.get(row.get("state_code"))
    if publication and (row.get("subject") or "").casefold() == "ela":
        from src.lms_agents.tools.standards_match import code_key

        key = code_key(code)
        if any(key == parent or key.startswith(parent + ".") for parent in SOURCE_HOLDS[publication]):
            return True
    for name, codes in SOURCE_HOLDS.items():
        pub = PUBLICATIONS[name]
        if (pub.state == row.get("state_code") and pub.subject.casefold() == (row.get("subject") or "").casefold()
                and code in codes):
            return True
    return False


def comparison(state, grade, subject, codes, *, rows=None):
    name = REFERENCE.get((state, grade, subject))
    if not name:
        return None
    source = PUBLICATIONS[name]
    expected = source.codes[grade]
    # No Common Core aliases. A national code that looks similar is not state evidence.
    actual = {canonical_code(code) for code in codes}
    result = {"id": name, "source_url": source.url, "edition": source.edition,
              "expected": len(expected), "matched": len(expected & actual),
              "missing": sorted(expected - actual), "unexpected": sorted(actual - expected)}
    if not actual:
        from src.lms_agents.tools.standards_reference_pages import reference_pages
        if pages := reference_pages(source.sha256, expected):
            result["reference_pages"] = pages
    if disputed := expected.intersection(SOURCE_DISAGREEMENTS.get(name, ())):
        result["source_disagreements"] = sorted(disputed)
        if name == "ks-ela-vertical-2025":
            result["transition"] = ("Kansas’s two charts differ on W.6.10.g. The whole W.6.10 entry "
                                    "is on hold. Compare PDF pages 39–41 with page 55 of the horizontal chart.")
            result["guidance_url"] = "https://www.ksde.gov/docs/default-source/csas/ela-standards-horizontal-document.pdf#page=55"
    if held := expected.intersection(SOURCE_REVIEW.get(name, ())):
        result["source_review"] = sorted(held)
        if name == "ms-ela-2025":
            result.update(transition="The literature and informational text tables both use RL.K.7, RL.K.8 "
                                     "and RL.K.9. These three codes are on hold. Compare PDF pages 29 and 30.",
                          guidance_url=source.url + "#page=29")
        if name == "ri-ela-2021":
            result.update(transition="W.2.5 through W.2.9 are on hold. The example under item 8 cites W.2.7, "
                                     "and items 5 and 9 include notes about later grades. Check PDF page 22.",
                          guidance_url=source.url + "#page=22")
        if name == "or-social-2024" and "K.G.GR.2" in held:
            result.update(transition="K.G.GR.2 is on hold. Oregon uses this code for both drawing a place "
                                     "and describing locations. Confirm which task your class needs.",
                          guidance_url=source.url + "#page=12")
    if source.info_url:
        result["info_url"] = source.info_url
    if source.wording is not None:
        result["wording_available"] = True
        if rows is not None:
            hashes = source.wording[grade]
            changed = {key for row in rows if (key := canonical_code(row["code"])) in hashes
                       and wording_digest(row.get("description")) != hashes[key]}
            result["different_wording"] = sorted(changed)
            result["matching_wording"] = result["matched"] - len(changed)
    if source.transition and (state != "OH" or grade in _OH_MATH):
        result.update(transition=source.transition, guidance_url=source.guidance)
    if name == "wa-ngss-2013" and grade == "3" and "3.ESE.1-1" in actual:
        result["transition"] = ("The imported 3.ESE.1-1 outline appears in a 2024 draft. "
                                "Confirm the local science edition before using it. " + source.transition)
    return result
