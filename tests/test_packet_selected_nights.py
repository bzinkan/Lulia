"""The approved homework nights follow both copies through every packet layout."""
from copy import deepcopy
from io import BytesIO
import re

from docx import Document
import pytest

from src.lms_agents.tools import assignment_docx, compact_homework, template_renderer as tr
from tests.test_compact_homework import packet


def four_nights():
    row = packet()
    row["content_json"].update(packet_nights=["mon", "tue", "wed", "thu"],
                               instructions="Do two questions each night.")
    return row


@pytest.mark.parametrize("invalid", [
    None, [], "mon", ("mon",), ["wed", "tue"], ["mon", "mon"], ["tue", "sat"],
    ["mon", "tue", "wed", "thu", "fri", "sat"], ["Friday"], ["MON"], ["<b>Friday</b>"],
    [None], [{"label": "Monday"}], [["wed"]], [1], True,
])
def test_invalid_selection_keeps_the_original_week(invalid):
    questions = list(range(8))
    assert tr.packet_days(questions, nights=invalid) == tr.packet_days(questions)


@pytest.mark.parametrize("nights, count, expected", [
    (["wed"], 4, [("Wednesday", 4)]),
    (["fri"], 1, [("Friday Review", 1)]),
    (["tue", "thu", "fri"], 8, [("Tuesday", 3), ("Thursday", 3), ("Friday Review", 2)]),
    (["mon", "wed", "fri"], 2, [("Monday", 1), ("Wednesday", 1)]),
    (["tue", "fri"], 0, []),
    (["mon", "tue", "wed", "thu", "fri"], 9, list(zip(tr.DAY_LABELS, (2, 2, 2, 2, 1)))),
])
def test_deal_in_order_and_skip_empty_nights(nights, count, expected):
    questions = list(range(count))
    days = tr.packet_days(questions, nights)
    assert [(d["label"], len(d["questions"])) for d in days] == expected
    assert [d["index"] for d in days] == list(range(1, len(days) + 1))
    assert [d["review"] for d in days] == [label == "Friday Review" for label, _ in expected]
    assert [q for day in days for q in day["questions"]] == questions


def test_schedule_check_uses_selected_pages_without_relabeling_story_text():
    content = four_nights()["content_json"]
    questions = content["questions"]
    questions[0]["question_text"] = "Friday had 8 visitors. How many came the next day?"
    questions[-1]["question_text"] = "Thursday · Find the sum."
    assert tr.packet_schedule_issues(content) == []
    questions[-1]["question_text"] = "Friday · Find the sum."
    assert "Thursday" in tr.packet_schedule_issues(content)[0]
    content["instructions"] = "Solve three problems per night."
    assert len(tr.packet_schedule_issues(content)) == 2


def test_printed_packet_has_four_even_nights_and_signs_on_thursday():
    content = four_nights()["content_json"]
    original = deepcopy(content)
    student = tr.render_template("homework_packet", content)
    teacher = tr.render_template("homework_packet", content, answer_key=True)
    assert "Friday" not in student + teacher
    for view in (student, teacher):
        assert re.findall(r'class="day-name">([^<]+)', view) == list(tr.DAY_LABELS[:4])
    assert re.findall(r'class="week-day">([^<]+)', student) == list(tr.DAY_LABELS[:4])
    nights = student.split('<div class="page sheet multi packet-page')[2:]
    assert [night.count('class="qnum"') for night in nights] == [2, 2, 2, 2]
    assert "Parent/Guardian Signature" in nights[-1] and student.count("Parent/Guardian Signature") == 1
    assert "Thursday: 2 points" in teacher and "Total: 8 points" in teacher
    assert original == content


def test_word_and_compact_copies_agree_on_nights_and_keep_key_private():
    row = four_nights()
    original = deepcopy(row)
    compact = compact_homework.prepare(row)
    for variant, html in (("student", compact["student_html"]), ("teacher", compact["answer_key_html"])):
        assert re.findall(r"<h2>([^<]+)", html) == list(tr.DAY_LABELS[:4])
        parts = assignment_docx.sheet_parts(row, variant)
        assert [(g["heading"], len(g["questions"])) for g in parts["groups"]] == [
            (label, 2) for label in tr.DAY_LABELS[:4]]
        doc = Document(BytesIO(assignment_docx.build_docx_bytes(row, variant, pictures=False)))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert all(label in text for label in tr.DAY_LABELS[:4]) and "Friday" not in text
        for copy in (text, html):
            assert ("ten, or 10" in copy) == (variant == "teacher")
    assert compact["answer_key_html"].count("<span>2 pt</span>") == 4
    assert row == original


def test_word_cache_follows_valid_selected_nights_only():
    row = packet()
    default = assignment_docx.docx_key("packet", row, "teacher")
    row["content_json"]["packet_nights"] = ["<i>Monday</i>"]
    assert assignment_docx.docx_key("packet", row, "teacher") == default
    row["content_json"]["packet_nights"] = ["mon", "wed"]
    selected = assignment_docx.docx_key("packet", row, "teacher")
    row["content_json"]["packet_nights"] = ["tue", "thu"]
    assert len({default, selected, assignment_docx.docx_key("packet", row, "teacher")}) == 3


@pytest.mark.parametrize("nights, count, schedule", [
    (["mon", "tue", "wed", "thu"], 8, "Monday 2, Tuesday 2, Wednesday 2, Thursday 2"),
    (["tue", "thu", "fri"], 8, "Tuesday 3, Thursday 3, Friday Review 2"),
    (["tue", "thu", "fri"], 2, "Tuesday 1, Thursday 1"),
])
def test_writer_and_refiner_see_the_printed_group_sizes(nights, count, schedule):
    from src.lms_agents.tools import assignment_refiner as refiner

    assert tr.day_plan_text(count, packet_nights=nights) == schedule
    content = four_nights()["content_json"]
    order = {"packet_nights": nights, "grade_level": "4", "subject": "Math"}
    intent = refiner.parse_intent("Make this easier.", "homework_packet", 8, question_count=count)
    _, prompt = refiner.build_prompt(content, intent, order, constraints={})
    for text in (tr.shape_brief("homework_packet", count, packet_nights=nights), prompt):
        assert schedule in text
        assert ("Friday Review" in text) == ("Friday Review" in schedule)


def test_refiner_restores_selected_nights_and_checks_revised_instructions():
    from src.lms_agents.tools import assignment_refiner as refiner

    content = four_nights()["content_json"]
    for q in content["questions"]:
        q["difficulty"] = "easy"
    intent = refiner.parse_intent("Change the title.", "homework_packet", 8)
    for candidate in (None, ["fri"]):
        changed = dict(content, title="A new title", packet_nights=candidate)
        checked, _, errors = refiner.normalize_and_check(content, changed, intent)
        assert not errors
        assert checked["packet_nights"] == content["packet_nights"]
    changed["instructions"] = "Do four problems per night."
    _, _, errors = refiner.normalize_and_check(content, changed, intent)
    assert any("printed pages" in e for e in errors)
    content.pop("packet_nights")
    checked, _, _ = refiner.normalize_and_check(content, changed, intent)
    assert "packet_nights" not in checked
    checked, _, errors = refiner.normalize_and_check(content, changed, intent, work_order={"packet_nights": ["tue", "thu"]})
    assert not errors and checked["packet_nights"] == ["tue", "thu"]
