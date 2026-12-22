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
        "ga-ela": 415, "ga-social": 301, "ga-math": 185, "ga-science": 160,
        "nj-ela-2023": 376, "nj-science-2026": 208, "or-math-2021": 229,
        "co-math": 93, "co-ela": 110, "co-social": 90, "co-science": 117,
        "or-science": 220, "nd-science": 209, "ok-science": 128, "wy-science": 87,
        "ks-science": 208, "sd-science": 204, "sd-ela": 428,
        "fl-math-best": 298, "fl-ela-best": 325,
        "wy-ela-2012": 455,
        "vt-social-2017": 283,
        "de-social-2018": 85,
        "il-ela-2010": 455,
        "il-math-2010": 384,
        "wi-social-2018": 254,
        "pa-ela-2014-k5": 332,
        "pa-ela-2014-612": 270,
        "pa-math-2014-core": 104,
        "wy-social-2018": 101,
        "ma-social-2018": 297,
        "nc-math-2017": 210,
        "nc-science-2023": 161,
        "pa-social-2026": 353,
        "ct-ela-2010": 455,
        "nc-social-2026": 168,
        "mn-science-2019": 201,
        "ct-math-2010": 229,
        "ny-high-social-2017": 183,
        "fl-math-high-2020": 337,
        "mt-social-2021": 144,
        "nh-social-2006": 328,
        "nm-social-2022": 790,
        "mt-science-2016": 124,
        "hi-ela-2025": 423,
        "hi-social-2018": 291,
        "ks-social-2026": 20,
        "dc-ccss-ela-2010": 542,
        "de-ccss-ela-2010": 542,
        "nh-ccss-ela-2010": 542,
        "vt-ccss-ela-2010": 542,
        "dc-ccss-math-2010": 385,
        "de-ccss-math-2010": 385,
        "nh-ccss-math-2010": 385,
        "vt-ccss-math-2010": 385,
        "hi-ccss-math-2010": 385,
        "nm-ccss-math-2010": 385,
        "ar-social-2022": 360,
        "or-ela-2019": 557,
        "or-hs-math-2021": 55,
        "wa-ela-2026": 275,
        "wy-math-2023": 141,
        "mt-ela-k-2011": 41, "mt-ela-1-2011": 41,
        "mt-ela-2-2011": 40,
        "mt-ela-3-2011": 45,
        "mt-ela-4-2011": 43,
        "mt-ela-5-2011": 43,
        "mt-ela-6-2011": 41,
        "mt-ela-7-2011": 41,
        "mt-ela-8-2011": 41,
        "mt-ela-9-10-2011": 41, "mt-ela-11-12-2011": 41,
        "me-social-2019": 95,
        "nv-math-k": 22,
        "nv-math-1": 21,
        "nv-math-2": 26,
        "nv-math-3": 25,
        "nv-math-4": 28,
        "nv-math-5": 26,
        "nv-math-6": 29,
        "nv-math-7": 24,
        "nv-math-8": 28,
        "nv-ela-v1-3": 455,
        "ar-science-2015": 157,
        "ut-math-elementary-2016": 149,
        "ut-math-middle-2016": 82,
        "ok-social-2026": 361,
        "nm-ela-2010": 570, "al-math-2019": 231, "la-math-2017": 233,
        "oh-math-2017": 227, "oh-ela-2017": 455, "ne-science-2024": 39, "ky-science-2022": 208,
        "ia-science-2025": 228, "ia-social-2026": 277, "mi-science-2015": 215,
        "dc-social-2023": 460, "mn-ela-2020": 490, "oh-science-2018": 74, "oh-social-2018": 166,
        "nd-ela": 334, "nd-social": 89, "nj-social-2020": 527, "or-social-2024": 331,
        "ct-social-2024": 342, "ma-science-2016": 152, "ri-social-2023": 160,
        "tn-social-2017": 1024, "tn-math-2021": 231, "tn-ela-2019": 168, "tn-science-2022": 176,
        "ut-ela-2023": 185, "ut-science-2023": 131, "ut-social-2022": 151, "ut-social-7-12": 55,
        "id-science-2022": 197, "id-social-2025": 137,
        "nc-ela-2017": 415, "ok-ela-2021": 732,
        "al-science-2023": 122, "la-science-2017": 126, "la-ela-2016": 455, "la-social-2022": 186,
        "ks-ela-vertical-2025": 452, "ks-math-2025": 227, "nd-math-2023": 359,
        "ma-ela-2017": 460, "ma-math-2017": 230, "ri-ela-2021": 418, "ri-math-2021": 230, "ms-ela-2025": 496,
        "in-math-2023-k": 15, "in-math-2023-1": 15, "in-math-2023-2": 20,
        "in-math-2023-3": 24, "in-math-2023-4": 25, "in-math-2023-5": 23,
        "in-math-2023-6": 25, "in-math-2023-7": 24, "in-math-2023-8": 20,
        "in-ela-2023-k": 29, "in-ela-2023-1": 33, "in-ela-2023-2": 31,
        "in-ela-2023-3": 34, "in-ela-2023-4": 30, "in-ela-2023-5": 30,
        "in-ela-2023-6": 28, "in-ela-2023-7": 28, "in-ela-2023-8": 26,
        "in-ela-2023-9-10": 28, "in-ela-2023-11-12": 27, "in-science-2023-k": 11,
        "in-science-2023-1": 10, "in-science-2023-2": 9, "in-science-2023-3": 16,
        "in-science-2023-4": 15, "in-science-2023-5": 11, "in-science-2023-6": 15,
        "in-science-2023-7": 24, "in-science-2023-8": 22,
        "in-social-2026-k": 14, "in-social-2026-1": 21, "in-social-2026-2": 23,
        "in-social-2026-3": 29, "in-social-2026-4": 32, "in-social-2026-5": 40,
        "in-social-2026-6": 29, "in-social-2026-7": 28, "in-social-2026-8": 44,
        "ar-ela-2023": 876, "sc-science-2021": 127, "il-science-2014": 208, "il-social-2025": 236,
        "wi-ela-2020": 336, "wi-science-2017": 239, "ny-science-2016": 221,
        "ar-math-2023": 290, "ms-social-2022": 110, "sc-ela-2024": 340,
        "sc-math-2025": 275, "sc-social-2019": 216,
        "mn-math-2007": 306, "wi-math-2021": 229,
        "ny-ela-2017": 296, "ny-math-2017": 236, "ny-social-2017": 313,
        "mo-math-2016": 372, "mo-science-2016": 214, "mo-ela-2016": 857, "mo-social-2016": 256,
        "al-ela-2021": 464, "al-social-2024": 197,
        "nj-math-2023-k": 23, "nj-math-2023-1": 23, "nj-math-2023-2": 28,
        "nj-math-2023-3": 27, "nj-math-2023-4": 32, "nj-math-2023-5": 30,
        "nj-math-2023-6": 29, "nj-math-2023-7": 24, "nj-math-2023-8": 29,
        "ia-ela-2024": 461, "ia-math-2024": 239, "id-ela-2022": 298,
        "wv-ela-2020": 564, "wv-math-2024": 724, "wv-science-2022": 384, "wv-social-2025": 482,
        "nv-social-2018": 438, "nv-science-2014": 208, "mt-math-2026": 234, "wa-social-2019": 544, "wa-math-2026": 264,
        "nm-science-2018": 214, "mn-social-2021": 398, "nh-ngss-2016": 208, "pa-science-2022": 289,
        "me-science-2019": 208, "me-math-2020": 318, "ok-math-2022": 276, "tx-ela-2017-a": 435, "tx-ela-2017-b": 220,
        "tx-math-2012-a": 342, "tx-math-2012-b": 196, "tx-science-2021-a": 329, "tx-science-2021-b": 190,
        "tx-social-2022-a": 439, "tx-social-2022-b": 316,
        "ct-ngss-2015": 208, "dc-ngss-2013": 208, "de-ngss-2013": 208, "hi-ngss-2016": 208,
        "md-ngss-2013": 208, "ri-ngss-2013": 208, "vt-ngss-2013": 208, "wa-ngss-2013": 208}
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
    assert comparison("GA", "9", "Science", [])["expected"] == 107
    assert "5.GM.B.3" in PUBLICATIONS["or-math-2021"].codes["5"]
    assert comparison("OR", "9", "Math", [])["id"] == "or-hs-math-2021"
    assert "9" not in PUBLICATIONS["or-math-2021"].codes
    nj = PUBLICATIONS["nj-science-2026"]
    # Four revisions called out in the June 3, 2026 adoption memo.
    for code, grades in (("K-ESS3-3", ["K"]), ("K-2-ETS1-1", GRADES[:3]),
                         ("3-ESS3-1", ["3"]), ("HS-ESS3-2", GRADES[9:])):
        assert [g for g in GRADES if code in nj.codes[g]] == list(grades)
    # A common code can have different wording in different jurisdictions.
    assert nj.wording["9"]["HS-ESS3-2"] != PUBLICATIONS["ca-science"].wording["9"]["HS-ESS3-2"]


