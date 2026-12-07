# High school: the plan

Nine worksheets made on 2026-12-05 are the baseline for Brian's High School Studio proposal. This roadmap was revised on 2026-12-06. Both teacher reviews are pending.

## The goal

A high school teacher can ask Lulia for a sheet in Algebra 1, Geometry or Biology and hand it out without fixing it first. Teachers will judge that goal from the printed pairs. On December 6, Brian authorized the Studio environment, courses, periods and standards work to proceed while those reviews are pending.

Teachers choose their environment during onboarding. K–8 teachers enter the existing class workspace. High School Studio teachers enter a separate workspace organized by course and period. Both environments use Lulia’s standards catalog and material-generation services. A Studio teacher can choose an earlier-grade state standard for an assignment while teaching the same high-school section.

Three rules for choosing work, the same as in `NEXT_STEPS_PLAN.md`:

1. Does it remove a kind of work from a teacher's week?
2. Could a chat app do it as well? Then it is table stakes, not a reason to pay.
3. Is there a cheaper way to find out than building it? Do that first.

One more for this plan: **work that also helps grades 6 to 8 goes first.** Brian teaches 5th and 6th, so it can be tried in his room, and it is not a detour from proving K-8.

## Where things stand

The table below describes the original nine sheets. PRs #150 and #151 subsequently merged the print work and the separate Studio environment. Both teacher reviews are pending.

### Corrected audit of the merged Studio

| Area | What teachers could do at revision `16a7f7f` | Follow-up |
|---|---|---|
| Course standards | Ohio Algebra 1 and Geometry have course presets. Ohio science can match a named course strand. Teachers can choose other active high-school standards for their state and subject. The 173 standards in the baseline were from the Ohio math sample. | An unmapped course starts with an empty course scope, even if the state catalog has rows. Surface setup from Create and planning, identify the framework and distinguish missing catalog data from a search with no matches. Offer applicable national standards under their own names when available. Production coverage by state still needs an inventory. |
| Math and science notation | The print path handles squares, cubes, four common chemical formulas and authored Unicode. Higher powers, grouped exponents, logarithm bases and other chemical formulas can remain raw or be partly transformed. Five graph families already support restricted domains, overlays and plotted features. | Build 4 covers expressions in questions, keys and exports. Additional graph families and discipline-specific schematics are separate work. |
| Science figures | Four diagrams have approved anchors. Six Biology candidates await an anchor check. Tables, Punnett squares and other structured figures are available. | Keep the candidates staged until a person checks their anchors. The parallel science-drawings branch (Phase 173) already serves teaching slides as well as sheets. Work on guide and deck imagery and longer tutorials was also underway (Phase 174). Recheck its merge status before changing those surfaces. Exact circuits, force diagrams and chemical structures need validated geometry. |
| Guides and decks | The guide uses teal except in ink-saver mode. Its two-illustration limit applies to generated artwork alongside structured figures. Teaching slides can illustrate the first eligible slide. The student deck uses a different teal, a short introductory tutorial, worked examples and practice, and at most one newly generated question scene. | Review a guide and both kinds of deck from the visual branch with teachers. Check the closing copy and the clarity of each worked example. The sample student deck had 19 slides and eight example/practice pairs. |
| Formats and periods | Grade 9 uses Field Notes and grades 10–12 use Academic. The same saved sheet and key can be used across periods for free. Difficulty controls adjust the work. Section setup captures period and grade. The existing lab activity and lab report renderers are available outside ordinary Studio Create. | Ask teachers about style consistency across a mixed-grade course, labs, DBQs, essays and unit exams. A section track such as Honors or AP is a separate choice from scaffolding. Copying an approved week and deciding whether later changes travel with it belong to Build 7. |

Ohio Algebra 1 and Geometry are candidates for a print pilot. For each pair ask, **“What would you have to fix before using this tomorrow?”** The two teacher reviews determine classroom readiness.

The sample set came through Create's own route at commit `dabc355`, using production's models and one message per sheet. Three sheets are for Algebra 1 (grade 9), three for Geometry and three for Biology (grade 10). They cost 61 cents in all and took 69 to 167 seconds each. The sample inventory is in `review_set/high_school/README.md` in Brian's original local checkout. The handoff below gives its absolute path.

| | State |
|---|---|
| Classes for grades 9 to 12 | Work today. Four 9-12 pedagogy packs, the field notes look for grades 7-9 and the academic look for 10-12 (Phase 87). |
| Writing and keys | All nine passed automated QA on the first try. Claude reviewed 90 key answers and reported no wrong answers. The subject teachers will judge accuracy against the printed questions, grade level, and classroom readiness. |
| Standards | All six math sheets and two of the three Biology sheets received Ohio codes. Sheet 07 on mitosis received none. Short imported headings such as “Cellular processes” are one possible explanation. The Biology review will identify which high-school expectation, if any, the sheet assesses. |
| Math on the page | Typed, and two different ways: `y = 1/2(x + 1)^2 - 1` on one sheet, x² on another. The quadratic formula is one line of text. `6CO2 + 6H2O` has no subscripts. |
| Line breaks | Lost. A system prints as `y = x + 1 y = -x + 5`; choices A, B, C run into the question. |
| Graphs | Blank grids: no numbers, half the page wide, two to a page (6 pages for 10 questions). The key prints the same empty grid and never draws the graph. The grid can draw points and straight lines, not curves. |
| Geometry | Ten proofs and ten circle problems with no figure. The trig sheet draws triangles; on one, the side labels contradict the key, and the checker called it minor. |
| Room to work | One line under a proof or a quadratic formula problem. Proofs print two across. |
| Biology drawings | Word boxes with arrows. No cell drawings, no Punnett square on the Punnett square sheet. |
| The course | Unknown to Lulia. The header says "Grade 9 · Math". Curriculum would offer the Algebra 1 class all 173 high school math standards in 21 units (vectors and matrices included), and the Biology class 214 standards in 35 units from seven science courses. |
| One plan for several periods | Not there. Each period is a class with its own week. Any finished sheet and key can be reused across periods for free. A mixed scanned stack sorts by class (Phase 54). |
| Grading multi-step work | Part credit exists (full, partial, none; two-part questions in halves). Reading lines of handwritten algebra has never been measured. |

