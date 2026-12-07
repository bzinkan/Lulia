# Grades 6–12 humanities pilot

Create and Next Week accept attributed prose or poetry for close reading, paired reading, corroboration and classroom DBQs. The teacher sees each text before generation. The assignment stores the ordered source editions with the questions and the key. In Review, the teacher marks the writing criteria and approves the grade. Source-free essay planning is also supported.

## Availability

Apply the database migrations through `0070` before running the pilot. Authorized administrators enroll individual test teachers through the existing feature override for `humanities_sources_pilot`. The default is off. An account outside the pilot can still open its completed materials. Single-passage repairs and the photorealistic image style work independently of enrollment.

In Create, select a grades 6–12 English or social studies class. Open **Reading, writing and primary sources**, choose an activity, and attach the texts in the order students should read them. For poetry, choose line numbering. Review each title, attribution and excerpt before choosing **Create activity**. From the saved sheet, create teaching slides or student slides. The same source picker is available by day in Next Week.

Pasted readings belong to the authenticated teacher. Their classes can reuse a finished version. The Community sharing check also applies to copies and derived materials.

## Ohio course standards

In Curriculum, enrolled teachers can preview candidates in **Edit course standards**. Saving applies the teacher’s choices to their course, including an empty selection. Other teachers can choose their own standards. Automatic ELA and social studies presets require a curriculum reviewer’s receipt for the matching Ohio edition.

To review a preset, open the editor for an enrolled course with no saved selection and inspect its authenticated course-standards response with `include_available=true`. Match every ID in `recommendation_candidates` to its code and wording in `available_standards`, then check coverage against `recommendation_source`. After review, add an entry to `src/lms_agents/config/ohio_humanities_reviews.json` keyed by the returned `recommendation_preset`. Set `digest` to the inspected `recommendation_digest`, `reviewer` to the reviewer’s name, and `reviewed_at` to the review date (YYYY-MM-DD). Deploy the receipt with the application. A changed code, wording, framework, grade, grouping or source URL requires a new review.

## Collection and maps

The candidate collection contains two ELA pairs, two history pairs and a seven-document AP U.S. History investigation about the federal suffrage amendment. A human editor compares the exact excerpt with its linked edition, checks attribution, reuse rights, grade suitability and the prompt, then records the review for that edition. These commands display the candidate sets and one complete review packet.

```sh
python -m scripts.review_humanities_sources --list
python -m scripts.review_humanities_sources --show suffrage-debate
```

The review tool's `--help` explains how to record the reviewer's name and the inspected digest. A change to a source, prompt or document order invalidates the receipt. AP practice uses an original prompt and an independently worded seven-point practice rubric. Compare it against the exam description and scoring guide each time the practice set is revised. [AP U.S. History course and exam description](https://apcentral.collegeboard.org/media/pdf/ap-us-history-course-and-exam-description.pdf) · [College Board scoring guidelines](https://apcentral.collegeboard.org/media/pdf/ap26-sg-us-history.pdf)

Two pilot maps cover the movement of the seat of Congress and trade on the Erie Canal. Before enabling `HUMANITIES_MAPS_PILOT=1` for the pilot environment, have a reviewer compare the dates, labels and connections to the credited sources, read the accessible description and inspect a black-and-white print. [U.S. Senate Historical Office](https://www.senate.gov/about/historic-buildings-spaces/meeting-places.htm) · [National Park Service](https://www.nps.gov/places/erie-canalway-national-heritage-corridor.htm)

## Classroom release decision

Recruit one ELA and one history teacher in each grade band. Each teacher teaches from the exported material. Give the comparison a decisive detail in the final paragraph of the second document. Ask a student to find it, then check that the key explains how the two texts support its answer. Repeat after a question edit, an accommodation and reopening the saved version.

Record the subject, grade band, assignment version, output format, question number, missing or incorrect evidence and any correction the teacher made. In Create, **Report a problem** records a source reference, export omission, key correction or layout correction with the assignment version. Existing assignment events carry the report category. Generation logs count rejected evidence checks by activity. Keep excerpts and student responses out of the pilot log.

For images, check one literary scene and one historical reconstruction in both teaching and student slides. Check a printed illustrated worksheet for contrast. Inspect period details and the visible reconstruction caption. Classroom release requires all four teachers to teach without supplying missing evidence or repairing the key. Use their corrections to select the next source sets and maps.

## Assisted scoring

Live writing criterion scores are teacher-entered. To evaluate suggestions separately, have two teachers independently score the same de-identified essays. Assess each high-confidence positive suggestion against the essay and source evidence. Supply the blinded criterion scores, abstentions and review outcomes to the offline evaluator. It reports teacher-to-teacher and model-to-teacher agreement, coverage and unsupported awards. Its module documentation includes an example input row.

```sh
python -m scripts.evaluate_writing_rubrics path/to/comparisons.json
```

Consider a scoring pilot only after agreement is comparable to a second teacher and reviewers find zero unsupported high-confidence awards. The classroom trials, editorial approvals and scoring comparison each require separate evidence.
