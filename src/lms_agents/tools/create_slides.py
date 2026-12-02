"""What a teacher asks for when they ask Create for slides (Phase 130). Plain reading of a message, no model.

Two different things are called slides. Slides to teach from are shown to a class (``slide_deck``). Slides students fill
in are an assignment with a box to type in (``student_slides``). When a message does not say which, Lulia asks, with a
button for each; it never makes a worksheet instead.
"""
from __future__ import annotations

import re
from typing import Optional

TEACH, STUDENT, ASK = "slide_deck", "student_slides", "ask"
KINDS = {TEACH: "slides to teach from", STUDENT: "slides students fill in"}
BUTTONS = {TEACH: "Slides to teach from", STUDENT: "Slides students fill in"}

# "flips, slides and turns", "microscope slides" and "a deck of cards" are topics.
_NOT_SLIDES = re.compile(
    r"\b(?:microscope|glass|prepared|playground|water|land|mud)\s+slides?\b|\bdecks?\s+of\s+(?:playing\s+)?cards\b"
    r"|\b(?:flips?|turns|rotations?|reflections?|translations?)(?:\s*,\s*(?:and\s+)?|\s+and\s+)slides?\b"
    r"|\bslides?(?:\s*,\s*(?:and\s+)?|\s+and\s+)(?:flips?|turns|rotations?|reflections?|translations?)\b",
    re.I)
_STRONG = re.compile(r"\b(?:google\s*slides?|slide\s*(?:decks?|shows?)|slideshows?|power\s*points?|pptx?|keynotes?)\b", re.I)
_LOOSE = re.compile(r"\b(?:slides?|decks?|presentations?)\b", re.I)
# A sheet named beside the word "slides" is the sheet, unless it is to be turned into slides.
_INTO = re.compile(r"\b(?:as|into|in|to|on|with|for)\s+(?:a\s+|an\s+|some\s+|my\s+)?(?:set\s+of\s+)?(?:google\s*)?slides?\b", re.I)

_STUDENT = re.compile(
    r"\bass?[a-z]{2,5}ments?\b|\bstudent\s+slides?\b|\bchromebooks?\b|\bfill(?:able|[- ]?(?:in|out))\b|\binteractive\b|\bdigital\b"
    r"|\b(?:students?|kids|they|class)\b[^.?!]{0,40}\b(?:type|fill|complete|write|answer|work|do|turn|finish|submit)\b"
    r"|\b(?:to\s+)?type\s+in(?:to)?\b|\bturn(?:ed)?\s+(?:it\s+|them\s+)?in\b|\bmake\s+a\s+copy\b|\bindependent(?:ly)?\b|\bstations?\b|\bcenters?\b"
    r"|\bhomework\b|\bpractice\b|\bactivit(?:y|ies)\b|\bwork\s?sheets?\b|\bquiz(?:zes)?\b|\btest\b|\bexit\s+(?:tickets?|slips?)\b", re.I)
_TEACH = re.compile(
    r"\bpresentations?\b|\bdecks?\b|\bpower\s*points?\b|\bslide\s?shows?\b|\bkeynotes?\b|\bteach(?:ing)?\b|\blectures?\b|\bdirect\s+instruction\b"
    r"|\bmini[- ]?lessons?\b|\blesson\s+slides?\b|\bintro(?:duce|ducing|duction)?\b|\b(?:smart\s?board|projector)\b|\bon\s+the\s+board\b"
    r"|\bshow\s+(?:the|my)\s+(?:class|students)\b|\bi\s+(?:can\s+)?(?:present|teach|show|project)\b|\bto\s+(?:present|show|project)\b|\bguided\s+notes\b", re.I)

_BACK = re.compile(
    r"\b(?:for|from|of|turn|make|convert|put|use|with|on|about)\s+(?:this|that|it|these|those|them|the\s+(?:sheet|worksheet|quiz|exit\s+ticket|lesson|same))\b(?!['’])(?:\s+(?:work\s?sheet|sheet|quiz|test|exit\s+ticket|packet|lesson|topic)\b)?"
    r"|\b(?:same\s+(?:topic|thing|lesson)|this\s+(?:topic|lesson|sheet|worksheet))\b", re.I)