Sizes below: **S** is part of one phase, **M** is one phase, **L** is several.

## Early teacher review of the original nine sheets and keys

Brian gives one high-school math teacher sheets 01–06 (Algebra 1 and Geometry) and one Biology teacher sheets 07–09. Give each teacher both `PRINT_student_copies.pdf` and `PRINT_answer_keys.pdf` in the original checkout’s `review_set/high_school/` directory. The sheet numbers appear on both packets. Have teachers mark the pages before showing them QA scores, proposed fixes, or mockups.

Ask, **“Would you hand this out tomorrow as printed? What would you have to fix first?”** Record one row per sheet using the fields below. For Biology 07, also record the high-school expectation the questions assess, or the prerequisite the teacher would use them to review.

| Sheet and topic | Would hand out as printed? | Course-level, prerequisite review, or unsuitable? | Is the key accurate for the printed questions? | First page or question to change | Edit the teacher would have to make |
|---|---|---|---|---|---|
| 01 · Graphing quadratics in vertex form | | | | | |
| 02 · Systems of linear equations | | | | | |
| 03 · Quadratic formula | | | | | |
| 04 · Triangle congruence proofs | | | | | |
| 05 · Right-triangle trigonometry | | | | | |
| 06 · Inscribed angles and arcs | | | | | |
| 07 · Mitosis and the cell cycle | | | | | |
| 08 · Punnett squares | | | | | |
| 09 · Photosynthesis and cellular respiration | | | | | |

After the worksheet review, show the math teacher Gemini's Course Hub. Ask whether copying an approved week to selected periods would save enough prep, or whether later edits must also reach those periods. Record the answer under Build 7. The local mockup is `%USERPROFILE%\.gemini\antigravity\scratch\lulia-gemini-lab\ui_mockups\hs_1_course_hub.html`.

Confirmed print fixes and the eight untried outputs can start while Brian lines up reviewers. Use their marked pages to prioritize the larger graph, geometry, and Biology builds. Keep this first set of nine verdicts for comparison at Gate A.

## Part 1: small fixes

Start with confirmed print defects that also cost grades 6–8 teaching time. Use stored sheets for rendering changes and fresh Create runs for fixes 6, 7, 9, 11 and 12. The checks below cover both.

| # | Fix | Today | Where it changes | Helps 6-8 |
|---|---|---|---|---|
| 1 | Keep line breaks | Sheet 02 Q1 stores two equations on separate lines. The page runs them together. | Preserve authored breaks in stems and worked steps through the template and export text paths. Each equation gets its own line in the PDF and Word copy. | Yes |
| 2 | Choices on their own lines | Some choices come from an options list. Sheet 06 Q1 already has A, B and C in the stem with no such list. | Lay out both forms with one choice per line. Preserve the structured options for interactive use, existing picture choices, and ordinary prose. | Yes |
| 3 | Numbers on the grid | No tick numbers, no x or y. | `visual_renderer._render_coordinate_grid`. | Yes |
| 4 | Grids that use the page | Ten grids take six pages. | Size graph-only items two across when the numbered grid supplies the workspace. Keep the axes legible at print size. | Yes |
| 5 | Room to work without asking | Proofs and quadratic-formula problems got a single answer line. The fractions layout gave the Punnett sheet work boxes. | Use the content to select `layout.work_space` (decision 33). In grades 6–12, give a proof, multi-step calculation, or written justification a full-width work area, including when it follows a graph. A short response read from the grid can stay beside it. | Yes |
| 6 | The key shows points and straight lines | The systems key repeats the student's empty grid. | Have the writer supply `answer_points` and `answer_lines` on a `coordinate_grid`. Draw them on the key through `reveal`. Include the fields in the schema, `printed_view`, and judge's checks. Build 1 supplies curves. | Yes |
| 7 | One way to write math, for now | Carets on one sheet, x² on the next. | The writer is told: x², `(1/2)(x + 1)²`, subscripts in chemical formulas. Code tidies `^2` and `^3`, and a closed list of formulas (CO₂, H₂O, O₂, C₆H₁₂O₆). Never a blanket rule: "G1 phase" must stay G1. | Yes |
| 8 | Triangle labels and orientation | Sheet 05 Q1 prints AC opposite A while the key says BC. The stored figure mixes vertex letters and an angle measure. The writer and page also use opposite y directions. | Keep vertex names distinct from angle annotations and numeric side lengths. Derive named edges from their endpoints and map y upward. For the old figure check that BC is printed opposite A, the right-angle mark is at the right vertex, and numeric lengths on Q2 survive. Flag inconsistent labels. | Yes |
| 9 | A Punnett square | None. | A new `punnett_square` drawing: the parents' alleles on the edges, empty boxes for the student, filled on the key. Schema, `printed_view`, the judge's list, the refiner. Needs fresh sheets. | Grade 7-8 science |
| 10 | Diagram labels that do not break mid-word | "Light-dependen / t reactions". | `mermaid_renderer`: Lulia breaks long labels at spaces and hyphens itself. | Yes |
| 11 | Name the course, and sin, cos, tan | "Grade 9 · Math". The student copy writes "sine A"; the key writes sin. | `sheet_looks._eyebrow`: for grades 9 to 12 the class's name is the line over the title until Part 2's course field exists. Find why the student copy spells the ratios out, and let 9-12 abbreviate. | No |
| 12 | Grade-level science reasoning and plausible data | Sheet 09 Q6 asks for 8 − 2. Q7 gives 3 mg CO₂ per mg of glucose, more than complete respiration of that glucose can yield (about 1.47 mg). QA flagged the error as minor and approved the sheet. Q8 already asks for a claim supported by values. | Give the science writer and checker two independent tests. The task should require reasoning appropriate to the course, and the numbers, units, and key should support a scientifically defensible conclusion. Use Q7 to test that a confirmed contradiction triggers revision. | No |

