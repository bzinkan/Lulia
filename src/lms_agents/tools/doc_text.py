"""What a Google Doc says, and where in it every character sits. No model and no network (writing feedback).

``read`` turns the Docs API's answer into paragraphs. Each character remembers its place in the Doc (``at``), so a
comment can be put on the very words it is about after a name was hidden or a smart quote made plain. Google counts
places in UTF-16 code units: an emoji is two.

Left out as the Doc is read: suggested insertions (nobody accepted them), headers, footers and footnotes (the API gives
those apart from the body), and the lines that say who wrote it: "Name: …", "By …", the heading of an MLA paper. The
Doc's title holds the student's name in Classroom, so nothing here reads it and ``doc_comments`` never asks for it.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import Any, Iterable, Optional

Span = tuple[int, int]

# What stands where something that is not text stood. A person chip is a name and an email address.
CHIPS = {"person": "[name]", "richLink": "[link]", "dateElement": "[date]", "inlineObjectElement": "[picture]",
         "equation": "[equation]"}
_CHIP = re.compile(r"\[(?:name|link|date|picture|equation|email|phone)\]")
_WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")

# One character for one character, so places hold.
_PLAIN = {**dict.fromkeys(map(ord, "‘’‚‛′`´"), "'"), **dict.fromkeys(map(ord, "“”„‟″«»"), '"'),
          **dict.fromkeys(map(ord, "‐‑‒–—―−"), "-"),
          **dict.fromkeys(map(ord, "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000\t"), " ")}


def width(char: str) -> int:
    """How many places Google counts for a character."""
    return 2 if ord(char) > 0xFFFF else 1


def units(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def plain(text: str) -> str:
    """The text with quotes, dashes, spaces and capitals made plain, the same number of characters long."""
    return "".join(low if len(low := char.lower()) == 1 else char for char in str(text or "").translate(_PLAIN))


def squeeze(text: str) -> str:
    return " ".join(plain(text).split())


def words(text: str) -> int:
    """How many words were typed: a picture or a hidden name is not one."""
    return len(_WORD.findall(_CHIP.sub(" ", str(text or ""))))


@dataclass(frozen=True)
class Paragraph:
    text: str
    at: tuple[Span, ...]          # for each character of ``text``, where it starts and ends in the Doc
    tab: str = ""
    given: bool = False           # the teacher's own words, already in the file the class was given
    n: int = 0

    def cut(self, a: int, b: int) -> "Paragraph":
        """The part from character ``a`` to ``b``, with the spaces round it left off."""
        while a < b and self.text[a].isspace():
            a += 1
        while b > a and self.text[b - 1].isspace():
            b -= 1
        return replace(self, text=self.text[a:b], at=self.at[a:b])

    def swap(self, spans: Iterable[Span], word: str) -> "Paragraph":
        """The paragraph with each stretch of characters replaced by ``word``, which stands where the stretch stood."""
        text, at, done = [], [], 0
        for a, b in sorted(spans):
            if a < done or b <= a:
                continue
            whole = (self.at[a][0], self.at[b - 1][1])
            text += [self.text[done:a], word]
            at += [*self.at[done:a], *([whole] * len(word))]
            done = b
        return replace(self, text="".join([*text, self.text[done:]]), at=(*at, *self.at[done:]))

    def characters(self, start: int, end: int) -> Span:
        """Which characters of this paragraph stand between two places in the Doc."""
        inside = [i for i, (s, e) in enumerate(self.at) if s >= start and e <= end]
        return (inside[0], inside[-1] + 1) if inside else (0, 0)

    def range(self, a: int, b: int) -> dict:
        """Characters ``a`` to ``b`` as the Docs API names a stretch of a Doc."""
        out = {"startIndex": self.at[a][0], "endIndex": self.at[b - 1][1]}
        return {**out, "tabId": self.tab} if self.tab else out

    @property
    def mark(self) -> str:
        """A fingerprint of the words, to know the paragraph again without keeping it."""
        return hashlib.sha256(squeeze(self.text).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Reading the API's answer
# ---------------------------------------------------------------------------
def _lines(paragraph: dict, tab: str) -> list[Paragraph]:
    """A paragraph's text; a line break typed inside it (Shift+Enter) starts another."""
    text: list[str] = []
    at: list[Span] = []
    here = int(((paragraph.get("elements") or [{}])[0]).get("startIndex") or 0)
    for element in paragraph.get("elements") or []:
        start = int(element.get("startIndex") or here)
        here = int(element.get("endIndex") or start)
        run = element.get("textRun")
        if run is not None:
            if run.get("suggestedInsertionIds"):
                continue
            for char in str(run.get("content") or ""):
                text.append(char)
                at.append((start, start + width(char)))
                start += width(char)
            continue
        kind = next((k for k in CHIPS if k in element), None)
        if kind and not (element[kind] or {}).get("suggestedInsertionIds"):
            text += CHIPS[kind]
            at += [(start, here)] * len(CHIPS[kind])
    whole, out, begin = "".join(text), [], 0
    for i, char in enumerate(whole + "\n"):
        if char in "\n\v\f\r\u2028\u2029":
            line = Paragraph(whole, tuple(at), tab).cut(begin, i)
            if line.text:
                out.append(line)
            begin = i + 1
    return out


