"""Published band boundaries and offline parsing with fictional statements."""
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts import standards_delaware as de
from scripts import standards_vermont_social as vt
from scripts.standards_editions import _SUBJECT_READERS
from src.lms_agents.tools.standards_sources import PUBLICATIONS, REFERENCE


@pytest.mark.parametrize("state,name,reader,counts", [
    ("VT", "vt-social-2017", vt.vermont_social, [63] * 3 + [72] * 3 + [73] * 3 + [75] * 4),
    ("DE", "de-social-2018", de.delaware_social, [19] * 4 + [22] * 2 + [23] * 3 + [21] * 4),
])
def test_social_studies_has_every_published_grade_band(state, name, reader, counts):
    source = PUBLICATIONS[name]
    assert _SUBJECT_READERS[state, "Social Studies"] is reader
    for n, count in enumerate(counts):
        grade = str(n) if n else "K"
        assert REFERENCE[state, grade, "Social Studies"] == name
        assert len(source.codes[grade]) == len(source.wording[grade]) == count


def test_vermont_placeholder_does_not_create_an_early_grade_expectation():
    indicators = list(vt._indicators(32, [
        "D2.Civ.4.K-2. ", "Begins in grades 3–5",
        "D2.Civ.4.3-5. Explain commu-\nnity roles.\nD2.Civ.4.6-8. Compare two examples.",
    ]))
    assert indicators == [(("3", "4", "5"), "D2.Civ.4.3-5", "Explain community roles."),
                          (("6", "7", "8"), "D2.Civ.4.6-8", "Compare two examples.")]
    source = PUBLICATIONS["vt-social-2017"]
    assert "D2.CIV.4.K-2" not in set().union(*source.codes.values())
    assert "D2.CIV.4.3-5" in source.codes["3"] and "D2.CIV.4.3-5" not in source.codes["6"]


@pytest.mark.parametrize("case", ["D2.Civ.4.K-2. Changed.", "D3.2.4-5. Example.", "D1.3.6-8. Cut off"])
def test_vermont_stops_on_changed_placeholder_band_or_text(case):
    with pytest.raises(ValueError, match="Vermont"):
        list(vt._indicators(32, [case]))


def test_delaware_repeated_codes_need_anchor_and_strand_and_keep_details(monkeypatch):
    monkeypatch.setitem(de._COUNTS, "Geography", 4)
    lines = [
        "Geography Anchor Standard One: Title", "9-12a: Students will describe the model.",
        "-- First", "-- Second", "-- Third", "-- Fourth",
        "Geography Anchor Standard Two: Title", "9-12a: Students will locate the pattern.",
        "Geography Anchor Standard Three: Title", "4-5a: Students will compare two maps.",
        "Geography Anchor Standard Four: Title", "K-3a: Students will read a map.",
    ]
    items = list(de._benchmarks("Geography", lines))
    assert items[0][1] == "Geography.1.9-12a" and items[0][2].endswith("-- Fourth")
    assert items[1][1] == "Geography.2.9-12a" and "Fourth" not in items[1][2]
    assert items[-1][0] == ("K", "1", "2", "3")
    with pytest.raises(ValueError, match="continuation"):
        list(de._benchmarks("Geography", lines[:5] + lines[6:]))
    with pytest.raises(ValueError, match="benchmark"):
        list(de._benchmarks("Geography", [*lines, lines[-1]]))


def test_delaware_packer_verifies_all_member_bytes_and_names(tmp_path, monkeypatch):
    for strand in de._MEMBERS:
        data = strand.encode()
        monkeypatch.setitem(de._MEMBERS, strand, sha256(data).hexdigest())
        (tmp_path / de._filename(strand)).write_bytes(data)
    first = de.pack(tmp_path)
    with ZipFile(BytesIO(first)) as archive:
        assert archive.namelist() == [de._filename(s) for s in de._MEMBERS]
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
    assert first == de.pack(tmp_path)
    (tmp_path / de._filename("Civics")).write_bytes(b"updated")
    with pytest.raises(ValueError, match="Civics"):
        de.pack(tmp_path)
    incomplete = BytesIO()
    with ZipFile(incomplete, "w") as archive:
        archive.writestr(de._filename("Civics"), b"only one")
    with pytest.raises(ValueError, match="four agency files"):
        list(de.delaware_social(incomplete.getvalue()))