### How to verify Part 1

- **Stored student and key PDFs.** Render the nine saved assignments on the base and candidate revisions with identical inputs and original work orders. Compare the visible text and pages at print size. Check equation and choice breaks (1–2), numbered axes and the ten-question graphing sheet's three-page maximum (3–4), writing space for calculations and proofs (5), notation and triangle labels (7–8), and whole diagram labels (10). On sheet 02, compare an item solved on the grid with one requiring written substitution. Check sheet 09's chemical subscripts and that “G1 phase” stays intact.
- **Fresh Create downloads.** Use the normal Create flow. For an ordinary worksheet, save the student PDF through the class print dialog and download the teacher key. For 6, graph a system on blank numbered student axes and check both lines and their intersection on the key. For 7 and 11, compare notation, trig abbreviations, and the course header across copies. For 9, check the parents' alleles, empty student cells, and filled key. For 12, check both the reasoning and the physical meaning of the data, then rescore the saved Q7 defect and a scientifically valid control. Inspect the returned QA verdict as well as the printed page.
- **Exports.** Open a Word copy of sheet 02 Q1 and sheet 06 Q1. Each equation and each lettered choice should occupy its own line. Check the corresponding content in PowerPoint and the affected Google Docs and Slides exports. On a Google Form made from a quiz with structured options, each choice should appear once, with its original answer mapping. Include a picture-choice question and a quiz with choices beside a visual.
- **K–5 baseline.** Compare the 24 stored printable sheet fixtures on both revisions, using identical content, template, theme, work order, and available rubric inputs. Check page count, visible text, and placement, including picture choices and numeric polygon labels. The four decks are separate fixtures. The old sheet JSON omits the separate rubric, which can also affect points on a student quiz. If matching rubric records are unavailable, report which historical key or point comparisons could not be verified.

### Eight additional Algebra 1 outputs

All eight were inspected on December 6 in a disposable Ohio grade 9 Algebra 1 class. The Create request in each case named the format and asked for “solving systems of two linear equations by graphing and substitution.” The print checks used the class master and teacher key. Both PowerPoints were opened and rendered. The planning checks inspected the responses used by the teacher screens.

| Output | What the teacher received and what the check found |
|---|---|
| Quiz and key | Fifteen questions, five student pages and four key pages. On student page 1, Q3 has blank axes. The key draws both lines and their intersection at (1, 2). Q5 originally ran A, B and C together after a system. Reprinting the same questions after the fix put each choice on its own line on both copies. |
| Teaching slides | Eleven slides. Slide 3 plots the worked intersection, slide 7 checks (3, 7) in both equations, and slides 8–11 provide practice and a closing check. |
| Student slides | Nineteen editable slides with eight worked-example/practice pairs. Slide 4 shows the system on separate lines with space for the student’s work and final answer. The first generation failed its tutorial check. A fresh request produced this complete deck. A regression also covers the case where distinct systems share the first coefficient. |
| Study guide | Four pages each for students and teachers, with vocabulary, a worked example, ten questions and a self-check. The stored Q3 on page 2 reproduced the quiz’s inline-choice defect. The reprint separates A, B and C. |
| Exit ticket | Four questions and one page per copy. For Q2, the student graphs two equations and the key shows their intersection at (1, 2). |
| Teacher guide | The initial free-text request produced a worksheet. After correcting Create’s routing, the same wording produced a two-page teacher PDF. Page 1 gives the board sequence and page 2 covers a likely mistake and guided-practice answers. |
| Next Week preview | Five dated lessons for December 7–11, progressing from graphing through substitution to a mixed-method assessment. With only the topic note supplied, the rationale explicitly calls the Common Core alignments inferred. |
| Curriculum, one unit | In the unit picker, choose Ohio, **Reasoning With Equations And Inequalities**, then generate that unit. The saved six-week unit contains 13 standards, including (+)A.REI.8 and (+)A.REI.9, and explicitly teaches matrix methods. This reproduces the course selection problem addressed by the joint Builds 5 and 6 plan. |

Seen on the nine sheets and not planned, because they are small: every question on the Punnett sheet opens with the same sentence; the cycle diagram on sheet 07 draws its return arrow oddly.

### Implementation and review evidence

The graph, geometry and print changes were exercised on a branch from `dabc355`. With identical stored inputs the ten-grid quadratic worksheet fell from six student pages to three, and its reprinted key also fit three pages. The class-coded, freshly written worksheets have different questions and page counts. On fresh sheet 01 Q10 the plotted projectile now stops at both stated endpoints. On sheet 02 the answer key shows both lines and the intersection. The geometry prints include congruence marks (04 Q1), the correct side opposite A (05 Q1), and the named intercepted arc (06 Q1).

The biology review used a candidate-only catalog in the disposable stack. Sheet 07 Q2 uses a mitosis drawing, sheet 08 prints four Punnett squares with blank student cells and filled keys, and sheet 09 Q4 uses a chloroplast drawing. Q7–8 on the regenerated 09 require students to interpret oxygen data. The original respiration Q7 was rejected on rescore and the corrected 1.4 mg/mg control passed. Two additional intact worksheets passed the stored-sheet checker, which rejected all five damaged variants. The six new illustrations and their proposed callouts still need a person to approve the anchors before catalog activation.

