# Assessment export pilot

Lulia offers a teacher-only QTI 1.2 ZIP for a limited Canvas import trial. The pilot is off by default. Set `LULIA_QTI_PILOT_TEACHERS` to a comma-separated list of teacher UUIDs in an approved test environment. Removing the IDs disables further downloads. Existing downloaded packages contain answer keys and belong in private teacher storage.

A participating teacher opens a completed quiz and chooses the QTI download from the export menu. The authenticated endpoint checks ownership and assessment holds. It builds the package locally without connecting to Canvas, creating a class, publishing, reading student responses or transmitting grades.

The pilot handles 1 to 100 plain-text, single-answer multiple-choice questions with 2 to 10 choices, one clear key and positive whole-number points. It preserves teacher corrections. Supporting passages, visual tasks, rich notation, extra scoring criteria and unsupported question types require a different format. Use the existing Word or PDF export for those quizzes.

[Canvas documents QTI import](https://community.instructure.com/en/instructure/kb/articles/660996-unknown). The format follows the [1EdTech QTI 1.2 assessment guidance](https://www.imsglobal.org/question/qtiv1p2/imsqti_asi_bestv1p2.html) and its [multiple-choice example](https://www.imsglobal.org/question/qtiv1p2/imsqti_litev1p2.html). Local ZIP and XML tests verify the manifest, item order, choices, Unicode, corrected keys, points and access controls. They do not establish Canvas acceptance. Before expanding access, import a fictional package into the intended sandbox quiz engine and compare the directions, every choice, point values, key, scoring and student preview. Keep it unpublished during review.

Google Forms is a separate integration. Lulia requests an unpublished draft using the [Forms create API](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms/create). Missing drawings, refused items or unsuccessful publication withhold the student link. Invalid point values stop creation. Review the draft in Forms before sharing. The offline regression suites use mocked Google responses and no external accounts.

```sh
python -m pytest tests/test_qti.py tests/test_export_fidelity.py tests/test_quiz_to_google_form.py
```

Run the complete suite in the local Compose stack for the route tests.

## Student reference tables

The Canvas, Moodle, Schoology and Teams pilots preserve a small public quiz table as labeled rows in the directions. A row might read “Station: North & West · Temperature in °C: −4”. The same text appears before each question marked to repeat the table. Google Forms uses separate text blocks for these rows. No rows become graded items. The directions carry the printed time allowance when present. Confirm any timer setting separately in the destination.

The [shared reference checks](../src/lms_agents/tools/google_exports.py) reject malformed public tables, missing required unit records and references to nonexistent questions. Private tables stay private. If the lesson requires the table, hiding it blocks export. The four text-only pilots still decline diagrams. When a destination limit would cut off the expanded directions or question, shorten the text or use Word or PDF. Never remove required measurements to make a quiz fit.

The [offline tests](../tests/test_quiz_transfer_references.py) compare the Google Forms plan with the actual QTI, Moodle XML, Schoology cartridge and Microsoft Forms Word files. For sandbox review, preview the instructions and each repeated row on a student-sized screen. Verify the units, signs, question numbering, corrected answer and total. Check that the import kept the table with its questions. Record the result for each destination before enabling broader use.

## Moodle question bank

A local rehearsal on Moodle 5.3.2 (build 20261207, PHP 8.4.29, PostgreSQL 18.1) imported three fictional XML files into separate private banks and hidden quizzes. Native scoring matched all 64 combinations for the three-question garden quiz and all four combinations each before and after a weather key correction. With the same responses the corrected score changed from 2/5 to 5/5. Check each response against the expected key because the score distributions alone were identical.

The directions showed 12 minutes but the native time limit stayed at zero. Both the file instructions and destination preview now prompt teachers to set the quiz timer separately. A second local pass used a non-admin editing teacher and two fictional learners. The hidden course denied normal student access. A temporary course-only permission let enrolled test learners enter, then was removed. The teacher imported all three files. Six saved attempts matched the native Moodle gradebook. The garden scores were 3/3 and 1/3. The weather scores of 2/5 and 5/5 changed to 5/5 and 2/5 with the corrected key. Learners could reload their responses but could not edit the question bank, inspect a classmate’s attempt or retake a single-attempt quiz. With the 720-second timer set manually, a simulated deadline triggered submission.

Four more XML files (first sounds, food chains, unit rates and language directions) produced eight saved attempts and twelve teacher marking actions. The local run used scripted forms, a non-admin teacher and two fictional learners. An independent database session reconciled all eight final scores with the quiz and gradebook. The original responses and the second learner’s 2/2 stayed unchanged.

**After correcting a mark, recheck visibility for the entire quiz.** With Moodle review marks disabled (`reviewmarks=0`), Moodle stored a provisional score immediately. The teacher marked and released a 1.5/2, then corrected it to 1/2. The correction hid the grade item for both learners until the teacher released it again. Confirm intended visibility before releasing. This check ran only inside the isolated local installation. It provides no evidence of remote grade transfers.

### Browser submission and gradebook check

On December 21, 2026, an isolated Moodle 5.3.2 site loaded four fictional two-question banks through the XML importer. Two fictional learners used Chromium to open the activities, choose answers, review the saved state and submit all four quizzes. The teacher used the Moodle report and correction screens. The site had no external network or exposed ports. All marks were scripted test values.

| Quiz | First attempt | Classmate | Narrowest browser width |
| --- | ---: | ---: | ---: |
| First sounds | 2/2 | 1/2 | 390 px |
| Food chains | 1/2 | 2/2 | 320 px |
| Unit rates | 2/2 | 1/2 | 390 px |
| Directions | 1/2 | 2/2 | 390 px |

- All eight finished attempts matched quiz results, gradebook records and teacher CSV rows. Match each learner by the roster identifier and exclude the average row. Both fictional learners had the same display name.
- On Food chains the teacher changed the second question from zero to half credit, then back to zero. The teacher CSV tracked the intermediate 1.5/2 and the corrected 1/2. Repeating the correction with both attempts present left the classmate at 2/2. The grade columns stayed hidden under this test policy. The learner could see completion with no score, answer key or repeat attempt.
- At 320 and 390 CSS pixels, the Moodle page extended four pixels past the viewport. The directions and question blocks fit. Both choices per question were reachable when scrolled into view. Check fixed navigation and scrolling on the target theme and physical devices.

The import and course setup were scripted. A CSV readback checks what the destination recorded. A transfer to another gradebook, teacher approval in a real class and school-specific access controls still require an authorized pilot.

### School sandbox requirements

The separate Moodle XML download is disabled by default. In an authorized test environment, set `LULIA_MOODLE_PILOT_TEACHERS` to the comma-separated IDs of participating teachers. The Canvas setting does not grant Moodle access. Removing access stops new downloads. Keep existing files private because they include answers.

The [exporter](../src/lms_agents/tools/moodle_xml.py) uses an ungraded description for instructions and plain-text, single-answer multiple-choice questions. Teachers should check unsupported assets or grading rules before exporting. The export stays local and does not create or publish an assignment. The [tests](../tests/test_moodle_xml.py) exercise the generated XML and access checks.

For the sandbox pilot, use a fictional class, import the XML into a private question bank, then build an unpublished quiz. Include the description, compare order and point values, preview all choices and check a known right and wrong response. Verify the final quiz total separately. Record the Moodle version and differences before expanding access. See the Moodle documentation on [question XML](https://docs.moodle.org/503/en/Moodle_XML_format) and [descriptions](https://docs.moodle.org/503/en/Description_question_type).

## Check the Canvas package before import

Regenerate earlier pilot ZIPs containing quiz instructions. The assessment directions must nest `material` inside `presentation_material/flow_mat`. This requirement is specific to the QTI assessment. Leave item prompts and Common Cartridge rubric paths separate. A quiz with no instructions, timing or public table omits the directions element.

Check `assessment.xml` against the [1EdTech QTI 1.2.1 schema](https://www.imsglobal.org/xsd/ims_qtiasiv1p2p1.xsd) and `imsmanifest.xml` against the [content package schema](https://www.imsglobal.org/xsd/imscp_v1p1p4.xsd). Use the matching W3C namespace schemas locally. The December 20 rehearsal checked seven fresh fictional downloads, 14 answer keys and 63 pairs of responses including skips. All seven assessments and manifests passed. The [export tests](../tests/test_qti.py) check the element paths without downloading schemas in CI. A successful file check still requires separate student preview and scoring verification in the target Canvas engine.

## Schoology and Teams handoffs

Both downloads start disabled. Set `LULIA_SCHOOLOGY_PILOT_TEACHERS` or `LULIA_TEAMS_PILOT_TEACHERS` to the comma-separated teacher UUIDs for that pilot in an authorized sandbox. Neither switch enables another destination. Removing a teacher stops new downloads. The archives already downloaded contain answers and must stay private.

The [shared quiz check](../src/lms_agents/tools/quiz_transfer.py) accepts 1–100 numbered single-answer multiple-choice items with 2–10 distinct plain-text choices each. It checks the teacher-corrected key and whole-number points. Use a different format for supporting passages, artwork, rich equations, rubrics or manual scoring. A quiz on hold cannot be downloaded. Lulia never signs into either service, imports, publishes, assigns or returns grades. The teacher controls each transfer.

### Schoology Personal Resources

The [Schoology exporter](../src/lms_agents/tools/schoology.py) writes a Common Cartridge 1.3 file with one QTI assessment and its key. Each item must be worth one point. PowerSchool describes point resets for its [legacy cartridge converter](https://uc.powerschool-docs.com/en/schoology/latest/common-cartridge-converter). Until direct 1.3 scoring has been checked in a private course, this pilot refuses weighted quizzes. Keep the title within 200 characters and other fields within 4,000 characters each. Avoid emoji and confirm the school still offers [tests and quizzes](https://uc.powerschool-docs.com/en/schoology/latest/test-and-quiz-question-types).

1. In a fictional class, prepare a two-question quiz with one correct answer in each position. Download the private `.imscc` file.
2. Under [Personal Resources](https://uc.powerschool-docs.com/en/schoology/latest/personal-resources), use the additional options menu to import Common Cartridge 1.3 into a new private collection. Keep the cartridge intact.
3. Check directions, punctuation, question order, choices and the key. If the school permits a private test course, preview there with no students enrolled. Verify two correct answers earn two points and one wrong earns one. Leave the quiz unpublished.

A local fictional two-item cartridge passed the manifest and assessment XML schemas in the [1EdTech 1.3 specification](https://www.imsglobal.org/cc/index.html). See the [implementation guide](https://www.imsglobal.org/cc/ccv1p3/imscc_Implementation-v1p3.html). Schoology import behavior still requires the sandbox checks above.

### Microsoft Forms and Teams for Education

The [Teams exporter](../src/lms_agents/tools/teams_quiz.py) creates a private ZIP. Pilot limits are 90 characters for the title, 500 for directions, 1,000 per single-line question and 300 per single-line choice. Microsoft documents a 10 MB import limit and excludes US Government Clouds from [Forms Quick Import](https://support.microsoft.com/en-gb/forms/convert-a-word-or-pdf-form-or-quiz-to-microsoft-forms).

1. Download a fictional two-question quiz worth two and three points. Unzip privately. In Forms choose **Quick Import**, **Upload from this device**, then only `Import into Forms.docx` and **Quiz**. Keep `Private - scoring checklist.txt` and the ZIP off the upload screen.
2. Choose **Start review** and resolve every conversion warning. Check the directions and each choice against the Word file. Use the private checklist to enter correct answers and point values. Preview all correct, then just the second correct, and verify totals of five and three.
3. In a fictional class team, use [Assignments, Create, New Quiz](https://support.microsoft.com/en-gb/education/assignments/assign-quizzes-to-students-through-microsoft-teams) to select the reviewed quiz. Check the class and settings, then stop before assigning.

### Verification before widening access

[Local tests](../tests/test_assessment_handoffs.py) read back the manifest, choices and scoring rules, parse the import document separately from its key and check access and quiz holds. They do not exercise either provider. For each sandbox, record the date, product version where shown, supported import options, warnings and any lost formatting or scoring. Repeat after correcting an answer and verify that only the fresh download has the new key. Keep identifying information and private keys out of the report. Leave the pilot disabled where any required check fails.

```sh
python -m pytest tests/test_assessment_handoffs.py tests/test_qti.py tests/test_moodle_xml.py tests/test_export_fidelity.py tests/test_quiz_transfer_references.py tests/test_google_forms_unit_sources.py -p no:cacheprovider
node --test dashboard/tests/exportReview.test.mjs
```

## Isolated Moodle gradebook rehearsal

On December 21, 2026 a disposable Moodle 5.3.2 installation imported four two-question Lulia XML quizzes into separate hidden banks. Each included ungraded directions. In addition to 36 scoring patterns, two fictional learners with logins disabled submitted each quiz through Moodle's native question and attempt APIs. All eight persisted attempts passed through submitted and finished states. Sixteen responses were checked.

For each quiz, verify these results before assessing a hosted integration.

1. Read the two initial marks of 1 and 2 out of 2 from the gradebook by learner ID.
2. Correct the first mark to 1.5 with a local gradebook override. Expect one new history entry and an unchanged second mark and history.
3. Repeat the correction. Expect no duplicate grade or extra history entry.
4. Resynchronize quiz grades. The override should remain 1.5 and the second mark 2. Recheck the original attempt scores and confirm the course, activities and grade items are hidden.

All four cases passed. These checks used the local command line. A hosted submission, student login, teacher-approved Lulia transfer and external visibility check still require a designated fictional class.