def _content(content: Any, tab: str) -> list[Paragraph]:
    out: list[Paragraph] = []
    for block in content or []:
        if "paragraph" in block:
            out += _lines(block["paragraph"] or {}, tab)
        elif "table" in block:
            for row in (block["table"] or {}).get("tableRows") or []:
                if row.get("suggestedInsertionIds"):
                    continue
                skip = False
                for cell in row.get("tableCells") or []:
                    lines = [] if cell.get("suggestedInsertionIds") else _content(cell.get("content"), tab)
                    if skip and lines:                    # the cell beside one that says only "Name"
                        lines, skip = [], False
                    elif lines and all(_ONLY_LABEL.match(line.text) for line in lines):
                        lines, skip = [], True
                    out += lines
    return out


def _tabs(tabs: Any) -> Iterable[tuple[str, dict]]:
    for tab in tabs or []:
        yield str((tab.get("tabProperties") or {}).get("tabId") or ""), (tab.get("documentTab") or {})
        yield from _tabs(tab.get("childTabs"))


def read(document: dict) -> list[Paragraph]:
    """Every line of the Doc that says something, but not the lines that say who wrote it."""
    out: list[Paragraph] = []
    tabs = list(_tabs(document.get("tabs"))) or [("", document)]
    for tab, body in tabs:
        out += _without_heading(_content((body.get("body") or {}).get("content"), tab))
    return number(out)


def number(paragraphs: Iterable[Paragraph]) -> list[Paragraph]:
    return [replace(p, n=i) for i, p in enumerate(paragraphs, start=1)]


# ---------------------------------------------------------------------------
# The lines that say who wrote it
# ---------------------------------------------------------------------------
_WHO = r"(?:(?:my|your|student(?:'s)?|first|last|full|author(?:'s)?|partner(?:'s)?)\s+)?(?:names?|author|partners?|group members?|written by)"
_WHEN = r"(?:date|due date|period|hour|block|class(?: period)?|teacher|section|homeroom|student id|id)"
_LABEL = re.compile(rf"^(?:(?P<who>{_WHO})|{_WHEN})\s*(?:[:=]|_{{2,}})\s*", re.I)
_ONLY_LABEL = re.compile(rf"^(?:{_WHO}|{_WHEN})\s*[:=]?[\s_]*$", re.I)
_NAME_TYPED = re.compile(r"^[Nn]ame\s+[A-Z]\S*(?:\s+[A-Z]\S*){0,3}$")
_BYLINE = re.compile(r"^by:?\s+[A-Z]\S*(?:\s+(?:[A-Z]\S*|and|&)){0,5}$", re.I)
_MONTH = r"(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?"
# The whole line is a date: "I may have 20 dogs" and "I ate 1/2 a pizza" are writing.
_DATE = re.compile(rf"^(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?(?:{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{2,4}})?|"
                   rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH},?(?:\s+\d{{2,4}})?|\d{{1,2}}[/.\-]\d{{1,2}}(?:[/.\-]\d{{2,4}})?)$", re.I)