All 24 K–5 fixtures were compared as both student and key, using the same available inputs on each revision. Their historical separate rubrics were unavailable, so this comparison cannot establish the historical quiz points. Saved sheets 02 and 06 were also checked in native Word and PowerPoint files and in recorded Google Docs, Slides and Forms requests. The Google service itself was outside this offline export check.

The run directory on Brian’s workstation is `D:\Codex\Staging\Lulia\high-school-20261206`. It contains `pinned-base/` and `pinned-candidate/` for the final fixed-font comparison, `eight-candidate/` and `quality-review/` for the additional outputs, `office-check/` for exports, `biology-art/anchor-review.png` for checking the proposed anchors, and `gate-a/Gate-A-student.pdf` (39 pages) and `gate-a/Gate-A-key.pdf` (36 pages) for the regenerated packets. Each packet has nine bookmarks and matching sheet numbers. The original packets remain the inputs to the early review. The final 07 and 09 reprints used the same content and answers in an equivalent disposable Biology class after the initial review login expired.

## Part 2: builds

Builds 1–3 supplied the changes for the nine regenerated pairs. Use the math and Biology teachers’ marked pages to prioritize further revisions. The six Biology candidates still need human anchor approval.

### Build 1. Graphs of functions (M)

The grid learns curves. The writer never sends a formula for code to work out: it picks a family from a closed list and gives numbers (linear: slope and intercept; quadratic: a, h, k; then absolute value, exponential, square root), and code draws the curve, the vertex, the intercepts and the axis of symmetry it is asked to mark. A shaded side for inequalities. A "graph it yourself" question keeps an empty numbered grid for the student and the curve on the key only.

- Same rules as every drawing (decision 21): structured JSON in, inline SVG out, restyled only through the look hooks, pictures in Word and PowerPoint for free.
- Helps grade 8 (linear functions) at once.
- **Print check.** Generate the topics of sheets 01 and 02 through Create and download both PDFs. For a graph-it-yourself quadratic such as `y = −2(x − 3)² + 8`, the student gets numbered axes with room to draw. The key plots the curve from the same parameters, with vertex (3, 8) and x-intercepts (1, 0) and (5, 0). Check these on the printed scale. On the systems sheet, check that the drawn intersection agrees with the worked solution.

### Build 2. Geometry figures (L, in three pieces)

1. **Triangles.** Sides and angles given as numbers; code works out the shape to scale. Tick marks for equal sides, arcs for equal angles, the right-angle box, two triangles side by side for congruence. Side names always come from the corners.
2. **Circles.** Points placed by angle, chords, radii, a tangent, central and inscribed angles, the arc between two points.
3. **Lines.** Two lines crossed by a third, segments that cross at a point.

Then the checker learns that a geometry question which names a figure and prints none goes back (`_detect_missing_visuals`, a fixed rule). Not before: the writer cannot draw them yet.

- **Done when:** sheets 04, 05 and 06 made again have a figure wherever a teacher would draw one, and no figure contradicts its key.

### Build 3. Biology drawings (M, then ongoing)

The diagram library grows the way it was built in Phase 48: drawn once, offline, looked at by a person, each part's anchor placed by hand, labels drawn by code. First six, chosen for the Biology sheets above: animal cell, the phases of mitosis as a strip, DNA, the cell membrane, a chloroplast, a mitochondrion. Phase 48 cost about 30 cents a drawing.

Gemini's lab reports placing anchors automatically for two drawings. That is its own report, not checked. If it is tried, a person still looks at every anchor before a drawing is kept.

- **Done when:** sheets 07 and 09 made again use a real drawing where they now print word boxes.

### Gate A — teacher review of regenerated sheets and keys

After Part 1 and Builds 1–3, generate fresh worksheets on all nine original topics through Create. Use the same class settings and request wording as the baseline. Download and print each student PDF and its matching key. Keep these nine pairs separate from the originals.

Invite the same math and Biology teachers where possible, with the same subject split and the same review questions. Have them mark the new pairs first. Then compare the two verdicts for each topic and record which edits disappeared, which are still needed, and which problems are new. A fresh question may differ from the original, so compare the teacher's work at the topic level.

Gate A stays open for the math and Biology teachers’ verdicts on the regenerated pairs. Brian authorized the standards fix first and Build 4 next while this review is pending. Builds 5 and 6 have merged. Keep the original nine pairs as the early-review baseline.

### Build 4. Typeset math (L)

The implementation uses inline, explicitly marked LaTeX in the existing editable question, choice, worked-step and key text. For example, `\(\frac{x+1}{x-1}\)` prints as a stacked fraction, and `\(\ce{SO4^2-}\)` prints sulfate with a subscript and superscript. Ordinary dollar amounts, prose and identifiers such as G1 retain their meaning. The editor retains the source. Unsupported expressions remain readable as entered.

