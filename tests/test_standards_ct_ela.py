"""Connecticut ELA grade scope, excerpts and archive safeguards."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.standards_ct_ela import _rows, connecticut_ela, ct_ela_bundle
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_ct_ela_band_and_placeholders():
    entries = [
        (36, "9-10.RL.8 (Not applicable to literature)"),
        (36, "9-10.RL.9 Compare character traits"),
        (81, "using evidence from each story."),
    ]
    assert list(_rows("9-10", entries)) == [
        (("9", "10"), "9-10.RL.9", "Compare character traits using evidence from each story."),
    ]
    assert not list(_rows("K", [(36, "K.L.3"), (72, "(Begins in grade 2)")]))
    with pytest.raises(ValueError, match="grade or code"):
        list(_rows("11-12", entries))
    with pytest.raises(ValueError, match="grade or code"):
        list(_rows("9-10", entries * 2))


def test_ct_ela_ligature_and_changed_layout():
    lines = [(36, "2.L.1"), (72, "Discuss di\ufffderences between su\ufffdixes.")]
    assert list(_rows("2", lines))[0][2] == "Discuss differences between suffixes."
    with pytest.raises(ValueError, match="wording"):
        list(_rows("2", [(36, "2.L.2"), (72, "Unexpected letter \ufffd.")]))
    with pytest.raises(ValueError, match="without a code"):
        list(_rows("2", lines[1:]))


def test_ct_ela_archive_requires_original_files(tmp_path):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("unrelated.pdf", b"")
    with pytest.raises(ValueError, match="eleven"):
        list(connecticut_ela(data.getvalue()))
    (tmp_path / "ct-core-standards-for-ela-at-a-glance-kindergarten.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="PDF changed"):
        ct_ela_bundle(tmp_path)


def test_ct_ela_primary_tables_exclude_nonstandards_and_preserve_hold():
    pub = PUBLICATIONS["ct-ela-2010"]
    assert len(set().union(*pub.codes.values())) == 455
    assert sum(map(len, pub.codes.values())) == 537
    assert pub.codes["9"] == pub.codes["10"]
    assert pub.codes["11"] == pub.codes["12"]
    assert not pub.codes["10"] & pub.codes["11"]
    assert "K.W.9" not in pub.codes["K"] and "3.RL.8" not in pub.codes["3"]
    assert "3.L.4" in pub.codes["3"] and "3.L.4" in SOURCE_REVIEW["ct-ela-2010"]
