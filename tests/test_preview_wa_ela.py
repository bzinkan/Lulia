"""Transition preview only. These fixtures do not register or activate a publication."""
import pytest

from scripts import preview_wa_ela as wa


def _fixture():
    values = []
    for band in (*"K12345678", "9-10", "11-12"):
        for domain, count in (("R", 6), ("W", 6), ("SLDF", 5), ("L", 5), ("RML", 5)):
            for n in range(1, count + 1):
                key = f"ELA.{band}.{domain}.{n}"
                text = "Not in this grade." if key in wa._SKIP else "Students read.\na. Share ideas."
                values.append([len(values) + 1, key.replace("-", "–"), band, domain, n, text])
    return values


def test_complete_bands_and_no_placeholder_leaks():
    values = _fixture()
    records = wa._rows(values)
    assert len(records) == 275
    assert sum(1 + ("-" in k) for k in records) == 323
    assert len(wa._SKIP) == 22
    assert {"ELA.K.W.4", "ELA.3.R.6", "ELA.8.R.3", "ELA.9-10.L.5", "ELA.11-12.L.5"} <= wa._SKIP
    assert not records.keys() & wa._SKIP
    assert records["ELA.9-10.R.6"] == "Students read. a. Share ideas."
    assert records["ELA.11-12.R.5"] == "Students read. a. Share ideas."
    with pytest.raises(ValueError, match="incomplete"):
        wa._rows(values[:-1])


@pytest.mark.parametrize("row,col,bad", [(0, 1, "ELA.K.W.1"), (0, 2, 2), (0, 5, "Not in K."),
                                         (5, 5, "Students read."), (296, 5, None)])
def test_misplaced_or_changed_rows_fail(row, col, bad):
    values = _fixture()
    values[row][col] = bad
    with pytest.raises(ValueError):
        wa._rows(values)


def test_pdf_checks_deferrals_and_ignores_inline_references():
    data = _fixture()
    records = wa._rows(data)
    lines = ["2026", "Page | 16"] + [f"PRIORITY: {row[1]} {row[5]}" for row in data]
    lines[2] = "ELA.K.R.1Students read.\na. Compare ideas from ELA.K.W.1."
    assert wa._compare(records, ["\n".join(lines)]) == ["ELA.K.R.1"]
    with pytest.raises(ValueError, match="inventory"):
        wa._compare(records, ["\n".join(lines[:-1])])
    lines[7] = "ELA.K.R.6 Students review."
    with pytest.raises(ValueError, match="deferrals"):
        wa._compare(records, ["\n".join(lines)])


def test_unpinned_workbook_fails_before_parsing():
    with pytest.raises(ValueError, match="workbook changed"):
        wa.preview(b"changed", b"pdf")
