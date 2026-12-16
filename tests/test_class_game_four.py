"""Printable partner boards. The endpoint and file grant are covered in test_class_games."""
import re
from collections import Counter

import pytest

from src.lms_agents.tools import class_game_pages as pages, class_games as games


def _game(count=12):
    return {
        "game_id": "four-demo",
        "title": "Math & <science>",
        "questions": [
            {"id": str(i), "text": f"Question {i} <script>", "answer": f"Key {i} <b>", "kind": "word"}
            for i in range(1, count + 1)
        ],
    }


@pytest.mark.parametrize("count", range(8, 17))
def test_each_board_has_four_different_prompts_on_every_winning_line(count):
    html = pages.four_html(_game(count), 4)
    boards = re.findall(r'<div class="board">(.*?)</div>', html)
    assert len(set(boards)) == len(boards) == 4
    assert pages.four_html(_game(count), 4) == html
    assert boards[0] in pages.four_html(_game(count), 1)
    for board in boards:
        cells = [int(n) for n in re.findall(r"<span>(\d+)</span>", board)]
        assert len(cells) == 16
        assert set(cells) == set(range(1, count + 1))
        assert max(Counter(cells).values()) <= 2
        for i in range(4):
            assert len(set(cells[i * 4:i * 4 + 4])) == 4
            assert len(set(cells[i::4])) == 4
        assert len(set(cells[::5])) == len(set(cells[3:13:3])) == 4


def test_numbered_questions_match_the_key_and_only_the_teacher_gets_answers():
    html = pages.four_html(_game(), 2, class_name="Class <6>")
    assert "<script>" not in html and "<b>" not in html and "Math &amp; &lt;science&gt;" in html
    _, key, first, second = html.split('<section class="page">')
    assert "Teacher key" in key and "Class &lt;6&gt;" in key
    for i in range(1, 13):
        question = f'<td class="n">{i}</td><td><strong>Which word means this?</strong> Question {i} &lt;script&gt;'
        assert f'{question}</td><td class="a">Key {i} &lt;b&gt;</td>' in key
        assert question in first and question in second
    for sheet in (first, second):
        assert "Key " not in sheet and "Class &lt;6&gt;" not in sheet and "Name" not in sheet


def test_four_in_a_row_limits_and_distinct_answer_rule():
    all_boards = re.findall(r'<div class="board">(.*?)</div>', pages.four_html(_game(8), 99))
    assert len(set(all_boards)) == len(all_boards) == games.MOST_CARDS
    assert pages.four_html(_game(), 0).count('class="board"') == 1
    repeated = _game(8)
    repeated["questions"][0]["answer"] = "$0.25"
    repeated["questions"][1]["answer"] = "0.25"
    for invalid in (_game(7), _game(17), repeated):
        with pytest.raises(games.GameProblem):
            pages.four_html(invalid, 4)