def _oh_row(page, x, text, size=10, flags=0):
    return page, x, size, flags, [dict(text=text, size=size, flags=flags)]


def test_ohio_grade_columns_bands_and_exclusions(monkeypatch):
    from scripts import standards_editions as reader

    lines = [
        _oh_row(15, 36, "Introduction"),
        _oh_row(15, 41, "RL.K. 7 Example text-"),
        _oh_row(15, 59, "to-text task."),
        _oh_row(16, 41, "RL.K.8 (Not applicable to literature)"),
        _oh_row(26, 532, "RI.8 10 Example."),
        _oh_row(29, 401, "RF.1.2 Example."),
        _oh_row(32, 284, "W.1.4 (Begins in grade 3)"),
        _oh_row(62, 401, "L.11-12.6 Example."),
    ]
    monkeypatch.setattr(reader, "_ohio_lines", lambda *_: lines)
    assert statements("OH", "ELA", "", b"") == {
        "K": {"RL.K.7": "Example text-to-text task."}, "1": {"RF.1.2": "Example."},
        "8": {"RI.8.10": "Example."}, "11": {"L.11-12.6": "Example."}, "12": {"L.11-12.6": "Example."}}
    lines.append(_oh_row(62, 41, "L.11-12.6 Wrong column."))
    with pytest.raises(ValueError, match="grade column"):
        statements("OH", "ELA", "", b"")
    lines[-1] = _oh_row(62, 41, "Unrelated text.")
    with pytest.raises(ValueError, match="continuation"):
        statements("OH", "ELA", "", b"")


