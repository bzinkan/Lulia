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
    high = comparison("FL", "10", "Math", [])
    assert high["id"] == "fl-math-high-2020" and high["expected"] == 337
    assert comparison("FL", "8", "Math", [])["id"] != high["id"]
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
        "indexed_grade_subjects": 1965, "unindexed_grade_subjects": 687,
        "indexed_wording_lists": 1965, "matching_wording_lists": 0,
        "matching_code_lists": 1, "verified_catalogs": 0, "spot_checked_catalogs": 0}


def test_state_rows_without_a_known_jurisdiction_cannot_fill_national_gaps(monkeypatch, capsys):
    row = dict(next(_rows()), grade_level="4", subject="Science", code="SC.4.1")
    malformed = [dict(row, state_code=state) for state in (None, "", "ZZ")]
    result = audit.inventory(malformed, receipts={})
    assert result["summary"] == {"unavailable": 2652}
    assert result["excluded_state_rows"] == 3
    national = dict(row, state_code=None, tier="national", framework_id="national")
    rows = [dict(row, tier="custom", state_code=None), national, *malformed]
    monkeypatch.setattr(audit, "catalog", lambda _: iter(rows))
    assert audit.main(["--database", "--summary"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["summary"] == {"national_fallback": 51, "unavailable": 2601}
    assert summary["excluded_state_rows"] == 3
    assert audit.main(["--database", "--publications", "--summary"]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["excluded_state_rows"] == 3 and published["matching_code_lists"] == 0


def test_source_gaps_cover_only_the_unindexed_matrix_without_reading_a_catalog(monkeypatch, capsys):
    monkeypatch.setattr(audit, "catalog", lambda _: pytest.fail("No database for the source index"))
    monkeypatch.setattr(audit, "reviews", lambda: pytest.fail("No catalog receipts for the source index"))
    assert audit.main(["--source-gaps"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["indexed_grade_subjects"] == 1965
    assert report["unindexed_grade_subjects"] == 687
    assert report["by_subject"] == {"ELA": 124, "Math": 240, "Science": 121, "Social Studies": 202}
    assert report["catalog_inspected"] is False and "by_catalog" not in report
    groups = report["gaps"]
    assert all(set(group) == {"state", "subject", "grades"} for group in groups)
    gaps = [(g["state"], grade, g["subject"]) for g in groups for grade in g["grades"]]
    assert len(gaps) == len(set(gaps)) == 687 and set(gaps).isdisjoint(REFERENCE)
    assert sum(state == "DC" for state, _, _ in gaps) == 4
    assert [g for g in groups if g["state"] == "OH" and g["subject"] == "Math"] == [
        {"state": "OH", "subject": "Math", "grades": ["9", "10", "11", "12"]}]
    assert audit.main(["--source-gaps", "--summary"]) == 0
    assert json.loads(capsys.readouterr().out) == {k: v for k, v in report.items() if k != "gaps"}
    for flags in (["--source-gaps", "--require-verified"], ["--source-gaps", "--publications"],
                  ["--source-gaps", "--reviews", "unused.json"], ["--summary"]):
        with pytest.raises(SystemExit) as error:
            audit.main(flags)
        assert error.value.code == 2


def test_source_gap_fixture_separates_local_rows_fallback_conflicts_and_unavailable(tmp_path, capsys):
    row = dict(next(_rows()), state_code="VA", subject="ELA", code="R.1", grade_level="3-4")
    rows = [row, dict(row, tier="national", state_code=None, grade_level="4-5"),
            dict(row, grade_level="4", framework_id="second", standard_id="B"),
            dict(row, tier="custom", description="Private"), dict(row, state_code=None)]
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert audit.main(["--source-gaps", "--fixture", str(path), "--require-verified"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["catalog_inspected"] is True and report["excluded_state_rows"] == 1
    assert report["by_catalog"]["state"] == 2 and sum(report["by_catalog"].values()) == 687
    grouped = {(g["catalog"], g["status"]): g["grades"] for g in report["gaps"]
               if g["state"] == "VA" and g["subject"] == "ELA"}
    assert grouped == {("state", "unverified"): ["3"], ("state", "ambiguous"): ["4"],
                       ("national", "national_fallback"): ["5"],
                       ("unavailable", "unavailable"): ["K", "1", "2", "6", "7", "8", "9", "10", "11", "12"]}
    assert "Private" not in json.dumps(report) and row["description"] not in json.dumps(report)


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


def test_washington_draft_is_disclosed_only_for_the_imported_science_item():
    from src.lms_agents.tools.standards_sources import comparison

    code = "3.ESE.1-1"
    review = comparison("WA", "3", "Science", [code])
    assert "2024 draft" in review["transition"] and "2028" in review["transition"]
    assert review["matched"] == 0 and review["unexpected"] == [code]
    assert "draft" not in comparison("WA", "3", "Science", [])["transition"]
    assert "draft" not in comparison("WA", "4", "Science", [code])["transition"]


def test_mississippi_repeated_printed_codes_require_review_on_both_tables():
    from src.lms_agents.tools.standards_sources import PUBLICATIONS, comparison, source_disagreement

    printed = PUBLICATIONS["ms-ela-2025"]
    result = comparison("MS", "K", "ELA", printed.codes["K"])
    assert result["expected"] == result["matched"] == 39
    assert result["source_review"] == ["RL.K.7", "RL.K.8", "RL.K.9"]
    assert result["guidance_url"] == printed.url + "#page=29"
    assert "source_review" not in comparison("MS", "1", "ELA", [])
    row = dict(tier="state", state_code="MS", subject="ELA", grade_level="K")
    for n in (7, 8, 9):
        assert f"RI.K.{n}" not in printed.codes["K"]
        for name in (f"RL.K.{n}", f"CCSS.ELA-Literacy.RL.K.{n}", f"rl.k.{n}.a"):
            assert source_disagreement(dict(row, code=name))
            assert not source_disagreement(dict(row, code=name, tier="national"))
            assert not source_disagreement(dict(row, code=name, uploaded_by="teacher"))
    for name in ("RL.K.10", "RL.K.70", "RL.1.7", "RI.K.7"):
        assert not source_disagreement(dict(row, code=name))
