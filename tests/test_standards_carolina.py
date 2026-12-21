"""Exercise NC DPI's 2017 plain-text layout without copying the agency publication."""

from collections import Counter
from hashlib import sha256

import pytest

from scripts import standards_carolina as reader


@pytest.fixture
def course():
    lines = ["ELA Standard Course of Study", "Reading Foundational Skills"]
    for number, grades in enumerate(("K1", "K12345", "K1", "K12345", "K12345"), 1):
        for grade in grades:
            lines.append(f"RF.{grade}.{number} Read the word.")
    for title, strand, count in (
        ("Reading Literature", "RL", 10), ("Reading Informational", "RI", 10),
        ("Writing", "W", 6), ("Speaking and Listening", "SL", 5), ("Language", "L", 6),
    ):
        lines.append(title)
        for number in range(1, count + 1):
            anchor = "R" if title.startswith("Reading") else strand
            lines.append(f"CCR Anchor Standard {anchor}.{number} – Anchor text.")
            if strand == "RL" and number == 8:
                lines.append("K-12 Not applicable to literature.")
                continue
            for grade in (*"K12345678", "9-10", "11-12"):
                code = f"{strand}.{grade}.{number}"
                text = "Use an example."
                if code == "RI.K.8":
                    text = "Begins in grade 1."
                elif code in {"L.K.3", "L.1.3"}:
                    text = "(Begins in grade 2)"
                elif code == "W.4.3":
                    text = 'Write a story.\na. Describe  the\nsetting.\nb. End it."'
                elif strand == "L" and number <= 2:
                    text = "Use the continuum.\n* Name a noun\n*  Use a verb"
                elif code == "RL.9-10.10":
                    text = "By the end of grade 9, compare.\nBy the end of grade 10, explain."
                lines.append(f"{code} {text}")
    return "\n\n".join(lines)


def test_grade_inventory_keeps_subparts_and_literal_punctuation(course, monkeypatch):
    body = course.replace("\n", "\r\n").encode("utf-8-sig")
    monkeypatch.setattr(reader, "_SHA256", sha256(body).hexdigest())
    rows = list(reader.nc_ela_2017(body))
    assert Counter(g for (g,), _, _ in rows) == dict(zip("K12345678", (39, 40, 39, 39, 39, 39, 36, 36, 36)))
    text = {code: statement for _, code, statement in rows}
    assert len(text) == 343
    assert text["W.4.3"] == 'Write a story. a. Describe the setting. b. End it."'
    assert text["L.8.2"] == "Use the continuum. * Name a noun * Use a verb"
    assert text["RL.8.10"] == "Use an example."
    assert text["RF.1.5"] == "Read the word."
    assert not {"L.K.3", "L.1.3", "RI.K.8", "SL.8.6", "RF.2.1", "RF.3.3", "RF.6.5"} & text.keys()
    assert not any(c.startswith("RL.") and c.endswith(".8") for c in text)
    with pytest.raises(ValueError, match="export changed"):
        next(reader.nc_ela_2017(body.replace(b"setting.", b"Setting.")))


@pytest.mark.parametrize("old,new", [
    ("ELA Standard Course of Study", "Different document"),
    ("Reading Literature", "Reading"),
    ("RF.K.2", "RF.K.1"),
    ("RF.1.3", "RF.2.3"),
    ("CCR Anchor Standard SL.2", "CCR Anchor Standard W.2"),
    ("K-12 Not applicable to literature.", "RL.K.8 New expectation."),
    ("RI.K.8 Begins in grade 1.", "RI.K.8 Read."),
    ("L.1.3 (Begins in grade 2)", "L.1.3 Read."),
    ("RL.9-10.10", "RL.8.10"),
    ("W.6.2 Use an example.", "W.6.2 Unfinished"),
    ("b. End it.", "c. End it."),
    ("* Name a noun\n*  Use a verb", ""),
    ("L.11-12.6 Use an example.", ""),
    ("L.11-12.6 Use an example.", "L.11-12.6 Use an example.\nExtra heading"),
])
def test_full_structure_checked_before_first_statement(course, monkeypatch, old, new):
    assert old in course
    changed = course.replace(old, new, 1).encode()
    # Exercise the layout guard even if a future maintainer updates the pin.
    monkeypatch.setattr(reader, "_SHA256", sha256(changed).hexdigest())
    with pytest.raises(ValueError) as exc:
        next(reader.nc_ela_2017(changed))
    assert "export changed" not in str(exc.value)
