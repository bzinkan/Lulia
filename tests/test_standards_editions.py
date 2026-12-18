"""Synthetic, offline source checks. No agency prose or production receipts."""
from dataclasses import replace
import hashlib
import json

import pytest

from scripts.check_standards_sources import checked_statements
from scripts.preview_standards_editions import catalog_rows, preview
from scripts.standards_editions import GRADES, statements
from src.lms_agents.tools.standards_coverage import coverage_for, digest
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison, wording_digest


def test_pinned_scope_and_exclusions():
    counts = {name: len(set().union(*p.codes.values())) for name, p in PUBLICATIONS.items() if p.wording}
    assert counts == {
        "ca-math": 289, "ca-ela": 457, "ca-history": 618, "ca-science": 208,
        "ga-ela": 415, "ga-social": 158, "ga-math": 67, "ga-science": 53,
        "nj-ela-2023": 376, "nj-science-2026": 208, "or-math-2021": 229}
    for name in counts:
        p = PUBLICATIONS[name]
        assert p.url.startswith("https://") and p.info_url.startswith("https://")
        for grade, codes in p.codes.items():
            assert REFERENCE[p.state, grade, p.subject] == name
            assert codes and grade in GRADES
            assert all(len(p.wording[grade][code]) == 64 for code in codes)
    assert comparison("CA", "9", "Social Studies", []) is None
    assert comparison("CA", "9", "Math", []) is None
    assert {"W.K.10", "RL.K.8", "L.K.3"}.isdisjoint(PUBLICATIONS["ca-ela"].codes["K"])
    assert "K-2-ETS1-1" in PUBLICATIONS["ca-science"].codes["2"] - PUBLICATIONS["ca-science"].codes["3"]
    assert comparison("GA", "9", "Science", []) is None
    assert "5.GM.B.3" in PUBLICATIONS["or-math-2021"].codes["5"]
    assert comparison("OR", "9", "Math", []) is None
    nj = PUBLICATIONS["nj-science-2026"]
    # Four revisions called out in the June 3, 2026 adoption memo.
    for code, grades in (("K-ESS3-3", ["K"]), ("K-2-ETS1-1", GRADES[:3]),
                         ("3-ESS3-1", ["3"]), ("HS-ESS3-2", GRADES[9:])):
        assert [g for g in GRADES if code in nj.codes[g]] == list(grades)
    # A common code can have different wording in different jurisdictions.
    assert nj.wording["9"]["HS-ESS3-2"] != PUBLICATIONS["ca-science"].wording["9"]["HS-ESS3-2"]


_CSV = ('Standard Identifier,Grade Range,Min Grade,Max Grade,Description\n'
        'W.K.4,K,0,0,"Standard:\n(Begins in grade 2)"\n'
        'W.K.1,K,0,0,"Standard:\nFictional work."\n')


@pytest.fixture
def reference(monkeypatch):
    source = replace(PUBLICATIONS["ca-ela"], sha256=hashlib.sha256(_CSV.encode()).hexdigest(),
                     codes={"K": frozenset(["W.K.1"])}, wording={"K": {"W.K.1": wording_digest("Fictional work.")}})
    for grade in GRADES[1:]:
        monkeypatch.delitem(REFERENCE, ("CA", grade, "ELA"))
    monkeypatch.setitem(PUBLICATIONS, "ca-ela", source)
    return source


def test_checked_preview_counts_only_grade_expectations_and_refuses_replaced_files(tmp_path, reference):
    path = tmp_path / "example.csv"
    path.write_bytes(_CSV.encode())
    data = checked_statements("ca-ela", path)
    assert data == {"K": {"W.K.1": "Fictional work."}}
    result = preview("ca-ela", catalog_rows("ca-ela", data))
    assert result["status"] == "unverified" and result["grades"] == {"K": 1}
    assert "Fictional" not in json.dumps(result)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="document changed"):
        checked_statements("ca-ela", path)
    with pytest.raises(ValueError, match="conflicting grade"):
        statements("CA", "ELA", "", _CSV.replace(",K,0,0", ",1,0,0").encode())
    with pytest.raises(ValueError, match="duplicate"):
        statements("CA", "ELA", "", (_CSV + 'W.K.1,K,0,0,"Standard:\nAnother."\n').encode())
    with pytest.raises(ValueError, match="after catalog cleaning"):
        preview("ca-ela", catalog_rows("ca-ela", {"K": {"W.K.1": "Changed."}}))


