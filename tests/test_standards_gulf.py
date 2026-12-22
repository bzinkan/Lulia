"""Regression coverage for the pinned Gulf publications without bundling the documents."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts import standards_gulf as gulf


def _pages(monkeypatch, *pages):
    monkeypatch.setattr(gulf, "_pages", lambda *args, **kwargs: iter(pages))


def test_alabama_uses_grade_number_and_keeps_details(monkeypatch):
    _pages(monkeypatch, (27, [
        (692, 35, 12, "Kindergarten"), (165, 101, 12, "1. Describe"),
        (183, 115, 12, "the change."), (219, 129, 12, "Examples: light and heat"),
        (183, 140, 18, "Topic heading"), (165, 159, 12, "2."),
        (196, 159, 12, "Build a model."), (208, 175, 12, "a. Show how."),
        (202, 190, 11, "Clarification: Use arrows."), (665, 204, 12, "Patterns")]))
    reader = gulf._al_science(b"")
    assert next(reader) == (("K",), "K.1", "Describe the change. Examples: light and heat")
    assert next(reader) == (("K",), "K.2", "Build a model. a. Show how. Clarification: Use arrows.")
    with pytest.raises(ValueError, match="count"):
        next(reader)


@pytest.mark.parametrize("grade,text", [
    ("Grade 1", "1. Identify."), ("Kindergarten", "2. Skipped."), ("Kindergarten", "1. Incomplete"),
])
def test_alabama_no_unscoped_or_partial_objective(monkeypatch, grade, text):
    _pages(monkeypatch, (27, [(692, 35, 12, grade), (165, 101, 12, text)]))
    with pytest.raises(ValueError):
        next(gulf._al_science(b""))


def _expectation(grade, code):
    return [(740, 20, 12, grade), (716, 585, 10, "MARCH 2017"), (690, 57, 14, code),
            (75, 127, 11, "Performance Expectation"), (274, 122, 11, "Describe"),
            (274, 134, 11, "the model."), (80, 185, 11, "Clarification Statement"),
            (274, 150, 11, "Examples are not part of the expectation.")]


@pytest.mark.parametrize("grade,page,code", [("K", 5, "K-LS-1-1"), ("8", 1, "8-MS-PS1-1")])
def test_science_preserves_primary_code_and_exact_cell(grade, page, code):
    lines = _expectation(grade, code)
    assert gulf._la_expectation(grade, page, lines) == (code, "Describe the model.")
    with pytest.raises(ValueError, match="headers"):
        gulf._la_expectation(grade, page, lines[:-2])


@pytest.mark.parametrize("grade,page,code", [
    ("K", 5, "K-LS1-1"), ("K", 4, "K-LS-1-1"), ("6", 1, "7-MS-LS1-1"), ("6", 1, "6-LS1-1"),
])
def test_louisiana_rejects_unsupported_identifiers(grade, page, code):
    with pytest.raises(ValueError, match="science code"):
        gulf._la_expectation(grade, page, _expectation(grade, code))


def test_archive_requires_grade_pdf_and_ignores_other_courses(monkeypatch):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("Science Standards - Life Science.pdf", b"")
    with pytest.raises(ValueError, match="grade file"):
        next(gulf._la_science(data.getvalue()))
    with ZipFile(data, "a") as archive:
        archive.writestr(f"{gulf._LA_FOLDER}/00 Science Standards - Kindergarten.pdf", b"test")
    _pages(monkeypatch, (1, _expectation("K", "K-PS2-1")), (2, _expectation("K", "K-PS2-1")))
    with pytest.raises(ValueError, match="Repeated"):
        list(gulf._la_science(data.getvalue()))


def test_louisiana_ela_preserves_grade_band_and_page_break(monkeypatch):
    monkeypatch.setattr(gulf, "_ELA_SECTIONS", {"Writing Standards": ("W", 2)})
    header = (490, 59, 12, "Grades 9 – 10")
    pages = [(48, [header, (36, 105, 12, "Writing Standards"),
                   (40, 672, 12, "1. Compare teacher-"), (566, 761, 10, "48")]),
             (49, [header, (54, 102, 12, "created texts."), (36, 125, 12, "a. Cite evidence."),
                   (36, 133, 12, "Range of Writing"), (36, 148, 12, "2. Write independently.")])]
    assert list(gulf._ela_grade("9-10", pages)) == [
        (("9", "10"), "W.9-10.1", "Compare teacher-created texts. a. Cite evidence."),
        (("9", "10"), "W.9-10.2", "Write independently."),
    ]
    with pytest.raises(ValueError, match="grade"):
        list(gulf._ela_grade("11-12", pages))
    with pytest.raises(ValueError, match="Missing"):
        list(gulf._ela_grade("9-10", pages[:1]))


def test_ela_omits_unavailable_objectives_without_renumbering(monkeypatch):
    monkeypatch.setattr(gulf, "_ELA_SECTIONS", {"Language Standards": ("L", 4)})
    lines = [(510, 55, 12, "Grade 2"), (36, 110, 12, "Language Standards"),
             (36, 180, 12, "1. Begins in grade 4"), (36, 208, 12, "2. Mastered in grade 1."),
             (36, 240, 12, "3. (Not applicable to literature)"), (36, 280, 12, "4. Ask questions.")]
    assert list(gulf._ela_grade("2", [(15, lines)])) == [(("2",), "L.2.4", "Ask questions.")]


def test_social_studies_does_not_mix_practices_or_footers(monkeypatch):
    _pages(monkeypatch, (9, [(49, 165, 11, "K-2.SP1. Practice"), (36, 180, 12, "HISTORY"),
                             (54, 450, 11, "● K.1 Compare sources."), (90, 460, 11, "a. Identify"),
                             (570, 745, 10, "9")]),
           (10, [(108, 65, 11, "their dates."), (36, 117, 12, "CIVICS"), (54, 221, 11, "● K.2 Discuss.")]))
    monkeypatch.setattr(gulf, "_SOCIAL_COUNTS", (2,))
    monkeypatch.setattr(gulf, "_GRADES", "K")
    assert list(gulf._la_social(b"")) == [
        (("K",), "K.1", "Compare sources. a. Identify their dates."),
        (("K",), "K.2", "Discuss."),
    ]
    _pages(monkeypatch, (9, [(54, 112, 11, "● 1.1 Wrong grade.")]))
    with pytest.raises(ValueError, match="sequence"):
        list(gulf._la_social(b""))


def test_mississippi_keeps_nested_parts_across_pages_and_excludes_headers():
    tables = [
        (113, [(72, 180, 12, "W.8.3"), (139, 191, 12, "Write a teacher-"),
               (139, 205, 12, "guided narrative."), (157, 219, 12, "a. Describe")]),
        (114, [(72, 96, 12, "Identifier"), (139, 96, 12, "Standard"),
               (175, 200, 12, "a setting."), (72, 219, 12, "W.8.4"), (139, 219, 12, "Edit.")]),
    ]
    assert list(gulf._ms_tables(tables)) == [
        ("W.8.3", "Write a teacher-guided narrative. a. Describe a setting."), ("W.8.4", "Edit.")
    ]


@pytest.mark.parametrize("marker", ["^", "ǂ", "*"])
def test_mississippi_attaches_grade_specific_notes_only_to_marked_items(marker):
    rows = [(72, 100, 12, "RI.11.8"), (139, 100, 12, f"Evaluate sources. {marker}"),
            (72, 130, 12, "RI.11.9"), (139, 130, 12, "Compare sources.")]
    with pytest.raises(ValueError, match="footnote"):
        list(gulf._ms_tables([(158, rows)]))
    note = [(86, 310, 12, f"{marker} Consider"), (86, 326, 12, "a second text.")]
    assert list(gulf._ms_tables([(158, rows), (159, note)])) == [
        ("RI.11.8", f"Evaluate sources. {marker} Consider a second text."),
        ("RI.11.9", "Compare sources."),
    ]


def test_mississippi_never_guesses_the_conflicting_kindergarten_labels():
    pages = [(29, [(72, 300, 12, "RL.K.7"), (139, 300, 12, "Explain a story.")]),
             (30, [(72, 300, 12, "RL.K.7"), (139, 300, 12, "Study information.")])]
    with pytest.raises(ValueError, match="Repeated"):
        list(gulf._ms_tables(pages))
    assert gulf._MS_SECTIONS[0][0] == 37


def test_mississippi_checks_course_grade_and_placeholder_scope(monkeypatch):
    lines = [(72, 115, 12, "RL.1.8"), (139, 115, 12, "Not applicable to literature"),
             (72, 205, 12, "W.1.9"), (139, 205, 12, "Begins in Grade 4")]
    assert list(gulf._ms_tables([(38, lines)])) == [("RL.1.8", None), ("W.1.9", None)]
    _pages(monkeypatch, (37, [(72, 75, 12, "English I")]), (38, lines))
    with pytest.raises(ValueError, match="introduction"):
        list(gulf._ms_ela(b""))
    _pages(monkeypatch, (37, [(72, 75, 12, "Grade 1")]), (38, lines))
    with pytest.raises(ValueError, match="identifiers"):
        list(gulf._ms_ela(b""))
