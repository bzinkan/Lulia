"""The name written on a paper with no code, read and matched to the class list (Phase 189).

Brian: "I need paper, assignment, ect that are not lulia able to be read, able to read students names on the
assignment and then be graded". Amazon Textract reads only the picture of the Name line; code decides whose the
paper is, and only when it is sure. These tests need no database and never call AWS.

Run: docker compose exec api pytest tests/test_name_reader.py -v
"""
from __future__ import annotations

import logging

import pytest

from src.lms_agents.tools import name_reader as nr


def _w(text: str, confidence: float = 97.0, handwriting: bool = True, line: int = 0) -> dict:
    return {"text": text, "confidence": confidence, "handwriting": handwriting, "line": line}


def _hand(*texts: str, confidence: float = 97.0) -> list[dict]:
    """A Name line as the reader gives it back: the printed label, then what the child wrote."""
    return [_w("Name:", 99.0, handwriting=False)] + [_w(t, confidence) for t in texts]


SIXTH = [
    {"student_id": "ava", "class_id": "6", "class_number": 1, "display_name": "Ava Stone"},
    {"student_id": "ben", "class_id": "6", "class_number": 2, "display_name": "Ortiz, Ben"},
    {"student_id": "kae", "class_id": "6", "class_number": 3, "display_name": "Kae’den O'Neil-Reed"},
    {"student_id": "jose", "class_id": "6", "class_number": 4, "display_name": "José Peña"},
    {"student_id": "emma1", "class_id": "6", "class_number": 5, "display_name": "Emma Smith"},
    {"student_id": "emma2", "class_id": "6", "class_number": 6, "display_name": "Emma Jones"},
    {"student_id": "bo", "class_id": "6", "class_number": 7, "display_name": "Bo Chen"},
    {"student_id": "lily", "class_id": "6", "class_number": 8, "display_name": "Lily May"},
]
FIFTH = [
    {"student_id": "eli", "class_id": "5", "class_number": 1, "display_name": "Eli Park"},
    {"student_id": "ava5", "class_id": "5", "class_number": 2, "display_name": "Ava Stone"},      # on two lists
    {"student_id": "nic", "class_id": "5", "class_number": 3, "display_name": "Nicole Smith"},
    {"student_id": "nico", "class_id": "5", "class_number": 4, "display_name": "Nicolas Smith"},
]


def _who(words, students=None, class_id="6", **more):
    got = nr.match(words, SIXTH + FIFTH if students is None else students, class_id, **more)
    return got["student_id"] if got else None


# ---------------------------------------------------------------------------
# 1. A name that is plainly one student's
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("written, who", [
    (("Ben", "Ortiz"), "ben"),                 # both parts
    (("Ortiz,", "Ben"), "ben"),                # either order
    (("ben", "ortiz"), "ben"),                 # any case
    (("Ben", "O."), "ben"),                    # a part and the initial of the other
    (("Ben",), "ben"),                         # a first name nobody else has
    (("Eli",), "eli"),                         # ... in another of the teacher's classes
    (("Kae'den",), "kae"),                     # an apostrophe is not a letter
    (("Kae", "den"), "kae"),                   # ... and neither is the gap a reader leaves for one
    (("Kaeden", "O'Neil-Reed"), "kae"),
    (("Jose", "Pena"), "jose"),                # accents
    (("José",), "jose"),
    (("Bo", "Chen"), "bo"),                    # a two-letter name beside its other part
    (("Emma", "Smith"), "emma1"),              # two Emmas: the last name says which
    (("Emma", "J"), "emma2"),                  # ... or its initial
    (("Emma", "Smth"), "emma1"),               # a last name read badly still looks like Smith, not Jones
])
def test_a_name_that_is_one_students_is_theirs(written, who):
    assert _who(_hand(*written)) == who


def test_the_words_a_child_writes_beside_a_name_do_not_get_in_the_way():
    assert _who(_hand("Ben", "Ortiz", "12/8/26", "Science", "Period", "3")) == "ben"
    assert _who(_hand("Ben", "Dec", "8")) == "ben"
    # The teacher's own name is on half the papers; it is never a student's and never a reason to doubt one.
    assert _who(_hand("Ben", "Mr.", "Zinkan"), also_stop=("zinkan", "brian")) == "ben"
    assert _who(_hand("Ben", "Zinkan")) is None                      # without that, it is a word that is not his


# ---------------------------------------------------------------------------
# 2. Anything less is the teacher's to say
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("written", [
    ("Emma",),                                 # two Emmas
    ("Smith",),                                # three Smiths
    ("Nicol", "Smith"),                        # Nicole or Nicolas
    ("Bo",),                                   # two letters alone
    ("Benn",),                                 # a near spelling is a question, never an answer
    ("Kayden",),
    ("Ben", "K"),                              # an initial that is not his
    ("Ben", "Carter"),                         # another word there that is not his name
    ("Zed", "Nobody"),                         # nobody on any list
    ("May",),                                  # the date, not Lily May
    (),                                        # nothing written
])
def test_a_name_that_could_be_two_students_or_none_is_never_guessed(written):
    assert _who(_hand(*written)) is None


def test_emma_s_is_the_only_emma_with_that_initial():
    """ "Emma S" is Emma Smith when the other Emma is a Jones; a second Emma S. makes it a question."""
    assert _who(_hand("Emma", "S"), SIXTH) == "emma1"
    more = SIXTH + [{"student_id": "emma3", "class_id": "6", "class_number": 9, "display_name": "Emma Sanchez"}]
    assert _who(_hand("Emma", "S"), more) is None


