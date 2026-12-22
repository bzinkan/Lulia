"""What a Google Doc says and where each word sits, from made-up Docs in the shape the Docs API gives (writing feedback)."""
from __future__ import annotations

import pytest

from src.lms_agents.tools import doc_text as dt


class Page:
    """Builds a Doc's body the way Google numbers it: in UTF-16 units, from 1."""

    def __init__(self, tab: str = "t.0", start: int = 1):
        self.tab, self.here, self.content = tab, start, []

    def _elements(self, *parts):
        out = []
        for part in parts:
            if isinstance(part, str):
                part = {"textRun": {"content": part}}
            size = dt.units(part["textRun"]["content"]) if "textRun" in part else 1
            out.append({"startIndex": self.here, "endIndex": self.here + size, **part})
            self.here += size
        return out

    def _paragraph(self, *parts):
        parts = [*parts[:-1], parts[-1] + "\n"] if isinstance(parts[-1], str) else [*parts, "\n"]
        return {"paragraph": {"elements": self._elements(*parts)}}

    def line(self, *parts):
        self.content.append(self._paragraph(*parts))
        return self

    def table(self, *rows):
        self.here += 1
        made = []
        for row in rows:
            self.here += 1
            cells = []
            for cell in row:
                self.here += 1
                cells.append({"content": [self._paragraph(text) for text in (cell if isinstance(cell, list) else [cell])]})
            made.append({"tableCells": cells})
        self.content.append({"table": {"tableRows": made}})
        self.here += 1
        return self

    def doc_tab(self, children=()):
        return {"tabProperties": {"tabId": self.tab}, "documentTab": {"body": {"content": [{"sectionBreak": {}}, *self.content]}},
                "childTabs": list(children)}


def doc(*pages, revision="rev1"):
    return {"revisionId": revision, "tabs": [page.doc_tab() for page in pages]}


def stands_at(document, where: dict) -> str:
    """What Google would highlight for a range: the page's own characters, counted in UTF-16 units."""
    def walk(content):
        for block in content:
            for element in (block.get("paragraph") or {}).get("elements") or []:
                raw = (element.get("textRun") or {}).get("content", "\ufffc").encode("utf-16-le")
                for i in range(0, len(raw), 2):
                    yield element["startIndex"] + i // 2, raw[i:i + 2]
            for row in (block.get("table") or {}).get("tableRows") or []:
                for cell in row["tableCells"]:
                    yield from walk(cell["content"])
    tab = next(t for t in document["tabs"] if t["tabProperties"]["tabId"] == where["tabId"])
    units = b"".join(u for i, u in walk(tab["documentTab"]["body"]["content"]) if where["startIndex"] <= i < where["endIndex"])
    return units.decode("utf-16-le")


def texts(document):
    return [p.text for p in dt.read(document)]


def test_a_quote_is_found_where_google_counts_it_after_an_emoji():
    page = doc(Page().line("I love dogs 🐶🐶 because they are loyal. They “never” leave you."))
    [paragraph] = dt.read(page)
    for quote in ("because they are loyal", 'They "never" leave you.', "THEY ARE  LOYAL"):
        found = dt.place([paragraph], 1, quote)
        assert dt.squeeze(stands_at(page, found[0].range(found[1], found[2]))) == dt.squeeze(quote)


def test_a_table_two_tabs_and_a_repeated_sentence():
    first = Page("t.0").line("Plants need light.").table(["What I saw", "The leaf turned yellow in the dark."], ["Why", "Plants need light."])
    second = Page("t.1").line("My second page is about roots.")
    page = doc(first, second)
    paras = dt.read(page)
    assert [p.text for p in paras] == ["Plants need light.", "What I saw", "The leaf turned yellow in the dark.", "Why",
                                       "Plants need light.", "My second page is about roots."]
    p, a, b = dt.place(paras, 3, "turned yellow in the dark")
    assert stands_at(page, p.range(a, b)) == "turned yellow in the dark"
    p, a, b = dt.place(paras, 6, "about roots")
    assert p.range(a, b)["tabId"] == "t.1" and stands_at(page, p.range(a, b)) == "about roots"
    # The sentence stands twice in the Doc: in the paragraph the comment names it is clear, without one it is not.
    assert dt.place(paras, 5, "Plants need light")[0].n == 5
    assert dt.place(paras, 99, "Plants need light") is None
    assert dt.place(paras, 3, "Plants need light") is None


