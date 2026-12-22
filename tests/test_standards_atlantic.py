"""End-of-band placement and table columns in the official social studies PDFs."""
import pytest

from scripts import standards_atlantic as reader


def test_new_jersey_uses_only_the_performance_column_and_band(monkeypatch):
    def pages(body, ranges):
        assert ranges == ((31, 52), (74, 79), (90, 95))
        yield [(78, "Core idea."), (448, "Performance Expectations"), (301, "•"),
               (319, "6.1.2.CivicsDP.3 Name the symbol."), (315, "6.3.5.Test.4: Explain the"),
               (315, "sign.")]  # no colon on NJ p.32
        yield [(296.5, "Performance Expectations"), (319, "6.2.8.Example.1.a:Examine an artifact.")]

    monkeypatch.setattr(reader, "_pages", pages)
    assert list(reader.READERS["NJ", "Social Studies"](b"")) == [
        (("K", "1", "2"), "6.1.2.CivicsDP.3", "Name the symbol."),
        (("3", "4", "5"), "6.3.5.Test.4", "Explain the sign."),
        (("6", "7", "8"), "6.2.8.Example.1.a", "Examine an artifact."),
    ]


def test_oregon_split_id_merged_lines_and_repeated_heading(monkeypatch):
    def pages(body, ranges):
        assert min(start for start, end in ranges) == 16  # kindergarten duplicates K.G.GR.2
        yield [(191, "Code"), (345, "Standard"), (190, "6/7.E."), (192, "11.ST"),
               (245, "Identify trade."), (530, "Ignore this example."),
               (191, "Code"), (345, "Standard"), (190, "6/7/E.MI.5"), (245, "Identify markets.")]
        yield [(181, "8.C.PI."), (198, "6"), (244, "Read the map.")]
        yield [(196, "HS.C.IR.10 Compare two"), (244, "events."), (165, "HS.WR.CP. 11"),
               (244, "Name the"), (324, "event."), (481, "Examples.")]

    monkeypatch.setattr(reader, "_pages", pages)
    assert list(reader.READERS["OR", "Social Studies"](b"")) == [
        (("6", "7"), "6/7.E.11.ST", "Identify trade."),
        (("6", "7"), "6/7/E.MI.5", "Identify markets."),
        (("8",), "8.C.PI.6", "Read the map."),
        (("9", "10", "11", "12"), "HS.C.IR.10", "Compare two events."),
        (("9", "10", "11", "12"), "HS.WR.CP.11", "Name the event."),
    ]


@pytest.mark.parametrize("lines", [[(188, "8.C.PI."), (244, "Truncated.")], [(185, "1.C.PI.2")]])
def test_oregon_rejects_incomplete_rows(monkeypatch, lines):
    monkeypatch.setattr(reader, "_pages", lambda *_: [lines])
    with pytest.raises(ValueError, match="Unrecognized Oregon"):
        list(reader.READERS["OR", "Social Studies"](b""))


def test_oregon_k_requires_two_sources_and_retains_both_readings(monkeypatch):
    from scripts import standards_or_kindergarten as k
    from src.lms_agents.tools.standards_sources import PUBLICATIONS

    rows = [(12, "K.G.GR.2", "First"), (12, "K.G.GR.2", "Second")]
    rows.extend((10, f"K.C.PI.{n}", "Test") for n in range(1, 20))
    monkeypatch.setattr(k, "_READINGS", tuple(k.wording_digest(v) for v in ("First", "Second")))
    k._check(rows)
    for change in (rows[1:], [rows[0], *rows[2:], rows[0]], [*rows, rows[0]],
                   [(10, "K.G.GR.2", "First"), *rows[1:]]):
        with pytest.raises(ValueError, match="hold"):
            k._check(change)
    with pytest.raises(ValueError, match="both Oregon"):
        k.evidence(b"untrusted", None)
    monkeypatch.setattr(k, "SOURCE_REVIEW", {})
    with pytest.raises(ValueError, match="hold"):
        k._check(rows)
    assert PUBLICATIONS["or-social-2024"].companion_sha256


def test_oregon_k_page_columns_and_duplicate_readings(monkeypatch):
    from scripts import standards_or_kindergarten as k

    lines = [(190, "Code"), (344, "Standard"), (180, "K.G.GR.2"),
             (236, "First"), (236, "entry."), (516, "Ignore"), (180, "K.G.GR.2"), (236, "Second.")]
    monkeypatch.setattr(k, "_pages", lambda *_: [lines])
    assert list(k._entries(b"", 12)) == [(12, "K.G.GR.2", "First entry."), (12, "K.G.GR.2", "Second.")]
    lines[2] = (180, "1.G.GR.2")
    with pytest.raises(ValueError, match="Unexpected"):
        list(k._entries(b"", 12))
