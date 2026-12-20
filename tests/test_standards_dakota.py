"""Guard North Dakota PDF section boundaries, grade bands, list numbering and subparts."""

import pytest

from scripts import standards_dakota as nd


def test_ela_keeps_lettered_subparts_excluding_reading_notes_and_headings():
    lines = ["Third Grade", "3.F.8 Decode a made-up well-", "known example.", "a. Use syllables.",
             "•", "closed syllables", "*NOTE: Teacher guidance.", "continued note", "Fluency",
             "3.F.12 Read examples.", "Foundations of Writing", "Learners will write.",
             "Standard F.13 is mastered in second grade.", "3.F.14 Write a sentence."]
    assert list(nd._ela_page(19, lines)) == [
        (("3",), "3.F.8", "Decode a made-up well-known example. a. Use syllables. • closed syllables"),
        (("3",), "3.F.12", "Read examples."), (("3",), "3.F.14", "Write a sentence.")]


def test_ela_high_school_pairs_keep_their_printed_band_and_letter():
    assert list(nd._ela_page(38, ["Eleventh and Twelfth Grades", "11-12.R.3b. Compare fictional texts."])) == [
        (("11", "12"), "11-12.R.3b", "Compare fictional texts.")]
    assert list(nd._ela_page(35, ["Ninth and Tenth Grades", "9-10.R.3a Summarize."])) == [
        (("9", "10"), "9-10.R.3a", "Summarize.")]


@pytest.mark.parametrize("label", ["Third Grade", "Eleventh and Twelfth Grades", "No label"])
def test_ela_rejects_missing_or_inconsistent_page_grade(label):
    with pytest.raises(ValueError, match="page 11"):
        list(nd._ela_page(11, [label, "K.R.3b Fictional."]))


def _economics(first):
    return [(0, 69, 100, 70, first),
            (0, 157, 100, 170, "\n".join(f"E.3_5.{n} Older." for n in range(1, 9))),
            (0, 307, 100, 325, "Guiding Questions\nE.K._2.5 Alternate spelling.")]


def test_social_pinned_overview_excludes_duplicate_teaching_table(monkeypatch):
    first = "\n".join(f"E.K_2.{n} Compare\nexamples. ♦" for n in range(1, 6))
    monkeypatch.setattr(nd, "_pages", lambda *_: [(13, _economics(first))])
    items = list(nd.DAKOTA_READERS["ND", "Social Studies"](b""))
    assert len(items) == 13
    assert items[4] == (("K", "1", "2"), "E.K_2.5", "Compare examples.")
    assert items[-1] == (("3", "4", "5"), "E.3_5.8", "Older.")


@pytest.mark.parametrize("line", [
    "E.K_2.2 Missing first.", "E.K_2.1 One.\nE.K_2.1 Duplicate.", "G.K_2.1 Wrong strand.",
    "E.K_2.1 Incomplete list.",
])
def test_social_rejects_numbering_or_strand_drift(monkeypatch, line):
    monkeypatch.setattr(nd, "_pages", lambda *_: [(13, _economics(line))])
    with pytest.raises(ValueError, match="page 13"):
        list(nd._social(b""))
