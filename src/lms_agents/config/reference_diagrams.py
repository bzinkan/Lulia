"""Original, unreviewed tasks with a closed vocabulary of student drawings.

All situations and measurements are fictional. Only the checked shapes, words
and positions below can enter the renderer. No arbitrary SVG, paths or key layers.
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


@dataclass(frozen=True)
class Word:
    text: str


@dataclass(frozen=True)
class DotArray:
    rows: int
    columns: int


@dataclass(frozen=True)
class PositionGrid:
    points: tuple[tuple[int, int], ...]


Drawing = Clock | NumberLine | Fractions | Word | DotArray | PositionGrid


def specification(model: Drawing) -> tuple[dict, str] | None:
    """Bound the geometry. Describe the visible evidence without giving the conclusion."""
    if type(model) is Word:
        word = model.text
        if not isinstance(word, str) or not word.isalpha() or len(word) > 14:
            return None
        return ({"type": "word_box", "word": word}, f"Word card showing {word}.")
    if type(model) is DotArray:
        if any(type(n) is not int or not 1 <= n <= 12 for n in (model.rows, model.columns)):
            return None
        return ({"type": "array", "rows": model.rows, "cols": model.columns},
                f"Dot pattern with {model.rows} horizontal rows and {model.columns} vertical columns.")
    if type(model) is PositionGrid:
        points = model.points
        if (type(points) is not tuple or not 1 <= len(points) <= 4
                or any(type(p) is not tuple or len(p) != 2 or any(type(x) is not int or not 1 <= x <= 7 for x in p)
                       for p in points) or len(set(points)) != len(points)):
            return None
        labels = [dict(label=letter, x=x, y=y) for letter, (x, y) in zip("ABCD", points)]
        locations = ", ".join(f"{p['label']} at ({p['x']}, {p['y']})" for p in labels)
        return ({"type": "coordinate_grid", "points": labels, "x_min": 0, "x_max": 8, "y_min": 0, "y_max": 8,
                 "size": "large", "show_axis_labels": True, "tick_size": "large"},
                "Square grid from 0 to 8 on each axis. Read right, then up. " + locations + ".")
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
    # Literacy. The word on each card is visible to students. The analysis is private.
    "ela.k2.blend": (
        "blending short a",
        "Point to each letter. Say its sound. Slide your finger under the word and blend the sounds. "
        "Change the first sound to /t/. Say the new word.",
        "Accept /m/ /ă/ /p/ blended as map, then tap. The vowel and last sound stay the same.",
        Word("map")),
    "ela.g35.prefix": (
        "prefixes and base words",
        "A stagehand must do the packing again. Use the card to explain how you know. "
        "Add the same beginning to a different action word and use it in a sentence.",
        "Re- means again in repack. Accept a parallel use such as ‘I reread the last line.’",
        Word("repack")),
    "ela.g68.transition": (
        "concessive transitions",
        "The forecast called for rain. The team carried the picnic tables outside. Join the claims "
        "using the word on the card. Explain what the reader might have expected instead.",
        "‘The forecast called for rain. Nevertheless, the team carried the picnic tables outside.’ "
        "Accept equivalent punctuation. Rain might lead the team to keep the tables indoors.",
        Word("nevertheless")),
    "ela.g912.hedging": (
        "qualifying a claim",
        "A report on a single school says, ‘Later starts improve attendance.’ Insert the card word "
        "and revise the claim to fit the evidence. What uncertainty does the change signal?",
        "For example, ‘Later starts may improve attendance at this school.’ The modal lowers certainty. "
        "Evidence from one school alone cannot establish a general causal relationship.",
        Word("may")),
    "science.k2.noticing": (
        "observing a seed tray",
        "Point to a row of seeds in this tray. Show where you would look tomorrow to see if a seed has changed. "
        "Draw something you could see with your eyes.",
        "The child identifies the same spot on both days and depicts a visible feature or change, "
        "such as a tiny root. Accept pointing and oral descriptions. A seed may look unchanged.",
        DotArray(3, 4)),
    "science.g35.measure": (
        "measuring plant growth",
        "The dots mark the height of one plant on Monday and the following Monday, in centimeters. "
        "The plant got taller. How much did it grow? Explain why measuring from the same soil mark matters.",
        "The scale increases by 2 cm. The heights are 6 cm and 14 cm, a change of 8 cm. "
        "Changing the starting mark could make a height difference appear larger or smaller.",
        NumberLine(0, 20, 2, (6, 14))),
    "science.g912.sampling": (
        "sampling bias in a habitat survey",
        "The bottom edge of this meadow borders a stream. A through D are quadrats used to estimate "
        "species richness throughout the meadow. Identify a possible source of bias and design a better survey.",
        "All quadrats are within two grid units of the stream. Distance from water may affect which species occur. "
        "Randomly locate equal-area quadrats at several distances, with equal search effort and replication.",
        PositionGrid(((1, 1), (3, 2), (5, 1), (7, 2)))),
    "social.k2.turns": (
        "taking turns in a community",
        "Our meeting starts when the short hand points to 9 and the long hand points to 12. "
        "Is it time? Two children want to speak first. Show a fair way for both to be heard.",
        "Both clock hands match, so the meeting can start. Accept a reasonable turn-taking plan "
        "such as using a speaking token and waiting until the first child finishes.",
        Clock(9, 0)),
    "social.g35.chronology": (
        "chronology and elapsed years",
        "On this fictional town timeline the first mark with a dot is the opening of the library. "
        "The second is the opening of the museum. The endpoints are years. When did each open? "
        "Could this timeline alone show that one opening caused the other?",
        "The events occur in years 190 and 220 with ten years per interval. Thirty years separate the events. "
        "Order alone does not prove a cause. Accept a request for records linking the decisions.",
        NumberLine(160, 260, 10, (190, 220))),
    "social.g68.public": (
        "access to public services",
        "Two towns are at A and B. Possible library sites are C and D. Travel follows the grid lines. "
        "Which site gives the towns equal walking distances? Name one other consideration for a public hearing.",
        "C is four blocks from A and B. D is one block from A and seven from B. "
        "Consider population, accessible crossings or actual travel routes before recommending a site.",
        PositionGrid(((1, 2), (7, 4), (4, 3), (2, 2)))),
    "social.g912.poll": (
        "representation in a public consultation",
        "Equal-length bars show the share of town residents who rent and the share of hearing attendees "
        "who rent, in that order. Make one defensible claim about representation and challenge one possible inference.",
        "Renters are half the residents and a quarter of those attending. They are underrepresented by "
        "25 percentage points. Attendance shares alone reveal neither renters’ opinions nor the cause of the gap.",
        Fractions("bar", ((1, 2), (1, 4)))),
    "computing.k2.grid": (
        "sequencing a grid walk",
        "A robot starts on the top left dot. Say ‘right’ twice and ‘down’ once. Point to the last dot it visits. "
        "Can you give different directions to the same dot?",
        "The robot reaches the bottom right dot. Down, right, right is another valid sequence. "
        "One move goes to the next dot in the direction named.",
        DotArray(2, 3)),
    "computing.g35.loop": (
        "nested loops for patterns",
        "One stamp makes a dot and moves the pen one space right. A new-row command moves down and resets "
        "the pen to the left. Describe a loop that draws the picture. What does one pass through the outer loop do?",
        "Repeat three times. Stamp five times, then start a new row. Each outer pass prints a complete row. "
        "No extra stamp is made by moving the pen.",
        DotArray(3, 5)),
    "computing.g912.path": (
        "greedy search counterexample",
        "A robot starts at A. It visits B and C in either order, then must finish at D. It can move only along "
        "grid lines. Test the rule ‘visit the nearer unvisited stop first’ by tracing both orders and totaling their costs.",
        "A–B–C–D costs 1 + 5 + 6 = 12 steps. A–C–B–D costs 4 + 5 + 1 = 10. "
        "The nearest first stop does not guarantee the shortest complete route.",
        PositionGrid(((2, 2), (3, 2), (2, 6), (4, 2)))),
    "languages.k2.greeting": (
        "greeting a classmate in Spanish",
        "Say the word to greet a partner. Your partner greets you back. Try it again using a wave or a name.",
        "Accept ‘Hola’ and a response such as ‘Hola, Ana.’ Accept a spoken or communication-device greeting.",
        Word("Hola")),
    "languages.g35.location": (
        "describing location in Spanish",
        "A is la escuela. B is el parque. C is la biblioteca. Describe where the park is compared with the school "
        "and where the library is compared with the park. Use Spanish.",
        "For example, ‘El parque está a la derecha de la escuela. La biblioteca está encima del parque en el mapa.’ "
        "Accept other accurate, understandable descriptions of the positions.",
        PositionGrid(((1, 3), (5, 3), (5, 6)))),
    "languages.g68.plans": (
        "making plans in Spanish",
        "The clock shows the afternoon start of a club meeting. Invite a friend in Spanish. Your partner cannot come. "
        "Have the partner suggest a later time, then confirm the plan.",
        "Example exchange in Spanish. ‘¿Nos vemos a las cuatro y cuarto?’ ‘No puedo. ¿A las cinco?’ "
        "‘Sí, a las cinco.’ Accept equivalent invitations, declines and confirmations.",
        Clock(4, 15)),
    "languages.g912.register": (
        "formal and familiar address in Spanish",
        "The card shows a request addressed to one friend. Ask a visiting judge for the same action, using usted. "
        "Extend both requests with the same object. Explain the change in verb form.",
        "Accept ‘Revisa el horario, por favor’ and ‘Revise el horario, por favor.’ "
        "The affirmative tú command changes to the usted form. Preserve the action and object.",
        Word("Revisa")),
    "music.k2.pulse": (
        "keeping a steady beat",
        "Each dot is one beat. Read the top row from left to right and then the bottom row. "
        "Tap the first row and pat the second. Show the same steady beat another way.",
        "Listen for two groups of four beats with even spacing and no pause between the rows. "
        "Accept a change in sound, gesture or instrument that keeps the pulse.",
        DotArray(2, 4)),
    "music.g68.syncopation": (
        "offbeat accents in four four time",
        "Each row is one bar of 4/4. Dots are eighth-note pulses. Say ‘one and two and three and four and’. "
        "In the first bar accent the counts. In the second accent the ‘ands’. Keep the tempo. What changed?",
        "The strong attacks move from positions 1, 3, 5 and 7 to positions 2, 4, 6 and 8. "
        "The second bar accents the offbeats. The speed and the number of pulses stay constant.",
        DotArray(2, 8)),
    "music.g912.phrase": (
        "phrase lengths and cadences",
        "A dot marks the end of each phrase on a timeline measured in bars from the opening. The last phrase "
        "continues from the second dot to the end. Compare the lengths. Propose a cadence plan that postpones closure.",
        "The phrases occupy 4, 4 and 8 bars. In a tonal setting, a half cadence can leave the first or second "
        "phrase open and an authentic cadence can close the last. Accept a justified alternative.",
        NumberLine(0, 16, 2, (4, 8))),
    "arts.g35.design": (
        "repetition and contrast",
        "Turn each dot into a shape. Repeat a two-shape pattern across the top row. Change the order on the "
        "middle row. Make the bottom row echo the top. Point to the contrast you created.",
        "Look for an intentional two-shape repeat, a visible change of order and a final return. "
        "Accept tactile shapes or cut paper with the same arrangement.",
        DotArray(3, 6)),
    "arts.g68.balance": (
        "asymmetrical balance",
        "The grid is a square poster. Plan a large dark shape at A and two smaller shapes at B and C. "
        "How could you adjust visual weight without moving the centers? Sketch two possibilities.",
        "Look for two trials that vary size, value, texture or detail. Require an explanation of which version "
        "balances the single shape on the left against the pair on the right.",
        PositionGrid(((2, 4), (6, 6), (6, 2)))),
    "arts.g912.space": (
        "composing with negative space",
        "The bars show the fraction occupied by printed marks in two same-size posters. "
        "Design a thumbnail reflecting each proportion. How might placement change where the viewer looks first?",
        "The posters leave about three quarters and two fifths unprinted, respectively. "
        "Assess the use of negative space and the explanation of focal hierarchy. Density alone cannot predict gaze.",
        Fractions("bar", ((1, 4), (3, 5)))),
    "drama.k2.pause": (
        "a freeze cue",
        "When the teacher shows this card, hold a pose like a surprised character. When the card goes away, "
        "show what happens next. Try the scene with your face, hands or a puppet.",
        "The performer responds to the stop cue, holds a readable expression and continues the scene on release. "
        "Accept any expressive movement range.",
        Word("Freeze")),
    "drama.g35.focus": (
        "sharing stage focus",
        "Each dot is a performer facing the audience at the bottom of the page. Draw a circle around one speaker. "
        "Show how the others can help the audience find the speaker without anyone leaving a spot.",
        "Accept turning heads, changing focus or holding still while the speaker gestures. "
        "Check that the proposed action directs attention to the selected spot.",
        DotArray(2, 5)),
    "drama.g68.cross": (
        "blocking a stage cross",
        "The audience is along the bottom edge. The narrator stands at C. A performer moves from A to B. "
        "Propose a route that keeps the performer upstage of the narrator. Mark a cue that motivates the crossing.",
        "A and B are both farther from the audience than C. A direct cross along y = 5 works. "
        "Accept a different path that remains above y = 3 and a meaningful spoken or physical cue.",
        PositionGrid(((1, 5), (7, 5), (4, 3)))),
    "drama.g912.tempo": (
        "timing a silent beat",
        "This timeline tracks a 30-second scene. The dots mark the end of a question and the start of the reply. "
        "Stage the gap as hesitation. Then keep the timing and change the subtext to defiance. What changes on stage?",
        "The gap lasts six seconds, from 12 to 18. Look for contrasting choices of gaze, breath or posture "
        "that suggest two distinct intentions without adding dialogue.",
        NumberLine(0, 30, 3, (12, 18))),
    "pe.k2.direction": (
        "following a movement cue",
        "Start at the left dot. Show a slow move to the next dot, then a quick move to the last dot. "
        "You can use a finger, a marker or a movement you choose. Show where you stopped.",
        "The sequence goes left to right with a clear change in speed and a controlled stop at the last dot.",
        DotArray(1, 3)),
    "pe.g35.sequence": (
        "creating a movement sequence",
        "Each row has four counts. Choose one motion for the first row, a different one for the second, "
        "then repeat both rows in the same order. Point or tap to keep time with a partner.",
        "Look for four groups of four counts in an A-B-A-B pattern. Accept seated and standing movements, "
        "partner cues or assistive switches.",
        DotArray(4, 4)),
    "pe.g68.passing": (
        "finding an open passing lane",
        "A has the ball. B and C are teammates. D is a stationary defender. Which straight passing lane avoids D? "
        "Draw the pass and mark a new position for the other teammate to create another lane.",
        "D is between A and B. The lane from A to C is clear. Moving B up one grid square is one way "
        "to take D off the second segment in this simplified model.",
        PositionGrid(((1, 2), (7, 2), (3, 6), (4, 2)))),
    "pe.g912.feedback": (
        "analyzing practice consistency",
        "The two bars show the share of attempts that hit a target during two drills. Each drill has 12 attempts. "
        "Compare results and propose one way to test whether a change in technique helped.",
        "Results are 6 of 12 and 9 of 12. The difference alone does not isolate technique. "
        "Compare repeated sets at equal distance using the same target and alternate which technique goes first.",
        Fractions("bar", ((1, 2), (3, 4)))),
    "health.k2.sharing": (
        "asking for a turn",
        "One dot stands for each person waiting for a turn. A child arrives after everyone else. "
        "Point to a fair spot for the child at the end of the line. Say what the child could ask.",
        "Accept placing the newcomer after the last dot, leaving room for others, and asking a clear question "
        "such as ‘May I have the next turn after you?’",
        DotArray(1, 5)),
    "health.g35.check": (
        "checking a claim",
        "A poster says a product will work for everyone. The card shows the only word printed in large type. "
        "What does the word make you expect? Name two questions the poster leaves unanswered.",
        "‘Guaranteed’ promises certainty. Ask what the product is meant to do and what evidence supports the claim. "
        "Accept questions about the author or what was actually tested.",
        Word("Guaranteed")),
    "health.g68.influence": (
        "recognizing persuasive messages",
        "An advertisement promises that a snack makes everyone feel like the word on the card. "
        "Write a question about the evidence and a neutral description of what you actually know from the ad.",
        "A student might ask how energy was measured and in whom. The ad makes a claim about a snack. "
        "The claim by itself is not evidence for the effect or its frequency.",
        Word("energized")),
    "health.g912.survey": (
        "response bias in a school survey",
        "In a fictional survey about quiet study spaces, the top bar shows the fraction of invited students who replied. "
        "The bottom bar shows the fraction of respondents in favor. What fraction of invited students definitely said yes? "
        "Could the principal claim majority support among everyone invited?",
        "Three fifths of one half is three tenths. Only 30 percent of those invited are known to favor the proposal. "
        "Nonrespondents’ views are unknown. Accept bounds of 30 to 80 percent support among all invitees.",
        Fractions("bar", ((1, 2), (3, 5)))),
    "business.k2.choice": (
        "choosing how to spend tokens",
        "Each dot is a play token. A notebook costs three tokens. A pencil costs two. "
        "Can you buy both? Cover the dots to show one choice. What would you give up?",
        "Four tokens cannot pay for both items. Model spending three and giving up the pencil, "
        "or spending two and giving up the notebook. Accept saving the tokens with a clear tradeoff.",
        DotArray(1, 4)),
    "business.g35.delivery": (
        "planning a delivery",
        "The clock shows the morning pickup time for a school store. Packing takes 20 minutes and labeling takes 10. "
        "One person does both before pickup. What is the latest start time? Show the jobs in order.",
        "Pickup is 11:15 a.m. Start packing by 10:45, finish at 11:05 and label until 11:15. "
        "Accept an equivalent timeline with the same durations and no overlap.",
        Clock(11, 15)),
    "business.g68.inventory": (
        "inventory and reorder points",
        "A store started with 40 identical folders. The shaded part of the bar shows the fraction left. "
        "The store orders more at 16 or fewer folders. Should the team order today? How many would restore the original stock?",
        "Three tenths of 40 is 12. That is below 16, so order today. Replacing 28 brings inventory back to 40 "
        "if there are no other sales or deliveries.",
        Fractions("bar", ((3, 10),))),
}
