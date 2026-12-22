"""Extract grade-specific NJDOE 2023 math expectations from the public grade pages."""
from __future__ import annotations

import re


# Domain order and the number of numbered expectations in each lettered
# cluster. These checks guard against truncated lists and silently reset counters.
_SHAPE = {
    "K": "CC322 OA5 NBT1 M21 DL1 G33",
    "1": "OA2222 NBT123 M212 DL1 G3",
    "2": "OA112 NBT45 M422 DL22 G3",
    "3": "OA4212 NBT3 NF3 M231 DL22 G2",
    "4": "OA311 NBT33 NF223 M33 DL41 G3",
    "5": "OA21 NBT43 NF25 M13 DL41 G22",
    "6": "RP3 NS134 EE441 G4 SP32",
    "7": "RP3 NS3 EE22 G33 SP224",
    "8": "NS3 EE422 F32 G531 SP4",
}


def _text(tag):
    return " ".join(tag.get_text().split())


def _expectation(item):
    """Preserve examples, equations, clarifications and subordinate lettered parts."""
    if item.name != "li" or item.has_attr("value"):
        raise ValueError("Unexpected New Jersey list numbering")
    for node in item.select("span.sr-only"):
        if "opportunity to integrate climate change education" not in _text(node).lower():
            raise ValueError("Unexpected New Jersey accessibility note")
        node.decompose()
    for ref in item.select("sup"):
        anchor = ref.find("a", href=re.compile(r"^#note\d+$"))
        if not anchor and not ref.find() and _text(ref) in {"", "th", "3"}:
            ref.replace_with({"": " ", "th": "th", "3": "³"}[_text(ref)])
            continue
        if not anchor or _text(ref) != anchor["href"][5:]:
            raise ValueError("Unrecognized New Jersey footnote")
        ref.decompose()  # Footnote references are not mathematical exponents.
    for parts in item.find_all("ol"):
        if parts.get("style") != "list-style-type: lower-alpha;" or parts.has_attr("start"):
            raise ValueError("Unexpected New Jersey subpart format")
        children = parts.find_all(recursive=False)
        if not children or parts.find("ol"):
            raise ValueError("Unexpected New Jersey nested list")
        for i, child in enumerate(children):
            if child.name != "li" or child.has_attr("value") or not _text(child):
                raise ValueError("Missing New Jersey subpart")
            child.insert(0, f" {chr(97 + i)}. ")
    text = _text(item)
    # Literal currency in grades 1–2 and escaped dollars inside TeX in grade 7.
    equations = text.replace(r"\$", "").replace("$ and ¢", "").replace("69¢, $10", "")
    if not text or equations.count("$") % 2 or item.find(["img", "math", "ul", "script"]):
        raise ValueError("Missing New Jersey wording or mathematical expression")
    return text


def new_jersey_math(body):
    from bs4 import BeautifulSoup

    doc = BeautifulSoup(body.decode("utf-8"), "html.parser")
    titles = doc.select("h2.pageTitle")
    title = _text(titles[0]) if len(titles) == 1 else ""
    match = re.fullmatch(r"2023 NJSLS-Mathematics: (Kindergarten|Grade [1-8])", title)
    if not match:
        raise ValueError("Expected one 2023 New Jersey math grade page")
    grade = "K" if match[1] == "Kindergarten" else match[1][-1]
    shape = _SHAPE[grade].split()
    headings = doc.select("h3.sectionTitle")
    if len(headings) != len(shape):
        raise ValueError("Incomplete New Jersey domains")
    for pos, (h, expected) in enumerate(zip(headings, shape, strict=True)):
        domain, counts = re.fullmatch(r"([A-Z]+)(\d+)", expected).groups()
        prefix = f"{grade}.{domain}"
        heading = _text(h)
        # NJDOE omits the parenthesized prefix on this one HTML heading.
        # The K.G prefix is explicit in its 2023_NJSLS_Mathematics.docx.
        if not (heading == "Geometry" and prefix == "K.G") and f"({prefix})" not in heading:
            raise ValueError(f"Wrong New Jersey domain for {prefix}")
        panel = h.find_next_sibling()
        if not panel or panel.get("id") != f"section_{pos}" or h.get("id") != f"heading_{pos}":
            raise ValueError("Unexpected New Jersey section")
        pairs = panel.find_all(["h4", "ol"], recursive=False)
        if len(pairs) != 2 * len(counts):
            raise ValueError(f"Missing New Jersey cluster in {prefix}")
        number = 1
        for i, count in enumerate(counts):
            letter = chr(65 + i)
            cluster, group = pairs[2 * i:2 * i + 2]
            if cluster.name != "h4" or not _text(cluster).startswith(letter + "."):
                raise ValueError(f"Wrong New Jersey cluster in {prefix}")
            if group.name != "ol" or group.attrs != ({} if number == 1 else {"start": str(number)}):
                raise ValueError(f"Wrong New Jersey numbering in {prefix}")
            items = group.find_all(recursive=False)
            if len(items) != int(count):
                raise ValueError(f"Truncated New Jersey expectations in {prefix}")
            for item in items:
                yield (grade,), f"{prefix}.{letter}.{number}", _expectation(item)
                number += 1


NEW_JERSEY_MATH_READERS = {("NJ", "Math"): new_jersey_math}
