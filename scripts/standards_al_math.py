"""Read the numbered Alabama mathematics parents from the 2019 Course of Study."""
import re


# PDF pages and last numbered parent, K through 8. The grade 7 accelerated
# pathway and secondary courses have their own numbering outside these tables.
_TABLES = (
    (31, 33, 23), (36, 40, 23), (43, 46, 27),
    (50, 53, 26), (56, 60, 29), (63, 67, 23),
    (73, 77, 28), (80, 84, 22), (87, 91, 30),
)
# The PDF emits stacked fractions in separate runs. Require their exact
# columns, numbers and accompanying text before expressing them linearly.
_FRACTIONS = {
    "5.3": ([(615, "1"), (613, "10 of what it represents in")], "1/10 of what it represents in"),
    "5.16": ([(603, "1"), (603, "2,"), (614, "1"), (614, "4,"), (624, "1"), (624, "8).")],
             "1/2, 1/4, 1/8)."),
}


def _column(page, grade):
    import pymupdf

    expected = ("Kindergarten" if grade == "K" else f"Grade {grade}") + " Mathematics"
    left = 211 if grade == "5" else 163
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
    heading = False
    result = []
    for block in data["blocks"]:
        for line in block["lines"]:
            # On page 66 the strand title from another column shares a line
            # with standard 16. Filter spans before joining the statement.
            spans = [s for s in line["spans"] if round(s["bbox"][0]) >= left]
            text = " ".join("".join(s["text"] for s in spans).split())
            if not text:
                continue
            y = round(line["bbox"][1])
            if y <= 41:
                heading |= text == expected
            elif y < 525:
                x = next(round(s["bbox"][0]) for s in spans if s["text"].strip())
                result.append((x, text))
    if not heading:
        raise ValueError(f"Missing Alabama math heading for {grade}")
    return result


def _parents(grade, lines):
    left = 217 if grade == "5" else 175
    for i, (x, line) in enumerate(lines):
        if abs(x - left) > 10 or not (match := re.fullmatch(r"(\d+)\. ([A-Z].*)", line)):
            continue
        code = f"{grade}.{match[1]}"
        parts = [match[2]]
        if code == "1.5":
            # An inline example follows the complete parent on this line.
            parts[0] = parts[0].partition(" Example:")[0]
        j = i + 1
        fraction = _FRACTIONS.get(code)
        while not parts[-1].endswith((".", ".”", ".)")):
            # The printed 8.28 has no terminal punctuation.
            if code == "8.28" and parts[-1] == "applications":
                break
            if j >= len(lines):
                raise ValueError(f"Incomplete Alabama math parent {code}")
            column, text = lines[j]
            if fraction and column > 500:
                runs, rendered = fraction
                if lines[j:j + len(runs)] != runs:
                    raise ValueError(f"Check Alabama math fraction {code}")
                parts.append(rendered)
                j += len(runs)
                fraction = None
            elif 16 <= column - x <= 22 and not re.match(r"(?:[a-z]\.|Examples?:|Note:)", text):
                parts.append(text)
                j += 1
            else:
                raise ValueError(f"Unexpected Alabama math continuation {code}")
        if fraction:
            raise ValueError(f"Missing Alabama math fraction {code}")
        statement = " ".join(parts).replace("( 1/2,", "(1/2,")
        # Rejoin split words, keeping suspended hyphens such as "two- and".
        statement = re.sub(r"\b(real|two|three)- (world|dimensional)\b", r"\1-\2", statement)
        yield (grade,), code, statement


def alabama_math(body):
    import pymupdf

    with pymupdf.open(stream=body, filetype="pdf") as pdf:
        if len(pdf) != 228:
            raise ValueError("Unknown Alabama math document")
        for index, (start, end, total) in enumerate(_TABLES):
            grade = str(index or "K")
            rows = [row for number in range(start, end + 1)
                    for row in _parents(grade, _column(pdf[number - 1], grade))]
            if [code for _, code, _ in rows] != [f"{grade}.{n}" for n in range(1, total + 1)]:
                raise ValueError(f"Check Alabama math numbering for {grade}")
            yield from rows
