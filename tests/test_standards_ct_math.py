"""Connecticut standards, separate from 2020–21 priority recommendations."""
import json

import pytest

from scripts.standards_ct_math import _entry, _math_text, connecticut_math
from src.lms_agents.tools.standards_sources import PUBLICATIONS


def test_ct_math_preserves_html_notation_and_subparts():
    example = (
        'Compare.<ol type="a"><li><i>x</i><sup>-5</sup> &gt; 3.</li>'
        '<li><sup>1/2</sup>/<sub>1/4</sub> &times; 3.</li>'
        '<li>-3 <sup>o</sup>C.</li></ol>'
    )
    assert _math_text(example) == "Compare. a. x⁻⁵ > 3. b. (1/2)/(1/4) × 3. c. -3 °C."
    with pytest.raises(ValueError, match="notation"):
        _math_text("Missing equation <img />")


def test_ct_math_does_not_import_temporary_prioritization():
    row = {
        "Grade": 8,
        "StandardCode": "CCSS.Math.Content.8.EE.A.1",
        "Standard": "Interpret 3<sup>2</sup>.",
        "RecommendationKeyword": "Eliminate",
        "Recommendation": "Guidance only.",
    }
    assert _entry(row) == (("8",), "CCSS.Math.Content.8.EE.A.1", "Interpret 3².")
    with pytest.raises(ValueError, match="code"):
        _entry({**row, "Grade": "7"})


def test_ct_math_rejects_incomplete_or_changed_source():
    with pytest.raises(ValueError, match="identify"):
        connecticut_math(b"<script>const data = [];</script>")
    with pytest.raises(ValueError, match="format"):
        connecticut_math(b"const mathDataset = [].concat(data);")
    row = {"Grade": "K", "StandardCode": "CCSS.Math.Content.K.CC.A.1", "Standard": "Count."}
    with pytest.raises(ValueError, match="scope"):
        connecticut_math(f"const mathDataset = {json.dumps([row])};".encode())


def test_ct_math_source_scope_and_codes():
    codes = PUBLICATIONS["ct-math-2010"].codes
    assert set(codes) == set("K12345678")
    assert sum(map(len, codes.values())) == 229
    for grade, rows in codes.items():
        assert all(code.startswith(f"CCSS.MATH.CONTENT.{grade}.") for code in rows)
