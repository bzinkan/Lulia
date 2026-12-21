"""Illinois table extraction checks use fictional statements."""

import pytest

from scripts.standards_illinois import _lines, _table, illinois_social
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_illinois_grade_and_complexity_bands():
    name = "il-social-2025"
    codes = PUBLICATIONS[name].codes
    assert [len(codes[g]) for g in ("K", *map(str, range(1, 13)))] == [
        15, 18, 18, 22, 24, 25, 71, 71, 71, 77, 77, 77, 77]
    assert codes["6"] == codes["7"] == codes["8"]
    assert codes["9"] == codes["10"] == codes["11"] == codes["12"]
    assert {"SS.6-8.G.1.LC", "SS.6-8.G.1.MDC", "SS.6-8.G.1.MC"} <= codes["6"]
    assert all("SS.K-2.IS.1" in codes[g] for g in ("K", "1", "2"))
    assert "SS.K-2.IS.1" not in codes["3"]
    assert "SS.9-12.EC.FL.6" not in codes["9"]
    assert {"SS.1 H.2", "SS.3-5 IS.7", "S.6-8.CV.2.MDC", "S.9-12.IS.12"} <= SOURCE_REVIEW[name]
    assert len(set().union(*codes.values())) == 236


def test_illinois_preserves_spacing_and_shared_membership():
    # Page 20 has twelve middle school objectives and fourteen high school ones.
    lines = [(x, f"SS.6-8.H.{n}.{level}. Compare accounts.")
             for n in range(1, 5) for x, level in ((125, "LC"), (271, "MdC"), (435, "MC"))]
    lines[0] = (125, "SS.6-8.H.1.LC. Consider a two-")
    lines.insert(1, (125, "part account of short- and long-term changes."))
    lines.extend((615, f"SS.9-12.H.{n}. Compare accounts.") for n in range(1, 15))
    rows = list(_table(20, lines))
    assert rows[0] == (("6", "7", "8"), "SS.6-8.H.1.LC",
                       "Consider a two-part account of short- and long-term changes.")
    assert rows[12][0] == ("9", "10", "11", "12")
    with pytest.raises(ValueError, match="count"):
        list(_table(20, lines[:-1]))


@pytest.mark.parametrize("line", [
    (615, "SS.6-8.H.1.LC. Middle school entry in high school column."),
    (125, "SS.6-8.H.1.MdC. Wrong complexity."),
    (125, "SS.6-8.EC.1.LC. Different disciplinary strand."),
    (125, "Detached continuation text."),
])
def test_illinois_rejects_layout_change(line):
    with pytest.raises(ValueError, match="Illinois"):
        list(_table(20, [line]))


def test_illinois_does_not_promote_footnotes_or_reserved_numbers():
    class Page:
        @staticmethod
        def get_text(kind, flags):
            return {"blocks": [{"lines": [
                {"bbox": (125,), "spans": [{"font": "AvenirNextCondensed-Ital", "text": line}]}
                for line in ("No standard, see SS.6-8.IS.1.MC.", "SS.9-12.EC.FL.6. No standard.")
            ]}]}

    assert list(_lines(Page())) == []
    with pytest.raises(ValueError, match="column"):
        list(_table(16, [(615, "SS.9-12.EC.FL.6. Unexpected objective.")]))


def test_illinois_requires_the_full_edition():
    import pymupdf

    with pymupdf.open() as document:
        document.new_page()
        with pytest.raises(ValueError, match="Unexpected Illinois"):
            list(illinois_social(document.tobytes()))