def _ends(text: str) -> bool:
    return text.rstrip().endswith((".", "!", "?", ":", ";"))


def _without_heading(lines: list[Paragraph]) -> list[Paragraph]:
    out: list[Paragraph] = []
    # The heading of a paper: a name, a teacher, a class and a date, each on a short line at the very top.
    top = 0
    for i, line in enumerate(lines[:6]):
        if words(line.text) > 6 or _ends(line.text):
            break
        if i and _DATE.match(line.text):
            top = i + 1
    owed = False                                       # a line that said only "Name:"; the name is on the next
    for line in lines[top:]:
        text = line.text
        if owed:
            owed = False
            if words(text) <= 4 and not _ends(text):
                continue
        if _ONLY_LABEL.match(text):
            owed = bool(re.match(_WHO, text, re.I))
            continue
        label = _LABEL.match(text)
        if label:
            rest = text[label.end():]
            if words(rest) <= 8:
                continue
            if label.group("who"):                     # "Name: Ava Stone I think dogs are …" all on one line
                after = [m.end() for m in _WORD.finditer(text, label.end())][:2]
                line = line.cut(after[-1], len(text))
            else:
                line = line.cut(label.end(), len(text))
        elif _NAME_TYPED.match(text) or (len(out) < 4 and _BYLINE.match(text) and not _ends(text)):
            continue
        if line.text:
            out.append(line)
    return out


# ---------------------------------------------------------------------------
# Whose words they are
# ---------------------------------------------------------------------------
_BLANK = re.compile(r"_{2,}|\.{4,}|…")


def mark_given(paragraphs: list[Paragraph], given: Iterable[str]) -> list[Paragraph]:
    """The paragraphs with the teacher's own words marked. A line that starts with the teacher's words and goes on
    ("Claim: I think …") becomes two: the label is the teacher's and the rest is the student's."""
    lines = [line for line in dict.fromkeys(squeeze(text) for text in given) if line]
    whole = set(lines)
    starts = sorted((line for line in lines if words(line) >= 3 or line.endswith((":", "?"))), key=len, reverse=True)
    near = [line for line in lines if words(line) >= 6 and not _BLANK.search(line)]
    out: list[Paragraph] = []
    for p in paragraphs:
        flat = squeeze(p.text)
        if flat in whole or any(_nearly(flat, line) for line in near):
            out.append(replace(p, given=True))
            continue
        start = next((line for line in starts if flat.startswith(line) and len(flat) > len(line)
                      and not (line[-1].isalnum() and flat[len(line)].isalnum())), None)
        cut = _after(p.text, start) if start else 0
        rest = p.cut(cut, len(p.text)) if cut else None
        if rest and rest.text:
            out += [replace(p.cut(0, cut), given=True), rest]
        else:
            out.append(p)
    return number(out)


