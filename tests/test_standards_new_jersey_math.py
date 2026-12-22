"""Exercise the NJDOE grade reader with fictional statements and the published list structure."""
import pytest

from scripts.standards_new_jersey_math import new_jersey_math


def _page():
    parts = ['<h2 class="pageTitle">2023 NJSLS-Mathematics: Kindergarten</h2>']
    for index, (domain, sizes) in enumerate([
        ("CC", (3, 2, 2)), ("OA", (5,)), ("NBT", (1,)), ("M", (2, 1)), ("DL", (1,)), ("G", (3, 3)),
    ]):
        heading = "Geometry" if domain == "G" else f"Title (K.{domain})"
        parts.append(f'<h3 class="sectionTitle" id="heading_{index}">{heading}</h3><div id="section_{index}">')
        start = 1
        for letter, size in zip("ABC", sizes):
            parts.append(f"<h4>{letter}. Cluster heading</h4>")
            parts.append("<ol>" if start == 1 else f'<ol start="{start}">')
            parts.extend("<li>Read the sample.</li>" for _ in range(size))
            parts.append("</ol>")
            start += size
        parts.append("</div>")
    return "".join(parts)


def test_nj_grade_domains_preserve_math_and_group_letters():
    statement = (
        r'Solve $x^2=9$.<sup><a href="#note2">2</a></sup>'
        '<ol style="list-style-type: lower-alpha;"><li>Check.</li><li>Use cm<sup>3</sup>.</li></ol>'
        '<span class="sr-only">opportunity to integrate climate change education.</span>'
    )
    doc = _page().replace("Read the sample.", statement, 1)
    rows = list(new_jersey_math(doc.encode()))
    assert len(rows) == 23
    assert rows[0] == (("K",), "K.CC.A.1", "Solve $x^2=9$. a. Check. b. Use cm³.")
    assert rows[3][1] == "K.CC.B.4"
    assert rows[-1][1] == "K.G.B.6"
    assert not any(code == "K.CC.A" for _, code, _ in rows)


@pytest.mark.parametrize(("old", "new"), [
    ("2023", "2016"), ("(K.CC)", "(1.CC)"), ('start="4"', 'start="3"'),
    ("<li>Read the sample.</li>", ""), ("B. Cluster", "D. Cluster"),
    ("Read the sample.", "$x^3"), ("Read the sample.", '<img alt="equation">'),
    ("Read the sample.", "cm<sup>7</sup>"), ("Geometry", "Data"),
])
def test_nj_rejects_wrong_or_incomplete_grade_file(old, new):
    with pytest.raises(ValueError):
        list(new_jersey_math(_page().replace(old, new, 1).encode()))
