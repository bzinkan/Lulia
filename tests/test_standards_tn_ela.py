"""Only two intact lower-grade tables accompany Tennessee's existing high school ELA."""
from hashlib import sha256
import json

import pytest

from scripts.standards_south import _lower_ela_page
from src.lms_agents.tools.standards_sources import PUBLICATIONS, comparison


def test_only_two_complete_sequences_are_added_without_changing_high_school():
    source = PUBLICATIONS["tn-ela-2019"]
    assert set(source.codes) == {"2", "8", "9", "10", "11", "12"}
    assert all(len(rows) == 41 for rows in source.codes.values())
    assert len(set().union(*source.codes.values())) == 168
    high = {g: source.wording[g] for g in ("9", "10", "11", "12")}
    assert sha256(json.dumps(high, sort_keys=True).encode()).hexdigest() == (
        "236daba1cd29d4cedc3d3ba56c14a63f047d340eec88acaf51f4d011fa74cc80"
    )
    assert {"2.FL.WC.4", "2.FL.SC.6", "2.FL.VA.7A", "2.FL.VA.7B", "2.FL.VA.7C"} <= source.codes["2"]
    assert "2.F.L.PC.1" not in source.codes["2"]
    assert comparison("TN", "K", "ELA", []) is None
    assert set(comparison("TN", "8", "ELA", [])["source_review"]) == {"8.TTP.1", "8.SL.PKI.6"}
    assert "8.W.TTP.1" not in source.codes["8"]


def test_rows_do_not_absorb_neighboring_grades_or_linking_standards():
    rows = [(131, 270, "8.SL.PKI.6. Speak clearly."), (469, 270, "Linking standards"),
            (131, 322, "7.SL.PKI.6 Another grade."), (131, 338, "Still another grade."),
            (131, 515, "2.SL.PKI.6 Use complete"), (132, 527, "sentences.")]
    assert list(_lower_ela_page(51, rows)) == [
        (("8",), "8.SL.PKI.6", "Speak clearly."), (("2",), "2.SL.PKI.6", "Use complete sentences."),
    ]
    with pytest.raises(ValueError, match="Repeated"):
        list(_lower_ela_page(51, rows * 2))


def test_below_margin_continuation_is_specific_to_page_60():
    rows = [(133, 568, "8.W.TTP.3 Write about"), (169, 738, "events."), (563, 749, "60")]
    assert list(_lower_ela_page(60, rows)) == [(("8",), "8.W.TTP.3", "Write about events.")]
    with pytest.raises(ValueError, match="8.W.TTP.3"):
        list(_lower_ela_page(59, rows))