def test_matching_codes_and_even_new_receipts_cannot_excuse_wrong_statements(reference):
    def examine(text):
        rows = list(catalog_rows("ca-ela", {"K": {"W.K.1": text}}))
        receipt = dict(edition=reference.edition, source_url=reference.url, reviewer="Synthetic",
                       reviewed_at="2025-01-01", digest=digest("CA", "K", "ELA", rows, reference.url, reference.edition))
        return coverage_for("CA", "K", "ELA", rows, receipts={"CA/K/ELA": receipt})
    assert examine(" Fictional\nwork. ")["status"] == "verified"
    result = examine("Fictional work?")
    assert result["status"] == "unverified"
    assert result["publication"]["different_wording"] == ["W.K.1"]
    assert result["publication"]["matching_wording"] == 0
    assert result["publication"]["matched"] == 1
    assert "Fictional" not in json.dumps(result)


def test_explicit_bands_only():
    data = {grade: {"MS-X": "Fictional"} for grade in ("6", "7", "8")}
    assert [r["grade_level"] for r in catalog_rows("nj-science-2026", data)] == ["6-8"]
    del data["7"]
    with pytest.raises(ValueError, match="noncontiguous"):
        list(catalog_rows("nj-science-2026", data))


def test_case_filters_by_course_ancestry_and_checks_level():
    def course(identifier, number):
        return dict(identifier=identifier, CFItemType="Course", humanCodingScheme=number, educationLevel=["KG"])

    def relation(child, parent):
        return dict(associationType="isChildOf", originNodeURI=dict(identifier=child),
                    destinationNodeURI=dict(identifier=parent))
    item = dict(CFItemType="Content Standard", humanCodingScheme="K.EX.1", educationLevel=["KG"],
                fullStatement="Fictional.")
    package = {
        "CFDocument": dict(creator="Georgia Department of Education", adoptionStatus="Adopted", identifier="math"),
        "CFItems": [course("a", "27.01100"), course("b", "OTHER"), dict(item, identifier="x"),
                    dict(item, identifier="y", fullStatement="Accelerated.")],
        "CFAssociations": [relation("x", "a"), relation("y", "b")]}
    def parse():
        return statements("GA", "Math", "https://example.org/math", json.dumps(package).encode())
    assert parse() == {"K": {"K.EX.1": "Fictional."}}
    package["CFItems"][2]["educationLevel"] = ["01"]
    with pytest.raises(ValueError, match="conflicting CASE"):
        parse()
    package["CFAssociations"].append(relation("x", "b"))
    with pytest.raises(ValueError, match="Ambiguous"):
        parse()


def test_new_jersey_parses_grade_band_and_ignores_the_preface_example():
    from io import BytesIO
    from zipfile import ZipFile

    def word(*lines):
        stream = BytesIO()
        with ZipFile(stream, "w") as doc:
            body = "".join(f"<p><r><t>{line}</t></r></p>" for line in lines)
            doc.writestr("word/document.xml", f"<doc>{body}</doc>")
        return stream.getvalue()

    science = word("5-PS1-1 Example only.", "K-PS2-1 Fictional kindergarten.",
                   "MS-PS1-1 Fictional middle.", "5-PS1-1 Actual statement.")
    checked = statements("NJ", "Science", "", science)
    assert checked["5"] == {"5-PS1-1": "Actual statement."}
    assert {grade for grade, rows in checked.items() if "MS-PS1-1" in rows} == {"6", "7", "8"}
    ela = word("RL.PP. 9–10.5. Fictional ELA.", "A separate subpart.")
    result = statements("NJ", "ELA", "", ela)
    assert result == {g: {"RL.PP.9-10.5": "Fictional ELA."} for g in ("9", "10")}
