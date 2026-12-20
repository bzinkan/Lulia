"""Synthetic grade and course fixtures. No teacher content or network calls."""
from copy import deepcopy
import json

import pytest

from scripts import standards_hoosier as indiana
from src.lms_agents.tools.standards_sources import wording_digest


def _pdf(first, pages):
    import pymupdf

    with pymupdf.open() as pdf:
        for _ in range(first - 1):
            pdf.new_page().insert_text((50, 50), "Front matter to exclude.")
        for number, text in enumerate(pages, first):
            pdf.new_page().insert_text((50, 50), f"{text}\n{number}", fontsize=6)
        return pdf.tobytes()


def _ela_pages():
    header = "2023 Indiana Academic Standards: Grades 11-12 English/Language Arts"
    lines = []
    for name, key, size in [
        ("Reading Comprehension", "RC", 14), ("Writing", "W", 5),
        ("Communication and Collaboration", "CC", 8),
    ]:
        lines.extend([name, "Learning Outcome: Do not include the introduction."])
        for i in range(1, size + 1):
            lines.extend([f"11-12.{key}.{i}", "Read the text and", "compare two details. (E)"])
    return ["\n".join([header, *lines[:4]]), "\n".join([header, *lines[4:]])]


def test_ela_bands_preserve_wrapped_statements():
    rows = list(indiana.HOOSIER_READERS["IN", "ELA"](_pdf(4, _ela_pages())))
    assert len(rows) == 27
    assert rows[0] == (("11", "12"), "11-12.RC.1", "Read the text and compare two details. (E)")
    assert rows[-1][1] == "11-12.CC.8"
    assert all(r[2] == rows[0][2] for r in rows)


@pytest.mark.parametrize(("original", "replacement"), [
    ("Grades 11-12", "Grades 9-10"), ("2023", "2022"), ("11-12.CC.4", "11-12.CC.3"),
    ("11-12.W.2", "11-12.RC.15"), ("11-12.W.4", ""), ("Writing", "History"),
])
def test_ela_rejects_header_drift_and_missing_boundaries(original, replacement):
    pages = _ela_pages()
    pages[1] = pages[1].replace(original, replacement)
    with pytest.raises(ValueError):
        list(indiana._ela(_pdf(4, pages)))


def _science_pages():
    return [
        f"Indiana Academic Standards: Grade 1 Science\n{code} Topic\n"
        f"Students who demonstrate understanding can:\n{code}\nObserve the model. [Clarification: Count dots.]\n"
        "Science and Engineering Practices\nThis is supporting material."
        for code in [*(f"1-PS4-{i}" for i in range(1, 9)), "K-2-ETS1-1", "K-2-ETS1-3"]
    ]


def test_science_banded_engineering_code_belongs_to_printed_grade():
    rows = list(indiana.HOOSIER_READERS["IN", "Science"](_pdf(6, _science_pages())))
    assert len(rows) == 10
    assert rows[-1] == (("1",), "K-2-ETS1-3", "Observe the model. [Clarification: Count dots.]")


@pytest.mark.parametrize(("original", "replacement"), [
    ("Grade 1", "Grade 2"), ("1-PS4-1", "1-PS4-2"), ("1-PS4-1", "3-5-ETS1-1"),
    ("1-PS4-1 Topic", "1-PS4-9 Topic"), ("Science and Engineering Practices", "Unknown heading"),
])
def test_science_rejects_mismatched_pages_and_identifiers(original, replacement):
    pages = _science_pages()
    pages[0] = pages[0].replace(original, replacement)
    with pytest.raises(ValueError):
        list(indiana._science(_pdf(6, pages)))


def test_course_reader_requires_both_printed_code_and_table_text():
    text = "2026 Indiana Academic Standards: Economics\nDomain 1\nE.1.1\nFirst line\ncontinues.\n5"
    cells = [("Domain 1", None), ("E.1.1", "First line continues.")]
    assert list(indiana._course_rows("Economics", [(5, text, cells)])) == [
        ("E.1.1", 5, "First line continues.")]
    for changed in (cells[:-1], cells + cells, [("E.1.1", "Invented.")], [("E.1.1", None)]):
        with pytest.raises(ValueError):
            list(indiana._course_rows("Economics", [(5, text, changed)]))
    with pytest.raises(ValueError):
        list(indiana._course_rows("Global Economics", [(5, text, cells)]))