def test_ohio_math_keeps_power_and_clauses_and_refuses_lost_answer_boxes(monkeypatch):
    from scripts import standards_editions as reader

    lines = [
        _oh_row(23, 36, "3.OA.4 Example \x00  \x00  \x00 .", 11, 16),
        _oh_row(50, 45, "7.SP.4 [Deleted standard]", 11, 16),
        _oh_row(50, 36, "Heading", 11, 16),
        _oh_row(50, 36, "7.SP.5 Example.", 11, 16),
        _oh_row(50, 45, "a. Explain.", 11, 16),
        _oh_row(53, 36, "8.EE.3 Example 10", 11, 16),
    ]
    lines[-1][-1].extend([dict(text="8", size=7, flags=3), dict(text=".", size=11, flags=0)])
    monkeypatch.setattr(reader, "_ohio_lines", lambda *_: lines)
    assert statements("OH", "Math", "", b"") == {
        "3": {"3.OA.4": "Example □ □ □."}, "7": {"7.SP.5": "Example. a. Explain."},
        "8": {"8.EE.3": "Example 10⁸."}}
    lines[0] = _oh_row(23, 36, "3.OA.4 Example.", 11, 16)
    with pytest.raises(ValueError, match="missing Ohio answer boxes"):
        statements("OH", "Math", "", b"")
    lines[0] = _oh_row(23, 36, "4.OA.4 Example.", 11, 16)
    with pytest.raises(ValueError, match="wrong Ohio grade"):
        statements("OH", "Math", "", b"")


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


