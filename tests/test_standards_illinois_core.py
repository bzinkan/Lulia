"""Table consistency and adoption scope for Illinois's grade documents."""
import pytest

from scripts.standards_illinois_core import _families, _row
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_REVIEW


def test_empty_illinois_family_has_no_unbound_parent():
    assert list(_families([None, None])) == []
    assert list(_families([("K", "CC.K.R.L.1", "A.")])) == [("K", "CC.K.R.L.1", "A.")]


def test_illinois_core_lists_and_holds():
    ela = PUBLICATIONS["il-ela-2010"].codes
    assert len(set().union(*ela.values())) == 455
    assert "CC.K.R.L.1" in ela["K"] and "CC.K.R.L.8" not in ela["K"]
    assert "CC.3.L.1" in SOURCE_REVIEW["il-ela-2010"]
    assert ela["9"] == ela["10"] and ela["11"] == ela["12"]
    math = PUBLICATIONS["il-math-2010"].codes
    assert len(set().union(*math.values())) == 384
    assert math["9"] == math["10"] == math["11"] == math["12"]
    assert len(math["9"]) == 155
    assert {"CC.8.NS.1", "CC.9-12.N.CN.2"} <= SOURCE_REVIEW["il-math-2010"]
    hs = PUBLICATIONS["il-science-2014"].codes
    assert hs["9"] == hs["10"] == hs["11"] == hs["12"]
    assert len(hs["9"]) == 71
    assert "HS-ETS1-4" in hs["9"] and "HS-ETS1-4" not in hs["8"]


def test_illinois_lettered_skill_stays_attached():
    entries = [
        _row("Math", 6, ("K", "MP", "1", "CC.K.MP.1 Discuss shapes.")),
        _row("Math", 6, ("K", "MP", "1a", "CC.K.MP.1a Count three-", "sided shapes.")),
    ]
    assert list(_families(entries)) == [
        ("K", "CC.K.MP.1", "Discuss shapes. CC.K.MP.1a Count three-sided shapes.")]
    with pytest.raises(ValueError, match="parent"):
        list(_families(entries[1:]))
    with pytest.raises(ValueError, match="Duplicate"):
        list(_families(entries * 2))


def test_illinois_irregular_identifier_is_narrowly_scoped():
    fields = ("3", "SL", "6", "CC.3.L.1 Set an example.")
    assert _row("ELA", 19, fields) == ("3", "CC.3.L.1", "Set an example.")
    with pytest.raises(ValueError, match="identifier"):
        _row("ELA", 18, fields)
    assert _row("ELA", 47, ("6-8", "R.H", "1", "CC.6-8.R.H.1 Compare sources.")) is None
    assert _row("Math", 1, ("K-12", "MP", "1", "CC.K-12.MP.1 Draw a model.")) is None
