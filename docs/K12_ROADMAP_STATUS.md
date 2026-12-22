# Lulia K–12 implementation status

December 22, 2026 · Brian’s solo launch

**A phase is done when CI passes for the released code and Brian has tried the phase successfully on his own account on the live site.** Brian is the only tester and reviewer. The [solo launch checklist](SOLO_LAUNCH_CHECKLIST.md) records what to try after each release. No live checks are recorded here yet.

## Release order

1. **[PR 230 · Nationwide standards](https://github.com/bzinkan/Lulia/pull/230)** goes first. Preserve Ohio’s active lists, saved selections and taught marks. Follow the [load procedure](STANDARDS_LOAD.md) only with separate authorization. Brian runs the first checklist on the live site before the second release.
2. **[PR 229 · Lesson Lab](https://github.com/bzinkan/Lulia/pull/229)** follows the standards release. Brian repeats the first checklist, then tries the new lesson and teaching workflows.

The [manual release choices](AWS_DEPLOYMENT_PLAN.md#two-releases-for-the-nationwide-launch) preserve this order after both merges. Choose `standards-230` first and `main` only after the catalog load and Brian’s first live checks. Run the catalog load only with separate authorization. After merge, wait for push CI on the exact main commit and follow the [AWS runbook](AWS_DEPLOYMENT_PLAN.md) when Brian authorizes deployment. A ready PR gives no permission to merge, load production or deploy.

## Launch settings

- **Canvas, Schoology, Moodle and Teams exports stay off.** Leave `LULIA_QTI_PILOT_TEACHERS`, `LULIA_SCHOOLOGY_PILOT_TEACHERS`, `LULIA_MOODLE_PILOT_TEACHERS` and `LULIA_TEAMS_PILOT_TEACHERS` unset or empty. This hides the four choices and disables their direct downloads. Google exports retain their own connection and consent checks.
- **The shared example library stays off.** Leave `LULIA_TEACHING_EXAMPLES_ENABLED` unset or `0`. Even an approved item cannot enter a generation request while the switch is off. Brian can still inspect the offline examples. His saved Library, teaching materials and public lesson previews remain available.
- **Standards spot checks can follow launch.** Keep the imported state copy visibly labeled until a reviewed edition is eligible for a separate switch. Never present a national fallback as state coverage. Use the [staging scoreboard](STANDARDS_LAUNCH.md) for current source gaps and held codes. A state batch decision changes no live data on its own.

## December 22 checks

- The [nationwide comparison](STANDARDS_LAUNCH.md) found 8 single-conflict lists, 343 open source positions and 18 positions without a state or national list. The staging replay matched all 2,652 positions, including Ohio. The [code comparison](standards/december-reader-check.md) identifies nine newly available choices and 14 removals from planning. No saved references were rewritten.
- For an empty home-state list or a list where every code conflicts, **Open My Standards** keeps the current class and opens its uploads. The shortcut was tested at four widths across 60 simulated cases including class switching, errors and retries. It makes no automatic upload or change to taught marks.
- The worksheet editor keeps one preview for up to 30 minutes while open. **Change selection** followed by **Return to preview** preserves linked-copy review progress without a second generation request. A new preview replaces it. Closing the editor or changing the session clears it. Browser tests used simulated API responses across five widths. The full offline benchmark checked 697 planning cases and 5,889 synthetic delivery items.
- The updated [Rhode Island and Oregon forms](STANDARDS_SPOT_CHECKS.md) reflect the new inactive IDs. The other 39 sample records remain unchanged. Mississippi still needs individual checks. A local rehearsal checked 53,912 inactive rows with embeddings and all 85,052 grade placements. No state was approved or activated.
- Estimated usage remains $96.04 against the $100 limit. This includes $95.99 in earlier OpenAI usage and reservations and less than $0.05 for AWS. The three refreshed batches reused 3,085 exact vectors. The 85 new public inputs used 4,685 tokens. Five earlier unsuccessful calls retain their full reserves. No new OpenAI calls were made.

## Phase checks

Use the steps in the [checklist](SOLO_LAUNCH_CHECKLIST.md) for the matching release. The two deferred features stay disabled. Checking their launch behavior does not certify them for later activation.

| Phase | Development evidence | What Brian checks on the live site |
| --- | --- | --- |
| 1. Reliability | [Adapted and student copies](../tests/test_optional_print_copies.py), [assessment checks](../tests/test_package_activity_guidance.py) | Inspect the student copy, adaptation and private key for matching layout, correct answers and points. |
| 2. OpenAI | [Model roles and usage](OPENAI_USAGE_AND_REVIEW.md), [trial history](K12_FIELD_TRIAL.md) | Generate a resource and check its review result and recorded usage. |
| 3. Visual audit | [Screen audit](TEACHER_VISUAL_AUDIT.md), [print tests](../tests/test_resource_print_matrix.py) | Check the worksheet at phone width and in print preview, including answer space and grayscale legibility. |
| 4. Visual generation | [Visual edits](../tests/test_worksheet_visuals.py), [package previews](../tests/test_package_preview.py) | Edit one worksheet visual and compare the question and key with the original. |
| 5. Teaching guidance | [Grade and subject guidance](../tests/test_learning_design.py) covers 12 subjects and four grade bands. | Check the level, terms and teaching examples against the selected class. |
| 6. Examples | [Offline review](../scripts/build_example_review.py) includes 384 teaching drafts and 105 visuals. | Confirm the normal Library and Create work with shared examples off. |
| 7. Preferences | [Class memory](../tests/test_practice_preferences.py) and [slide preferences](../tests/test_class_slide_intro.py) | Save a class preference, override it once and check that other classes keep their own settings. |
| 8. Lessons and units | [Package walkthrough](CREATE_PACKAGES.md), [durable jobs](../tests/test_durable_package.py), [private downloads](../tests/test_lesson_downloads.py) | Make a complete lesson from one request, approve it once and open both ZIPs. |
| 9. Next instruction | [Evidence and reassessment checks](../tests/test_tomorrow_plan.py) | Inspect a follow-up suggestion from approved results or the explanation for insufficient evidence. |
| 10. Standards | [Staging comparison](STANDARDS_LAUNCH.md) covers 2,652 grade and subject positions across 50 states and DC. | Check Ohio, three other states and the return to Ohio after the first release. |
| 11. Destinations | [Forms](../tests/test_google_forms_draft.py), [Office graphics](../tests/test_office_diagrams.py) and [shared science figures](../tests/test_office_science.py) | Check a private Google copy against the student preview. Confirm no post or grade transfer. |
| 12. Additional LMS | [Export controls](../tests/test_assessment_handoffs.py) and [file formats](ASSESSMENT_EXPORT_PILOT.md) | Open a quiz and confirm all four deferred exports are absent. |
| 13. Product experience | Public lessons and [Library previews](../tests/test_library_previews.py) | Try a public example, sign in and find the new lesson in the Library. |
| 14. Release | [CI](../.github/workflows/ci.yml) and [release runbook](AWS_DEPLOYMENT_PLAN.md) | Confirm sign-in and existing work after each release. Record the live results separately. |

## Development evidence

The following checks describe local runs and earlier engineering trials. They do not mark a phase complete. Optional design research, scoring and conversion measurements can continue after launch.

- Teachers can compare original, adapted and ink-saving student pages directly in the Create package sample. The mobile reader presents one copy at a time. A keyboard and layout check covered four lessons at five widths from 320 to 1,340 pixels. It included slide navigation, focus return and answer-key exclusion.
- A private [Moodle gradebook rehearsal](ASSESSMENT_EXPORT_PILOT.md#isolated-moodle-gradebook-rehearsal) saved eight fictional attempts, four corrected grades and four retries.

- Checked Read, Page and Zoom in for all four homepage demos with a keyboard on desktop and phone. All 126 inline and enlarged format checks passed on the locally compiled dashboard. The [Moodle browser rehearsal](ASSESSMENT_EXPORT_PILOT.md#browser-submission-and-gradebook-check) matched eight submissions to CSV and gradebook records. The narrow Moodle page still extended four pixels beyond the screen.

- A print check rendered 192 single-exercise PDFs across all 48 combinations of grade band and subject. Large lined, extra-large boxed, ink-saving and teacher copies kept the exercise on one page. Criteria appeared only on teacher copies. The print regression now measures the extra answer box in Chromium and checks all 48 enlarged student and teacher pairs.

- In 156 fictional K–12 classes, a second five-day rehearsal saved worksheet and slide defaults, used one-time overrides, reset future class settings and approved the original preview. Each package retained its reviewed layout on the intended materials and rejected repeat approval. Planning responses and the job queue were simulated. No student submissions, finished exports or live grades are implied by these checks.

- Added Minnesota and Wisconsin math plus corrected South Carolina social studies. The [public comparison](STANDARDS_REVIEW.md#current-public-development-comparison) cleared 254 disputed lookups across 21 newly conflict-free lists and other lists that still need review. All 464 printed K–8 math codes in these two states are now represented. Teachers can search for a particular code across all reasons for review. The isolated rehearsal matched 54,608 grade placements, with no activation.

- The [standards report](STANDARDS_REVIEW.md#current-public-development-comparison) now compares all 13 Wisconsin science lists. The local replay cleared 170 grade and code disputes in Virginia, Iowa and West Virginia. The conflict view shows totals even without a source. A separate staging rehearsal checked 53,715 grade placements with no picker discrepancies and rolled back every candidate.
- Four fictional Moodle quizzes now have [saved submission and gradebook checks](ASSESSMENT_EXPORT_PILOT.md#moodle-question-bank). Teachers see a reminder to recheck visibility after corrections. School-hosted submissions and grade transfers remain unverified.

- Google Slides round trip, fictional grade 5 science. The two seven-slide imports preserved the passage, illustration and four editable 4.4-inch response boxes. The PDF export confirmed that body text increased from 17 to 24 pt and the section label contrast rose from 3.30 to 15.06 against white. Neither export lost text. The returned PowerPoint files passed local response extraction with and without the original template. These were locally entered fictional answers. No student submission or grade transfer occurred.

- Added 44 grade lists from Alabama, Iowa, New Jersey and Oklahoma. The [nationwide comparison](STANDARDS_REVIEW.md#current-public-development-comparison) records 741 disputed lookups cleared and 117 newly visible. A strict inequality in an Iowa grade 7 example remains under review. No framework was activated.
- Arkansas English now separates named courses when all core identifiers are present. Oregon and Maine science respect the original heading and subject relationships. These checks clear 24 additional lists. All 449 published Arkansas core placements in grades 6–12 remain visible.
- Brian can enlarge all 55 candidate diagrams using a keyboard or touch. Browser checks covered 275 width and diagram combinations, grayscale and print fit. These checks supply no human ratings.

- Washington K–8 math adds nine publication comparisons. Idaho's seven secondary social studies sections require an explicit course choice. Arizona ELA shows grade exceptions with page links. See the [current nationwide comparison](STANDARDS_REVIEW.md#current-public-development-comparison).
- All four sample lessons have a phone reading view. A component test exercised 180 preview states at widths from 320 to 1,440 pixels. The 320-pixel worksheet reading view uses 16-pixel body text.
- A private Google Drive conversion of the fictional microscope lesson preserved the worksheet text and one image in Docs. All five student slides retained their text, four images and three instructional image descriptions. Three response prompts remained editable. The comparison checked ordered text after normalization, image counts and slide descriptions. Google’s one-page worksheet PDF retained all three answer spaces in grayscale. At 1,280 pixels wide the first student deck had a faint name prompt and small paired figure labels. After a second private import, the prompt contrast reached 5.96 to 1 and paired labels were larger. Neither deck had out-of-page text. Physical prints, classroom projection, native publishing, submissions and grade return still need separate checks.
- Local review forms protect partial notes when resuming a file that includes blank placeholders.

## What teachers can try in this branch

### Five-day generation check

#### Automatic recovery during generation

New approved units [check measured drawings](../tests/test_unit_grid_authoring.py) before independent review. A clear reference to a named grid can use the approved table directly. Ambiguous, mismatched or unprintable drawings go back to the writer. The [preflight](../tests/test_unit_visual_preflight.py) can target a single broken question without rewriting the others.

An eligible new question sheet that still fails a structural or blocking check can use one additional [worker attempt](../tests/test_unit_worker_recovery.py) before publication. The worker checks the original teacher, class, plan, work order and funds, claims that attempt once and requires a passing independent check. This does not retry exports, provider outages or billing failures. A synthetic five-day approval with six injected defects recovered those six slots in place across 36 jobs. The other 30 needed no recovery. These tests do not score the educational content of a live run.

The [trial guard](../tests/test_trial_settlement.py) freezes a reviewed set of 429 earlier completed receipts alongside the garden unit. The authorized 125% reserve applies only to those verified receipts. The playground test can borrow up to $12 of released checking capacity for writing while keeping the cumulative $100 ceiling and outstanding holds. These adjustments do not change teacher charges.

#### Checking unit corrections

The [unit worker](../src/lms_agents/inngest/functions/unit_review.py) can improve newly generated, approved measurement units that have a verified length and width table. It does not reopen old assignments, revised materials or accommodation copies. A teacher, class, plan, work order and credit check precede the single durable claim. A claim can cover a second targeted correction if the checker identifies another concrete problem. A scale clarification requires its own independent check. A failed edit cannot replace the earlier checked draft. Any unresolved finding stays visible. Only the teacher approves the plan, grades and sharing.

- The [independent check](../src/lms_agents/tools/unit_review_view.py) considers the displayed evidence. It distinguishes teaching days from assigned homework nights and student tasks from separate partner activities. A private oral follow-up on a warm-up key does not add another scored question.
- The [diagrams](../tests/test_rectangle_markings.py) use table values. The [print and Word tests](../tests/test_unit_references.py) cover repeated references and separate nightly rows. The [guided key](../tests/test_guided_study_key.py) requires an exact match for every original blank. Editing a prompt invalidates the fill.
- The [archive tests](../tests/test_archive_browser.py) cover reuse within one download and separation across downloads. Every batch uses an isolated offline browser context. Small downloads retain the 42-second render budget. Large downloads receive three seconds per file, capped at 120 seconds within the load balancer’s 180-second idle limit. The byte limits are unchanged.
- See the [current source inventory](STANDARDS_LAUNCH.md) for published lists and remaining gaps. Missing or unrecognized state identifiers cannot create a national fallback.

#### Playground trial

##### Retest of the 18 flagged materials

**One request, five days, 36 completed materials and no open automated findings.** The original 18 materials had 35 comments. In a new fictional Grade 4 class, the browser submitted the original request and approved the unedited proposal once. The worker revised 13 materials once and five twice. The other 18 did not need this review step. No one edited or retried an individual material. The browser downloaded 32 class files and 74 private kit files. This checks the Create, Week Plan and Downloads components, local API and workers with a supplied class and navigation shell. No grade, external assignment or production data changed.

The verification covered 81 question grids, the six terms shared with the vocabulary cards, the four assigned homework nights, the three private guided-note answers and the five-point untimed quiz. The day plan sets aside 19 minutes to start it. Friday’s practice deck uses some of the same measurements and results. Collect the practice materials before independent work.

The last live-assisted pass matched 147 saved OpenAI requests exactly and needed one new Sol check ($0.016 estimated). Across the correction attempts, 64 new Astra 6.2 and 84 Sol responses completed, with estimated usage of $3.24. The advanced visual plan reused the original Astra 6.3 response. This measures reproducibility on one unit. It does not measure the success rate on new requests.

The trial needed the authorized 125% reserve for the 201 verified original playground receipts. Both unknown playground calls retained their full holds. The cumulative estimates were $52.00 of metered usage and $95.99 with reserves and holds against the $100 trial limit. These estimates do not establish a provider balance or authorization to spend the difference.

Visual inspection caught a title-only homework key page and three missing introductory diagrams after the teaching text changed. The [four nightly keys](../tests/test_unit_references.py) now carry their own titles. The [editable slides](../tests/test_student_grid_slides.py) illustrate a unit edge, a closed ribbon and two equal paths. The last diagram shows the grouping in `2 × (length + width)` when the explanation teaches the rule. Practice questions do not get that formula.

The final export test repeated the whole request in a separate empty class with provider calls disabled. All 148 requests matched prior inputs. The content, keys and review reports matched for all 36 materials. Both browser downloads succeeded. The class ZIP includes the quiz, so share the individual files at the appropriate time. The teacher kit includes answers and stays private.

Local testing covered 490 regression tests, 697 planning cases and 5,889 synthetic delivery items. The first gallery of 73 documents had 339 pages and slides, including 182 slides. The class PDFs grew from 42 to 47 pages as writing space and references were added.

The follow-up browser replay used the same 148 responses offline. It switched between [scale drawings and the data table](../dashboard/src/components/next-week/PackageAppearance.jsx) on each of five days before approving the original proposal. All 36 materials matched the earlier content and keys. The [preview tests](../tests/test_package_preview.py) cover teacher scope and separation from stored lesson content. The five warm-ups now fit on a page each and the [large-print quiz](../tests/test_quiz_large_print_pages.py) shares the first question’s table with the directions. The 22 class PDFs now total 44 pages. The quiz still has 26 writing lines. Compare the remaining print cost with the available working space when trying the live package. Page counts do not establish visual quality.

The [Forms preview](../tests/test_google_forms_unit_sources.py) now withholds estimated scoring when the saved total, approved key, privacy check or processing status blocks transfer. Local fictional exports exercised Canvas, Schoology, Moodle and Teams. Actual imports, publication and grade transfers remain unverified.

In a subsequent [print test](../tests/test_warm_up_print.py), the five illustrated warm-ups took five student pages instead of seven. Each short task had four writing lines alongside the original diagram. Requested large print and explicit layout choices take precedence. The earlier browser ZIPs remain the record of that run.

##### Original baseline

**December 19 result — 36 of 36 jobs completed, with no hand edits or manual retries in the final run.** In a fresh isolated class, a single request produced five 40-minute plans. No assignments existed before the simulated teacher approved the unchanged outline. The authenticated API and real background workers then created 12 formats. Two jobs used their one automatic recovery. Tuesday's student deck now asks for a round trip because later questions already state the one-way distance. Friday's warm-up kept the corrected hint while repairing a unit cue. Independent checks and the download gate passed. No classroom publishing, grade changes or production deployment occurred.

The two authenticated downloads contain 32 class files and 74 files in the private kit, including the class copies. The plan, 106 scored prompts and keys, Monday–Thursday homework and a five-point quiz use the same four courts. Friday reserves 19 minutes to begin the untimed quiz. This request included no separate accommodation profile. All 18 materials with nonblocking notes remain visible in the [day-by-day checklist](../dashboard/src/components/next-week/LessonDownloads.jsx). Checkmarks are local reminders and cannot change a grade, approval or download decision. For Monday's teaching slide 9, clarify that the left edge's label belongs on the opposite right edge. On Tuesday distinguish a round trip on one edge from a complete circuit. Close the worked examples for independent assessment. Some examples use the same numbers as the quiz.

The final pass reused 105 exact OpenAI responses and made three new live calls. This tests the workflow and changed prompts, not 108 independent fresh samples. Across playground attempts, 113 Astra 6.2, one Astra 6.3 and 87 Sol calls completed. The first 503 retained its full hold. Playground usage was an estimated $9.78, including $0.15 for the final pass. The cumulative grant trial recorded $48.76 of estimated usage and $96.32 including outstanding holds and reserves against $100. These are local cost estimates. The test did not generate new paid images.

The [exit tickets](../tests/test_exit_ticket_record.py) print a named reference row or a blank comparison chart from verified dimensions. [Teacher board drawings](../tests/test_measured_boards.py) show real edges and corners for measured grids. [Large-print quiz checks](../tests/test_quiz_large_print_pages.py) keep the comparison organizer and final total on their intended pages. The private kit cautions teachers about worked examples. In a separate, rolled-back follow-up exercise, five of six fictional students missed the question about equal area and different perimeter. These simulated results cannot establish learning gains.

##### Browser and export verification

A separate browser test connected the actual Create, Week Plan and Downloads components to a local authenticated API. Its class context and navigation shell were supplied by the test. One preview and one approval created all 36 materials in a new class. All 108 requests matched saved OpenAI responses, with external model access disabled. The browser downloaded both ZIPs. The daily plans, content, answer keys and archive paths matched the live-assisted test. The new class had its own download revision.

The final PDF, Word plan and PowerPoint inspection covered 73 documents with 331 pages and slides, including 183 slides. The two large-print quiz files each have six pages. The first version used seven for students and eight for the teacher. The gallery was checked at five widths from 320 to 1366 pixels. A [local Forms draft](../tests/test_google_forms_unit_sources.py) kept five diagrams, six copies of the reference table and five manually graded points. Removing a required diagram or changing an approved dimension blocked the draft. The four direct LMS pilots declined this illustrated quiz because they could not preserve its supporting material. No remote draft or import was attempted.

Separately, four [editable Word exports](../tests/test_quiz_word_reference.py) preserved 11 prompts, matching answers, the study table and the private scoring guide. The two six-page quiz files and two four-page study guides were inspected in Word. The student quiz keeps the larger type and working area. These are additional exports outside the package ZIP.

The [visual audit](TEACHER_VISUAL_AUDIT.md) includes eight optional layout comparisons. Browser tests used synthetic responses with no teacher scores retained. No classroom quality grade has been inferred from the file checks.

##### Earlier attempts

One Grade 4 request specified rectangular playground courts, a fixed table of four measurements, five illustrated worksheets and four homework nights. The browser component and authenticated API were tested separately using the same request and unchanged approval. The first attempt stopped after an OpenAI 503. A clean repeat used previously completed exact requests and new live calls. It completed 33 of 36 jobs. One deck still needed review and three question sheets failed. Download remained blocked. No teacher edited the generated content.

The [deck checks](../tests/test_deck_measures.py) now catch references to unprinted brackets and drawings. A table can keep its [full caption](../tests/test_slide_edits.py) on a student slide. A [worksheet repair](../tests/test_unit_response_tables.py) can restore approved blank rows in a second question's chart without changing its key. A quiz can share a verified reference table with the checker and print renderer. The scheduled work block on an untimed quiz is a planning estimate. The [warm-up repair](../tests/test_unit_warm_up_recovery.py) keeps a corrected scaffold and asks for fresh review after removing a verified answer hint.

The next repeat passed the Monday deck check but stopped at the writing limit. One slide retry changed a layout unnecessarily. Also, a sibling assignment finishing earlier could tell the next writer to replace the teacher's fixed numbers. The [history tests](../tests/test_unit_generation_history.py) keep prior class work while excluding the current unit from that instruction.

The later offline rehearsal reproduced 24 passing jobs from exact saved model requests, including all five teaching decks. Twelve jobs required a new call. The [print checks](../tests/test_measured_unit_pages.py) exercise two-page measured worksheets, enlarged type and geometry-based covers. The [projection checks](../tests/test_classroom_slide_layout.py) cover row labels and one-row tables. An additional [budget guard](../tests/test_trial_settlement.py) allows this unit's writing and checking calls to share up to $6 of otherwise unused visual capacity when needed.

#### Earlier garden trial

A fictional fourth-grade class requested a complete garden measurement unit. Desktop and phone browser tests captured matching request and approval bodies with simulated responses. The captured bodies went separately through an authenticated local API, real Inngest queue and grant-limited OpenAI transport. The planner preserved the four measurements on all five days. Before approval there were zero assignments. Approval started 36 jobs across 12 formats. The live run reached 31 completed jobs, including one with a blocking review. Five writing jobs remained unresolved at the spending stop. No live package was released.

The check exposed a five-meter edge drawn with four intervals, a quiz timing mismatch and a homework schedule that extended past Thursday. Regression tests cover [exact named grids](../tests/test_rectangle_grid.py), [the shared printable](../tests/test_rectangle_plate.py), [approval and timing](../tests/test_package_activity_guidance.py), [homework nights](../tests/test_packet_selected_nights.py) and [retrying a blocked original](../tests/test_pack_retry_blocked.py). A separate local rendering exercise used corrected content, five test fixtures and simulated model checks. It is evidence for file delivery only.

The follow-up checks cover alternate answers that could receive credit despite an incorrect value, stale class settings on a retry, conflicting homework requests and the writing space above Word footers. The [authoring tests](../tests/test_unit_author.py) also verify that the teacher's usage is recorded separately from the masked lesson sent for visual planning.

#### December 19 live recovery

The six outstanding jobs now pass. In an isolated local copy of that approved plan, the teacher retry action regenerated only the homework packet, Tuesday worksheet, Wednesday warm-up, worksheet and task cards, and Friday quiz. Astra 6.2 wrote the replacements and Sol checked them. The six have 29 questions and 29 points in total. [Older approvals](../tests/test_legacy_unit_retry.py) retain Monday through Thursday homework and the 19-minute Friday quiz. All 36 jobs completed. The other 30 approved originals were preserved.

The original package still failed the download check because 12 older materials used typed characters for grids. In a separate draft, those 12 received measured diagrams and independent live review. Five required further edits to directions, accessible descriptions or grading. For example, the key accepts the three equal perimeters in any order. The [grid description](../tests/test_rectangle_grid.py) gives boundary lines when students must infer the row count. The [quiz print checks](../tests/test_quiz_print_reference.py) cover the shared table, teacher example, duration and three rows of seven squares.

The revised package passed the normal download validator inside a rolled-back transaction. It has 22 class PDFs, 10 presentations, 5 teacher guides and 30 keys or teaching notes. There are still 46 minor suggestions across 23 materials for teacher review. This was a resumed run followed by edited copies.

Local export checks covered 143 PDF pages, six Word plan pages and 181 slides. Separate [editable quiz and guide checks](../tests/test_quiz_word_reference.py) covered another 20 Word pages. The final versions keep full table headings on student slides, preserve the study guide’s worked diagram and [check printed text](../tests/test_printed_support.py) for split paragraphs and stranded credit lines. Friday’s existing directions still refer to question numbers as slide numbers. Review them before teaching, and use the printable grids where a tutorial needs a visual.

The recovery used 11 Astra writing and 32 Sol review calls. The estimated incremental cost was $1.60. Cumulative estimated usage reached $38.99 and the conservative total including reserves was $97.80 of $100. Only [verified completed calls](../tests/test_trial_settlement.py) in this unit qualified for the authorized 125% uncached cost reserve. All prior ledger records and the incomplete call’s full hold were preserved. These are local estimates, independent of the account balance.

A local [Forms draft test](../tests/test_quiz_word_reference.py) kept all five points for teacher marking, checked the images and reference rows and excluded the private example. No remote form was created. The study guide needs a worked diagram in its introduction, so its Forms export explains how to use the Word or PDF copy. The same quiz and key were exercised separately with six fictional students. The follow-up excluded drafts and other classes, and withheld comparisons for stale keys and insufficient evidence. Classroom impact remains unmeasured.

### Practice before assessment

For a completed unit that contains both kinds of materials, [Practice only](../tests/test_lesson_downloads.py) excludes quiz and test files on the server. The full class ZIP still includes formal assessments. The teacher kit remains private. A change to any file, including the omitted assessment, requires a fresh review of the list.

### Teacher walkthrough

Start in **Create** with one request for a complete lesson or a two-to-five-day unit. [Follow the package walkthrough](CREATE_PACKAGES.md) to inspect the grade-band sample, adjust dates and supports, approve the outline and download separate class and teacher files.

1. In **Week Plan**, choose a lesson or a unit, then open a day in the preview. Edit the objective, terms, example, fact, source, illustration directions and scoring evidence. Choose teaching and student slides, a guide, guided notes, study materials, assessments and selected support copies. See [package checks](../tests/test_complete_week_package.py). Save the outline and approve the resulting revision. Artwork and final pages come after approval.
2. In **Week Plan**, choose a shared diagram on an eligible science outline. Use **Edit visuals** on an unused package worksheet to compare each linked version and review any skipped questions. In **Create**, try a different worksheet appearance or edit an eligible question's layout. Compare the proposed revision and save it separately. Reopen the original to check the corrected key and unchanged questions. Materials tied to approved plans have separate revision rules.
3. From an eligible text-only homework packet, select **Try one page**. Compare the writing space at full size before saving a separate copy. The original remains the class default.
4. In **Grades**, use approved results to open **Plan tomorrow from these results**. Review the evidence and the proposed focus before adding a note to Week Plan.
5. In a new interactive diagram, select parts by mouse, touch, or keyboard. Students can retry for practice. The result records the first selected part for each question. A teacher reviews scores before any grade transfer.
6. On the public homepage, switch grade bands, inspect the student and teacher copies and try the print versions. These are fixed demonstrations without per-visitor generation.

## Optional development checks

- [Stage a jurisdiction from its official publications](STANDARDS_REVIEW.md#build-from-the-agency-files). Confirm the preview scope and compare the candidate to the active list. The inactive import checks the stored wording again. The 48-jurisdiction rehearsal was rolled back. No framework was approved or activated.
- With the local dashboard running, use `python -m scripts.check_lesson_preview --port 3000` to check public lesson controls in Playwright. Use `--chromium PATH` for an installed Chromium binary. It restricts navigation to the loopback server and blocks API and analytics requests. The keyboard checks cover both Enlarge buttons, heading levels, every grade band and format, visible focus and returning to the original button. The layout checks measure labels and exercise the third slide across phone, landscape and desktop sizes.

- For early literacy, ask for five days of blending, segmenting, contrasting two vowels, changing a sound and reading connected text. Check adult directions against the actual student print. On Friday, listen to the oral responses. A blank Forms response carries no evidence of decoding. See the [scoring and export tests](../tests/test_quiz_scoring.py).
- For Spanish II, try a festival schedule with an invitation, a preference, a polite refusal with an alternative and a meeting confirmation. Compare the tutorial with the information actually on the slide. Check that each speaker models the required moves, that “Puedo” appears once per goal and that the printed quiz and lesson allow the same time. See the [package checks](../tests/test_package_activity_guidance.py).

- Run the [development checks](DEVELOPMENT.md) and the repository's [CI workflow](../.github/workflows/ci.yml) against a clean database. Keep generated reports outside source control.
- Run `python -m scripts.assessment_benchmark --all-strands --delivery` for the 697 planning cases and 5,889 synthetic delivery items. These checks exercise plans and delivery rules. See [live package repeats](K12_FIELD_TRIAL.md#complete-package-repeats) for the Grade 7 live lesson, the Grade 3 adapted trial and the cumulative grant ledger.
- Run `python -B -m src.lms_agents.tools.teaching_examples --coverage` for approved counts and missing examples by subject and band. Keep student data, private work and held-out examples out of this collection.
- Follow the [public source checks](STANDARDS_REVIEW.md) before staging a standards batch. Review an actual catalog and its edition before any activation.