def test_a_word_the_reader_was_not_sure_of_names_nobody():
    assert _who(_hand("Ben", confidence=97)) == "ben"
    assert _who(_hand("Ben", confidence=85)) is None                 # one part alone has to be read surely
    assert _who(_hand("Ben", "Ortiz", confidence=85)) == "ben"       # two that agree need less
    assert _who(_hand("Ben", "Ortiz", confidence=60)) is None


def test_only_handwriting_is_a_name():
    printed = [_w("Name:", handwriting=False), _w("Ava", handwriting=False), _w("Stone", handwriting=False)]
    assert _who(printed) is None                                     # a page that prints a name names nobody
    assert _who(printed + [_w("Ben")]) == "ben"


def test_a_date_word_is_never_half_a_name():
    """ "Lily May" beside the date "May 5" could be Lily Chen's paper: the month is not taken as her last name."""
    two = SIXTH + [{"student_id": "lily2", "class_id": "6", "class_number": 9, "display_name": "Lily Chen"}]
    assert _who(_hand("Lily", "May", "5"), two) is None
    assert _who(_hand("Lily", "Chen", "May", "5"), two) == "lily2"
    assert _who(_hand("Lily", "May"), SIXTH) == "lily"               # the only Lily there is


def test_the_same_child_on_two_class_lists_is_the_stacks_class():
    assert _who(_hand("Ava", "Stone"), class_id="6") == "ava"
    assert _who(_hand("Ava", "Stone"), class_id="5") == "ava5"
    assert _who(_hand("Ava", "Stone"), class_id=None) is None         # no class to settle it
    assert _who(_hand("Ava", "Stone"), class_id="7") is None


# ---------------------------------------------------------------------------
# 3. The reader: Amazon's, the name picture only, off unless it is turned on
# ---------------------------------------------------------------------------
REPLY = {"Blocks": [
    {"BlockType": "PAGE", "Id": "p"},
    {"BlockType": "LINE", "Id": "l1", "Text": "Name: Ben Ortiz",
     "Relationships": [{"Type": "CHILD", "Ids": ["w1", "w2", "w3"]}]},
    {"BlockType": "LINE", "Id": "l2", "Text": "12/8", "Relationships": [{"Type": "CHILD", "Ids": ["w4"]}]},
    {"BlockType": "WORD", "Id": "w1", "Text": "Name:", "Confidence": 99.8, "TextType": "PRINTED"},
    {"BlockType": "WORD", "Id": "w2", "Text": "Ben", "Confidence": 96.1, "TextType": "HANDWRITING"},
    {"BlockType": "WORD", "Id": "w3", "Text": "Ortiz", "Confidence": 91.4, "TextType": "HANDWRITING"},
    {"BlockType": "WORD", "Id": "w4", "Text": "12/8", "Confidence": 88.0, "TextType": "HANDWRITING"},
]}


class _Textract:
    def __init__(self, reply=None, fail=None):
        self.reply, self.fail, self.calls = reply, fail, []

    def detect_document_text(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise self.fail
        return self.reply


def test_the_readers_answer_becomes_words_with_how_sure_and_whose_hand():
    words = nr.words_of(REPLY)
    assert [(w["text"], w["handwriting"], w["line"]) for w in words] == [
        ("Name:", False, 0), ("Ben", True, 0), ("Ortiz", True, 0), ("12/8", True, 1)]
    assert _who(words) == "ben"
    assert nr.words_of({}) == [] and nr.words_of(None) == []


def test_only_the_picture_is_sent_and_nothing_read_is_logged(caplog):
    client = _Textract(REPLY)
    people = {"students": SIXTH, "also_stop": ()}
    with caplog.at_level(logging.DEBUG):
        got = nr.whose(b"\xff\xd8 a name picture", people, "6", client=client)
    from src.lms_agents.tools.sheet_codes import student_label
    assert got == {"student_id": "ben", "class_id": "6", "label": student_label(SIXTH[1])}   # as any paper names him
    assert client.calls == [{"Document": {"Bytes": b"\xff\xd8 a name picture"}}]     # no roster, no page, no id
    assert "Ben" not in caplog.text and "Ortiz" not in caplog.text


def test_the_reader_is_off_unless_it_is_turned_on(monkeypatch):
    called = []
    monkeypatch.setattr(nr, "_textract", lambda: called.append(1) or _Textract(REPLY))
    monkeypatch.delenv("NAME_READER", raising=False)
    assert not nr.enabled() and nr.read(b"picture") is None and called == []
    monkeypatch.setenv("NAME_READER", "off")
    assert not nr.enabled() and nr.read(b"picture") is None and called == []
    monkeypatch.setenv("NAME_READER", "Textract")
    monkeypatch.setattr(nr, "_down_until", 0.0)
    assert nr.enabled() and _who(nr.read(b"picture")) == "ben" and called == [1]
    assert nr.read(b"") is None and nr.read(None) is None            # no picture, no call
    assert nr.read(b"x" * (nr.MAX_BYTES + 1)) is None and called == [1]


def test_a_reader_that_cannot_be_reached_asks_the_teacher_and_rests(monkeypatch, caplog):
    class Denied(Exception):
        response = {"Error": {"Code": "AccessDeniedException", "Message": "not allowed"}}

    broken = _Textract(fail=Denied("not allowed"))
    monkeypatch.setenv("NAME_READER", "textract")
    monkeypatch.setattr(nr, "_down_until", 0.0)
    monkeypatch.setattr(nr, "_textract", lambda: broken)
    with caplog.at_level(logging.WARNING):
        assert nr.read(b"picture") is None
    assert "AccessDeniedException" in caplog.text
    assert nr.read(b"picture") is None and len(broken.calls) == 1    # not tried again for every paper of the stack
    assert nr.whose(b"picture", {"students": SIXTH}, "6") is None
    assert nr.whose(b"picture", {"students": []}, "6", client=_Textract(REPLY)) is None   # no class list, no call
