"""No network or state prose. Check grade, edition and companion-file boundaries."""
from dataclasses import replace

import pytest

from scripts.check_standards_sources import checked_statements
from scripts.standards_ngss import _state_additions, new_mexico
from scripts.standards_south import _course_rows
from src.lms_agents.tools.standards_coverage import classroom_coverage, coverage_for, digest, publication_choice
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_DISAGREEMENTS, wording_digest


def test_tennessee_course_and_edition_boundaries():
    pub = PUBLICATIONS["tn-social-2017"]
    assert sum(len(pub.codes[g]) for g in "K12345678") == 406
    assert all(pub.codes[g] == pub.codes["9"] for g in ("10", "11", "12"))
    assert len(pub.codes["9"]) == 618
    assert "GC.35" in pub.codes["9"] and "GC.36" not in pub.codes["9"]
    assert "US.01" not in pub.codes["8"] and "SSP.01" not in pub.codes["9"]
    assert "2027" in pub.transition


def test_wrapped_bullets_never_take_text_from_the_neighboring_column():
    from scripts.standards_south import _content_lines

    lines = [(150, 10, "Compare"), (169, 25, "• Area of"), (413, 27, "• Climate in"),
             (431, 40, "the north"), (187, 42, "the region"), (169, 57, "• Roads"),
             (413, 58, "•"), (431, 58, "Railways")]
    assert " ".join(_content_lines(lines)) == "Compare • Area of the region • Climate in the north • Roads • Railways"
    with pytest.raises(ValueError, match="continuation"):
        _content_lines([(169, 25, "• First"), (151, 40, "Orphan")])


def test_course_table_preserves_hyphen_and_ignores_strand_column():
    pages = [("US", 203, [(91, 22, "US.01"), (151, 20, "Check a two-"),
                           (151, 29, "page source."), (657, 20, "G, P")], [10, 35])]
    assert list(_course_rows(pages, "US", 1)) == [(("9", "10", "11", "12"), "US.01", "Check a two-page source.")]
    with pytest.raises(ValueError, match="course"):
        list(_course_rows(pages, "GC", 1))
    with pytest.raises(ValueError, match="count"):
        list(_course_rows(pages, "US", 2))


def test_nm_state_codes_preserve_suffix_and_are_added_only_to_their_band():
    pub = PUBLICATIONS["nm-science-2018"]
    base = PUBLICATIONS["de-ngss-2013"]
    assert pub.companion_sha256 == base.sha256 and pub.guidance == base.url
    for grade in base.codes:
        assert all(pub.wording[grade][k] == v for k, v in base.wording[grade].items())
        new = pub.codes[grade] - base.codes[grade]
        if grade in ("1", "5"):
            assert new == {f"{grade}-SS-1 NM"}
        elif grade in ("6", "7", "8"):
            assert new == {"MS-ESS3-3 NM"}
        elif grade in ("9", "10", "11", "12"):
            assert new == {"HS-LS2-7 NM", "HS-SS-1 NM", "HS-SS-2 NM"}
        else:
            assert not new


def test_nm_never_uses_a_partial_rule_or_substitute_topic_list(tmp_path, monkeypatch):
    text = ("(a) 1-SS-1 NM: One. (b) 5-SS-1 NM: Two. (2) Middle and high school: "
            "(a) MS-ESS3-3 NM: Three. (b) HS-LS2-7 NM: Four. (c) HS-SS-1 NM: Five. (d) HS-SS-2 NM: Six.")
    assert [x[2] for x in _state_additions(text)] == ["One.", "Two.", "Three.", "Four.", "Five.", "Six."]
    with pytest.raises(ValueError):
        list(_state_additions(text.replace("HS-LS2-7 NM", "HS-LS2-7")))
    with pytest.raises(ValueError, match="NGSS"):
        list(new_mexico(b"rule", b"other"))
    name = "nm-science-2018"
    rule = tmp_path / (name + ".pdf")
    rule.write_bytes(b"rule")
    prior = digest("NM", "K", "Science", [])
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], sha256=wording_digest("rule")))
    with pytest.raises(FileNotFoundError):
        checked_statements(name, rule)
    monkeypatch.undo()
    monkeypatch.setitem(PUBLICATIONS, name, replace(PUBLICATIONS[name], companion_sha256="changed"))
    assert prior != digest("NM", "K", "Science", [])


@pytest.mark.parametrize("code", sorted(SOURCE_DISAGREEMENTS["pa-science-2022"]))
def test_pa_competing_official_statements_block_automatic_choices_and_receipts(code, monkeypatch):
    name = "pa-science-2022"
    pub = PUBLICATIONS[name]
    grade = next(g for g, values in pub.codes.items() if code in values)
    rows = [{"standard_id": str(i), "framework_id": "public", "state_code": "PA", "tier": "state",
             "code": code, "grade_level": grade, "subject": "Science", "description": text}
            for i, text in enumerate(["Agency version.", "Other version."])]
    monkeypatch.setitem(PUBLICATIONS, name, replace(pub, codes={grade: {code}},
                        wording={grade: {code: wording_digest(rows[0]["description"])}}))
    assert publication_choice("PA", grade, "Science", rows) is None
    chosen = rows[:1]
    review = classroom_coverage("PA", grade, "Science", chosen)
    from scripts.audit_standards import _published_codes
    assert review["code_checks"] == {code: "sources"}
    assert _published_codes([code], review["publication"], review)["disputed"] == [code]
    both = classroom_coverage("PA", grade, "Science", chosen, conflicts=[code])
    assert both["code_checks"] == {code: "conflict"}
    assert both["publication"]["source_disagreements"] == [code]
    assert review["publication"]["source_disagreements"] == [code]
    receipt = {"reviewer": "Fixture", "reviewed_at": "2025-01-01", "source_url": pub.url, "edition": pub.edition,
               "digest": digest("PA", grade, "Science", chosen, pub.url, pub.edition)}
    assert coverage_for("PA", grade, "Science", chosen, receipts={review["key"]: receipt})["status"] == "unverified"
    custom = [dict(rows[0], tier="custom")]
    assert "code_checks" not in classroom_coverage("PA", grade, "Science", custom)
