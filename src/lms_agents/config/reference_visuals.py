"""Original table-based drafts for specialist review. Fictional data, no learner records.

Each entry contains a topic, task, success criteria, headers and body rows. The
teaching_examples loader wraps the final two fields in its immutable Table type.
This module has no review status and cannot authorize use in generation.
"""

DRAFTS = {
    "math.k2": (
        "pairing to compare groups",
        "A toy train has a seat for each bear. Use a counter for each seat and each bear in the chart. "
        "Match them in pairs. Point to the group with more and show how many are left over.",
        "Match four bears to four seats. Two seats remain empty. Accept a drawing with four matching lines.",
        ("Train", "How many"),
        (("Seats", "6"), ("Bears", "4"))),
    "math.g35": (
        "rectangle area and perimeter",
        "These garden beds are rectangles. Which two cover the same amount of ground? "
        "Which of those two needs less edging along all four sides? Label both kinds of measurement.",
        "Pine and Fern each cover 24 square metres. Reed covers 25. Pine needs 22 metres of edging "
        "and Fern needs 20, so choose Fern. Accept labelled arrays with the boundaries counted.",
        ("Bed", "Length (m)", "Width (m)"),
        (("Pine", "8", "3"), ("Fern", "6", "4"), ("Reed", "5", "5"))),
    "math.g68": (
        "comparing linear plans",
        "Two fictional studios each use a fixed setup fee plus a constant charge per print. "
        "Use the estimates to find the number of prints at which their costs match. "
        "Check your result and decide where to order ten prints.",
        "In dollars Ash charges 8 + 2n and Bay charges 2 + 3n. Six prints cost 20 at either shop. "
        "Ten cost 28 at Ash and 32 at Bay. Accept extending both columns in equal steps.",
        ("Prints", "Ash ($)", "Bay ($)"),
        (("2", "12", "8"), ("4", "16", "14"), ("8", "24", "26"))),
    "math.g912": (
        "quadratic finite differences",
        "The table samples a quadratic model at equal intervals. Find its equation using differences "
        "and the value at zero. Explain why the paired equal outputs fit the location of the vertex.",
        "First differences are −3, −1, 1 and 3. With unit steps, the second difference 2 gives a leading "
        "coefficient of 1. The constant is 5 and f(1) gives a linear coefficient of −4. "
        "Thus f(x) = (x − 2)² + 1. Inputs 1 and 3 lie equally far from the axis x = 2, as do 0 and 4.",
        ("x", "f(x)"),
        (("0", "5"), ("1", "2"), ("2", "1"), ("3", "2"), ("4", "5"))),

    "ela.k2": (
        "story sequence clues",
        "Listen to these made-up story strips. What must happen before the kite can fly? "
        "Point to the strips in story order and tell it back using first, next and last.",
        "C, A, B. The kite starts in the box, comes out, then flies. Accept a retelling with gestures "
        "or by moving the strips while a partner says the sequence words.",
        ("Strip", "Story"),
        (("A", "I lift it from the box."), ("B", "Up flies my kite!"), ("C", "My kite is in a box."))),
    "ela.g35": (
        "inferring a change of feeling",
        "Read the three lines of a fictional scene. How might the speaker feel before and after the bell? "
        "Point to one detail from each side of the change. Offer another reason for the final action.",
        "The speaker may be nervous while gripping the script and more confident after stepping forward. "
        "Line 3 could also show an effort to perform despite nerves. Accept different inferences tied to lines 1 and 3.",
        ("Line", "Scene"),
        (("1", "I grip my script tightly."), ("2", "The stage bell rings."), ("3", "I step into the light."))),
    "ela.g68": (
        "repetition in free verse",
        "Read the original poem aloud or trace each line. What pattern do the opening words establish? "
        "Explain how the last line breaks that pattern and how it might change a reader’s sense of time.",
        "Lines 1–3 repeat ‘Still’ and hold attention on quiet details. Line 4 starts with ‘Then’ and "
        "introduces an action and sound. Accept a reading of sudden release or interruption supported by the shift.",
        ("Line", "At the crossing"),
        (("1", "Still the closed gate."), ("2", "Still the long road."), ("3", "Still my breath."),
         ("4", "Then a wheel sings."))),
    "ela.g912": (
        "agency in headline revisions",
        "These fictional drafts describe the same event. Compare who appears responsible in each. "
        "Identify the grammatical choice that shifts attention. Write a concise revision that preserves "
        "both the decision maker and the distinction between a cut and a cancellation.",
        "A names the board as the actor. B uses a passive verb with no agent. C gives the hours the subject "
        "position and leaves the decision maker implicit. A defensible revision is ‘Board reduces library hours.’ "
        "Reject claims about closure, motive or the amount of the cut.",
        ("Draft", "Headline"),
        (("A", "Board cuts library hours"), ("B", "Library hours are cut"), ("C", "Library hours shrink"))),

    "science.k2": (
        "tracking a moving toy",
        "In this pretend test a toy rolls from the same line each time. Listen as someone reads each row. "
        "Point to the place it stopped both times on the mat. What changed on the smooth floor?",
        "Both mat trials stop at the second mark. On the floor the toy reaches the fourth and fifth marks, "
        "farther in both trials. Accept pointing or showing both distances with blocks.",
        ("Surface", "Try 1", "Try 2"),
        (("Mat", "Mark 2", "Mark 2"), ("Floor", "Mark 4", "Mark 5"))),
    "science.g35": (
        "seedling growth comparison",
        "These are made-up measurements of three seedlings. Which grew most during the week? "
        "Use both measurements. Explain why picking the tallest plant on the last day could mislead someone.",
        "A grew 2 cm, B grew 4 cm and C grew 1 cm. B grew most even though C ended tallest at 10 cm. "
        "A fair comparison of change uses each plant’s own starting height.",
        ("Plant", "Start (cm)", "Day 7 (cm)"),
        (("A", "5", "7"), ("B", "4", "8"), ("C", "9", "10"))),
    "science.g68": (
        "isolating variables in a model stream",
        "A fictional stream model uses the same tray, soil and run time in every trial. "
        "Which pair tests the effect of slope alone on soil carried away? State the observed difference "
        "and explain why comparing trials A and C would leave a question.",
        "A and B keep flow at 2 L/min. Raising the slope from 5° to 10° coincides with 6 g more soil loss. "
        "A and C change both slope and flow. Repeats would show whether the difference is consistent.",
        ("Trial", "Slope", "Flow (L/min)", "Soil lost (g)"),
        (("A", "5°", "2", "8"), ("B", "10°", "2", "14"), ("C", "10°", "3", "19"))),
    "science.g912": (
        "mass balance in a closed model",
        "A simulated sealed vessel contains only the listed materials. Each scale reading has an error "
        "bound of ±0.2 g. Does the apparent mass change require rejecting the closed-system model? "
        "Support your answer with worst-case bounds and propose a measurement improvement.",
        "The totals are 50.0 g before and 49.7 g after. Each total can vary by 0.6 g, "
        "so the difference of −0.3 g can range from −1.5 g to +0.9 g. Zero is plausible. "
        "Weigh the whole sealed vessel before and after on a more precise balance.",
        ("Material", "Before (g)", "After (g)"),
        (("Solid", "12.0", "8.5"), ("Liquid", "36.0", "37.2"), ("Gas", "2.0", "4.0"))),

    "social.k2": (
        "community service map",
        "In this pretend town, each box shows one place. Start at school. Move one box down, then one box "
        "to the right. Where did you land? Point to another place where a whole group could play.",
        "From School move down to the Pond and right to the Park. The Field is another possible play space. "
        "Accept a spoken route or a finger following the boxes as the labels are read aloud.",
        ("Left", "Middle", "Right"),
        (("School", "Shop", "Field"), ("Pond", "Park", "Library"))),
    "social.g35": (
        "reading a local timeline",
        "These invented Pine Bay notices all concern the same footbridge. Put them in order by date. "
        "Which notice gives the strongest evidence people could cross the new bridge? Why is a vote alone weaker?",
        "The council voted in March, builders started in April and the clerk announced opening in June. "
        "The clerk’s notice reports access. Approval alone would not tell us construction was finished.",
        ("Date", "Author", "Notice"),
        (("Jun 9, 2015", "Clerk", "Bridge open today"), ("Mar 2, 2015", "Council", "Plan approved"),
         ("Apr 6, 2015", "Builders", "Work begins"))),
    "social.g68": (
        "interpreting voter participation",
        "These fictional 2025 election office figures cover two districts in Lake City. "
        "A council member says Harbor had stronger participation because more ballots arrived. "
        "Evaluate the claim using counts and rates. What question about nonvoters remains open?",
        "Harbor had 30 more ballots, yet its turnout among eligible voters was 60% compared with Hill’s 75%. "
        "The conclusion depends on the measure. Counts cannot explain barriers or reasons for abstaining.",
        ("District", "Eligible voters", "Ballots cast"),
        (("Harbor", "200", "120"), ("Hill", "120", "90"))),
    "social.g912": (
        "corroborating a transit claim",
        "At a fictional Riverton hearing in 1931 a merchant argued that the new tram had emptied the market. "
        "Use the clerk’s gate counts for two Saturdays to test that claim. Distinguish a possible shift in "
        "arrival route from a decline in total visits. Which further record would you seek?",
        "Both days total 800 entries. The west gate loses 200 while the east gate gains 200. "
        "This is consistent with a change of route. Two Saturdays cannot establish a trend, unique visitors "
        "or a cause. Seek several weeks of comparable gate logs and a dated tram stop map.",
        ("Clerk’s log", "West gate", "East gate"),
        (("Before tram", "500", "300"), ("After tram", "300", "500"))),

    "computing.k2": (
        "following a two-state rule",
        "A toy lamp starts off. Point to a row as someone reads it. A press changes off to on or on to off. "
        "A wait leaves it alone. Is the lamp on or off after each step? Show the changes with a two-sided card.",
        "The card should show on, on, off. The middle wait preserves the current side. "
        "Accept a spoken, drawn or pointed trace.",
        ("Step", "Command"),
        (("1", "Press"), ("2", "Wait"), ("3", "Press"))),
    "computing.g35": (
        "debugging a robot counter",
        "A pretend robot starts with zero stars. A moon adds two stars. A cloud takes one away. "
        "The log has one copying mistake. Find the first wrong total. Why can the next recorded total be right?",
        "The correct trace is 2, 4, 3. Step 2 was copied as 3. Taking one from the actual 4 gives the recorded 3 at step 3.",
        ("Step", "Card", "Logged total"),
        (("1", "Moon", "2"), ("2", "Moon", "3"), ("3", "Cloud", "3"))),
    "computing.g68": (
        "testing a boundary condition",
        "A game should give one badge when the score is at least 10 and zero otherwise. "
        "Read the test log. Identify the failing case, propose a comparison that could cause the bug "
        "and write a corrected rule. Include a test below the threshold.",
        "A score of 10 should earn a badge. A strict greater-than comparison fits the log. "
        "Use score ≥ 10 for one badge and zero otherwise. A score of 9 still returns zero.",
        ("Score", "Badges returned"),
        (("9", "0"), ("10", "0"), ("11", "1"))),
    "computing.g912": (
        "queue processing and peak size",
        "An empty first-in, first-out queue receives each row’s arrivals from left to right before serving "
        "up to two jobs that tick. Trace the jobs left after each tick. Find the smallest queue capacity "
        "that avoids losing a job before service. Explain why checking only the final sizes fails.",
        "After each tick the queues are [C], [E, F] and [G]. Sizes before service are 3, 4 and 3, "
        "so capacity 4 is required. A check after service would see at most 2 and miss the peak.",
        ("Tick", "Arrivals"),
        (("1", "A, B, C"), ("2", "D, E, F"), ("3", "G"))),

    "languages.k2": (
        "Spanish classroom colors",
        "Listen to a partner read this pretend supply list in Spanish. When you hear ‘¿De qué color es la mesa?’, "
        "point to its color word or answer in Spanish. Now answer for the book.",
        "For the table accept ‘roja’ or ‘La mesa es roja.’ For the book accept ‘azul’ or ‘El libro es azul.’ "
        "A correct point to each written answer also shows recognition.",
        ("Objeto", "Color"),
        (("la mesa", "roja"), ("el libro", "azul"))),
    "languages.g35": (
        "Spanish singular and plural objects",
        "You are helping a partner pack a pretend bag. Read the list. Answer ‘¿Cuántas reglas hay?’ "
        "in Spanish. Then ask a question about the notebooks and give the answer.",
        "Accept ‘Hay dos reglas’ and ‘¿Cuántos cuadernos hay? Hay tres cuadernos.’ "
        "Listen for the change from cuántas to cuántos and accept shorter answers that fit the exchange.",
        ("Material", "Cantidad"),
        (("reglas", "2"), ("cuadernos", "3"), ("lápiz", "1"))),
    "languages.g68": (
        "Spanish directions at a festival",
        "A visitor at an imaginary festival asks ‘¿Dónde está el taller de dibujo? ¿Y el de música?’ "
        "Use the directory to answer both questions in Spanish. Then ask the visitor which workshop they prefer.",
        "One possible exchange is ‘El taller de dibujo está en la sala dos. El de música está en la sala cuatro. "
        "¿Qué taller prefieres?’ Accept natural phrasing with the same rooms, including a consistent formal address.",
        ("Taller", "Sala"),
        (("Música", "4"), ("Teatro", "1"), ("Dibujo", "2"))),
    "languages.g912": (
        "Spanish recommendation with a tradeoff",
        "En esta feria imaginaria, tu grupo dispone de 40 minutos y cada persona puede gastar hasta 5 euros. "
        "Recomienda una sola actividad en español. Justifica la elección y explica por qué las otras dos "
        "no cumplen los requisitos. Propón un cambio que permita elegir otra actividad.",
        "Una respuesta posible es ‘Recomiendo el mural porque cuesta cuatro euros y dura media hora. "
        "El paseo dura demasiado y el taller de grabado cuesta más de cinco euros. Con diez minutos más "
        "podríamos elegir el paseo.’ Se admiten otras propuestas viables con una justificación clara.",
        ("Actividad", "Minutos", "Euros por persona"),
        (("Paseo", "50", "2"), ("Mural", "30", "4"), ("Grabado", "35", "6"))),

    "arts.k2": (
        "repeating marks in a border",
        "Read each row from left to right with a partner. Which row keeps switching between a dot and a line? "
        "Copy its four marks and add the next two. You may place shapes or point instead of drawing.",
        "Row A alternates dot, line, dot, line. Extend it with a dot and a line. "
        "Accept raised marks, pointing or a spoken pattern.",
        ("Row", "1", "2", "3", "4"),
        (("A", "Dot", "Line", "Dot", "Line"), ("B", "Dot", "Line", "Line", "Dot"))),
    "arts.g35": (
        "spacing and visual rhythm",
        "These border plans use four equal squares on the same long strip. The table gives the three spaces "
        "between them. Sketch or arrange each plan at the same scale. Which feels more grouped in pairs? "
        "Explain using the spaces, then move one pair closer to the other.",
        "Both plans use 6 cm of gaps. B has a large middle gap of 4 cm and two gaps of 1 cm, "
        "so it can read as two pairs. Reduce the middle space while keeping equal squares and pair spacing.",
        ("Plan", "Gap 1 (cm)", "Gap 2 (cm)", "Gap 3 (cm)"),
        (("A", "2", "2", "2"), ("B", "1", "4", "1"))),
    "arts.g68": (
        "comparing value studies",
        "In these imaginary studies, value 0 is black and 10 is white. Sketch or describe both designs "
        "with identical shapes. Which places the strongest value contrast at the leaf’s edge? "
        "Change one value in the other design to match that contrast.",
        "A has a leaf-to-background difference of 7. B has a difference of 2. "
        "Set B’s background to 9 while leaving the leaf at 2.",
        ("Study", "Leaf", "Background"),
        (("A", "2", "9"), ("B", "2", "4"))),
    "arts.g912": (
        "testing poster hierarchy",
        "A fictional studio tests two poster layouts with separate groups of ten. Each viewer names the "
        "first element noticed. The brief requires the date to be noticed first. Recommend a design, "
        "identify a limit in the test and specify one controlled revision for a new round.",
        "B gets 6 of 10 first mentions for date compared with A’s 2 of 10. Small separate groups limit "
        "generalization. Accept changing only the date’s scale in B, holding text, color and placement steady "
        "and retesting under matched viewing conditions with new viewers.",
        ("Layout", "Image first", "Date first", "Title first"),
        (("A", "5", "2", "3"), ("B", "2", "6", "2"))),

    "music.k2": (
        "matching sound and silence",
        "Start on beat 1. Read across as someone counts four even beats. Tap, point or nod for each sound "
        "and wait for each rest. Which beat has a sound in both rows?",
        "Only beat 3 has two sounds. Keep all four beats in each row, including the quiet fourth beat.",
        ("Part", "1", "2", "3", "4"),
        (("A", "Tap", "Rest", "Tap", "Rest"), ("B", "Rest", "Tap", "Tap", "Rest"))),
    "music.g35": (
        "contrasting dynamics",
        "Imagine two groups echoing the same three notes at the same speed. Read each row from beat 1. "
        "Trace loudness with your hand or describe it. Which group grows louder? "
        "Change one row so the two groups finish at the same volume.",
        "A grows louder and B grows softer. For example, revise the final beat of B to loud to match A. "
        "Keep three beats, pitch and tempo fixed. Accept another change that gives a shared ending volume.",
        ("Echo", "Beat 1", "Beat 2", "Beat 3"),
        (("A", "Soft", "Medium", "Loud"), ("B", "Loud", "Medium", "Soft"))),
    "music.g68": (
        "recognizing melodic sequences",
        "Each pitch lasts one beat. C4 is middle C. Compare the original motif to two responses. "
        "Which preserves all directed intervals by moving each pitch up a whole step? "
        "Find the single pitch to revise in the other response.",
        "A maps C4 to D4, D4 to E4 and E4 to F♯4, each up a whole step. B ends on F4, "
        "only a half step above E4. Raise the last pitch in B by a half step.",
        ("Phrase", "Beat 1", "Beat 2", "Beat 3"),
        (("Motif", "C4", "D4", "E4"), ("A", "D4", "E4", "F♯4"), ("B", "D4", "E4", "F4"))),
    "music.g912": (
        "layered rhythmic cycles",
        "A three-pulse pattern and a four-pulse pattern start together on pulse 1. "
        "Each row lists all sounding pulses in one cycle. Each repeats without pauses. Map the first "
        "12 pulses and locate every shared attack. When do both cycle starts next coincide?",
        "A sounds on 1, 3, 4, 6, 7, 9, 10 and 12. B sounds on 1, 4, 5, 8, 9 and 12. "
        "Shared attacks occur on 1, 4, 9 and 12. Both written cycles restart on pulse 13 after 12 pulses.",
        ("Part", "Cycle length", "Sound on"),
        (("A", "3 pulses", "1 and 3"), ("B", "4 pulses", "1 and 4"))),

    "drama.k2": (
        "responding to stage cues",
        "In this pretend play, the storyteller says the cue words in order. Point to or show what the puppet "
        "does for ‘hello’, ‘wind’ and ‘night’. Now start with ‘wind’. Which action comes first?",
        "In the first version the puppet waves, sways and rests. In the changed version the first action is sway. "
        "Accept a small movement, a spoken answer or a point to the action in the chart.",
        ("Cue", "Puppet"),
        (("Hello", "Wave"), ("Wind", "Sway"), ("Night", "Rest"))),
    "drama.g35": (
        "changing emphasis in dialogue",
        "Read or sign the line ‘You took my hat’ three ways. Follow the row’s emphasis each time. "
        "Which reading could suggest surprise about the person? Which could suggest surprise about the object? "
        "Describe one change a listener or viewer might notice.",
        "A stresses ‘You’ and can question the person. C stresses ‘hat’ and can question the object. "
        "Accept a change in duration, volume, expression or gesture tied to the chosen word.",
        ("Take", "Emphasize"),
        (("A", "You"), ("B", "my"), ("C", "hat"))),
    "drama.g68": (
        "blocking and sightlines",
        "Here is a stage viewed from an audience directly below the front row. Assume two equal-height actors "
        "in the same column will block one another for the center viewer. Which performer is hidden? "
        "Place that performer in another empty square and explain how the new sightline works.",
        "Kit stands directly behind Lou. Moving Kit to either empty side column opens the sightline "
        "for the specified viewer. Accept a revised grid or an explanation using paper markers.",
        ("Stage row", "Left of page", "Center", "Right of page"),
        (("Back", "Empty", "Kit", "Empty"), ("Front", "Empty", "Lou", "Empty"))),
    "drama.g912": (
        "subtext in a cue sequence",
        "Direct this original scene twice. In the first version, Sol trusts Ari. In the second, Sol suspects a trap. "
        "Keep all three cues and lines in order. Mark a pause and one gesture in each version and explain "
        "how both choices support the interpretation without adding dialogue.",
        "An example of trust is an easy nod and a short pause before handing over the box. Suspicion might "
        "use a long pause before the question and a hand drawn back at cue 3. Accept distinct, playable "
        "choices tied to the actual exchange, including seated or signed staging.",
        ("Cue", "Role", "Line"),
        (("1", "Ari", "Leave the box here."), ("2", "Sol", "You’ll wait?"), ("3", "Ari", "Of course."))),

    "pe.k2": (
        "mirroring a partner pattern",
        "The leader shows two actions. Read each row from left to right. Point to the partner who copies "
        "the actions in the same order. You may show the pattern seated, standing or by pointing.",
        "Partner B echoes the wave followed by the finger tap. A uses both actions in reverse order. "
        "Accept a correct point to B without requiring a performance.",
        ("Role", "First", "Next"),
        (("Leader", "Wave", "Tap fingers"), ("A", "Tap fingers", "Wave"), ("B", "Wave", "Tap fingers"))),
    "pe.g35": (
        "choosing an open passing lane",
        "Use the pretend game board. Start at the center bottom with the ball. A pass may travel straight up "
        "or diagonally through one middle box to a ready teammate. Which teammate can receive it "
        "without crossing a guard? Trace the path with your finger or describe it.",
        "The diagonal through column 2 reaches teammate A. A guard blocks the right diagonal "
        "to B, and there is no teammate straight ahead.",
        ("1", "2", "3", "4", "5"),
        (("Ready A", "Empty", "Empty", "Empty", "Ready B"), ("Empty", "Open", "Guard", "Guard", "Empty"),
         ("Empty", "Empty", "Ball", "Empty", "Empty"))),
    "pe.g68": (
        "choosing a practice station",
        "Two fictional practice stations recorded successful target passes and total attempts. The goal is "
        "accuracy. Which station had the higher success rate? Explain why the number of hits alone could "
        "lead to another choice and name one condition to match in a repeat.",
        "Oak has 8 of 10, or 80%. Elm has 9 of 15, or 60%. Elm has more hits but more attempts. "
        "Match target size or distance and offer the same seated or standing options at both stations.",
        ("Station", "Hits", "Attempts"),
        (("Oak", "8", "10"), ("Elm", "9", "15"))),
    "pe.g912": (
        "evaluating participation in a team game",
        "These invented counts show how often each role started a passing sequence in two rounds. "
        "A coach wants more even participation while keeping total starts steady. Which round meets that goal "
        "better? Propose one rule for a third round and a second measure of participation.",
        "Each round has 12 starts. The range narrows from 7 in round 1 to 2 in round 2. "
        "Rotate starting roles before repeating one and also record successful receptions or chances to choose "
        "a pass. Starts alone cannot establish that everyone was involved throughout.",
        ("Role", "Round 1", "Round 2"),
        (("A", "8", "5"), ("B", "3", "4"), ("C", "1", "3"))),

    "health.k2": (
        "respecting a friend’s choice",
        "In this pretend story, friends choose how to say hello. Listen to each choice. "
        "What could you do to greet Owl? What could you do for Fox? Point or tell. No touching is needed.",
        "Wave to Owl and smile at Fox. Accept pointing to the matching action for each friend. "
        "If a friend changes their choice, pause and listen to the new one.",
        ("Friend", "Choice"),
        (("Fox", "Smile"), ("Owl", "Wave"), ("Hare", "Nod"))),
    "health.g35": (
        "listening before helping",
        "Read the fictional conversation options. A character says ‘I want someone to listen before we solve it.’ "
        "Which reply respects that request? Rewrite one of the other replies to give the speaker a choice.",
        "B invites the speaker to continue. A gives advice immediately and C changes the subject. "
        "Accept a rewrite such as ‘Would you like me to listen now or give you some space?’",
        ("Reply", "Words"),
        (("A", "Here is my solution."), ("B", "I’m listening. Go on."), ("C", "Let’s talk about me."))),
    "health.g68": (
        "privacy in a fictional club survey",
        "A pretend club needs an anonymous count of preferred break activities. Examine the proposed form. "
        "Which field answers the club’s question? Which two should be removed? Suggest how to report the "
        "result without inviting anyone to reveal a personal experience.",
        "Keep only the activity choice and remove the name and reason. Offer an option to skip. Report grouped "
        "counts without individual comments or profiles. Accept a private token vote with the same safeguards.",
        ("Field", "Requested entry"),
        (("1", "Full name"), ("2", "Preferred activity"), ("3", "Personal reason"))),
    "health.g912": (
        "interpreting a wellness program claim",
        "A fictional quiet-space program claims its room caused more visitors to feel ready for class. "
        "Different voluntary groups responded each month. Compare the percentages and evaluate that causal "
        "claim. Rewrite it accurately and suggest one improvement to the evaluation without collecting names.",
        "April has 18 of 30, or 60%. May has 28 of 40, or 70%. The share of respondents reporting readiness "
        "rose by 10 percentage points. Self-selection and different groups limit causal inference. "
        "Use the same anonymous sampling procedure and add a comparable group with no program change.",
        ("Month", "Responses", "Felt ready"),
        (("April", "30", "18"), ("May", "40", "28"))),

    "business.k2": (
        "filling a pretend order",
        "A toy shop gets this make-believe order. Listen to the list. Which item needs one more box "
        "before the order can go out? Point to the row or use counters to show what is missing.",
        "The cars are ready because two were ordered and two were packed. Pack one more box of boats "
        "to bring the total from two to three.",
        ("Toy", "Boxes ordered", "Boxes packed"),
        (("Cars", "2", "2"), ("Boats", "3", "2"))),
    "business.g35": (
        "checking an invoice",
        "A pretend art booth receives this bill. Each line should show the number of items times the price "
        "for one. Which charge needs fixing? Find the corrected total with no extra fees.",
        "The rolls cost 3 times $4, or $12. The $10 charge is $2 short. The $6 card charge is correct. "
        "The corrected total is $18.",
        ("Item", "Count", "Each", "Billed"),
        (("Rolls", "3", "$4", "$10"), ("Cards", "2", "$3", "$6"))),
    "business.g68": (
        "inventory and unmet demand",
        "A fictional kiosk starts with 15 notebooks and receives no deliveries. Each day, fill as many "
        "requests as possible. Unfilled requests expire that day. Which day first loses a sale? "
        "How many extra notebooks at opening would cover all three days?",
        "There are nine left after Monday and two after Tuesday. On Wednesday the kiosk can fill only two "
        "of five requests. Three extra notebooks would bring opening stock to 18 and cover the demand.",
        ("Day", "Notebooks requested"),
        (("Mon", "6"), ("Tue", "7"), ("Wed", "5"))),
    "business.g912": (
        "choosing a product mix under a bottleneck",
        "A fictional print shop has 60 press minutes. Sell at most the order limits shown. Contribution "
        "is revenue minus variable cost per item. With fixed costs unchanged and only whole items allowed, "
        "which mix maximizes total contribution? Explain why choosing the larger per-item amount first can fail.",
        "Cards contribute $3 per minute and signs $2.50. Print six cards in 24 minutes and three signs in "
        "the remaining 36 for $162. Five signs alone contribute $150. The mix reaches the upper bound "
        "because card minutes earn more, all 24 available card minutes are used and no time is wasted.",
        ("Item", "Min each", "Contribution", "Order limit"),
        (("Card", "4", "$12", "6"), ("Sign", "12", "$30", "5"))),
}