def _nearly(flat: str, line: str) -> bool:
    """The teacher's line with a slip of the keyboard in it, not a line the student built on it."""
    if abs(len(flat) - len(line)) > max(3, len(line) // 20):
        return False
    return SequenceMatcher(None, flat, line, autojunk=False).ratio() >= 0.95


def _after(text: str, start: str) -> int:
    """Where ``start`` (squeezed) ends in ``text``."""
    found = re.match(r"\s*" + r"\s+".join(map(re.escape, start.split())), plain(text))
    return found.end() if found else 0


def student_words(paragraphs: Iterable[Paragraph]) -> int:
    return sum(words(p.text) for p in paragraphs if not p.given)


# ---------------------------------------------------------------------------
# Finding a quotation again
# ---------------------------------------------------------------------------
def find(text: str, quote: str) -> list[Span]:
    """Every place the quotation stands in the text, however its quotes, dashes, spaces and capitals are written."""
    wanted = squeeze(quote).strip("\"' ").strip()
    if wanted.endswith("..."):
        wanted = wanted[:-3].rstrip()
    if not wanted:
        return []
    pattern = r"\s+".join(map(re.escape, wanted.split()))
    if wanted[0].isalnum():
        pattern = r"(?<![^\W_])" + pattern
    if wanted[-1].isalnum():
        pattern += r"(?![^\W_])"
    return [m.span() for m in re.finditer(pattern, plain(text))]


def place(paragraphs: list[Paragraph], n: Any, quote: str) -> Optional[tuple[Paragraph, int, int]]:
    """The student's words a drafted comment is about. In the paragraph it names they must stand once; failing that,
    once in all the student wrote. Two places, or none, is no place: the teacher is shown the comment without one."""
    theirs = [p for p in paragraphs if not p.given]
    named = next((p for p in theirs if str(p.n) == str(n).strip()), None)
    if named and (spans := find(named.text, quote)):
        return (named, *spans[0]) if len(spans) == 1 else None
    found = [(p, a, b) for p in theirs for a, b in find(p.text, quote)]
    return found[0] if len(found) == 1 else None


def anchor(paragraph: Paragraph, a: int, b: int) -> dict:
    """What to keep of a place, to find it again in the Doc as it is later: the words, a fingerprint of their
    paragraph, and which one it is when the paragraph says them twice."""
    quote = paragraph.text[a:b]
    spans = find(paragraph.text, quote)
    return {"p": paragraph.n, "quote": quote, "near": paragraph.mark,
            "k": next((i for i, span in enumerate(spans) if span[0] < b and span[1] > a), 0)}


def chosen(paragraph: Paragraph, start: int, end: int) -> Optional[Span]:
    """The characters a teacher selected on the page, which counts as Google does, stretched to whole words. None when
    no word of the paragraph is in it."""
    at = [i for i in range(len(paragraph.text)) if start <= units(paragraph.text[:i]) < end]
    if not at:
        return None
    a, b, text = at[0], at[-1] + 1, paragraph.text
    while a > 0 and text[a - 1].isalnum() and text[a].isalnum():
        a -= 1
    while b < len(text) and text[b - 1].isalnum() and text[b].isalnum():
        b += 1
    part = paragraph.cut(a, b).text
    a = text.index(part, a) if part else a
    return (a, a + len(part)) if words(part) and find(text, part) else None


GONE = "changed"
TWICE = "twice"


def locate(paragraphs: list[Paragraph], kept: dict) -> tuple[Optional[tuple[Paragraph, int, int]], Optional[str]]:
    """Where a kept place is in the Doc now, or why there is none: the student changed the words (``GONE``) or they
    stand in more than one place (``TWICE``). Never a guess."""
    quote = str(kept.get("quote") or "")
    same = [p for p in paragraphs if p.mark == kept.get("near")]
    if len(same) == 1:
        spans = find(same[0].text, quote)
        k = int(kept.get("k") or 0)
        if k < len(spans):
            return (same[0], *spans[k]), None
    found = [(p, a, b) for p in paragraphs for a, b in find(p.text, quote)]
    if len(found) == 1:
        return found[0], None
    return None, TWICE if found else GONE


def first_line(paragraphs: list[Paragraph]) -> Optional[tuple[Paragraph, int, int]]:
    """The first sentence the student wrote, where the note goes."""
    p = next((p for p in paragraphs if not p.given and words(p.text)), None)
    if p is None:
        return None
    stop = re.search(r"[.!?](?=\s|$)", p.text)
    end = stop.end() if stop else len(p.text)
    if end > 200:                                      # a page with no full stop
        end = p.text.rfind(" ", 0, 200)
        end = end if end > 0 else 200
    return p, 0, end
