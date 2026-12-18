"""Original, unreviewed tasks with a closed vocabulary of student drawings.

All situations and measurements are fictional. Only numbers and the two whole
shapes below can enter the renderer. No arbitrary SVG, image paths or key layers.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Clock:
    hour: int
    minute: int


@dataclass(frozen=True)
class NumberLine:
    left: int
    right: int
    step: int
    dots: tuple[int, ...]


@dataclass(frozen=True)
class Fractions:
    shape: str
    portions: tuple[tuple[int, int], ...]


Drawing = Clock | NumberLine | Fractions


def specification(model: Drawing) -> tuple[dict, str] | None:
    """Bound the geometry. Describe the visible evidence without giving the conclusion."""
    if type(model) is Clock:
        h, m = model.hour, model.minute
        if type(h) is not int or type(m) is not int or not 1 <= h <= 12 or not 0 <= m < 60 or m % 5:
            return None
        position = f"at {h}" if not m else f"between {h} and {h % 12 + 1}"
        return ({"type": "clock", "hour": h, "minute": m},
                f"Clock face. The short hand points {position}. The long hand points at {m // 5 or 12}.")
    if type(model) is NumberLine:
        lo, hi, step, dots = model.left, model.right, model.step, model.dots
        if (type(dots) is not tuple or not 1 <= len(dots) <= 3
                or any(type(x) is not int or abs(x) > 999 for x in (lo, hi, step, *dots))
                or step <= 0 or (hi - lo) % step or not 2 <= (hi - lo) // step <= 12
                or tuple(sorted(set(dots))) != dots
                or any(not lo < x < hi or (x - lo) % step for x in dots)):
            return None
        places = " and ".join(str((x - lo) // step) for x in dots)
        marks = "A dot sits" if len(dots) == 1 else "Dots sit"
        return ({"type": "number_line", "min": lo, "max": hi, "interval": step,
                 "highlights": list(dots), "end_labels_only": True},
                f"Number line from {lo} to {hi} with {(hi - lo) // step} equal intervals. "
                f"{marks} {places} intervals to the right of {lo}.")
    if type(model) is Fractions:
        parts = model.portions
        if (model.shape not in ("bar", "circle") or type(parts) is not tuple or not 1 <= len(parts) <= 2
                or any(type(p) is not tuple or len(p) != 2 or any(type(n) is not int for n in p)
                       or not 0 < p[0] < p[1] <= 12 for p in parts)):
            return None
        shape = model.shape
        items = [{"numerator": n, "denominator": d} for n, d in parts]
        position = "top to bottom" if shape == "bar" else "left to right"
        count = f"Two equal-sized {shape}s, {position}." if len(parts) == 2 else f"One {shape}."
        start = "from the left" if shape == "bar" else "clockwise from the top"
        descriptions = [f"{d} equal parts with the first {n} shaded {start}." for n, d in parts]
        return ({"type": "fraction_" + shape, shape + "s": items}, " ".join([count, *descriptions]))
    return None


# ID -> topic, student prompt, private success criteria, drawing. No approval metadata.
DRAFTS = {
    "math.k2.hour": (
        "reading a clock on the hour",
        "This is when story time starts. Point to the short hand. Say or show the time. "
        "Where will both hands point one hour later?",
        "The start is 8 o’clock. An hour later the short hand points to 9 and the long hand is back at 12. "
        "Accept a demonstration on a movable clock.",
        Clock(8, 0)),
    "math.k2.half": (
        "half past the hour",
        "It is time to feed the class fish. One friend says it is already three o’clock. "
        "Use both hands on the clock to show what time it is.",
        "It is half past two, or 2:30. The short hand is halfway from 2 to 3. The long hand at 6 "
        "marks half of a trip around the face. Accept pointing and saying ‘half past two.’",
        Clock(2, 30)),
    "math.k2.hops": (
        "counting jumps on a number line",
        "A frog starts on the left dot. Trace one small jump for each space until you reach the right dot. "
        "How many jumps? What number did the frog land on?",
        "The frog starts at 3 and makes four jumps, landing on 4, 5, 6 and 7. "
        "A child may move a counter. Check that the starting mark was not counted as a jump.",
        NumberLine(0, 10, 1, (3, 7))),
    "arts.k2.print": (
        "mirror printing across a fold",
        "Imagine folding this paper circle along the straight edge of the wet paint. "
        "Trace the fold. Point to where the paint will print when you press the halves together.",
        "Identify the straight line through the center. The painted half prints onto the opposite half. "
        "Accept a gesture, a folded paper model or a drawing of the matching halves.",
        Fractions("circle", ((1, 2),))),
    "math.g35.elapsed": (
        "elapsed time across an hour",
        "A bus leaves at the time shown in the morning and arrives at 11:12 that morning. "
        "How many minutes did the ride take? Break the trip at the next full hour.",
        "The clock reads 10:45. From 10:45 to 11:00 is 15 minutes, then 12 more minutes to arrival. "
        "The ride took 27 minutes. Accept a labeled time line with the same two jumps.",
        Clock(10, 45)),
    "math.g35.strips": (
        "comparing fractions with unlike denominators",
        "Each strip is one metre of ribbon. Which shaded length is longer? "
        "Divide both metres into the same size pieces to find the difference.",
        "The top length is 2/3 m and the bottom length is 3/5 m. Split each third into five and each "
        "fifth into three. The lengths are 10/15 m and 9/15 m, so the top is longer by 1/15 m.",
        Fractions("bar", ((2, 3), (3, 5)))),
    "math.g35.slices": (
        "equivalent fractions in equal circles",
        "Two round loaves are the same size. A baker says the right loaf has more bread marked for toast "
        "because more slices are shaded. Decide by matching the slices across the two loaves.",
        "The same amount is shaded in both. Two eighths cover one fourth, so the six shaded eighths "
        "match the three shaded fourths. More pieces can mean smaller pieces.",
        Fractions("circle", ((3, 4), (6, 8)))),
    "math.g35.scale": (
        "finding the value of an unlabeled interval",
        "The end labels show metres along a path. Two flags stand at the dots. "
        "How far apart are they? Explain how you worked out the value of one space.",
        "There are eight spaces from 0 to 24, so one space is 3 metres. The flags are at 9 and 21 metres. "
        "The four spaces between them cover 12 metres. Check for counting nine marks as nine spaces.",
        NumberLine(0, 24, 3, (9, 21))),
    "music.g35.beats": (
        "performing equal beats and rests",
        "Read each strip from left to right. One box lasts one beat. Tap once for each shaded box "
        "and stay silent for each empty box. Perform the two strips in order at one steady speed. "
        "Which has the longer silence?",
        "Tap, tap, rest, rest. Then tap, tap, tap, rest. The first strip has one extra silent beat. "
        "Accept moving a marker along each strip while showing a tap or a rest without sound.",
        Fractions("bar", ((2, 4), (3, 4)))),
    "math.g68.signed": (
        "distance between signed numbers",
        "Two sensors sit at the dots on a straight track marked in metres. Zero is the reference point. "
        "Compare the distance between the sensors with the distance each is from zero.",
        "Each interval is 2 m. The sensors are at −6 m and 4 m. Their distances from zero are 6 m "
        "and 4 m. They lie on opposite sides, so the separation is 6 + 4 = 10 m.",
        NumberLine(-10, 10, 2, (-6, 4))),
    "math.g68.tank": (
        "recovering a whole from a fractional remainder",
        "The shaded part shows the water left in a tank. The empty part holds 16 litres. "
        "How much water is in the tank now? Explain how you know the full capacity.",
        "The two unshaded fifths together hold 16 L, so one fifth holds 8 L. The three shaded fifths "
        "hold 24 L. Capacity is 40 L. Check that 24 L and 16 L add to the full amount.",
        Fractions("bar", ((3, 5),))),
    "science.g68.warming": (
        "interpreting a temperature change",
        "The dots show two fictional temperature readings in °C. The colder reading came first. "
        "The second came four hours later. Find the average change per hour. "
        "Can these readings establish that the temperature rose every hour?",
        "Each interval is 2 °C. The change from −2 °C to 6 °C is 8 °C in four hours, or 2 °C per hour "
        "on average. A drop and a later rise could give the same endpoints. Intermediate readings are missing.",
        NumberLine(-8, 12, 2, (-2, 6))),
    "computing.g68.storage": (
        "estimating digital storage",
        "A fictional 80 MB drive has the shaded blocks in use. Each block holds the same amount. "
        "A recording takes 12 MB. How many complete recordings fit in the free space if files can share "
        "blocks and no extra storage is needed?",
        "Each of eight blocks holds 10 MB. Five free blocks provide 50 MB. Four recordings use 48 MB, "
        "leaving 2 MB. A fifth would require 60 MB. Count complete files only.",
        Fractions("bar", ((3, 8),))),
    "math.g912.boundaries": (
        "absolute value inequalities from interval boundaries",
        "Find a single absolute value inequality describing all real numbers strictly outside the two marked "
        "boundaries. Explain the role of the midpoint and check one boundary value.",
        "The boundaries are −4 and 8. The midpoint is 2 and the distance to either boundary is 6. "
        "The solution is |x − 2| > 6. Substituting −4 gives 6 > 6, which is false as required.",
        NumberLine(-8, 12, 2, (-4, 8))),
    "math.g912.roots": (
        "quadratic functions from two roots",
        "The dots are the only zeros of a quadratic function f. Given f(0) = 12, determine the function "
        "in factored form. Does the vertex represent a maximum or minimum? Find its coordinates.",
        "The roots are −3 and 2, so f(x) = a(x + 3)(x − 2). At zero, −6a = 12, giving a = −2. "
        "The graph opens downward. The maximum is at the midpoint x = −0.5, with f(−0.5) = 12.5.",
        NumberLine(-5, 5, 1, (-3, 2))),
    "business.g912.margin": (
        "percentage points and operating margin",
        "A fictional shop’s operating margin moved from the lower dot to the higher one. The scale is in percent. "
        "Sales fell from $100,000 to $50,000. Margin equals operating profit divided by sales. "
        "Did operating profit grow? Report the margin change in percentage points.",
        "The margin rose from 3% to 7%, an increase of four percentage points. Operating profit rose "
        "from $3,000 to $3,500, a gain of $500. Comparing margins alone would miss the change in sales.",
        NumberLine(0, 12, 1, (3, 7))),
}
