"""Public launch evidence is distinct from activation or a claim of verified coverage."""
import csv
import json

import pytest

from scripts import standards_launch as launch
from scripts.capture_standards_baseline import before_grades
from src.lms_agents.tools.standards_coverage import coverage_for


def test_unchecked_state_copy_is_counted_and_usable():
    row = dict(tier="state", state_code="AK", code="A.3", description="A local import.")
    review = coverage_for("AK", "3", "Math", [row], receipts={})
    assert review["status"] == "unverified" and review["count"] == 1
    before = {"codes": ["A.3"], "catalog": "state"}
    summary, changes = launch.evaluate({**review, "catalog": "state", "reader_codes": ["A.3"]}, before, 5)
    assert summary["bucket"] == "unchecked" and summary["usable_state_codes"] == 1
    assert summary["thin_state_lists"] == 1 and not changes


@pytest.mark.parametrize("bucket", ["spot_checked", "verified", "unchecked", "national_fallback", "nothing"])
def test_one_bucket_per_grade(bucket):
    row = {"status": "unverified" if bucket == "unchecked" else bucket,
           "catalog": "national" if bucket == "national_fallback" else "state",
           "reader_codes": [] if bucket == "nothing" else ["K.2"]}
    summary, _ = launch.evaluate(row, {"catalog": "unavailable", "codes": []}, 5)
    assert summary["bucket"] == bucket
    assert summary["usable_national_codes"] == int(bucket == "national_fallback")


def test_exact_spelling_losses_and_blocked_teacher_choices_are_separate():
    before = {"catalog": "state", "codes": ["3.1", "3.2", "CCSS.ELA-Literacy.L.3.2", "3.4"]}
    row = {"catalog": "state", "status": "ambiguous",
           "reader_codes": ["3.1", "3.2", "L.3.2", "3.5"],
           "conflicting_codes": ["3.1"], "disputed_keys": ["3.1", "3.2"]}
    stats, delta = launch.evaluate(row, before, 5)
    assert stats["usable_state_codes"] == 2
    assert stats["held_conflicts"] == stats["held_source"] == 1
    assert stats["codes_dropped"] == 4 and stats["codes_added"] == 2
    reasons = {d["code"]: d["reason"] for d in delta if d["direction"] == "dropped"}
    assert reasons == {"3.1": "conflict", "3.2": "source hold",
                       "CCSS.ELA-Literacy.L.3.2": "alternate spelling", "3.4": "reader change"}


def test_every_grade_once_and_ohio_is_included():
    sources = list(launch.source_rows(launch.exceptions()))
    assert len(sources) == 2652
    assert all(s["agency_url"].startswith("https://") and s["reason"]
               for s in sources if s["source"] == "no_grade_list")
    before = {f"{s['state']}/{s['grade']}/{s['subject']}": {"codes": [], "catalog": "unavailable"} for s in sources}
    before["OH/3/Math"] = {"catalog": "state", "codes": ["3.A"]}
    cells = [{"key": key, "status": "unavailable", "catalog": "unavailable"} for key in before]
    totals, details, changes = launch.compare({"cells": cells}, before, sources)
    assert len(totals) == 51 and len(details) == 2652 and len(changes) == 1
    assert all(state["nothing"] == 52 and state["codes_dropped"] == int(state["state"] == "OH") for state in totals)
    assert changes[0]["code"] == "3.A"
    with pytest.raises(ValueError):
        launch.compare({"cells": cells[:-1]}, before, sources)


