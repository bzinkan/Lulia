"""Public identifiers with fictional descriptions, isolated from any production catalog."""
from dataclasses import replace
import json

import pytest

from scripts import audit_standards as audit
from scripts.check_standards_sources import check
from scripts.import_standards import normalize_grade
from src.lms_agents.tools.standards_coverage import coverage_for, digest
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE, comparison, wording_digest


def _rows():
    for i, code in enumerate(sorted(PUBLICATIONS["oh-math-2017"].codes["7"])):
        yield dict(code=code, tier="state", framework_id="fiction", standard_id=str(i),
                   state_code="OH", grade_level="7", subject="Math", description="Fictional wording.", embedded=True)


def test_all_current_references_check_wording_and_keep_next_year_separate():
    assert all(PUBLICATIONS[v].wording for v in REFERENCE.values())
    assert {name: len(set().union(*p.codes.values())) for name, p in PUBLICATIONS.items() if p.wording is None} == {
        "oh-ela-2026": 402}
    assert "7.SP.4" not in PUBLICATIONS["oh-math-2017"].codes["7"]  # Deleted on PDF page 50.
    assert comparison("OH", "7", "Math", ["7.SP.4"])["unexpected"] == ["7.SP.4"]
    current = PUBLICATIONS["oh-ela-2017"].codes
    assert {"RL.K.7", "RL.K.9"} <= current["K"] and {"RL.K.8", "W.K.9"}.isdisjoint(current["K"])
    assert "RI.8.10" in current["8"] and "RL.9-10.1" in current["9"] == current["10"]
    assert "RF.5.3" in PUBLICATIONS["oh-ela-2026"].codes["5"]
    assert "WF.4.1" in PUBLICATIONS["oh-ela-2026"].codes["4"] - current["4"]
    assert "2027" in comparison("OH", "4", "ELA", [])["transition"]
    assert "transition" not in comparison("OH", "9", "ELA", [])
    assert comparison("FL", "10", "Math", []) is None
    assert comparison("OH", "K", "ELA", ["CCSS.ELA-Literacy.RL.K.1"])["matched"] == 0


def test_untrusted_publication_is_rejected_before_pdf_extraction(tmp_path):
    path = tmp_path / "different.pdf"
    path.write_bytes(b"replaced")
    with pytest.raises(ValueError, match="document changed"):
        check("fl-ela-best", path)


def test_replacing_an_agency_pdf_at_the_same_url_invalidates_existing_receipts(monkeypatch):
    rows = list(_rows())
    source = PUBLICATIONS["oh-math-2017"]
    def fingerprint():
        return digest("OH", "7", "Math", rows, source.url, source.edition)
    before = fingerprint()
    monkeypatch.setitem(PUBLICATIONS, "oh-math-2017", replace(source, sha256="a" * 64))
    assert fingerprint() != before


def test_code_presence_is_not_verification_and_a_receipt_cannot_certify_wrong_wording_or_codes(monkeypatch):
    rows = list(_rows())
    pub = PUBLICATIONS["oh-math-2017"]
    def status(items, source=pub.url, edition=pub.edition):
        review = dict(source_url=source, edition=edition, reviewer="Fixture Reviewer", reviewed_at="2025-01-01",
                      digest=digest("OH", "7", "Math", items, source, edition))
        return coverage_for("OH", "Grade 7", "Math", items, receipts={"OH/7/Math": review})

    assert coverage_for("OH", "7", "Math", rows, receipts={})["status"] == "unverified"
    checked = status(rows)
    assert checked["status"] == "unverified"
    assert checked["publication"]["different_wording"] == sorted(r["code"] for r in rows)
    # Use a fictional publication with matching prose to isolate receipt validation.
    wording = {**pub.wording, "7": {r["code"]: wording_digest(r["description"]) for r in rows}}
    monkeypatch.setitem(PUBLICATIONS, "oh-math-2017", replace(pub, wording=wording))
    assert status(rows)["status"] == "verified"
    assert status(rows + [dict(rows[0], code="7.SP.4")])["status"] == "unverified"
    assert status(rows, edition="2025")["status"] == "unverified"
    assert status(rows, source="https://example.org/")["status"] == "unverified"
    missing = [r for r in rows if r["code"] != "7.SP.5"]
    review = status(missing)
    assert review["status"] == "unverified" and review["publication"]["missing"] == ["7.SP.5"]
    assert status(missing + [dict(rows[0], code="7.SP.99")])["status"] == "unverified"
    assert "publication" not in coverage_for("OH", "7", "Math", rows, course="Algebra")
    assert "publication" not in coverage_for("OH", "7", "Math", [dict(rows[0], tier="custom")])


def test_audit_compares_all_indexed_cells_without_counting_national_rows_as_state_codes(monkeypatch, capsys):
    rows = list(_rows())
    national = {**rows[0], "state_code": None, "grade_level": "5", "code": "5.NF.1", "tier": "national"}
    result = audit.inventory([national, *rows], receipts={})
    pub = audit.publication_report(result)
    assert pub["matching_code_lists"] == 1 and pub["verified_catalogs"] == 0
    cells = {r["key"]: r for r in pub["cells"]}
    assert cells["OH/5/Math"]["status"] == "national_fallback"
    assert cells["OH/5/Math"]["publication"]["matched"] == 0
    assert cells["FL/K/ELA"]["publication"]["expected"] == 25
    monkeypatch.setattr(audit, "catalog", lambda candidate: iter(rows))
    assert audit.main(["--database", "--summary", "--publications"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "indexed_grade_subjects": 309, "unindexed_grade_subjects": 2343,
        "indexed_wording_lists": 309, "matching_wording_lists": 0,
        "matching_code_lists": 1, "verified_catalogs": 0}


def test_grade_labels_are_not_iterated_as_individual_digits():
    assert normalize_grade("KG") == "K"
    assert normalize_grade(["KG", "01", "02"]) == "K-2"
    assert normalize_grade("10") == normalize_grade(10) == "10"
    assert normalize_grade("Grades 9–12") == "9-12"
    assert normalize_grade(["Kindergarten", "1 to 2"]) == "K-2"
    assert normalize_grade(["Grade 5", "Grade 7"]) == "5, 7"
    assert normalize_grade("9-HigherEducation") == "9-HigherEducation"
    assert normalize_grade("1-Adult").startswith("Level ")
    assert normalize_grade("7-3").startswith("Levels ")
