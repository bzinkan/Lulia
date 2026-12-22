"""Test Montana's printed social studies identifiers and grade bands."""
import pytest

from scripts.standards_mt_social import _page_rows
from src.lms_agents.tools.standards_sources import PUBLICATIONS, SOURCE_DISAGREEMENTS


def test_mt_single_kg_rows_use_their_printed_codes():
    text = """SS.K
    Grade heading
    SS.E.K
    The economics content standards for kindergarten are that each student will
    SS.E.K.1
    Name a product made locally.
    SS.G.K
    The geography content standard for kindergarten is that each student will
    point to a location on a map.
    SS.H.K
    The history content standard for kindergarten is that each student will
    sequence three events.
    """
    rows = dict(_page_rows("K", text))
    assert list(rows) == ["SS.E.K.1", "SS.G.K", "SS.H.K"]
    assert rows["SS.G.K"].endswith("point to a location on a map.")
    with pytest.raises(ValueError, match="Missing kindergarten"):
        list(_page_rows("K", text.split("point to")[0]))


def test_mt_repeated_grade_headers_do_not_duplicate_objectives():
    text = "SS.6-8\nMiddle grades\nSS.H.6-8.4\nCompare the perspectives\nof two accounts."
    assert list(_page_rows("6-8", text)) == [("SS.H.6-8.4", "Compare the perspectives of two accounts.")]
    with pytest.raises(ValueError, match="grade heading"):
        list(_page_rows("9-12", text))
    with pytest.raises(ValueError, match="code"):
        list(_page_rows("6-8", text.replace(".H.6-8.", ".H.9-12.")))


def test_mt_social_grade_inventory_and_difference():
    name = "mt-social-2021"
    codes = PUBLICATIONS[name].codes
    assert len(set().union(*codes.values())) == 144
    assert sum(map(len, codes.values())) == 331
    assert len(codes["K"]) == 7 and {"SS.G.K", "SS.H.K"} <= codes["K"]
    assert codes["6"] == codes["7"] == codes["8"]
    assert codes["9"] == codes["10"] == codes["11"] == codes["12"]
    assert not codes["8"] & codes["9"]
    assert "SS.E.4.1" in codes["4"] and "SS.E.4.1" in SOURCE_DISAGREEMENTS[name]
