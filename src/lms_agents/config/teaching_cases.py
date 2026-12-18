"""Original candidate classroom tasks. The teaching_examples module enforces review before use.

Each case supplies compatible formats, topical phrases, a complete activity, success criteria,
a plausible weak response and a diagnosis with a next teaching move. Fictional data and
reconstructed sources are identified in the activity itself.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    formats: tuple[str, ...]
    topics: tuple[str, ...]
    task: str
    criteria: str
    weak_response: str
    assessment: str


CASES = {
    ("math", "k2"): Case(
        ("teacher_guide", "worksheet", "student_slides"), ("compose 7", "make seven", "make 7", "number bonds", "adding to 7"),
        "Put three buttons in a red circle and four in a blue circle. How many buttons are there? Move one blue button to red. Count again.",
        "Seven both times. Accept pointing, counting on, or showing 3 + 4 and 4 + 3 with fingers.",
        "There are eight now because red got one more.",
        "The child attended to a single group. Slide one button slowly between circles and ask which group has one fewer. Touch each button once to verify the total."),
    ("math", "g35"): Case(
        ("worksheet", "student_slides", "exit_ticket"), ("equivalent fractions", "fraction equivalence", "sixths", "one half", "halves"),
        "Draw two identical bars with their left edges lined up. Split one into six equal parts and shade the first three from the left. Shade the left half of the other. How can the bars show whether the fractions agree?",
        "Both shaded ends line up. Three sixths and one half cover the same amount of an equal whole. Accept matching folded strips.",
        "Three sixths is larger because three pieces are shaded instead of one.",
        "Counting pieces ignores their size. Group the six small sections into two sets of three and mark the halfway point on both bars."),
    ("math", "g68"): Case(
        ("worksheet", "quiz_test", "student_slides", "exit_ticket"), ("unit rate", "unit rates", "unit price", "per pencil", "better buy"),
        "The school store offers six pencils for $3 and ten for $4. Which pack costs less per pencil? Explain why someone with only $3 might choose differently.",
        "$3 ÷ 6 = $0.50 and $4 ÷ 10 = $0.40 per pencil. The larger pack has the lower rate, but only the smaller pack is affordable with $3.",
        "The six-pack wins because $3 is less than $4.",
        "This answers the affordability question only. Add columns for dollars, pencils and dollars per pencil. Have the learner label the divisor before comparing rates."),
    ("math", "g912"): Case(
        ("worksheet", "quiz_test", "teacher_guide"), ("removable discontinuity", "rational functions", "hole in the graph", "rational function"),
        "Sketch f(x) = (x² − 4)/(x − 2). Compare its domain with that of g(x) = x + 2. What single change to f would make their graphs coincide?",
        "Factor the numerator and cancel only for x ≠ 2. The domain of f is all real numbers except 2. The domain of g is all real numbers. For f, sketch the line with an open circle at (2, 4). Defining f(2) = 4 fills the hole.",
        "The graphs are identical because the factor cancels.",
        "Cancellation preserves values only where division was defined. Substitute 2 into the original denominator, then compare the value of g there with the missing point."),

    ("ela", "k2"): Case(
        ("teacher_guide", "lesson_plan"), ("initial sounds", "beginning sounds", "onset", "phonemic awareness"),
        "Read bat, ball, moon aloud without showing print. Say the two that start with the same sound. Try again with map, bat, moon.",
        "Bat and ball share /b/. Map and moon share /m/. A student may point to two objects after hearing the words.",
        "Bat goes with map because I hear the middle sound.",
        "The child can compare vowels but selected a different sound position. Repeat each onset briefly, pause, then say the rest. Retest with a different word order."),
    ("ela", "g35"): Case(
        ("worksheet", "student_slides", "exit_ticket"), ("precise verbs", "strong verbs", "word choice", "verb choice"),
        "Read two versions. The keeper walked toward the gate. The keeper sprinted toward the gate. Which better fits an urgent alarm? Name the clue in the verb.",
        "Sprinted suggests fast movement and makes urgency more plausible. Accept a reasoned alternative if the student describes how a calm response would fit.",
        "Sprinted proves the keeper was scared.",
        "Speed is supported. Fear is an inference about a motive. Ask the student to underline the changed verb and distinguish what it describes from what it suggests."),
    ("ela", "g68"): Case(
        ("worksheet", "quiz_test", "student_slides"), ("narrator perspective", "point of view", "two narrators", "narrative perspective"),
        "A rider writes, ‘At last the bus came, crawling up the hill.’ The driver writes, ‘I eased up the hill to stay on the icy road.’ Why might their views of the ride differ?",
        "Both describe slow travel. ‘At last’ or ‘crawling’ suggests impatience, while ‘eased’ and the icy road support a focus on caution. Cite both voices.",
        "Both narrators say the driver was careless.",
        "The response invents agreement. Sort phrases into observable actions and judgments. Revisit the driver's stated reason before drawing a conclusion."),
    ("ela", "g912"): Case(
        ("worksheet", "teacher_guide", "quiz_test"), ("concession", "counterargument", "counterclaim", "rhetorical strategy"),
        "An original editorial says, ‘A longer lunch would cut the rush. It would also shorten our only shared study period. We should open a second serving line first.’ Identify the concession and evaluate the reply.",
        "The writer grants a benefit of more time, then protects study time by proposing another line. Strong answers ask for wait-time or staffing evidence before accepting the alternative.",
        "The editorial supports a longer lunch because the first sentence praises it.",
        "A quotation is accurate but selective. Ask the student to identify the final recommendation, then explain how the first two sentences frame that decision."),

    ("science", "k2"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("seed to sprout", "germination", "plant growth", "seedling"),
        "Draw two observations of the same bean. On day one it has an unbroken coat. On day four a little root sticks out. Point to the new part and draw the later view.",
        "The later view shows the root emerging. Accept an oral comparison or pointing to where the coat opened.",
        "I can see that the bean got more sunlight.",
        "The pictures show a root but give no information about light. Ask what another observer could point to, then invite a separate prediction about the next picture."),
    ("science", "g35"): Case(
        ("worksheet", "student_slides", "teacher_guide"), ("temperature patterns", "day and night", "temperature data", "weather data"),
        "A fictional weather log records noon and midnight temperatures in °C. Monday 18 and 11, Tuesday 16 and 12, Wednesday 20 and 13. Plot each pair on one 0–20 scale. Which day had the smallest difference?",
        "The differences are 7, 4 and 7 °C. Tuesday has the smallest gap. All three noon readings are warmer than the paired midnight readings.",
        "Wednesday had the greatest change because 20 was the highest reading.",
        "Wednesday ties Monday for the greatest change at 7 °C. The question asks for the smallest gap. The highest reading alone cannot tell us the gap. Count intervals between each pair of marks and compare all three counts."),
    ("science", "g68"): Case(
        ("worksheet", "quiz_test", "teacher_guide"), ("cooling curves", "thermal insulation", "heat transfer", "cooling rate"),
        "Model data for two equal cups in the same room show temperatures at 0, 5 and 10 minutes. Wrapped cup 60, 54, 50 °C. Bare cup 60, 49, 42 °C. Compare the average cooling rates over ten minutes.",
        "The wrapped cup cooled by 10 °C, or 1 °C per minute. The bare cup lost 18 °C, or 1.8 °C per minute. Accept signed rates of −1 and −1.8 °C per minute respectively. The observations support slower cooling with the wrap under these conditions.",
        "The wrap made heat because its last temperature was higher.",
        "A higher final temperature can coexist with net cooling. Compare each cup to its own start. Ask what additional trials or measurements could strengthen the conclusion."),
    ("science", "g912"): Case(
        ("worksheet", "quiz_test", "student_slides"), ("natural selection", "population frequency", "heritable variation", "evolution"),
        "In a fictional beetle population, a heritable dark shell occurs in 20 of 100 adults in one generation and 46 of 100 five generations later. One beetle also moves into shade at noon. Which observation concerns population change?",
        "The dark-shell frequency changed from 20% to 46%, a 26 percentage point increase. Shade seeking describes one individual's behavior. These counts alone cannot separate selection from other causes.",
        "The beetle went into the shade and evolved a darker shell.",
        "This conflates behavior within a lifetime with a heritable difference across generations. Mark the unit of observation for each record and request evidence about relative reproductive success."),

    ("social", "k2"): Case(
        ("worksheet", "teacher_guide", "student_slides"), ("cardinal directions", "map skills", "classroom map", "east and west"),
        "Draw a grid map with north at the top. Use three side-by-side squares in a row. Put a rug, a door and a shelf in the squares from left to right. Start at the door. What is one square east? Show how to return.",
        "The shelf is east of the door. Move one square west to return. Accept pointing or moving a token.",
        "The rug is east because it is on my right when I turn around.",
        "The answer uses the student's orientation. Point to the fixed north arrow, label east in relation to it and repeat after moving to a different side of the desk."),
    ("social", "g35"): Case(
        ("teacher_guide", "worksheet", "student_slides"), ("change over time", "then and now", "historical photographs", "continuity and change"),
        "Compare two fictional archive captions for the same corner. In 1970 the town photographer recorded a stone clock tower and a dirt street. In 2020 the school club photographed the stone tower and a paved street. What stayed and what changed?",
        "Both descriptions include the stone tower. The street surface changed. The dates bound the period but do not tell when paving occurred.",
        "The town paved the street in 2020 because the picture is dated 2020.",
        "An image date establishes when a feature was observed. Ask the student to give the possible date interval and identify a maintenance record that could narrow it."),
    ("social", "g68"): Case(
        ("worksheet", "teacher_guide", "quiz_test"), ("stakeholder perspectives", "local government", "civic decision", "public hearing"),
        "At a fictional 2024 hearing, a shop owner says, ‘Closing Oak Street on Saturdays blocks deliveries.’ A resident says, ‘The closure gives us room for a market.’ Give each speaker's interest and one question for the council.",
        "The owner prioritizes access and the resident values market space. An apt question asks about delivery hours, alternative routes or attendance during a trial.",
        "Everyone wants the street closed except the shop owner.",
        "Two voices provide perspectives without establishing prevalence. Ask whose views are missing and propose a way to collect responses across the neighborhood."),
    ("social", "g912"): Case(
        ("worksheet", "quiz_test", "teacher_guide"), ("migration data", "census data", "source corroboration", "population change"),
        "A fictional town census reports 8,000 people in 2000 and 8,600 in 2010. A 2011 editorial attributes all growth to arrivals for factory work. What does the table establish? Propose a test of the editorial's explanation.",
        "Population rose 600, or 7.5%. Totals alone cannot isolate migration or its motive. Compare records of births, deaths, departures, arrivals and reasons for moving with the factory's hiring timeline.",
        "The census proves that 600 workers moved in.",
        "The response turns net change into a count of arrivals and assumes their occupation. Construct a second scenario with births and departures that produces the same total."),

    ("computing", "k2"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("grid commands", "following commands", "sequencing commands", "coding directions"),
        "Put a paper arrow in the center of a five-by-five grid facing up. Turn right, move forward one square, move forward one square. Start over and swap the first two commands. Mark the two finishing squares.",
        "The first path ends two squares right of center. The second ends one square up and one right. The turn changes direction in place.",
        "Both paths finish two squares right because both have two steps.",
        "The student counted moves but overlooked the direction of the first step. Pause after each command and rotate the arrow without sliding it."),
    ("computing", "g35"): Case(
        ("worksheet", "teacher_guide", "student_slides"), ("repeat loop", "repeated doubling", "loop tracing", "repeat block"),
        "A number card starts at 1. A robot repeats ‘replace the number with twice its value’ three times. Fill a row for the start and a row after each repeat. What if it repeats zero times?",
        "The four rows read 1, 2, 4, 8. Zero repeats leaves 1. Accept a diagram showing each update.",
        "The rows are 1, 2, 4, so the final value is 4.",
        "The start was counted as a repeat. Label it step zero and draw one connecting arrow for each time the instruction runs."),
    ("computing", "g68"): Case(
        ("worksheet", "quiz_test", "student_slides"), ("running sum", "accumulator", "trace table", "running total"),
        "Set total to 0. Visit [3, 0, 2] in order, adding each value to total. Record the item and the new total on every visit. Does the middle visit run?",
        "Rows are (3, 3), (0, 3), (2, 5). Adding zero preserves the value, but the visit still happens. A trace must include all three visits.",
        "The total is 5, and the loop ran twice because zero does nothing.",
        "The numerical result is correct but the trace is incomplete. Add a visit counter beside total and compare which variable changes during the second visit."),
    ("computing", "g912"): Case(
        ("worksheet", "teacher_guide", "quiz_test"), ("off by one", "loop boundary", "range stop", "list indexing"),
        "A Python function sums a list using total = 0 and then for i in range(len(xs) - 1) with total += xs[i] in its body. It returns total. Find a minimal failing input and repair the loop.",
        "For [5] the range is empty and the function returns 0 instead of 5. Use range(len(xs)) or iterate over values. Check [], [5] and [2, -3], expecting 0, 5 and -1.",
        "Change the stop to len(xs) + 1 to include the last item.",
        "The stop is exclusive. The proposed repair visits index len(xs), which does not exist. Trace the index sequence on a singleton and check the empty case again."),

    ("languages", "k2"): Case(
        ("teacher_guide", "lesson_plan"), ("spanish greetings", "greetings", "classroom objects", "saludos"),
        "In Spanish, greet a partner. Point to a classroom object and name it. Your partner points to the object they heard and returns the greeting. Switch roles.",
        "‘Hola. Un libro.’ with a gesture toward a book is sufficient. Accept ‘Buenos días’ and an accurate object word. Pointing can demonstrate listening.",
        "A student says ‘Hola, libro’ while pointing to a pencil.",
        "Credit the greeting. Check comprehension by placing a book and pencil side by side and asking the student to point to el libro before trying the exchange again."),
    ("languages", "g35"): Case(
        ("teacher_guide", "student_slides", "lesson_plan"), ("ordering food", "spanish menu", "pedir comida", "menu requests"),
        "Draw a menu with an apple labeled manzana and a pear labeled pera. In Spanish ask for an apple. The server says ‘No hay manzanas.’ Choose a different item politely.",
        "An exchange such as ‘Una manzana, por favor.’ followed by ‘Entonces, una pera, por favor.’ responds to the change. Accept other natural requests.",
        "The customer repeats ‘Una manzana, por favor’ after hearing the apple is unavailable.",
        "The form is courteous but the response overlooks the message. Cover the unavailable picture, repeat ‘No hay’ and have the learner point to the remaining choice before speaking."),
    ("languages", "g68"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("making plans", "confirm a time", "meeting time", "la hora"),
        "Arrange a study meeting in Spanish for Tuesday at four. Your partner says ‘A las cuatro no puedo. ¿A las cinco?’ Confirm the final day and time aloud.",
        "‘Sí, el martes a las cinco’ communicates both details. Accept a complete sentence or another natural confirmation with the same information.",
        "‘Sí, el martes a las cuatro.’",
        "The response preserves the day and the original hour. Have partners cross out only the changed detail on a schedule and confirm the revised appointment again."),
    ("languages", "g912"): Case(
        ("worksheet", "teacher_guide", "student_slides"), ("formal register", "tú and usted", "formal and informal", "register in spanish"),
        "In a Spanish-speaking setting where the host expects usted and a friend uses tú, write each person a request to move a visit to Friday. Explain how the verb signals the relationship.",
        "‘¿Podría cambiar la visita al viernes?’ and ‘¿Podrías cambiar la visita al viernes?’ distinguish the addressees. Accept other consistent, idiomatic phrasing and an explanation of context.",
        "The student writes ‘¿Podrías…?’ twice and says adding por favor makes the first form usted.",
        "A polite phrase does not change grammatical person. Compare podría and podrías in otherwise matched requests and check that the learner respects the stated regional context."),

    ("music", "k2"): Case(
        ("teacher_guide", "lesson_plan"), ("steady beat", "silent beats", "clap pattern", "keeping a pulse"),
        "Count four even beats aloud. Clap on one and two, then trace two silent beats in the air. Have students echo the pattern twice, beginning again on the next one.",
        "Each echo lasts four beats, including beats three and four without sound. A finger tap or visible gesture can replace a clap.",
        "The student claps twice and starts the second pair immediately.",
        "Both sounds were copied, but the silent beats disappeared. Point to four equally spaced boxes and keep moving through the two empty boxes before repeating."),
    ("music", "g35"): Case(
        ("worksheet", "teacher_guide", "student_slides"), ("quarter notes", "half note", "four beats", "rhythm notation"),
        "In 4/4, show a measure containing two quarter notes followed by one half note. Mark the beats where a new note starts. Move the half note to the beginning and repeat.",
        "The first onsets are beats 1, 2 and 3 with the final sound held through 4. The second starts on 1, 3 and 4 with beat 2 held.",
        "There are three notes, so this measure has three beats.",
        "The student equates attacks with duration. Span two beat cells with the half note, then sustain one sound while a partner counts both cells."),
    ("music", "g68"): Case(
        ("teacher_guide", "worksheet", "lesson_plan"), ("eighth notes", "beat subdivision", "rhythm subdivision", "quarter note duration"),
        "With a steady quarter-note pulse, perform a quarter note and then a pair of even eighth notes. Mark the attack points over two beat cells. What stays the same and what changes?",
        "Each group fills one beat. There is one attack on beat one and two on beat two, at the beat and halfway through. The pulse remains constant.",
        "The tempo doubles on the second beat.",
        "The number of attacks doubled within an unchanged interval. Have one partner mark the pulse while the other alternates a single tap and a pair of taps."),
    ("music", "g912"): Case(
        ("teacher_guide", "worksheet", "lesson_plan"), ("cadence", "cadences", "3/4 time", "harmonic endings"),
        "In C major and 3/4, write two two-bar chord endings. Start each on G major. Make one settle on the tonic and one delay that arrival. Label the chords and their durations.",
        "One solution holds G for three beats and C for three, then contrasts G for three and A minor for three. V–I resolves to tonic while V–vi redirects the expected resolution.",
        "The second ending is G for three beats and A minor for two, so it sounds unfinished.",
        "Changing the bar length confounds the comparison. Supply the missing beat with a sustained chord and listen again for the harmonic effect. Other justified harmonizations are acceptable."),

    ("arts", "k2"): Case(
        ("teacher_guide", "lesson_plan", "worksheet"), ("line texture", "curved lines", "jagged lines", "line quality"),
        "Draw a row of repeated curved lines. Below it make a row of short jagged lines using the same crayon. Point to the row that looks softer to you and show what made it feel that way.",
        "The two rows show a visible change of line shape. A student can trace a rounded bend or sharp corner to explain either preference.",
        "The second row gets full credit because its lines are neater.",
        "Neatness was never the target. Ask the learner to show how the line changes direction and connect that change to a texture word or gesture."),
    ("arts", "g35"): Case(
        ("worksheet", "teacher_guide", "lesson_plan"), ("value contrast", "light and dark", "focal point", "background value"),
        "Draw two same-size medium-gray circles. Leave the first background almost white and shade the second background close to the circle's gray. Which circle is easier to find? Explain.",
        "The first circle usually stands out because its edge has greater value contrast. Accept another result if the student's actual samples and explanation support it.",
        "I made the second circle larger so everyone could see it.",
        "The change is visible, but size became a second variable. Trace the same circle twice, keep the fill constant and compare only the surrounding values."),
    ("arts", "g68"): Case(
        ("teacher_guide", "worksheet", "student_slides"), ("cropping", "composition crop", "framing a composition", "focal points"),
        "Sketch a tree at the left of a park and a bicycle at the right. Use two paper windows to crop the same sketch, first emphasizing the bicycle and then the tree. Redraw one crop and explain your decision.",
        "The crops shift relative prominence through position, visible area or excluded detail. The redraw preserves a deliberate framing decision and links it to a viewer's attention.",
        "The bicycle stands out more because I colored it red only in the second version.",
        "Color can affect focus, but it prevents a fair comparison of crops. Return to one source sketch and move the frame while keeping all marks fixed."),
    ("arts", "g912"): Case(
        ("worksheet", "teacher_guide", "lesson_plan"), ("negative space", "poster readability", "visual hierarchy", "poster design"),
        "Make two thumbnails of a school concert poster with identical wording and type size. Alter the open space around the date. Ask a viewer at the same distance to identify the date in each. Revise one version.",
        "Record which date was found more readily and point to a spacing choice that could account for it. Explain the revision and acknowledge that one viewer provides limited evidence.",
        "The crowded poster is stronger because it took longer to draw.",
        "Time spent gives no evidence about legibility. Compare the viewer's responses, locate visual competition near the date and test a change in spacing while keeping the type fixed."),

    ("drama", "k2"): Case(
        ("teacher_guide", "lesson_plan"), ("mirror gestures", "freeze signal", "mirroring", "movement cues"),
        "Partners face each other, seated or standing. One slowly opens a hand and the other mirrors it. When the teacher shows a stop card, both freeze. Switch leaders.",
        "The follower matches the gesture's direction and speed as a reflection, and both pause on the cue. A smaller hand or facial gesture is equally valid.",
        "The follower performs the gesture after the leader has frozen.",
        "The learner remembers the gesture but responds in sequence. Slow the leader's motion and have both stop partway through one gesture on the shared cue."),
    ("drama", "g35"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("dramatic pause", "voice and timing", "drama pauses", "performance timing"),
        "Perform ‘Hello, I saved you a seat’ twice. First say it smoothly. Then pause after ‘Hello’ for two counts. Keep volume and pose the same. Ask a listener how each greeting came across.",
        "A response should name the pause and connect it to a plausible interpretation such as hesitation or suspense. Different listeners may interpret it differently.",
        "One version is friendlier because the actor shouted the greeting.",
        "The actor also changed volume. Repeat at a shared speaking level and mark the two silent counts so the listener can judge timing separately."),
    ("drama", "g68"): Case(
        ("teacher_guide", "lesson_plan", "worksheet"), ("stage entrance", "audience focus", "stage blocking", "entrance cue"),
        "Place an audience along the bottom of a stage sketch. A says ‘The package is here.’ B enters from the side either on ‘package’ or after the line. Keep A in place. Predict and then observe where watchers look.",
        "Both versions mark a precise cue. A supported explanation links the timing of B's motion to attention during or after A's line. A tabletop model is acceptable.",
        "Everyone must look at B because B is on stage right.",
        "A position alone cannot establish where observers looked. Ask for a watcher’s report for each cue, then mark B's entrance from the actor's perspective on the stage map."),
    ("drama", "g912"): Case(
        ("teacher_guide", "lesson_plan", "worksheet"), ("status reversal", "dramatic status", "blocking and status", "power shift"),
        "Keep this dialogue fixed. A says ‘Wait here.’ B says ‘I have the letter.’ A says ‘Show me.’ Stage a change in who appears to control the exchange using only space and a pause.",
        "For example, A starts at center. B holds still after mentioning the letter and A crosses toward B before the last line. Explain how A's movement transfers control. Accept an alternate staging with clear evidence.",
        "B says ‘I am in charge now’ and points at A.",
        "The added dialogue declares the effect and removes the directing problem. Restore the three lines, mark distances before and after the pause, and test whether the shift reads without extra words."),

    ("pe", "k2"): Case(
        ("teacher_guide", "lesson_plan"), ("partner patterns", "movement pattern", "hand pattern", "movement sequence"),
        "Choose a comfortable seated or standing position with space for your hands. Show a partner palms up, then touch your own shoulders. Have the partner echo both actions or use two agreed hand signals.",
        "The partner reproduces both actions in order and waits for the next turn. A smaller range of motion or an agreed alternative earns the same credit.",
        "The first partner to finish is scored highest, even after skipping the first action.",
        "Speed hides the missing step. Show two cue cards, let the learner rehearse each action and score the sequence and turn-taking separately."),
    ("pe", "g35"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("passing signals", "partner passing", "ready signal", "passing a ball"),
        "Agree on a ready signal such as an open palm or spoken ‘ready.’ With partners facing each other and the path clear, roll a soft ball only after the receiver signals. Then swap roles.",
        "The sender waits for the signal and aims a controlled roll toward the partner. The receiver signals when prepared. A tabletop roll works too.",
        "The ball reached the partner, so the pass succeeded even though the receiver had turned away.",
        "Accuracy alone misses the communication goal. Rehearse the ready exchange without the object, then repeat and observe whether the signal precedes release."),
    ("pe", "g68"): Case(
        ("worksheet", "student_slides", "teacher_guide"), ("passing lanes", "open teammate", "passing strategy", "open route"),
        "On a court sketch mark passer P at (1,1), teammates A at (5,1) and B at (1,5), and a defender at (3,1). Which straight passing lane is open? What changes if the defender moves to (1,3)?",
        "P to B is initially clear. After the move, P to A is clear. A correct explanation traces the defender's position relative to each segment.",
        "Pass to A both times because A is closer.",
        "The routes are each four grid units. Trace both segments, mark where the defender intersects one and ask what changed even though the lengths stayed equal."),
    ("pe", "g912"): Case(
        ("teacher_guide", "lesson_plan", "worksheet"), ("inclusive game", "adapted games", "small sided game", "inclusive play"),
        "In a fictional four-player possession game, two players initiate nearly every pass. Design a rule and a space adjustment that allow each player to receive and initiate a pass. Explain how to check the redesign.",
        "One option rotates the restart role and provides reachable passing lanes with a rolling option. Tally receives and passes for each position before and after play. Revise if any position lacks a meaningful turn.",
        "Give everyone a point whenever the team scores.",
        "Equal scoring does not show participation. A student can earn team points without handling the ball. Ask which rule creates an actual decision for each player and what observation would verify it."),

    ("health", "k2"): Case(
        ("teacher_guide", "lesson_plan", "student_slides"), ("trusted helper", "trusted adults", "asking for help", "playground helpers"),
        "In an imaginary playground scene, a child cannot find the class line. The teacher on duty is beside the gate and two children are playing tag. Point to a school helper and practice one sentence asking for help.",
        "The learner identifies the teacher on duty and communicates the need, such as ‘Please help me find my class.’ A picture card or gesture is acceptable.",
        "The child runs after the tag players because they look busy.",
        "Activity is not evidence that someone is responsible for helping. Name the teacher's role in the scene, then let the learner practice with a figure or card without sharing a personal story."),
    ("health", "g35"): Case(
        ("worksheet", "teacher_guide", "student_slides"), ("advertising claims", "health advertising", "evidence in ads", "media literacy"),
        "An invented poster says ‘Our playground shoes help every child jump farther. Everybody loves them!’ What evidence would help you judge the first sentence? What does the second sentence tell you?",
        "Look for a fair comparison under similar conditions, how many jumps were observed and whether results varied. The popularity statement provides no measurements of distance.",
        "It must work because the poster shows a crowd cheering.",
        "Enthusiasm can persuade without testing the claim. Circle the measurable outcome and request a table comparing distances, including results that do not improve."),
    ("health", "g68"): Case(
        ("worksheet", "quiz_test", "student_slides"), ("source reliability", "online health claims", "poll evidence", "health information"),
        "A fictional lunchtime poll says 12 of 20 volunteers prefer a quieter break. An unsigned post says ‘Quiet breaks help every student concentrate.’ What does each source allow you to conclude?",
        "The poll gives a preference for 60% of those volunteers. It cannot measure attention or represent the whole school. The post supplies neither an author nor a method for its claim.",
        "The poll proves quiet breaks improve concentration for 60% of students.",
        "The student calculated a percentage correctly but changed the outcome and population. Label who answered and what was asked before evaluating the concentration claim."),
    ("health", "g912"): Case(
        ("worksheet", "teacher_guide", "quiz_test"), ("voluntary survey", "sampling bias", "representative sample", "survey design"),
        "A fictional wellness club receives 80 replies to an optional newsletter link. Of these, 64 request more quiet study space. Can the club say 80% of the school requested it? Design a stronger follow-up.",
        "The 80% applies to respondents. Newsletter reach and self-selection can bias the estimate. Invite a random sample within each grade, protect anonymity, and report response rates and remaining limitations.",
        "The percentage is reliable because 80 replies are more than enough.",
        "More volunteers can leave a selection problem intact. Ask who never saw the link, then compare two sampling plans by coverage, participation and privacy."),

    ("business", "k2"): Case(
        ("teacher_guide", "lesson_plan", "worksheet"), ("spending tokens", "allocate tokens", "limited resources", "classroom budget"),
        "Put five paper tokens on the table. A book display and a plant display each need at least one. Show two ways to share all five tokens. What changes if you give the plants one more?",
        "Accept any two positive splits totaling five, such as 3 and 2, then 2 and 3. Giving the plants another token costs the books one token. With one token for books and four for plants, accept that no further transfer is allowed because books must keep one.",
        "Give three to books and three to plants because both jobs matter.",
        "The student considered fairness but exceeded the supply. Move real tokens into two labeled spaces and count the combined total before approving the plan."),
    ("business", "g35"): Case(
        ("worksheet", "student_slides", "exit_ticket"), ("budget constraint", "class budget", "spending plan", "making a budget"),
        "A class has $12 for a display. It must buy one $5 paper pack. Markers cost $2 each. Find the greatest number of markers the class can buy and the money left.",
        "After paper, $7 remains. Three markers cost $6 for a total of $11 and $1 left. Four markers would bring the total to $13.",
        "Buy six markers because 12 divided by 2 is 6.",
        "The division is correct for an all-marker purchase. Put the required paper on the first invoice line, subtract that cost and test the next possible marker count."),
    ("business", "g68"): Case(
        ("worksheet", "quiz_test", "student_slides"), ("delivery charge", "supplier costs", "fixed and variable costs", "supplier comparison"),
        "A club needs twenty folders. Supplier A charges $0.80 each plus $6 delivery. Supplier B charges $1.00 each plus $1 delivery. Which costs less? Would thirty folders change the decision?",
        "For twenty, A costs $22 and B costs $21. For thirty, A costs $30 and B costs $31. A's lower unit price eventually offsets its larger fixed charge.",
        "Choose A for either order because each folder costs twenty cents less.",
        "The unit comparison ignores the flat fee. Draw a two-row invoice for each order with the delivery charge listed once and compare the final totals."),
    ("business", "g912"): Case(
        ("worksheet", "quiz_test", "teacher_guide"), ("break even", "break-even", "contribution margin", "unit margin"),
        "A fictional school enterprise has $90 fixed costs. Each fulfilled order contributes $6 after variable costs. With 14 orders, calculate the result and explain what one additional order would change.",
        "Fourteen orders contribute $84, leaving a $6 loss after fixed costs. Order 15 brings contribution to $90 and breaks even. A sixteenth order would generate a $6 profit if costs stay fixed.",
        "Fourteen orders produce $84 of profit, so there is no need for another sale.",
        "The figures show contribution before fixed cost. Ask the learner to label both terms in 6n − 90 and check n = 14, 15 and 16 to distinguish loss, break-even and profit."),
}