def test_guide_reads_current_column_only_and_keeps_empty_older_rows():
    import pymupdf
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=792, height=612)
        for y in (70, 130, 190, 250):
            page.draw_rect(pymupdf.Rect(57, y, 119, y + 0.75))
        for x, y, value in [(70, 95, "E.1.1"), (124, 95, "Identify costs."), (413, 95, "E.1.2"),
                            (413, 150, "E.1.1"), (70, 215, "E.1.2"), (124, 215, "Choose.")]:
            page.insert_text((x, y), value)
        assert indiana._guide_fingerprints(pdf, "Economics") == {
            "E.1.1": wording_digest("Identify costs."), "E.1.2": wording_digest("Choose."),
        }
        with pytest.raises(ValueError, match="Missing USG.2.4"):
            indiana._guide_fingerprints(pdf, "U.S. Government")
        page.insert_text((70, 155), "E.1.2")
        with pytest.raises(ValueError, match="guide row"):
            indiana._guide_fingerprints(pdf, "Economics")


def test_review_only_guide_exceptions(tmp_path):
    courses = json.loads(indiana.COURSE_FILE.read_text(encoding="utf-8"))["courses"]
    guides = {k: v["guide"] for k, v in courses.items() if v.get("guide")}
    assert len(guides) == 5 and sum(len(g["held_codes"]) for g in guides.values()) == 21
    assert all(set(g["held_codes"]) <= courses[k]["wording"].keys() for k, g in guides.items())
    assert len(guides["Economics"]["guide_only"]) == 14
    (tmp_path / guides["Economics"]["file"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="correlation guide changed"):
        indiana.checked_guides(tmp_path, courses)
    del courses["Economics"]["guide"]
    with pytest.raises(ValueError, match="guide inventory"):
        indiana.checked_guides(tmp_path, courses)


def test_pinned_registry_keeps_ambiguous_economics_statements_separate():
    registry = json.loads(indiana.COURSE_FILE.read_text(encoding="utf-8"))
    courses = registry["courses"]
    assert len(courses) == 10
    assert {k: len(v["wording"]) for k, v in courses.items()} == indiana._COURSES
    assert sum(indiana._COURSES.values()) == 474
    for source in courses.values():
        assert source["wording"].keys() == source["pages"].keys() == source["normalized_words"].keys()
    indiana._check_collisions(courses)
    altered = deepcopy(courses)
    altered["Economics"]["wording"]["GE.6.1"] = altered["Global Economics"]["wording"]["GE.6.1"]
    with pytest.raises(ValueError, match="collisions"):
        indiana._check_collisions(altered)


def _records():
    return [
        dict(standard_id=str(i), code="E.1.1", tier="state", subject="Social Studies", state_code="IN",
             framework_id="a", grade_level="9-12", description=description)
        for i, description in enumerate(["Name two resources.", "Draw two resources."])
    ]


def _source(code, text):
    return dict(wording={code: wording_digest(text)}, normalized_words={code: indiana._word_hash(text)},
                pages={code: 5})


def test_course_review_flags_other_codes_and_cross_course_collisions_without_picking_rows():
    courses = {"Economics": _source("E.1.1", "Name two resources.")}
    rows = _records()
    review = list(indiana.course_review(courses, rows))
    assert [item["grade"] for item in review] == ["9", "10", "11", "12"]
    assert all(r["exact_without_other_code"] for r in review)
    for alternate in ("E.1.1", "GE.2.1"):
        courses["Global Economics"] = _source(alternate, "Draw two resources. (E)")
        review = list(indiana.course_review(courses, rows))
        assert all(not item["exact_without_other_code"] and len(item["candidates"]) == 2 for item in review)
    assert rows == _records()


@pytest.mark.parametrize("bad", [
    {"tier": "custom"}, {"uploaded_by": "teacher"}, {"state_code": "OH"},
    {"subject": "Science"}, {"is_active": False},
])
def test_course_review_rejects_private_or_mixed_partitions(bad):
    rows = _records()
    rows[-1].update(bad)
    with pytest.raises(ValueError, match="public Indiana"):
        list(indiana.course_review({}, rows))