@pytest.mark.parametrize(("state", "subject", "first", "host", "detail"), [
    ("AK", "Science", 6, "education.alaska.gov", "physical"),
    ("AK", "Social Studies", 9, "education.alaska.gov", "Alaska history"),
    ("AZ", "Science", 9, "www.azed.gov", "HS+"),
    ("AZ", "Social Studies", 9, "www.azed.gov", "government"),
    ("ID", "Math", 9, "www.sde.idaho.gov", "district"),
    ("KY", "Math", 9, "www.education.ky.gov", "Algebra I"),
    ("KY", "Social Studies", 9, "www.education.ky.gov", "civics"),
    ("MS", "Math", 9, "mdek12.org", "compacted"),
    ("NE", "Math", 9, "www.education.ne.gov", "Advanced Topics"),
    ("NE", "Social Studies", 9, "www.education.ne.gov", "discipline"),
    ("SD", "Math", 9, "doe.sd.gov", "Geometry"),
    ("SD", "Social Studies", 9, "doe.sd.gov", "world history"),
])
def test_course_guidance_does_not_certify_a_list_or_hide_an_unresolved_grade(state, subject, first, host, detail):
    from urllib.parse import urlsplit

    from src.lms_agents.tools.standards_guidance import agency_note

    cells = {s["grade"]: s for s in launch.source_rows(launch.exceptions())
             if s["state"] == state and s["subject"] == subject}
    for grade in ["K", *map(str, range(1, first))]:
        assert cells[grade]["source"] == "unresolved"
    for n in range(first, 13):
        row = cells[str(n)]
        assert row["source"] == "no_grade_list" and not row["document"]
        assert urlsplit(row["agency_url"]).hostname == host and detail in row["reason"]
        for status in ("unavailable", "ambiguous", "unverified"):
            assert agency_note(state, str(n), subject, status) == {"url": row["agency_url"], "note": row["reason"]}
        for status in ("custom", "spot_checked", "verified"):
            assert agency_note(state, str(n), subject, status) is None


def test_pennsylvania_social_studies_benchmarks_are_not_individual_course_lists():
    cells = {s["grade"]: s for s in launch.source_rows(launch.exceptions())
             if s["state"] == "PA" and s["subject"] == "Social Studies"}
    assert all(cells[g]["document"] == "pa-social-2026" for g in ("3", "6", "9", "12"))
    for g in ("10", "11"):
        assert cells[g]["source"] == "no_grade_list" and "Economics" in cells[g]["reason"]
    for grades, band, target in (("K12", "kindergarten through grade 2", "3"),
                                 ("45", "grades 3–5", "6"), ("78", "grades 6–8", "9")):
        for grade in grades:
            note = cells[grade]
            assert note["source"] == "no_grade_list" and not note["document"]
            assert band in note["reason"] and f"toward grade {target}." in note["reason"]
            assert note["agency_url"].startswith("https://www.pa.gov/")


@pytest.mark.parametrize(("state", "subject", "url", "detail"), [
    ("IA", "Social Studies", "educate.iowa.gov", "examples"),
    ("OH", "Math", "education.ohio.gov", "integrated"),
    ("NJ", "Math", "www.nj.gov", "recommend"),
    ("RI", "Math", "ride.ri.gov", "model"),
    ("WA", "Math", "ospi.k12.wa.us", "optional 2026–27"),
])
def test_high_school_course_guidance_keeps_middle_school_lists(state, subject, url, detail):
    from urllib.parse import urlsplit

    cells = {s["grade"]: s for s in launch.source_rows(launch.exceptions())
             if s["state"] == state and s["subject"] == subject}
    for grade in ("9", "10", "11", "12"):
        note = cells[grade]
        assert note["source"] == "no_grade_list" and not note["document"]
        assert urlsplit(note["agency_url"]).hostname == url
        assert detail in note["reason"].lower()
    assert cells["8"]["source"] == "indexed" and cells["8"]["document"]


@pytest.mark.parametrize(("state", "subject", "grade", "total", "term"), [
    ("MO", "Social Studies", "6", 3, "Geography"),
    ("SC", "ELA", "9", 4, "English 4"),
    ("LA", "Science", "9", 4, "chemistry"),
    ("MA", "Math", "9", 4, "Algebra I"),
])
def test_course_sections_leave_existing_earlier_grade_list_in_place(state, subject, grade, total, term):
    sources = {s["grade"]: s for s in launch.source_rows(launch.exceptions())
               if s["state"] == state and s["subject"] == subject}
    for n in range(int(grade), int(grade) + total):
        note = sources[str(n)]
        assert note["source"] == "no_grade_list" and term in note["reason"]
        assert note["agency_url"].startswith("https://")
    assert sources[str(int(grade) - 1)]["source"] == "indexed"