def test_a_suggestion_nobody_accepted_is_not_the_students_writing():
    page = doc(Page().line("Soil holds ", {"textRun": {"content": "a lot of ", "suggestedInsertionIds": ["s1"]}}, "water for the roots."))
    [p] = dt.read(page)
    assert p.text == "Soil holds water for the roots."
    # The range still covers the right words: it runs from "holds" to "water", over the suggestion between them.
    a, b = dt.find(p.text, "holds water")[0]
    assert stands_at(page, p.range(a, b)) == "holds a lot of water"


def test_chips_and_pictures_stand_as_a_word_and_a_person_is_never_read():
    page = doc(Page().line("I worked with ", {"person": {"personProperties": {"name": "Ben Cole", "email": "ben@example.test"}}},
                           " on this ", {"inlineObjectElement": {"inlineObjectId": "k"}}, "."))
    assert texts(page) == ["I worked with [name] on this [picture]."]
    assert dt.words("[picture] A [name] dog") == 2


def test_a_line_break_inside_a_paragraph_starts_another_line():
    page = doc(Page().line("Name: Ava Stone\vMy cat is soft.\vShe naps."))
    assert texts(page) == ["My cat is soft.", "She naps."]
    p, a, b = dt.place(dt.read(page), 1, "cat is soft")
    assert stands_at(page, p.range(a, b)) == "cat is soft"


@pytest.mark.parametrize("lines, left", [
    (["Name: Ava Stone", "Date: 12/3/26", "Dogs are loyal."], ["Dogs are loyal."]),
    (["Name ____Ava Stone____  Period 3", "Dogs are loyal."], ["Dogs are loyal."]),
    (["Name:", "Ava Stone", "Dogs are loyal."], ["Dogs are loyal."]),
    (["Name Ava Stone", "Dogs are loyal."], ["Dogs are loyal."]),
    (["My Dog", "By Ava Stone", "Dogs are loyal."], ["My Dog", "Dogs are loyal."]),
    (["Ava Stone", "Mr. Cole", "English 10", "14 May 2026", "Fate in Verona", "Romeo acts first."], ["Fate in Verona", "Romeo acts first."]),
    (["Ava Stone", "Dec 3, 2026", "Dogs are loyal."], ["Dogs are loyal."]),
    # Not headings: young writers leave out full stops, and a class or a date can be what the writing is about.
    (["My dog", "I may have 20 dogs", "I ate 1/2 a pizza"], ["My dog", "I may have 20 dogs", "I ate 1/2 a pizza"]),
    (["Name one reason why dogs are good."], ["Name one reason why dogs are good."]),
    (["By the river I saw a heron."], ["By the river I saw a heron."]),
])
def test_the_lines_that_say_who_wrote_it_are_left_out(lines, left):
    page = Page()
    for line in lines:
        page.line(line)
    assert texts(doc(page)) == left


def test_a_name_on_the_same_line_as_the_writing_goes_and_the_writing_stays():
    [p] = dt.read(doc(Page().line("Name: Ava Stone I think dogs are the best pets because they are loyal")))
    assert p.text == "I think dogs are the best pets because they are loyal"


def test_a_name_in_the_cell_beside_the_label_is_left_out():
    page = doc(Page().table(["Name", "Ava Stone"], ["Claim", "Plants need light to grow."]))
    assert texts(page) == ["Claim", "Plants need light to grow."]


