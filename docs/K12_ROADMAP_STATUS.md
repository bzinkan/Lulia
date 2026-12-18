# Lulia K–12 implementation status

Development branch · December 18, 2026 · [Draft PR 229](https://github.com/bzinkan/Lulia/pull/229)

**The 14-phase plan is incomplete.** The branch contains working features, verification tools and pilots. A successful build cannot establish classroom quality, production coverage or customer outcomes. No production release is recorded here.

## What teachers can try in this branch

1. In **Week Plan**, choose a lesson or a unit, then open a day in the preview. Edit the objective, terms, example, fact, source, illustration directions and scoring evidence. Choose teaching and student slides, a guide, guided notes, study materials, assessments and selected support copies. See [package checks](../tests/test_complete_week_package.py). Save the outline and approve the resulting revision. Artwork and final pages come after approval.
2. In **Create**, try a different worksheet appearance or edit an eligible question's layout. Compare the proposed revision and save it separately. Reopen the original to check the corrected key and unchanged questions. Materials tied to approved plans have separate revision rules.
3. From an eligible text-only homework packet, select **Try one page**. Compare the writing space at full size before saving a separate copy. The original remains the class default.
4. In **Grades**, use approved results to open **Plan tomorrow from these results**. Review the evidence and the proposed focus before adding a note to Week Plan.
5. In a new interactive diagram, select parts by mouse, touch, or keyboard. Students can retry for practice. The result records the first selected part for each question. A teacher reviews scores before any grade transfer.
6. On the public homepage, switch grade bands, inspect the student and teacher copies and try the print versions. These are fixed demonstrations without per-visitor generation.

## Delivery ledger

| Phase | Working in development | What still blocks completion |
| --- | --- | --- |
| 1. Reliability | Safer early-grade targets, checked adaptations, scoped standards, essential graphics, [one-page homework safeguards](../tests/test_compact_homework.py) and [class print isolation](../tests/test_optional_print_copies.py). | Exercise remaining accommodation combinations, printers and destinations. Extend preflight to every passage, equation and page break. |
| 2. OpenAI | [Central routing](OPENAI_USAGE_AND_REVIEW.md), owner estimates, an isolated trial ledger and [four-model development results](K12_FIELD_TRIAL.md). Astra 6.2 writes, Astra 6.3 handles advanced visual reasoning, Sol checks and Sunburst paints. | Validate these roles on complete resources with blinded teachers. Reconcile metering and funding before any further funded trials. Verify the release environment separately. |
| 3. Visual audit | [Screen audit and weighted scorecard](TEACHER_VISUAL_AUDIT.md), public product comparisons and [print regression matrix](../tests/test_resource_print_matrix.py) covering color, monochrome and key pages across 48 cells. | Finish assistive technology, student, sign-in, administration and failure-state reviews. Obtain independent judgments against the 85 and 90 targets. |
| 4. Visual generation | Worksheet looks, shared figures, diagram geometry, per-item layout and drawing edits, revised early-grade headings, cut-apart cards, optional shorter homework and [slide layout checks](../tests/test_classroom_slide_layout.py). | Complete photo and asset selection, cross-lesson styling and remaining diagram controls. Check the final files at live destinations. |
| 5. Teaching guidance | [Instructional guidance](../tests/test_learning_design.py) spans 12 subject families and four bands. Individual grade and course context affect planning. | Validate the actual course catalog with teachers. Review each discipline's prerequisites, misconceptions, scaffolds and assessments. |
| 6. Examples | [Review library](../src/lms_agents/tools/teaching_examples.py) contains 240 exemplar drafts and 144 annotated failures. Every band and family has five exemplars and three failures. Two visual references are separate. Unreviewed tasks stay out of generation. | **0 of 384** approved. Require a specialist to solve, correct and sign off on each exact version. Expand and review the separate visual collection. |
| 7. Preferences | Class settings, saved supports and appearances plus one-time question count, difficulty and worked-example choices in Create and Week Plan. Reset returns to class defaults. | Extend remembering from edits to page length, visual density, activities and slide controls. Verify opt-out across destinations. |
| 8. Complete lessons and units | Editable outline, exact-revision approval, shared lesson context, durable jobs for teaching slides and guided notes, selected versions, teacher key links and selective rebuild. The [package tests](../tests/test_complete_week_package.py) exercise the format choices. | Verify a complete 14-format live build and multi-week continuity. Review every accommodated version. A successful request alone cannot establish content quality. |
| 9. Next instruction | [Review and reassessment](../tests/test_tomorrow_plan.py), approval before Week Plan and responsive charts with denominators for both assessments. Charts describe responses, even when different papers were collected. | Validate the full reteach and reassessment cycle with teachers, including thin evidence and key changes. Do not infer matched student growth from class totals. |
| 10. Standards | [Official publication index](STANDARDS_REVIEW.md) covers 166 of 2,652 core cells across CA, FL, GA, NJ, OH and OR. Of these, 122 have wording fingerprints. Import previews are read-only. | **2,486 cells lack a publication index.** Check wording, edition, licensing, course and teacher scope before activation. No new activations or production audit. |
| 11. Destinations | Destination warnings, essential graphics, [Forms draft checks](../tests/test_google_forms_draft.py), shared slide layout and text readback. Fifteen sample slides inspected in native PowerPoint. | Verify Google conversions, real Word and printer output, submissions, approved transfers, pacing, HMH, IXL, OptionC and Reader. Inspect any remote draft that fails verification. |
| 12. Additional LMS | [Canvas QTI and Moodle XML](ASSESSMENT_EXPORT_PILOT.md) have separate off-by-default gates. Both check ownership, points, keys and unsupported content before download. | Test actual imports in fictional classes. Schoology and Teams workflows and live pilots remain open. |
| 13. Product experience | Four public lesson collections, Library discovery and dashboard improvements, and separated interaction measurements. | Finish real thumbnails across resource types and the marketing asset collection. Run a powered homepage comparison through retention and purchase before reporting conversion effects. |
| 14. Release | Reproducible automated checks and fictional pilot materials. | Blinded teacher review across the four pilot groups, specialist review, operational monitoring, PR and exact main-commit CI, authorized AWS release and verified production smoke tests. |

## How to verify the next increment

- Run the [development checks](DEVELOPMENT.md) and the repository's [CI workflow](../.github/workflows/ci.yml) against a clean database. Keep generated reports outside source control.
- Run `python -m scripts.assessment_benchmark --all-strands --delivery` for the 697 planning cases and 5,889 synthetic delivery items. These checks exercise plans and delivery rules. See [trial scope](K12_FIELD_TRIAL.md) for the smaller live comparison.
- Run `python -B -m src.lms_agents.tools.teaching_examples --coverage` for approved counts and missing examples by subject and band. Keep student data, private work and held-out examples out of this collection.
- Follow the [public source checks](STANDARDS_REVIEW.md) before staging a standards batch. Review an actual catalog and its edition before any activation.
- Collect the same teacher ratings on early literacy, elementary science, middle-school math and high-school world languages. Record defects and time to a usable file. A factual, accessibility or key defect blocks distribution regardless of the visual score.

Release status belongs to the exact tested commit. Follow the [AWS runbook](AWS_DEPLOYMENT_PLAN.md) after authorization. Keep grading decisions and publishing under teacher control.
