"""Numbered parents from the Alabama Courses of Study. See STANDARDS_REVIEW.md."""
import re

from scripts.standards_gulf import _pages


# PDF page range and final printed number. Recurring standards and lettered
# details are separate. Grade 12 social studies restarts numbering by course.
_ELA = (
    (36, 43, 40), (45, 53, 43), (55, 65, 46), (67, 76, 42), (80, 87, 42),
    (89, 95, 42), (99, 104, 30), (106, 111, 33), (113, 118, 32),
    (122, 126, 27), (128, 132, 27), (134, 138, 30), (140, 144, 30),
)
_SOCIAL = (
    (22, 23, 11), (25, 27, 13), (29, 31, 15), (35, 37, 11), (40, 45, 17),
    (48, 53, 18), (57, 64, 20), (67, 72, 16), (75, 80, 18),
    (84, 90, 18), (93, 101, 20), (104, 113, 20),
)


def _parents(lines, *, ela):
    for i, (y, x, text) in enumerate(lines):
        if ela:
            if x not in (92, 95, 244, 246, 247, 248, 261, 262, 263, 265):
                continue
            m = re.fullmatch(r"(\d+)\.\s*(.*)", text)
            if not m:
                continue
            number, parts, indent, bottom = int(m[1]), [m[2]], x + 18, y + 18
        elif x in (40, 41) and text.isdigit():
            number, parts, indent, bottom = int(text), [], 73, y + 2
        else:
            continue

        # Follow only the parent column. The PDF also splits lines at font
        # changes (e.g. individual words in the grade 9 listening standard).
        for top, left, part in lines[i + 1:]:
            if top > bottom:
                break
            if abs(left - indent) <= 1 or (top == y and left > indent + 1):
                parts.append(part)
                y, bottom = top, top + 18
        yield number, " ".join(parts).strip()


def _read(body, sections, *, ela):
    pages = iter(_pages(body, 1, 147 if ela else 163, whole_file=True))
    for index, (first, last, expected) in enumerate(sections):
        grade = str(index or "K")
        heading = f"Grade {index}" if index else "Kindergarten"
        entries = []
        for page, raw in pages:
            if page < first:
                continue
            if not any(y < 50 and " ".join(text.split()) == heading for x, y, size, text in raw):
                raise ValueError(f"Check Alabama grade on page {page}")
            lines = sorted((round(y), round(x), " ".join(text.split()))
                           for x, y, size, text in raw if 55 <= round(y) < 730 and size == 12)
            if not ela and page == 71:
                # Grade 7, number 13 runs onto the next page above part 13a.
                if (not lines or lines[0][:2] != (76, 73) or not entries or entries[-1][0] != 13
                        or not entries[-1][1].endswith("Huang He River")
                        or not lines[0][2].endswith("Han Dynasty.")):
                    raise ValueError("Check Alabama social studies page break")
                entries[-1] = (13, entries[-1][1] + " " + lines[0][2])
            entries.extend(_parents(lines, ela=ela))
            if page == last:
                break
        if [number for number, _ in entries] != list(range(1, expected + 1)):
            raise ValueError(f"Check Alabama numbering for {heading}")
        for number, text in entries:
            text = re.sub(r"\s+([,.])", r"\1", text)
            if not text.endswith(".") or not text[0].isupper() or "Example" in text:
                raise ValueError(f"Check Alabama wording for {heading} {number}")
            # Only the integer is printed. As in science, qualify by grade.
            yield (grade,), f"{grade}.{number}", text


def alabama_ela(body):
    return _read(body, _ELA, ela=True)


def alabama_social(body):
    return _read(body, _SOCIAL, ela=False)
