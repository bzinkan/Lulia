"""Each cut-apart card must carry the evidence its example asks students to use."""
import re
from copy import deepcopy

import pytest

from src.lms_agents.tools.template_renderer import render_vocab_cards


def _card(number):
    return {
        "question_number": number,
        "question_text": f"Term {number}",
        "answer": "A day tells when something happened.",
        "explanation": "Read across the row for Tuesday.",
        "visual": {"type": "data_table", "headers": ["Day", "Sightings"],
                   "rows": [["Mon", 3], ["Tue", 5], ["Wed", 4]], "label": "Fictional garden <record>"},
    }


@pytest.mark.parametrize("key", [False, True])
def test_each_card_keeps_the_whole_record_after_cutting(key):
    content = {"title": "Days and butterfly sightings", "questions": [_card(i) for i in range(1, 7)]}
    original = deepcopy(content)
    html = render_vocab_cards(content, {"work_order_meta": {"grade": "2", "subject": "Science"}}, key)
    assert content == original
    cards = re.findall(r"<article.*?</article>", html, re.S)
    assert len(cards) == 6
    assert html.count('class="terms"') == 3
    for i, card in enumerate(cards, 1):
        assert f"Term {i}" in card and "Read across" in card
        assert card.count('<table class="visual-table"') == 1
        assert "<th>Day</th><th>Sightings</th>" in card
        assert all(f"<td>{day}</td><td>{value}</td>" in card for day, value in original["questions"][0]["visual"]["rows"])
        assert "Fictional garden &lt;record&gt;" in card
        assert ("Draw an example" in card) is not key


def test_dense_record_has_its_own_page_and_never_spreads_to_another_term():
    first, second = _card(1), _card(2)
    first["visual"].update(headers=["Day", "Time (minutes)", "Count"], rows=[["Thu", 10, 0]] * 6)
    del second["visual"]
    html = render_vocab_cards({"questions": [first, second]}, {})
    cards = re.findall(r"<article.*?</article>", html, re.S)
    assert html.count('class="terms"') == 2
    assert cards[0].count("<td>0</td>") == 6
    assert "<table" not in cards[1]
    assert render_vocab_cards({"questions": [second] * 6}, {}).count('class="terms"') == 1


@pytest.mark.parametrize("rows", [[], [["Mon"]], [{"Day": "Tue"}]])
def test_incomplete_evidence_cannot_print_as_a_finished_card(rows):
    card = _card(1)
    card["visual"]["rows"] = rows
    with pytest.raises(ValueError, match="vocabulary card"):
        render_vocab_cards({"questions": [card]}, {})