**Engine trial, December 6.** Native MathML and KaTeX 0.16.22 both printed the fraction, full radical and sulfate charge in Lulia’s Chromium 131 image. Both could produce pictures for Office. Median time for the warm page, PDF and one picture over four runs was 756 ms for native and 777 ms for KaTeX, with overlapping ranges. We chose native MathML because the print and image paths can share it without shipping a second rendering engine or font bundle. [Chromium MathML support](https://developer.chrome.com/blog/new-in-chrome-109/#mathml-core-support) · [KaTeX browser assets](https://katex.org/docs/browser.html)

**Scope.** The typesetter draws notation. Graph families, new artwork, Biology anchor approval, symbolic grading and advanced physics diagrams have their own acceptance cases. Build 4 uses the existing guide/deck layouts and image pipeline. The Phase 173–174 owners retain the visual changes described in the audit. A three-way comparison with their local work merged the overlapping Python paths cleanly. Keep both sets of phase entries when reconciling the changelog and project guide.

- **How math is stored:** inside the question's words, between markers, in a small set of LaTeX. Everything else about the content JSON stays as it is (decision 27).
- **One function turns it into what each place needs:** typeset for the page and the PDF, plain text (x², √) for a Google Form, a game read aloud and the grader, a picture for Word, PowerPoint and Slides, the way drawings already travel (`visual_images`).
- **Verification.** Use the same marked content for the printed student sheet and key, the editable export, and the textual answer. Check grouped numerators and denominators, radical extent, ion charge, choice mapping and teacher-only solutions. Include an unmarked elementary sheet and currency as controls.
- **Everything it touches:** the writer's schema and the refine prompt, the sheet editor (how a teacher types math), `printed_view` for the checker, the grading key, Word, PowerPoint, Google Docs, Slides and Forms, student slides, teaching slides, the teacher guide's `equation_check`.

**Offline acceptance evidence.** An Algebra 2 worksheet and key, and a chemistry worksheet and key, each fit on one page. The algebra key shows the quadratic formula, a fraction over a radical, a logarithm base and a worked power. Chemistry covers a parenthesized group, an ion charge and a balanced equation. The Word exports embed equation pictures and their reading text. In desktop Word, fractions, groups and ion charges sit on the baseline of the prose beside them after each equation image is lowered by its measured descent.

**Review, December 6.** The first proofs had four faults, now fixed. Chemistry printed a gap after every subscript ("H₂ SO₄"), because the image had no font with math metrics; it now installs TeX Gyre Termes Math, and brackets are kept from stretching in it. Word's own Save as PDF drew a line's words wider than Word laid them out (about 0.7 pt more a space) while the equation pictures stayed where Word put them, so the white picture hid the ", " before "SO₄²⁻". The pictures are now transparent, and a Word file with equation pictures turns kerning on, as every file Word makes itself does, which makes Word's PDF agree with its layout: measured in Word 365, the comma sat 4.4 pt under the equation and now ends 2.4 to 3.4 pt before it, one space. Slides and teacher guides now get the same LaTeX check as sheets. Unsupported LaTeX printed as written; the checker now sends such a sheet back (decision 92). A key such as x = ¾ or 2½ was no longer marked by rule; it is again, and a mixed number reads "2 1/2" in plain text. The Forms request contains plain text. The student and teacher PowerPoint proofs were opened in desktop PowerPoint. The student slide keeps its writable response boxes and the teacher slide shows the solution. The Google checks exercise the exported Office bytes and Forms request offline. The examples are in `D:\Codex\Staging\Lulia\studio-standards-math\print-proof\`; they are engineering proofs and the Gate A packets remain the nine regenerated pairs.

<a id="build-5-a-course-m-to-l"></a>
<a id="build-6-academic-studio-the-words-and-the-look-s-to-m"></a>

### Builds 5 and 6 together — High School Studio

**Product decision.** During onboarding the teacher chooses **K–8** or **High School Studio**. A Studio teacher lands on their courses and periods at sign-in. Opening a different period or choosing an earlier-grade skill in Create keeps them in Studio. Build 5 supplies course and section data. Build 6 uses that data for onboarding, navigation and Create. Build and verify them as one teacher workflow while the regenerated worksheets are with reviewers.

#### Studio implementation and review

The Studio branch implements the joint workflow in phase 171. The authenticated profile stores the environment. A course groups existing class IDs by period and shares its standards across them. Choose **Curriculum → State Standards → Edit course standards** to change the catalog used for future work. Teachers can select their own scope for courses without a published preset. Ohio Algebra 1 and Geometry use the state’s course matrix, including its individual indicators. Ohio science uses named course strands. [Ohio mathematics standards by course](https://education.ohio.gov/Topics/Learning-in-Ohio/Mathematics/Ohio-s-Learning-Standards-in-Mathematics)

The December 6 disposable Ohio classroom produced an Algebra 1 equations unit with nine standards, a five-day preview covering A.REI.5 and A.REI.6.a, and a 13-unit year plan covering all 48 course defaults. A grade 9 Period 2 problem set assessed Ohio grade 7 standard 7.RP.2. Both two-page PDFs were reopened and checked. Period 4 had no assignment and kept the same Algebra 1 defaults.

K–8 and High School Studio teachers can add as many classes, courses and periods as they teach, on every plan. Each teacher has one available credit balance across them all. Generating new work uses its listed credit cost once. A teacher can use that finished version and its key in another period, choose a date there, and print again for free, even with zero credits. A generated revision has its own cost. When Lulia prepares a draft automatically, the teacher spends credits only if they keep it or print it for the first time.

In a billing-enabled Studio test, a teacher started with one credit and generated a four-question problem set for Period 2. Create and Billing both showed zero after the single charge. The teacher used the saved sheet in Period 4 for December 9 while Period 2 kept December 7. Both periods had the same assignment ID and answer key. Repeated saves and coded prints for both periods kept the balance at zero. A new generation request at zero created no assignment and no charge.

#### Onboarding walkthrough

On the welcome screen the teacher chooses a workspace and confirms their name and state. School name is optional.

- **K–8.** Choose a grade, subject and name for each class, or skip class setup. After saving, a teacher who closes the browser can continue with the saved classes. Finish opens Today for a teacher with classes. Create opens with the selected class and uses the Worksheet label.
- **High School Studio.** Name a course, choose its subject, and add the grade and period for each section. Save the courses, then open the Courses and periods hub. Selecting a period opens that section’s materials, Create and Grades. A teacher can select a K–8 standard in Create while keeping the high-school period.
- **Returning teachers.** Signing in again opens the teacher’s chosen workspace. An unfinished account resumes setup, and password recovery follows the same routing rules as sign-in.

#### Implementation order and acceptance checks

- [x] **1. Save the environment choice on the teacher account.** Present the choice before class setup, return it with the authenticated teacher profile, and use it to route sign-in and refresh. K–8 leads to its existing class setup. Studio asks “What courses do you teach?” and then “Which periods or sections?” Existing teachers can choose Studio and link their existing classes. Preserve their current entry flow until they choose. Test both onboarding paths, an interrupted setup, and a returning Studio teacher signing in on a second device.
- [x] **2. Create a course once and attach its periods.** A teacher-owned course has a stable ID, name and subject. Each section uses the existing class ID, grade and period and belongs to one of that teacher’s courses. Onboarding can add Algebra 1 once with Periods 2 and 4, or attach existing Algebra 1 classes to those periods. Save the course and sections together so retrying setup creates each once. Preserve existing roster, calendar, gradebook, print and Google Classroom links. Check that opening Period 2 shows only its own records and that another teacher cannot attach or open either section. With billing enabled and a zero balance, add more than eight K–8 classes or Studio periods. Verify that a retry keeps each class once.
- [x] **3. Open Studio on courses and periods.** The Studio home groups periods under each course. Selecting **Algebra 1 → Period 2** opens that section’s materials, planning and grades, with the course and period visible. Keep the selected section on Create and on return from a material. Use the quieter Retro Earth look and high-school terms such as Bell ringer and Problem set. Use Lab for an actual lab activity. Test switching between two periods of the same course and verify the K–8 home and material labels for a K–8 account. Shared assignment, printing and grading services continue to use the selected class.
- [x] **4. Scope planning to the course.** Give Curriculum, Next Week, the year plan and Create the teacher-reviewed course standards by default. Use Ohio’s course groups where the state supplies them. For math, provide a maintained, editable mapping and retain teacher-authored units and uploaded pacing guides. Generate the Ohio Algebra 1 equations unit again and verify its default omits the matrix standards previously observed. Then generate a week and a year from the same course. Show the course name on sheets and in the gradebook.
- [x] **5. Let Create browse K–8 standards for a single assignment.** Alongside the course default, offer **Browse all grades**. Use the teacher’s state and selected subject, let the teacher choose a grade from K through 8, and show each result’s code, description and grade. If the catalog has no match, let the teacher change the search. Resolve the selected state standard by its catalog ID and framework so a matching code in another framework cannot replace it. Carry that selection into generation, QA, the saved assignment and later edits. The skill determines what students practice. The section’s grade determines the audience, examples and print style. Starting a new assignment returns to the course defaults.
- [x] **6. Verify the complete teacher journey.** Onboard an Ohio teacher into Studio with grade 9 Algebra 1, Periods 2 and 4. In Period 2, select a grade 7 proportional-relationships standard, make a problem set, review its key, and assign it. Reopen and print both copies. Verify the task assesses the selected grade 7 standard, the published alignment identifies it accurately, and the presentation suits ninth graders. The assignment belongs to Period 2. Period 4’s materials and the Algebra 1 course plan are intact. Open Create again and confirm Algebra 1 standards appear first.

#### Standards follow-up after the audit

An Ohio preset still starts with its reviewed course scope. For other courses, open **Course standards** from Studio, Create or planning. The editor offers high-school rows for this subject in the selected state. Suggestions use the imported course strand or identifiable standard codes, and the teacher reviews and saves the selection. Where that state and subject have no usable high-school rows, a teacher can explicitly adopt loaded national rows from the named framework. A course with neither source can still use the teacher’s own curriculum. A saved choice is shared by the course’s periods. K–8 prerequisite choices remain specific to the assignment.

#### Implementation references

| Area | Starting points |
|---|---|
| Teacher choice and section setup | `dashboard/src/app/onboarding/page.jsx`, `dashboard/src/lib/onboardingClasses.mjs`, `src/lms_agents/routers/onboarding.py`, `src/lms_agents/routers/classes.py`. Add an Alembic migration for the teacher choice, courses and section links. Extend `tests/test_onboarding_classes.py` for existing accounts, retries and multiple periods. |
| Studio navigation | `dashboard/src/components/AuthContext.jsx` supplies the teacher profile. `dashboard/src/components/ClassContext.jsx` and `dashboard/src/lib/classRoutes.mjs` keep routes scoped to the open section. Reuse `dashboard/src/lib/materialKinds.mjs` and `src/lms_agents/tools/class_materials.py` for material names. Extend `tests/test_class_environments.py` for section isolation. |
| Course planning | `src/lms_agents/tools/curriculum_units.py`, `src/lms_agents/routers/next_week.py`, `src/lms_agents/tools/year_plan.py`. Exercise the same mapping through the Curriculum unit picker, Next Week preview and year plan. |
| Assignment standards | `dashboard/src/app/create/page.jsx`, `dashboard/src/components/StandardsPickerModal.jsx`, `src/lms_agents/routers/standards.py`, and `src/lms_agents/tools/create_orchestrator.py`. The existing typed-code path can pin a different grade. Keep Curriculum’s `from_standard` action scoped to the class and carry an explicit catalog selection through Create’s work order into `src/lms_agents/crews/assignment_crew.py`. |

**Evidence for the course mapping.** The Ohio high-school math import has 2,656 rows grouped by category. About a fifth carry Ohio course marks such as A1, G and A2 in their wording. Ohio science includes course groups and some short Biology headings. Compare the state elaboration with the Biology teacher’s verdict on sheet 07 before assigning a high-school code. Mitosis is also a grade 6 expectation and may be a deliberate prerequisite choice in Studio. [Ohio science standards, 6.LS.2](https://education.ohio.gov/getattachment/Topics/Learning-in-Ohio/Science/Ohios-Learning-Standards-and-MC/SciFinalStandardsMC060719.pdf#page=147)

**Scope of the mockups.** Course and period setup belongs here. Copying an approved week across periods belongs to Build 7, and step-level rubric grading belongs to Build 8. Gemini’s STEM preview shows a hand-authored curve and illustrative SymPy and QA badges. Its On-Level view also exposes Honors content. When variants are introduced, verify the initially selected version and both switch directions in the student sheet, key and downloads.

### Build 7. One plan for several periods (L)

- **Early Course Hub feedback (pending).** Record the math teacher's answer about copying a week versus keeping later edits linked, plus one example from their own periods. The mockup's print and sync buttons illustrate the idea. Measure the value by the prep this teacher could reuse.
- **First step (M):** "Use this week for my other periods". The approved week and its sheets are shared with the teacher's other classes of the same course. Each class keeps its own check-in, calendar, prints and gradebook, so a period that falls behind drifts by itself. Printing and scanning already cope: one sheet prints for several classes, and the code on each paper says whose it is.
- **Later, only if teachers ask:** classes that stay linked, so a change to the plan reaches every period.
- **Acceptance case.** Copy an approved week to selected periods, then postpone Tuesday's lesson to Wednesday in one period after an assembly. Verify the other periods keep their dates, the Honors section gets its intended materials, and each class keeps its own prints, check-ins, and grades.
- A sixth grade teacher with three math periods needs this as much as a high school teacher.
- **Credit rule for Build 7.** Reusing an existing week’s finished materials in five periods draws no additional credits. Each period keeps its own schedule and gradebook. Generating new material for one period uses the teacher’s shared balance. Whole-week copying still awaits the Course Hub review.

### Build 8. Grading multi-step work (L, measured first)

1. **Measure before building anything.** Run `scripts/grader_bakeoff.py` on real handwritten algebra with marks supplied by a high-school teacher. Include valid alternative methods, partially correct work, and ambiguous handwriting. Count wrong grades that pass without a flag first (decision 38). Compare credit and flags against the teacher's marks. If the reader cannot read worked algebra reliably, stop here.
2. **A question in rows.** The key gives a multi-step question its steps and their points. The judge marks each row full, partial or none; code adds them up. A model never picks a score (decision 38), and every paper is a draft until the teacher approves it (decision 40).
3. **Review shows the rows** beside the scan and uses the existing teacher approval flow. Change a row's points, then verify that the displayed total, approval action, and saved grade all agree before moving to the next paper. Gemini's demo updates the total while its approval button still says 4.5/6. Its confidence percentages and “38 quizzes in four minutes” are illustrative. Measure review time on teacher-marked papers once the accuracy check passes.

## Later, and not in this plan

- Canvas and Schoology for grades out: each is a row in `school_gradebook.SYSTEMS` (decision 55), when a teacher who uses one asks.
- Lab reports, document-based questions and essay rubrics. The old `lab_report` and `lab_activity` templates exist but Create does not offer them and they do not wear the grade looks.
- High school English and social studies. They need real passages and primary sources, which is its own problem.
- Chemistry structures, circuit diagrams, free-body diagrams: each its own library, after Biology.
- Checking keys with SymPy. Claude's review of 90 answers and the mockup's verification badge do not establish the value of a symbolic checker. Revisit if teacher-marked examples show algebraic errors it could catch.
- A Gemini model as the checker. Lulia's rule is to measure a judge on stored and broken sheets before moving it (decision 35), and a change of provider for one role is Brian's decision (decision 1).

## What it costs to find out

| Step | Cost |
|---|---|
| The sample set | 61 cents (done) |
| Early teacher review and offline rerenders | Existing content and keys. No model charge. Allow time for printing and for both teachers to mark their subjects. |
| Fresh sheets after each build | Estimated at about 7 cents a sheet from the original nine |
| Eight untried outputs | Rough estimate of 50 cents. Record actual usage by output. |
| Six Biology drawings | Estimated at about $2 using Phase 48's price |
| Gate A | Estimated under $1 for the nine regenerated worksheets, plus printing and the teachers' second review |

## For whoever builds this

Written so another agent or a person can start without the conversation this plan came from.

**Rules**

- Read `CLAUDE.md` first. Decisions 21, 27, 28, 33, 34 and 35 bind every fix in Part 1: drawings are structured JSON drawn by code, a look reaches a drawing only through CSS, layout is a function of the content, a new field needs its schema line and its place in `printed_view` and the judge's list, and a mechanical defect is a fixed rule.
- Work in a new worktree from `origin/main`. `C:\GitHub\lulia` is behind `origin/main` and holds other sessions' uncommitted files: do not switch its branch, pull into it or commit there. This plan first existed there as an untracked file. The high-school print PR includes the revised copy. The original local evidence and tools are still outside git.
- The repository is public. Open a pull request; never push to `main`. Brian starts every release himself.
- Each phase gets tests in `tests/`, a row in `CLAUDE.md`'s phase table and an entry in `CHANGELOG.md`. Take the next free phase number from `CHANGELOG.md` when you start (167 was the newest on 2026-12-05).
- Do not write to the main local database (`lulia-db-1`; it is at alembic 0018 and its API is stopped). Leave the other running stacks alone (`lulia-ci-plan-*`, `lulia-browser-preview-091-*`).
- A change to the checker is measured before it is trusted: `scripts/rescore_stored_sheets.py`, normal and `--broken`.
- Keep **Gate A** open for Brian and the subject teachers to decide classroom readiness on the nine regenerated pairs. Use the early review and Gate A feedback to prioritize revisions to Builds 1–3.

**Where the evidence is** (on Brian's machine; `review_set/` is not in git)

`C:\GitHub\lulia\review_set\high_school\` holds the inventory, two original packets, individual sheets, page pictures, tools, and `data/NN_*.json`. Each data file holds the request and assignment, including the content, rubric in `answer_key`, work order, QA report, template ID, and stored HTML.

Treat the original packets, JSON and tools as read-only inputs. Before a new run, verify the designated Toshiba D: volume's identity, availability, and health. Use the project's D: output directory, or a new dated run directory under `D:\Codex\Outputs\` for standalone artifacts. Put new packets, page pictures, review notes, logs and temporary staging there. If the drive is unavailable or unsuitable, pause the run.

**Printing a stored sheet again (no model, no cost)**

For each high-school assignment, call `assignment_crew.render_python_view` with its template, content, stored rubric, theme, and original work order (decision 34). Pass `False` for the student view and `True` for the key. Feed each resulting HTML string to `assignment_pdf.html_to_pdf_bytes`. Use PyMuPDF to count and inspect pages. Downloading an older assignment can return a cached PDF or convert its persisted HTML, so it cannot verify a renderer change. For K–5, use the matched-input checks above and the original PDFs in `review_set/sheets/` for visual reference.

**Making fresh sheets (about 7 cents each)**

The locally saved `review_set/high_school/tools/compose.hs.yml` recipe was assembled after the sample run. It has yet to be verified end to end in that form. Before generation, check its worktree mounts, port, isolated service names, and D: staging. Point host copies and packaging at the new run directory. The recipe's relative `./raw/` would otherwise write into the current directory.

In the isolated stack, `load_shared_data.sh` reads shared standards and passages from the main database and writes to the disposable database. The worksheet driver (`hs_driver.py`, actions `start`, `status`, `collect`) creates a test teacher and three classes, submits the nine original worksheet requests through `POST /create/turns`, and collects their plain PDFs. Check that all nine completed and both variants were saved for each. Exercise the class print dialog separately for the student-facing check. Use the eight checklist items' own entry points for those outputs. Run `hs_package.py` from the D: run directory with its `raw/` inputs there, and give `hs_pages.py` a D: output directory.

**The places in the code** (main at dabc355)

| Fix | Place |
|---|---|
| 1 | `tools/template_renderer.py`, including `_q_block` and the worked example. For Word, inspect `_text` and question paragraphs in `tools/assignment_docx.py`. |
| 2 | `crews/assignment_crew.py` folds structured choices in `fold_unprinted_options`. Also cover the stem rendering path for inline choices such as sheet 06 Q1. `tools/google_exports.py` strips the old folded suffix in `form_plan`. Extend the existing cases in `tests/test_qa_checker.py` and `tests/test_file_quiz.py`. |
| 3, 6 | `tools/visual_renderer.py`: `_render_coordinate_grid` (1081), `KEY_REVEAL_TYPES` and `for_answer_key` (2961) |
| 4, 5 | `tools/template_renderer.py`: `two_column` (814), `page_layout` and `WORK_SPACES` (722-760). The accidental work box is `tools/fraction_worksheet.py` `WORK_SPACE`, reached from `render_worksheet` |
| 7 | A tidy step beside `fold_unprinted_options`; the writer's schema block in `run_content_agent` |
| 8 | `tools/visual_renderer.py` draws labels in `_render_polygon`. Cover vertex identity and angle/length labels in its inputs, and check for contradictory named edges alongside the fixed rules in `crews/assignment_crew.py`. |
| 9 | A new type in `visual_renderer`'s renderer table; `printed_view` (506); `assignment_refiner`'s schema and checks |
| 10 | `tools/mermaid_renderer.py`: `_esc` and `_node_labels` |
| 11 | `tools/sheet_looks.py`: `_eyebrow` (253); `config/pedagogy_packs/subjects/g912_math.yaml` lines 276-281 list "sine" and "cosine" |
| 12 | `config/pedagogy_packs/subjects/g912_science.yaml` for the writer. For QA use the `false_statement` category, judge instructions, and severity handling in `crews/assignment_crew.py`. Rescore the Q7 case and a valid control to verify that a supported correction blocks approval without rejecting sound data. |
| Build 2's rule | `assignment_crew.py`: `_detect_missing_visuals` (454) |

**Examples to test against** (all in `data/`)

- Sheet 02, question 1: the stored text is `Graph the system and write its solution as an ordered pair.\ny = x + 1\ny = -x + 5`.
- Sheet 05, question 1: `{"type": "polygon", "vertices": [[0,0],[4,0],[0,3]], "side_labels": ["AB","BC","AC"], "angle_labels": ["90°","A","C"]}`. The second and third side labels are swapped, and the key's answer is BC.
- Sheet 06 Q1 stores the choices about an inscribed angle directly in `question_text`, with no `options` array. On the printed page, A, B and C should each start on their own line with their original wording and order.
- Sheet 01: every question is `{"type": "coordinate_grid", "x_min": -8, "x_max": 8, "y_min": -8, "y_max": 8}` with stems such as `Graph y = 1/2(x + 1)^2 - 1`.
- Sheet 09, question 2: a `flow_chart` whose first box is "Light-dependent reactions".
- Sheet 09 Q6, Q7 and Q8 are separate cases for subtraction, an implausible yield, and a claim supported by data. Keep the original Q7 checker verdict with the regression.
- Sheet 08: no question has a drawing, and it printed work boxes; sheets 03 and 04 did not.

## Questions for Brian

1. Which high-school math and Biology teachers can mark the original pairs and return for Gate A?
2. When should Builds 7 and 8 start relative to Gate A and the K–8 pilot?
3. Once Studio has courses and periods, should Build 7 copy approved weeks on demand or keep later edits linked?
4. Is Algebra 1, Geometry and Biology the right first three, or would you swap one?