def test_only_pinned_pa_economics_can_repeat_in_separated_benchmark_lists(monkeypatch):
    from dataclasses import replace
    from src.lms_agents.tools.standards_sources import wording_digest

    name, code, text = "pa-social-2026", "6.1.9-12.A", "Economic choices."
    data = {g: {code: text} for g in ("9", "12")}
    with pytest.raises(ValueError, match="noncontiguous"):
        list(catalog_rows(name, data))
    index = {g: {code: wording_digest(text)} for g in data}
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], wording=index))
    rows = list(catalog_rows(name, data))
    assert [r["grade_level"] for r in rows] == ["9", "12"]
    assert {r["code"] for r in rows} == {code} and len({r["standard_id"] for r in rows}) == 2
    with pytest.raises(ValueError, match="different statements"):
        list(catalog_rows(name, dict(data, **{"12": {code: "Different"}})))
    with pytest.raises(ValueError, match="noncontiguous"):
        list(catalog_rows(name, {"9": data["9"], "11": data["12"]}))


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


def test_florida_preserves_subparts_stacked_fractions_and_grade_placement(monkeypatch):
    from scripts import standards_editions as reader

    pages = [
        ("K", 27, [(72, 12, 4, "ELA.K.F.1.1: Fictional example."),
                   (90, 12, 4, "a. Keep this part."), (74, 11, 4, "Benchmark Clarifications:")]),
        ("11", 127, [(71, 12, 4, "ELA.11.R.2.3: Another"), (71, 11, 4, "fictional example.")]),
    ]
    monkeypatch.setattr(reader, "_florida_pages", lambda *_: iter(pages))
    assert statements("FL", "ELA", "", b"") == {
        "K": {"ELA.K.F.1.1": "Fictional example. a. Keep this part."},
        "11": {"ELA.11.R.2.3": "Another fictional example."}}
    pages[:] = [("3", 41, [(77, 12, 4, "MA.3.FR.1.1"), (152, 12, 4, "Model"),
                          (391, 9, 4, "1"), (390, 9, 4, "𝑛 with paper."),
                          (152, 11, 6, "Example: Ignore this.")])]
    assert statements("FL", "Math", "", b"") == {"3": {"MA.3.FR.1.1": "Model 1/𝑛 with paper."}}
    pages[0][2].pop(3)
    with pytest.raises(ValueError, match="incomplete"):
        statements("FL", "Math", "", b"")
    pages[:] = [("4", 49, [(77, 12, 4, "MA.3.FR.1.1 Wrong grade.")])]
    with pytest.raises(ValueError, match="unexpected Florida grade"):
        statements("FL", "Math", "", b"")


def test_florida_pinned_wording_keeps_the_previous_grade_sets_and_cannot_certify_a_different_claim():
    from src.lms_agents.tools.standards_sources import _fl_ela, _FL_MATH

    assert PUBLICATIONS["fl-math-best"].codes == _FL_MATH
    assert PUBLICATIONS["fl-ela-best"].codes == {g: _fl_ela(g) for g in GRADES}
    assert PUBLICATIONS["fl-ela-best"].edition == "B.E.S.T. 2025"
    codes = PUBLICATIONS["fl-ela-best"].codes["8"]
    rows = [{"code": c, "description": "Different."} for c in codes]
    result = comparison("FL", "8", "ELA", codes, rows=rows)
    assert result["matched"] == len(codes) and result["matching_wording"] == 0
    assert result["different_wording"] == sorted(codes)


def test_nebraska_parent_standards_only_and_grade_sections(monkeypatch):
    from scripts import standards_editions as reader

    publication = PUBLICATIONS["ne-science-2024"]
    assert [len(publication.codes[g]) for g in GRADES[:9]] == [3, 3, 3, 4, 4, 4, 5, 6, 7]
    assert comparison("NE", "9", "Science", []) is None
    assert comparison("NE", "4", "Math", []) is None
    assert comparison("NE", "4", "Science", ["SC.4.4", "SC.4.4.2", "SC.4.4.2.a"])["matched"] == 1
    lines = [(20, ["SC.4.4 Topic", "SC.4.4.2 First line", "and continuation.",
                   "SC.4.4.2.a Indicator.", "Other guidance."])]
    monkeypatch.setattr(reader, "_nebraska_pages", lambda _: lines)
    assert statements("NE", "Science", "", b"") == {"4": {"SC.4.4.2": "First line and continuation."}}
    lines[0] = (20, ["SC.5.4.2 Another grade."])
    with pytest.raises(ValueError, match="grade"):
        statements("NE", "Science", "", b"")
    lines[0] = (20, ["SC.4.4.2 Missing continuation", "SC.4.4.2.a Indicator."])
    with pytest.raises(ValueError, match="incomplete"):
        statements("NE", "Science", "", b"")


