"""Typeset marked expressions in visible HTML, leaving the template and its attributes intact."""
from html import unescape
from html.parser import HTMLParser

from src.lms_agents.tools.math_notation import MATH_SPAN, html_math


class _TextRanges(HTMLParser):
    """Keep source offsets so a sheet's SVG, CSS, entities and URLs survive byte for byte."""
    _verbatim = {"script", "style", "textarea", "title", "svg", "math"}

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.lines = [0] + [i + 1 for i, c in enumerate(source) if c == "\n"]
        self.ranges = []
        self.protected = []

    def source_offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag in self._verbatim:
            self.protected.append(tag)

    def handle_endtag(self, tag):
        if self.protected and self.protected[-1] == tag:
            self.protected.pop()

    def handle_startendtag(self, tag, attrs):
        pass

    def keep(self, start, end):
        if self.protected:
            return
        if self.ranges and self.ranges[-1][1] == start:
            self.ranges[-1] = (self.ranges[-1][0], end)
        else:
            self.ranges.append((start, end))

    def handle_data(self, data):
        start = self.source_offset()
        self.keep(start, start + len(data))

    def handle_entityref(self, name):
        start = self.source_offset()
        end = start + len(name) + 1
        self.keep(start, end + int(self.source[end:end + 1] == ";"))

    def handle_charref(self, name):
        self.handle_entityref("#" + name)


def typeset_document(source):
    if r"\(" not in source:
        return source
    parser = _TextRanges(source)
    # Some legacy templates interpolate a stem directly. In the parser's view only,
    # keep x<y inside a single text node. Offsets still address the original HTML.
    def mask_comparisons(span):
        return span[0] if "</" in span[1] else span[0].replace("<", "‹")

    parser.feed(MATH_SPAN.sub(mask_comparisons, source))
    parser.close()
    parts = []
    pos = 0
    for start, end in parser.ranges:
        for span in MATH_SPAN.finditer(source, start, end):
            parts.extend((source[pos:span.start()], html_math(unescape(span[0]))))
            pos = span.end()
    return "".join(parts) + source[pos:]