GIVEN = ["Write a conclusion for our plant lab. Use the data table on page 2.", "Claim:", "I think ____ because ____."]


def test_what_the_class_was_given_is_the_teachers():
    page = doc(Page().line("Write a conclusion for our plant lab. Use the data table on page 2.")
               .line("Claim:  Plants need light. 🌱 They grew 4 cm.").line("I think it grew because of the sun."))
    paras = dt.mark_given(dt.read(page), GIVEN)
    assert [(p.n, p.given, p.text) for p in paras] == [
        (1, True, "Write a conclusion for our plant lab. Use the data table on page 2."), (2, True, "Claim:"),
        (3, False, "Plants need light. 🌱 They grew 4 cm."), (4, False, "I think it grew because of the sun.")]
    assert dt.student_words(paras) == 15
    p, a, b = dt.place(paras, 3, "They grew 4 cm")
    assert stands_at(page, p.range(a, b)) == "They grew 4 cm"
    # The teacher's words are never quoted back at a student.
    assert dt.place(paras, 1, "Use the data table") is None
    assert dt.first_line(paras)[0].n == 3


def test_a_line_the_student_built_on_the_teachers_is_the_students():
    given = ["Explain how the character changes from the start of the story to the end."]
    page = doc(Page().line("Explain how the character changes from the start of the story to the end")
               .line("The character changes from shy to brave from the start of the story to the end."))
    assert [p.given for p in dt.mark_given(dt.read(page), given)] == [True, False]


def test_a_hidden_name_keeps_every_other_word_in_its_place():
    page = doc(Page().line("Then Ava Stone 🎈 ran home and Ava cried."))
    [p] = dt.read(page)
    hidden = p.swap([(5, 14), (30, 33)], "[name]")
    assert hidden.text == "Then [name] 🎈 ran home and [name] cried."
    a, b = dt.find(hidden.text, "ran home and [name] cried")[0]
    assert stands_at(page, hidden.range(a, b)) == "ran home and Ava cried"
    start, end = hidden.at[a][0], hidden.at[b - 1][1]
    assert p.text[slice(*p.characters(start, end))] == "ran home and Ava cried"


def test_a_kept_place_is_found_again_or_not_at_all():
    before = dt.read(doc(Page().line("The leaf was dry. The leaf was dry and brown.").line("It needed water.")))
    p = before[0]
    second = dt.anchor(p, *dt.find(p.text, "The leaf was dry")[1])
    assert second["k"] == 1 and second["quote"] == "The leaf was dry"

    # A line added above moves the place; the same paragraph is known by its words.
    moved = doc(Page().line("My lab").line("The leaf was dry. The leaf was dry and brown.").line("It needed water."))
    (q, a, b), why = dt.locate(dt.read(moved), second)
    assert why is None and a == 18 and stands_at(moved, q.range(a, b)) == "The leaf was dry"

    water = dt.anchor(before[1], 0, len(before[1].text))
    edited = dt.read(doc(Page().line("The leaf was dry and brown.").line("I think it needed water. Lots.")))
    (q, a, b), _ = dt.locate(edited, water)
    assert q.text[a:b] == "it needed water."
    # The student rewrote it, or now says it twice in a changed paragraph: never a guess.
    assert dt.locate(dt.read(doc(Page().line("The leaf turned brown."))), second) == (None, dt.GONE)
    twice = dt.read(doc(Page().line("It needed water. It needed water. So I gave it some.")))
    assert dt.locate(twice, water) == (None, dt.TWICE)


def test_the_note_goes_on_the_first_sentence_and_not_on_a_whole_page():
    [p] = dt.read(doc(Page().line("Dogs are loyal. They wait for you.")))
    assert dt.first_line([p])[1:] == (0, 15)
    long = dt.read(doc(Page().line("and then we went to the park " * 30)))
    p, a, b = dt.first_line(long)
    assert a == 0 and b <= 200 and p.text[b] == " "
    assert dt.first_line([]) is None
