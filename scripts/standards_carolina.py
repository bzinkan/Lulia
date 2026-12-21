"""Read NC DPI's 2017 English Language Arts text export for K–12 comparison."""

from hashlib import sha256
import re


# The public Google document can change in place and its title omits the
# adoption year. Recheck NC DPI's current-course link before accepting new bytes.
_SHA256 = "40969456e94bbde5a892e45a509acb3c4251e4335e06c10177edfd600d6bddd5"
_SECTIONS = (
    ("Reading Foundational Skills", "RF", 5),
    ("Reading Literature", "RL", 10),
    ("Reading Informational", "RI", 10),
    ("Writing", "W", 6),
    ("Speaking and Listening", "SL", 5),
    ("Language", "L", 6),
)
_GRADES = (*"K12345678", "9-10", "11-12")
_PLACEHOLDERS = {"RI.K.8": "Begins in grade 1.", "L.K.3": "(Begins in grade 2)", "L.1.3": "(Begins in grade 2)"}
_CODE = re.compile(r"((RF|RL|RI|W|SL|L)\.(K|[1-8]|9-10|11-12)\.(10|[1-9])) (.+)")


def _statement(lines, code, first, *, bullets):
    """Keep continuation lines and subparts under their printed parent."""
    parts = [first]
    letter = "a"
    count = 0
    while lines:
        line = lines[-1]
        if re.match(r"^[a-z]\.", line):
            if not line.startswith(f"{letter}. ") or bullets:
                raise ValueError(f"{code}: unexpected lettered component")
            letter = chr(ord(letter) + 1)
        elif line.startswith("*"):
            if not bullets or not line.startswith("* "):
                raise ValueError(f"{code}: unexpected list marker")
            count += 1
        elif not line[0].islower() and not line.startswith("By the end of grade "):
            break
        parts.append(lines.pop())
    text = " ".join(" ".join(parts).split())
    if code in _PLACEHOLDERS:
        if text != _PLACEHOLDERS[code]:
            raise ValueError(f"{code}: later-grade placeholder changed")
    elif (bullets and not count) or (not bullets and not text.endswith((".", '."'))):
        raise ValueError(f"{code}: incomplete statement")
    return text


def _parse(text):
    # Read in source order. Every non-RF anchor has one entry per grade or
    # band, except the explicitly inapplicable literature anchor. Check both
    # high school bands so their text can never spill into a Grade 8 entry.
    lines = [line.strip() for line in reversed(text.splitlines()) if line.strip()]
    rows = []

    def take():
        if not lines:
            raise ValueError("NC ELA: truncated export")
        return lines.pop()

    if take() != "ELA Standard Course of Study":
        raise ValueError("NC ELA: unexpected title")
    for heading, strand, last in _SECTIONS:
        if take() != heading:
            raise ValueError(f"NC ELA: expected {heading}")
        for number in range(1, last + 1):
            if strand == "RF":
                grades = _GRADES[:2 if number in (1, 3) else 6]
            else:
                anchor = "R" if strand in ("RL", "RI") else strand
                if not take().startswith(f"CCR Anchor Standard {anchor}.{number} – "):
                    raise ValueError(f"NC ELA: unexpected anchor for {strand} {number}")
                if strand == "RL" and number == 8:
                    if take() != "K-12 Not applicable to literature.":
                        raise ValueError("NC ELA: literature exemption changed")
                    continue
                grades = _GRADES
            for grade in grades:
                found = _CODE.fullmatch(take())
                if not found or found.group(2, 3, 4) != (strand, grade, str(number)):
                    raise ValueError(f"NC ELA: unexpected code in {heading}, grade {grade}, section {number}")
                code = found[1]
                statement = _statement(lines, code, found[5], bullets=strand == "L" and number <= 2)
                # Both high school bands retain the printed code and full text.
                # The final reading anchors have two separate year-end expectations.
                placement = tuple(grade.split("-"))
                if len(placement) == 2 and strand in ("RL", "RI") and number == 10:
                    if tuple(re.findall(r"By the end of grade (\d+),", statement)) != placement:
                        raise ValueError(f"{code}: incomplete or misplaced grade-band expectations")
                if code not in _PLACEHOLDERS:
                    rows.append((placement, code, statement))
    if lines or len(rows) != 415:
        raise ValueError("NC ELA: unexpected material or incomplete K–12 inventory")
    return rows


def nc_ela_2017(body):
    """Yield literal codes and wording only after checking the whole pinned publication."""
    if sha256(body).hexdigest() != _SHA256:
        raise ValueError("NC 2017 ELA text export changed. Recheck the agency publication.")
    yield from _parse(body.decode("utf-8-sig"))