_ABOUT = re.compile(r"\b(?:on|about|covering|over|for\s+teaching|that\s+teach(?:es)?|to\s+teach)\s+(?!(?:this|that|it|these|those|them|the\s+(?:sheet|worksheet|board|same))\b)\w", re.I)
_FILLER = re.compile(
    r"\b(?:please|now|also|just|quick(?:ly)?|simple|short|nice|fun|good|some|few|set|new|kind|of|type|that|which|where|so|and|or|with|"
    r"in|into|to|from|as|on|about|the|this|it|them|these|those|me|my|our|for|is|are|be|can|could|would|you|we|i|lulia|one|"
    r"slides?|decks?|students?|kids|class|teacher|lesson|version|instead|too|up|put|turn|convert|use|want|need|like|save|drive|"
    r"do|does|doing|fill|filling|type|typing|work|out|complete|answer|write|finish|submit|present|show|project|teach|teaching|"
    r"google|pages?|questions?|topic|same|thing|sheet|quickly|today|tomorrow|day|lets?|let's|something|stuff|thanks?)\b", re.I)


def asks_for_slides(text: str, *, sheet_named: bool = False) -> bool:
    """Does the message ask for slides? ``sheet_named``: it also names a kind of sheet (a worksheet, a quiz)."""
    t = _NOT_SLIDES.sub(" ", text or "")
    if _STRONG.search(t):
        return True
    if not _LOOSE.search(t):
        return False
    return bool(_INTO.search(t)) if sheet_named else True


def kind(text: str, *, sheet_named: bool = False) -> Optional[str]:
    """TEACH, STUDENT, or ASK when the message asks for slides and does not say which; None when it asks for none."""
    if not asks_for_slides(text, sheet_named=sheet_named):
        return None
    said = _BACK.sub(" ", text)             # "turn this worksheet into slides" does not say who the slides are for
    student, teach = bool(_STUDENT.search(said)), bool(_TEACH.search(said))
    if student != teach:
        return STUDENT if student else TEACH
    return ASK


def topic_left(text: str) -> str:
    """What is left of a slides request once every word about the slides is taken out ("cells"), or ""."""
    from src.lms_agents.tools.create_orchestrator import strip_google_words, strip_request_words

    t = _BACK.sub(" ", strip_google_words(text or ""))
    for pattern in (_STRONG, _STUDENT, _TEACH, _LOOSE):
        t = pattern.sub(" ", t)
    t = re.sub(r"\b\d{1,2}\b", " ", strip_request_words(t))
    t = _FILLER.sub(" ", t)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s.'’-]", " ", t)).strip(" .'’-")


def names_topic(text: str) -> bool:
    """Does the message say what the slides are about, or point at what is already there ("make slides for it")?"""
    left = topic_left(text)
    if not left:
        return False
    return bool(_ABOUT.search(text or "")) if _BACK.search(text or "") else True


def deck_edit(text: str) -> bool:
    """With slides on the screen: words about changing them ("add a slide on the heart", "make slide 3 simpler")."""
    return bool(re.search(
        r"\bslides?\s*#?\s*\d|\b(?:first|second|third|fourth|fifth|last|next|that|this|each|every|another|one more|extra|closing|title|"
        r"worked|practice|goal|objective)\s+(?:teach(?:ing)?\s+|example\s+)?slides?\b"
        r"|^\s*(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:add|remove|delete|take\s+out|shorten|simplify)\b", text or "", re.I))


def asks_for_new(text: str) -> bool:
    """With slides on the screen: a request for other slides ("make google slides on volcanoes"), not a change to these."""
    return bool(_ABOUT.search(text or "")) and bool(topic_left(text)) and asks_for_slides(text) and not deck_edit(text)


def answer(text: str) -> Optional[str]:
    """Which slides a teacher's words pick when Lulia has asked ("the ones students fill in", "to teach from")."""
    t = text or ""
    if len(t.split()) > 12:
        return None
    student = bool(_STUDENT.search(t) or re.search(r"\b(?:students?|kids|second|2nd|the other)\b", t, re.I))
    teach = bool(_TEACH.search(t) or re.search(r"\b(?:first|1st|for me|i teach)\b", t, re.I))
    if student == teach:
        return None
    return STUDENT if student else TEACH


def choose(topic: str) -> str:
    """What Lulia asks when the message does not say which slides."""
    about = f" on {topic}" if topic else ""
    return f"Which slides{about}: ones you teach from, or ones students fill in and turn in?"