def test_nebraska_comparison_keeps_pdf_punctuation_and_rejects_unknown_changes(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from scripts import preview_standards_editions as review

    companion = tmp_path / "ne-science-2024.xlsx"
    rows = {"4": {"SC.4.4.2": "Fictional.", "SC.4.2.1": "Example."}}
    assert review.nebraska_workbook(companion, rows)["status"] == "not_checked"
    book = Workbook()
    book.active.title = "Sheet1"
    book.active.append(["SC.4.2.1", "Example."])
    book.active.append(["SC.4.4.2 ", "Fictional"])
    book.active.append(["SC.4.4.2.a", "Indicator."])
    book.active.append(["SC.HS.1.1", "High school."])
    book.save(companion)
    with pytest.raises(ValueError, match="changed"):
        review.nebraska_workbook(companion, rows)
    monkeypatch.setattr(review, "_NE_WORKBOOK_SHA256", hashlib.sha256(companion.read_bytes()).hexdigest())
    result = review.nebraska_workbook(companion, rows)
    assert result["status"] == "needs_review" and result["matching_wording"] == 1
    assert result["different_wording"] == ["SC.4.4.2"]
    assert "Fictional" not in json.dumps(result) and rows["4"]["SC.4.4.2"] == "Fictional."
    rows["4"]["SC.4.4.2"] = "Other."
    with pytest.raises(ValueError, match="wording"):
        review.nebraska_workbook(companion, rows)
    del rows["4"]["SC.4.2.1"]
    with pytest.raises(ValueError, match="identifiers"):
        review.nebraska_workbook(companion, rows)


def _fictional_guide(guide, monkeypatch, last_heading="SC.4.4.2.f\nStandard: SC.4.4.2 Fictional."):
    import pymupdf
    from scripts import preview_standards_editions as review

    headings = {page: f"SC.4.4.2.{letter}\nStandard: SC.4.4.2 Fictional."
                for page, letter in zip([34, 41, 50, 58, 66], "abcde", strict=True)}
    headings[74] = last_heading
    with pymupdf.open() as pdf:
        for page in range(1, 75):
            sheet = pdf.new_page()
            if page in headings:
                sheet.insert_text((40, 40), headings[page])
        guide.write_bytes(pdf.tobytes())
    monkeypatch.setattr(review, "_NE_GUIDE_SHA256", hashlib.sha256(guide.read_bytes()).hexdigest())


def test_nebraska_guide_corroborates_only_the_known_period_difference(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from scripts import preview_standards_editions as review

    companion = tmp_path / "ne-science-2024.xlsx"
    book = Workbook()
    book.active.title = "Sheet1"
    book.active.append(["SC.4.4.2", "Fictional"])
    book.save(companion)
    monkeypatch.setattr(review, "_NE_WORKBOOK_SHA256", hashlib.sha256(companion.read_bytes()).hexdigest())
    rows = {"4": {"SC.4.4.2": "Fictional."}}
    guide = tmp_path / "ne-science-2024-guide-4.pdf"
    guide.write_bytes(b"changed")
    with pytest.raises(ValueError, match="guide changed"):
        review.nebraska_workbook(companion, rows)

    _fictional_guide(guide, monkeypatch)
    result = review.nebraska_workbook(companion, rows)
    assert result["status"] == "pdf_corroborated"
    assert result["matching_wording"] == 0 and result["different_wording"] == ["SC.4.4.2"]
    assert result["guide"]["pages"] == [34, 41, 50, 58, 66, 74] and result["guide"]["code"] == "SC.4.4.2"
    assert result["guide"]["wording_sha256"] == wording_digest("Fictional.")
    assert result["guide"]["url"].startswith("https://www.education.ne.gov/")
    assert "Fictional" not in json.dumps(result)


@pytest.mark.parametrize("last_heading", [
    "SC.4.4.2.f\nStandard: SC.4.4.2 Fictional",
    "SC.4.4.2.e\nStandard: SC.4.4.2 Fictional.",
    "SC.4.4.2.f\nStandard: SC.4.4.2 Fictional.\nStandard: SC.4.4.2 Different.",
    "SC.4.4.2.f\nStandard: SC.4.4.2 Different.",
])
def test_nebraska_guard_checks_each_heading_with_its_own_indicator(tmp_path, monkeypatch, last_heading):
    from scripts import preview_standards_editions as review

    guide = tmp_path / "guide.pdf"
    _fictional_guide(guide, monkeypatch, last_heading)
    with pytest.raises(ValueError, match="page 74"):
        review.nebraska_guide(guide, "Fictional.")


def test_kentucky_preserves_numbered_middle_grades_and_engineering_bands():
    from scripts.standards_editions import _kentucky_expectation

    codes = PUBLICATIONS["ky-science-2022"].codes
    assert [len(codes[g]) for g in GRADES] == [13, 12, 14, 17, 18, 16, 21, 23, 23, 71, 71, 71, 71]
    for code, grades in (("6-ESS1-1", ("6",)), ("MS-ETS1-1", GRADES[6:9]), ("K-2-ETS1-3", GRADES[:3]),
                         ("3-5-ETS1-1", GRADES[3:6]), ("HS-PS1-1", GRADES[9:])):
        assert tuple(g for g in GRADES if code in codes[g]) == grades
    page = "228\nHS-ESS3-2. Compare mock-\nups. *\nClarification Statement: Example."
    assert _kentucky_expectation(229, page, "HS") == (GRADES[9:], "HS-ESS3-2", "Compare mock-ups.")
    for invalid in (page.replace("228", "227"), page.replace("HS-", "MS-"),
                    page.replace("Clarification Statement:", ""), page.replace("ups.", "ups")):
        with pytest.raises(ValueError, match="Kentucky"):
            _kentucky_expectation(229, invalid, "HS")


def test_iowa_and_michigan_science_retain_their_grade_and_state_specific_codes():
    ia = PUBLICATIONS["ia-science-2025"].codes
    mi = PUBLICATIONS["mi-science-2015"].codes
    assert [g for g in GRADES if "6-ETS1-1" in ia[g]] == ["6"]
    assert [g for g in GRADES if "K-2-ETS1-1" in mi[g]] == ["K", "1", "2"]
    assert {"MS-ESS2-5", "MS-ESS2-5MI"} <= mi["7"]
    assert "4-ESS1-1MI" in mi["4"] and "4-ESS1-1MI" not in ia["4"]
    ss = PUBLICATIONS["ia-social-2026"].codes
    assert ss["7"] == {f"SS.7.{i}" for i in range(1, 40)}
    assert comparison("IA", "9", "Social Studies", []) is None


def test_michigan_keeps_wrapped_local_identifier_and_detects_conflicting_repeated_rows():
    from scripts.standards_editions import _michigan_rows

    rows = [("MS-ESS2-5", "MS", "A task. * **"), ("MS-ESS2-5", "MS", " MI A local task.**"),
            ("K-2-ETS1-1", "K-2", "An engineering task.")]
    assert list(_michigan_rows(rows + [rows[-1]])) == [
        (GRADES[6:9], "MS-ESS2-5", "A task."), (GRADES[6:9], "MS-ESS2-5MI", "A local task."),
        (GRADES[:3], "K-2-ETS1-1", "An engineering task.")]
    with pytest.raises(ValueError, match="Michigan repetition"):
        list(_michigan_rows(rows + [("K-2-ETS1-1", "K-2", "A changed task.")]))


def test_explicit_grade_placements_and_publication_gaps():
    assert len(REFERENCE) == 1960
    assert len({s for s, _, _ in REFERENCE}) == 48
    assert sum(len(hashes) for p in PUBLICATIONS.values() for hashes in (p.wording or {}).values()) == 84777
    for state, grade, subject in [("KS", "6", "ELA"), ("KS", "9", "Math"), ("RI", "2", "ELA"),
                                  ("AL", "9", "Science"), ("LA", "9", "Social Studies"), ("MA", "9", "Math"),
                                  ("MS", "K", "ELA")]:
        assert (state, grade, subject) not in REFERENCE
    for state in ("NC", "OK"):
        assert comparison(state, "8", "ELA", [])["wording_available"]
    nc = PUBLICATIONS["nc-ela-2017"].codes
    assert all(len(nc[str(g)]) == 36 for g in range(9, 13))
    assert nc["9"] == nc["10"] and nc["11"] == nc["12"] and nc["10"].isdisjoint(nc["11"])
    assert [comparison("PA", g, "Social Studies", []) for g in ("10", "11")] == [None, None]
    assert [comparison("OK", str(g), "ELA", [])["expected"] for g in range(9, 13)] == [53, 53, 52, 52]
    assert {"RI.K.8", "L.K.3"}.isdisjoint(PUBLICATIONS["nc-ela-2017"].codes["K"])
    assert "L.1.3" not in PUBLICATIONS["nc-ela-2017"].codes["1"]
    assert comparison("CO", "9", "Math", []) is None
    assert "SC.MS.3.11" in PUBLICATIONS["co-science"].codes["8"] - PUBLICATIONS["co-science"].codes["9"]
    assert "1.ETS1.1" in PUBLICATIONS["or-science"].codes["1"] - PUBLICATIONS["or-science"].codes["K"]
    assert "5.RI.5" in PUBLICATIONS["sd-ela"].codes["5"]
    assert comparison("SD", "6", "ELA", []) is None
    assert comparison("OK", "9", "Science", []) is None
    assert {"HS-LS1-6", "HS-LS1-7"} <= PUBLICATIONS["nd-science"].codes["12"]
    # The Kansas source has a band. Wyoming places the same identifier under Grade 1 alone.
    for source, grades in (("ks-science", ["K", "1", "2"]), ("wy-science", ["1"])):
        assert [g for g in GRADES if "K-2-ETS1-1" in PUBLICATIONS[source].codes[g]] == grades


def test_colorado_repeats_an_expectation_on_skills_rows_but_never_with_conflicting_text():
    from io import BytesIO
    from openpyxl import Workbook

    def extract(code, second):
        book = Workbook()
        book.active.append(["Subject", "Grade", *[""] * 6, "Grade Level Expectation", "GLE Code"])
        for statement in ["1. Fictional.", second]:
            book.active.append(["Science", "Middle School", *[""] * 6, statement, code])
        body = BytesIO()
        book.save(body)
        return statements("CO", "Science", "", body.getvalue())

    assert extract("SC.MS.1.1", "1. Fictional.") == {g: {"SC.MS.1.1": "Fictional."} for g in GRADES[6:9]}
    with pytest.raises(ValueError, match="inconsistent"):
        extract("SC.MS.1.1", "1. Other.")
    with pytest.raises(ValueError, match="conflicting"):
        extract("SC.HS.1.1", "1. Fictional.")


def test_grade_column_and_footnote_handling_in_science_and_ela(monkeypatch):
    from scripts import standards_editions as reader

    sample = [(31, 43, "5.RI.5"), (31, 92, "First line"), (32, 32, "Adopted April 14, 2025"),
              (32, 92, "second line."), (37, 43, "5.RI.5"), (37, 92, "Ambiguous."),
              (41, 43, "7.RL.8"), (41, 92, "Not applicable to literature")]
    monkeypatch.setattr(reader, "_lines", lambda *_: iter(sample))
    assert statements("SD", "ELA", "", b"") == {"5": {"5.RI.5": "First line second line."}}
    sample[:] = [(3, 72, "Grade 1 Science Content Standards"), (3, 108, "K-2-ETS1-1 Fictional"),
                 (3, 112, "continuation."), (3, 108, "• Extra guidance.")]
    assert statements("WY", "Science", "", b"") == {"1": {"K-2-ETS1-1": "Fictional continuation."}}
    del sample[2]
    with pytest.raises(ValueError, match="incomplete Wyoming"):
        statements("WY", "Science", "", b"")
    monkeypatch.setattr(reader, "_blocks", lambda *_: [(11, ["K.PS2.1 Fictional.*", "Clarification Statement: Extra."])])
    assert statements("OK", "Science", "", b"") == {"K": {"K.PS2.1": "Fictional."}}