def test_exception_conflicts_and_duplicate_entries_are_rejected(tmp_path):
    path = tmp_path / "AK.json"
    note = {"state": "AK", "subject": "Math", "grades": ["11"], "reason": "Grouped by course.",
            "agency_url": "https://education.alaska.gov/"}
    for invalid in [[note, note], [dict(note, grades=["13"])], [dict(note, agency_url="")],
                    [dict(note, reason=" ")], [dict(note, state="AZ")]]:
        path.write_text(json.dumps(invalid))
        with pytest.raises(ValueError):
            launch.exceptions(tmp_path)


def test_previous_grade_filter_and_csv_safety(tmp_path):
    assert before_grades("K-2") == ("K",)
    assert before_grades("9-VocationalTraining") == ("9", "10", "11", "12")
    assert before_grades("7-8") == ("7", "8")
    assert before_grades("HS") == ()
    dest = tmp_path / "check.csv"
    launch.write_csv(dest, [{"code": "=1+1"}])
    with dest.open(encoding="utf-8-sig") as fp:
        assert next(csv.DictReader(fp))["code"] == "'=1+1"


def test_reference_only_guidance_stays_out_of_custom_and_course_lists():
    from src.lms_agents.tools.standards_coverage import classroom_coverage
    assert "elective" in classroom_coverage("CA", "9", "Social Studies", [])["agency_note"]["note"]
    assert "K.G.GR.2" in classroom_coverage("OR", "K", "Social Studies", [])["publication"]["source_review"]
    assert "agency_note" not in classroom_coverage("CA", "9", "Social Studies", [], course="World History")
    assert "agency_note" not in classroom_coverage("CA", "9", "Social Studies", [dict(tier="custom", code="A")])
    assert "agency_note" not in classroom_coverage("IL", "1", "Social Studies", [])


def test_standards_alignment_uses_shared_openai_client(monkeypatch):
    from types import SimpleNamespace
    from src.lms_agents.tools import alignment_providers as providers

    assert set(providers.list_providers()) == {"openai-batch", "openai-sync"}
    with pytest.raises(ValueError):
        providers.get_provider("anthropic")
    calls = []

    def fake_client(**options):
        calls.append(options)
        return SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: kwargs))

    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setattr(providers, "get_client", fake_client)
    monkeypatch.setattr(providers, "response_text", lambda response: '{"alignments":[]}')
    assert providers.get_provider("openai-sync")("sample") == {"alignments": []}
    assert calls == [{"provider": "openai"}]


@pytest.mark.parametrize("state,subject,start", [
    ("CO", "Math", 9), ("CT", "Math", 9), ("ME", "Math", 9), ("NV", "Math", 9),
    ("NE", "Science", 9), ("OK", "Science", 9), ("OK", "Math", 8),
])
def test_secondary_course_notes_end_at_the_grade_table(state, subject, start):
    from src.lms_agents.tools.standards_coverage import classroom_coverage
    from src.lms_agents.tools.standards_sources import REFERENCE

    notes = launch.exceptions()
    assert (state, str(start - 1), subject) in REFERENCE
    assert (state, str(start - 1), subject) not in notes
    for n in range(start, 13):
        grade = str(n)
        key = state, grade, subject
        assert key not in REFERENCE
        view = classroom_coverage(state, grade, subject, [])
        assert view["agency_note"]["url"] == notes[key]["agency_url"]
        assert view["status"] == "unavailable"
        assert "agency_note" not in classroom_coverage(state, grade, subject, [], course="local")


def test_mixed_high_school_courses_only_exclude_grades_without_annual_tables():
    cells = {(r["state"], r["subject"], r["grade"]): r for r in launch.source_rows(launch.exceptions())}
    assert all(cells["KS", "Math", str(g)]["source"] == "unresolved" for g in range(9, 12))
    assert cells["KS", "Math", "12"]["source"] == "no_grade_list"
    assert "fourth-year" in cells["KS", "Math", "12"]["reason"]
    assert cells["MT", "Science", "8"]["source"] == "indexed"
    for grade in range(9, 13):
        note = cells["MT", "Science", str(grade)]
        assert note["source"] == "no_grade_list" and "Five" in note["reason"]
